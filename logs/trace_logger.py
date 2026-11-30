"""Structured JSONL audit trace logger and centralized application logger."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import List, Optional

import config
from models import TraceEvent, utc_now_iso
from safety.guardrails import sanitize_for_log, safe_resolve_output_path

_TRACE_LOCK = threading.Lock()


def get_app_logger(name: str = "researchwatch") -> logging.Logger:
    """Return a configured centralized logger writing to logs/researchwatch.log."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        file_handler = logging.FileHandler(config.APP_LOG_PATH, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    return logger


class TraceLogger:
    """Thread-safe JSONL execution trace writer and reader."""

    def __init__(self, trace_path: Path = config.TRACE_LOG_PATH) -> None:
        self.trace_path = trace_path
        self.trace_path.parent.mkdir(parents=True, exist_ok=True)

    def log_event(
        self,
        run_id: str,
        event_type: str,
        stage: str,
        action: str,
        input_summary: str,
        result: str,
        status: str = "OK",
        duration_ms: Optional[float] = None,
        retry_count: int = 0,
        error_details: Optional[str] = None,
    ) -> TraceEvent:
        event = TraceEvent(
            timestamp=utc_now_iso(),
            run_id=run_id,
            event_type=event_type,
            stage=stage,
            action=action,
            input_summary=sanitize_for_log(input_summary),
            result=sanitize_for_log(result, max_length=400),
            status=status,
            duration_ms=round(duration_ms, 2) if duration_ms is not None else None,
            retry_count=retry_count,
            error_details=sanitize_for_log(error_details, max_length=400) if error_details else None,
        )
        line = json.dumps(event.to_dict(), ensure_ascii=False)
        with _TRACE_LOCK:
            with self.trace_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        return event

    def read_events(self, run_id: Optional[str] = None, limit: int = 500) -> List[TraceEvent]:
        """Read trace events from JSONL, optionally filtered by run_id (most recent last)."""
        if not self.trace_path.exists():
            return []
        events: List[TraceEvent] = []
        with _TRACE_LOCK:
            with self.trace_path.open("r", encoding="utf-8") as fh:
                for raw in fh:
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        data = json.loads(raw)
                        if run_id and data.get("run_id") != run_id:
                            continue
                        events.append(TraceEvent(**data))
                    except (json.JSONDecodeError, TypeError):
                        continue
        if limit and len(events) > limit:
            return events[-limit:]
        return events

    def export_run_trace(self, run_id: str, filename: str) -> Path:
        """Export trace events for a specific run_id to a JSONL file inside EXPORTS_DIR."""
        target = safe_resolve_output_path(config.EXPORTS_DIR, filename)
        events = self.read_events(run_id=run_id, limit=5000)
        with target.open("w", encoding="utf-8") as fh:
            for ev in events:
                fh.write(json.dumps(ev.to_dict(), ensure_ascii=False) + "\n")
        return target
