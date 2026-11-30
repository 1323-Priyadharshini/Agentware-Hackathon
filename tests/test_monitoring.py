"""Tests for bounded background monitoring worker."""

from __future__ import annotations

import time

from agent.orchestrator import ResearchAgentOrchestrator
from database.db import ResearchDatabase
from logs.trace_logger import TraceLogger
from models import RunConfig
from monitoring.scheduler import MonitoringWorker
from safety.guardrails import CancellationController


def test_monitoring_worker_bounded_execution_and_stop(tmp_path):
    db = ResearchDatabase(db_path=tmp_path / "mon.db")
    trace = TraceLogger(trace_path=tmp_path / "mon_trace.jsonl")
    orch = ResearchAgentOrchestrator(db=db, trace_logger=trace, cancellation=CancellationController())
    worker = MonitoringWorker(orchestrator=orch)

    # Disabled by default
    assert worker.get_state().is_running is False

    cfg = RunConfig(topic="autonomous agents", use_sample_data=True, min_relevance=0.1)
    started = worker.start(cfg, interval_seconds=5, max_iterations=1)
    assert started is True

    # Wait up to 3s for the 1 bounded iteration to complete
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline and worker.get_state().iterations_completed < 1:
        time.sleep(0.05)

    worker.stop(timeout_seconds=2.0)
    state = worker.get_state()
    assert state.is_running is False
    assert state.iterations_completed == 1
    assert state.total_new_papers >= 1
    assert state.last_success_at is not None
