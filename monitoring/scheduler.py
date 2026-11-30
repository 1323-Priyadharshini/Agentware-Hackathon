"""Bounded background monitoring scheduler for ResearchWatch AI."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from agent.orchestrator import ResearchAgentOrchestrator
from models import RunConfig, RunStatus, utc_now_iso
from safety.guardrails import GLOBAL_CANCELLATION


@dataclass
class MonitoringState:
    """Observable state of the autonomous monitoring worker."""

    is_running: bool = False
    interval_seconds: int = 300
    max_iterations: int = 50
    iterations_completed: int = 0
    last_check_at: Optional[str] = None
    last_success_at: Optional[str] = None
    next_check_at: Optional[str] = None
    last_new_papers: int = 0
    total_new_papers: int = 0
    total_duplicates_skipped: int = 0
    failure_count: int = 0
    recent_errors: List[str] = field(default_factory=list)
    last_run_id: Optional[str] = None


class MonitoringWorker:
    """
    Thread-based bounded monitoring service.
    Disabled by default until explicitly started by the user.
    Respects GLOBAL_CANCELLATION (Emergency STOP) and graceful shutdown.
    """

    def __init__(self, orchestrator: Optional[ResearchAgentOrchestrator] = None) -> None:
        self.orchestrator = orchestrator or ResearchAgentOrchestrator()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._state = MonitoringState()
        self._config: Optional[RunConfig] = None

    def get_state(self) -> MonitoringState:
        with self._lock:
            return MonitoringState(
                is_running=self._state.is_running,
                interval_seconds=self._state.interval_seconds,
                max_iterations=self._state.max_iterations,
                iterations_completed=self._state.iterations_completed,
                last_check_at=self._state.last_check_at,
                last_success_at=self._state.last_success_at,
                next_check_at=self._state.next_check_at,
                last_new_papers=self._state.last_new_papers,
                total_new_papers=self._state.total_new_papers,
                total_duplicates_skipped=self._state.total_duplicates_skipped,
                failure_count=self._state.failure_count,
                recent_errors=list(self._state.recent_errors),
                last_run_id=self._state.last_run_id,
            )

    def start(self, run_config: RunConfig, interval_seconds: int = 300, max_iterations: int = 50) -> bool:
        """Start background monitoring if not already running. Returns True if started."""
        with self._lock:
            if self._state.is_running:
                return False
            self._stop_event.clear()
            self._config = RunConfig(
                topic=run_config.topic,
                keywords=list(run_config.keywords),
                categories=list(run_config.categories),
                max_papers=run_config.max_papers,
                date_from=run_config.date_from,
                date_to=run_config.date_to,
                min_relevance=run_config.min_relevance,
                max_runtime_seconds=run_config.max_runtime_seconds,
                max_retries=run_config.max_retries,
                use_sample_data=run_config.use_sample_data,
                trigger_source="monitor",
            )
            self._state.is_running = True
            self._state.interval_seconds = max(5, int(interval_seconds))
            self._state.max_iterations = max(1, int(max_iterations))
            self._state.iterations_completed = 0
            self._state.next_check_at = utc_now_iso()

        self._thread = threading.Thread(target=self._loop, name="ResearchWatchMonitor", daemon=True)
        self._thread.start()
        return True

    def stop(self, timeout_seconds: float = 5.0) -> None:
        """Gracefully stop the monitoring worker."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout_seconds)
        with self._lock:
            self._state.is_running = False
            self._state.next_check_at = None

    def _loop(self) -> None:
        try:
            while not self._stop_event.is_set() and not GLOBAL_CANCELLATION.emergency_stop_active:
                with self._lock:
                    if self._state.iterations_completed >= self._state.max_iterations:
                        break
                    cfg = self._config
                    interval = self._state.interval_seconds

                if cfg is None:
                    break

                result = self.orchestrator.run(cfg)
                now = datetime.now(timezone.utc)
                next_dt = now + timedelta(seconds=interval)

                with self._lock:
                    self._state.iterations_completed += 1
                    self._state.last_check_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
                    self._state.last_run_id = result.summary.run_id
                    self._state.last_new_papers = result.summary.papers_accepted
                    self._state.total_new_papers += result.summary.papers_accepted
                    self._state.total_duplicates_skipped += result.summary.duplicates_skipped

                    if result.summary.final_status in {RunStatus.SUCCESS.value, RunStatus.PARTIAL.value}:
                        self._state.last_success_at = self._state.last_check_at
                    else:
                        self._state.failure_count += 1
                        if result.summary.error_summary:
                            self._state.recent_errors = (
                                [result.summary.error_summary] + self._state.recent_errors
                            )[:5]

                    if self._state.iterations_completed >= self._state.max_iterations:
                        self._state.next_check_at = None
                        break
                    self._state.next_check_at = next_dt.strftime("%Y-%m-%dT%H:%M:%SZ")

                # Wait in small increments so STOP/shutdown is responsive
                waited = 0.0
                while waited < interval:
                    if self._stop_event.is_set() or GLOBAL_CANCELLATION.emergency_stop_active:
                        break
                    step = min(0.5, interval - waited)
                    self._stop_event.wait(step)
                    waited += step
        finally:
            with self._lock:
                self._state.is_running = False
                self._state.next_check_at = None
