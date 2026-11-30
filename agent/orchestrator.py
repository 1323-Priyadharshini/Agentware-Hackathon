"""Autonomous multi-stage research agent orchestrator."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from database.db import ResearchDatabase, normalize_title
from logs.trace_logger import TraceLogger, get_app_logger
from models import (
    BriefingReport,
    Paper,
    RunConfig,
    RunStatus,
    RunSummary,
    WorkflowStage,
    utc_now_iso,
)
from safety.guardrails import (
    GLOBAL_CANCELLATION,
    CancellationController,
    detect_prompt_injection,
    validate_and_sanitize_run_config,
)
from services.analyzer import analyze_paper, generate_briefing, score_paper_relevance
from services.arxiv_client import ArxivClient, ArxivFetchError, is_within_date_range, validate_paper_record
from services.sample_data import get_sample_papers


@dataclass
class RunExecutionResult:
    summary: RunSummary
    accepted_papers: List[Paper] = field(default_factory=list)
    briefing: Optional[BriefingReport] = None


class ResearchAgentOrchestrator:
    """
    Executes the bounded, auditable multi-stage workflow:
    TRIGGER -> PLAN -> DISCOVER -> VALIDATE -> FILTER -> DEDUPLICATE ->
    ANALYZE -> SAVE -> GENERATE REPORT -> VERIFY -> COMPLETE.
    """

    def __init__(
        self,
        db: Optional[ResearchDatabase] = None,
        arxiv_client: Optional[ArxivClient] = None,
        trace_logger: Optional[TraceLogger] = None,
        cancellation: CancellationController = GLOBAL_CANCELLATION,
    ) -> None:
        self.db = db or ResearchDatabase()
        self.arxiv_client = arxiv_client or ArxivClient()
        self.trace_logger = trace_logger or TraceLogger()
        self.cancellation = cancellation
        self.logger = get_app_logger("orchestrator")

    def _check_limits(self, run_id: str, started_mono: float, max_runtime: int) -> Optional[str]:
        if self.cancellation.is_cancelled(run_id):
            return "Cancelled by user or emergency STOP."
        if (time.monotonic() - started_mono) > max_runtime:
            return f"Exceeded max runtime limit ({max_runtime}s)."
        return None

    def run(
        self,
        raw_config: RunConfig,
        progress_callback: Optional[Callable[[str, str], None]] = None,
    ) -> RunExecutionResult:
        run_id = f"run-{uuid.uuid4().hex[:10]}"
        started_at = utc_now_iso()
        started_mono = time.monotonic()

        summary = RunSummary(
            run_id=run_id,
            topic=raw_config.topic,
            trigger_source=raw_config.trigger_source,
            data_source="sample_fixture" if raw_config.use_sample_data else "arxiv_live",
            started_at=started_at,
            finished_at="",
            current_stage=WorkflowStage.TRIGGER.value,
            final_status=RunStatus.RUNNING.value,
        )

        def notify(stage: WorkflowStage, msg: str) -> None:
            summary.current_stage = stage.value
            if progress_callback:
                progress_callback(stage.value, msg)

        accepted_papers: List[Paper] = []
        briefing: Optional[BriefingReport] = None
        errors: List[str] = []

        try:
            # 1. TRIGGER
            notify(WorkflowStage.TRIGGER, f"Run {run_id} triggered ({raw_config.trigger_source}).")
            self.trace_logger.log_event(
                run_id, "RUN_TRIGGERED", WorkflowStage.TRIGGER.value, "trigger",
                f"topic={raw_config.topic}, source={raw_config.trigger_source}", "Run initialized", "OK"
            )

            # 2. PLAN
            t0 = time.monotonic()
            cfg = validate_and_sanitize_run_config(raw_config)
            summary.topic = cfg.topic
            notify(WorkflowStage.PLAN, f"Planned bounded search: max_papers={cfg.max_papers}, cats={cfg.categories}")
            self.trace_logger.log_event(
                run_id, "PLAN_CREATED", WorkflowStage.PLAN.value, "validate_and_sanitize_run_config",
                f"topic={cfg.topic}, max_papers={cfg.max_papers}, min_rel={cfg.min_relevance}",
                f"Categories={cfg.categories}, max_runtime={cfg.max_runtime_seconds}s", "OK",
                duration_ms=(time.monotonic() - t0) * 1000,
            )

            if reason := self._check_limits(run_id, started_mono, cfg.max_runtime_seconds):
                raise InterruptedError(reason)

            # 3. DISCOVER
            t0 = time.monotonic()
            notify(WorkflowStage.DISCOVER, "Discovering papers...")
            raw_papers: List[Paper] = []
            retries_used = 0
            if cfg.use_sample_data:
                raw_papers = get_sample_papers()
                summary.data_source = "sample_fixture"
                self.trace_logger.log_event(
                    run_id, "DISCOVER_SAMPLE", WorkflowStage.DISCOVER.value, "get_sample_papers",
                    "use_sample_data=True", f"Loaded {len(raw_papers)} sample fixture papers", "OK",
                    duration_ms=(time.monotonic() - t0) * 1000,
                )
            else:
                try:
                    raw_papers, parse_warnings, retries_used = self.arxiv_client.fetch_papers(
                        cfg, cancel_check=lambda: self.cancellation.is_cancelled(run_id)
                    )
                    for w in parse_warnings:
                        summary.failed_operations += 1
                        errors.append(w)
                    self.trace_logger.log_event(
                        run_id, "DISCOVER_ARXIV", WorkflowStage.DISCOVER.value, "arxiv_client.fetch_papers",
                        f"topic={cfg.topic}, categories={cfg.categories}",
                        f"Fetched {len(raw_papers)} raw entries", "OK",
                        duration_ms=(time.monotonic() - t0) * 1000,
                        retry_count=retries_used,
                    )
                except ArxivFetchError as exc:
                    summary.failed_operations += 1
                    errors.append(str(exc))
                    self.trace_logger.log_event(
                        run_id, "DISCOVER_FAILED", WorkflowStage.DISCOVER.value, "arxiv_client.fetch_papers",
                        f"topic={cfg.topic}", "Discovery failed", "ERROR",
                        duration_ms=(time.monotonic() - t0) * 1000,
                        error_details=str(exc),
                    )
                    summary.final_status = RunStatus.FAILED.value
                    summary.error_summary = "; ".join(errors)
                    summary.finished_at = utc_now_iso()
                    summary.duration_seconds = round(time.monotonic() - started_mono, 2)
                    self.db.save_run_summary(summary)
                    return RunExecutionResult(summary=summary)

            summary.papers_discovered = len(raw_papers)

            if reason := self._check_limits(run_id, started_mono, cfg.max_runtime_seconds):
                raise InterruptedError(reason)

            # 4. VALIDATE (and prompt-injection scan)
            t0 = time.monotonic()
            notify(WorkflowStage.VALIDATE, f"Validating {len(raw_papers)} discovered records...")
            validated: List[Paper] = []
            for p in raw_papers:
                ok, reason = validate_paper_record(p)
                if not ok:
                    summary.failed_operations += 1
                    errors.append(f"Validation failed for '{p.arxiv_id or p.title[:30]}': {reason}")
                    self.trace_logger.log_event(
                        run_id, "RECORD_INVALID", WorkflowStage.VALIDATE.value, "validate_paper_record",
                        f"id={p.arxiv_id}", f"Rejected: {reason}", "WARN"
                    )
                    continue

                injections = detect_prompt_injection(f"{p.title} {p.abstract}")
                if injections:
                    self.trace_logger.log_event(
                        run_id, "INJECTION_DETECTED", WorkflowStage.VALIDATE.value, "detect_prompt_injection",
                        f"id={p.arxiv_id}",
                        f"Untrusted text contained suspicious patterns ({', '.join(injections)}); treated strictly as data.",
                        "BLOCKED",
                    )
                p.run_id = run_id
                validated.append(p)

            self.trace_logger.log_event(
                run_id, "VALIDATE_COMPLETE", WorkflowStage.VALIDATE.value, "validate_batch",
                f"raw={len(raw_papers)}", f"valid={len(validated)}", "OK",
                duration_ms=(time.monotonic() - t0) * 1000,
            )

            if reason := self._check_limits(run_id, started_mono, cfg.max_runtime_seconds):
                raise InterruptedError(reason)

            # 5. FILTER (date range + relevance threshold + max_papers)
            t0 = time.monotonic()
            notify(WorkflowStage.FILTER, "Scoring relevance and filtering...")
            filtered: List[Paper] = []
            for p in validated:
                if not is_within_date_range(p.published_date, cfg.date_from, cfg.date_to):
                    continue
                score, explanation, tags = score_paper_relevance(p, cfg)
                p.relevance_score = score
                p.relevance_explanation = explanation
                p.topic_tags = tags
                if score >= cfg.min_relevance:
                    filtered.append(p)

            filtered.sort(key=lambda x: x.relevance_score, reverse=True)
            filtered = filtered[: cfg.max_papers]
            self.trace_logger.log_event(
                run_id, "FILTER_COMPLETE", WorkflowStage.FILTER.value, "score_and_filter",
                f"valid={len(validated)}, min_rel={cfg.min_relevance}",
                f"filtered={len(filtered)}", "OK",
                duration_ms=(time.monotonic() - t0) * 1000,
            )

            if reason := self._check_limits(run_id, started_mono, cfg.max_runtime_seconds):
                raise InterruptedError(reason)

            # 6. DEDUPLICATE (in-batch + against SQLite library)
            t0 = time.monotonic()
            notify(WorkflowStage.DEDUPLICATE, "Removing duplicates...")
            seen_ids: set[str] = set()
            seen_titles: set[str] = set()
            unique_papers: List[Paper] = []
            dups = 0
            for p in filtered:
                norm_t = normalize_title(p.title)
                if p.arxiv_id in seen_ids or norm_t in seen_titles or self.db.has_paper(p.arxiv_id, p.title):
                    dups += 1
                    continue
                seen_ids.add(p.arxiv_id)
                seen_titles.add(norm_t)
                unique_papers.append(p)

            summary.duplicates_skipped = dups
            summary.papers_accepted = len(unique_papers)
            self.trace_logger.log_event(
                run_id, "DEDUPLICATE_COMPLETE", WorkflowStage.DEDUPLICATE.value, "deduplicate",
                f"candidates={len(filtered)}", f"unique={len(unique_papers)}, duplicates_skipped={dups}", "OK",
                duration_ms=(time.monotonic() - t0) * 1000,
            )

            if reason := self._check_limits(run_id, started_mono, cfg.max_runtime_seconds):
                raise InterruptedError(reason)

            # 7. ANALYZE
            t0 = time.monotonic()
            notify(WorkflowStage.ANALYZE, f"Analyzing {len(unique_papers)} papers...")
            for p in unique_papers:
                if reason := self._check_limits(run_id, started_mono, cfg.max_runtime_seconds):
                    raise InterruptedError(reason)
                try:
                    p.analysis = analyze_paper(p)
                    summary.papers_analyzed += 1
                except Exception as exc:
                    summary.failed_operations += 1
                    p.processing_status = "partial_error"
                    p.error_message = str(exc)
                    errors.append(f"Analysis failed for {p.arxiv_id}: {exc}")
            accepted_papers = unique_papers
            self.trace_logger.log_event(
                run_id, "ANALYZE_COMPLETE", WorkflowStage.ANALYZE.value, "analyze_paper",
                f"papers={len(unique_papers)}", f"analyzed={summary.papers_analyzed}", "OK",
                duration_ms=(time.monotonic() - t0) * 1000,
            )

            if reason := self._check_limits(run_id, started_mono, cfg.max_runtime_seconds):
                raise InterruptedError(reason)

            # 8. SAVE
            t0 = time.monotonic()
            notify(WorkflowStage.SAVE, "Saving papers to SQLite library...")
            saved_count, db_dups = self.db.save_papers(accepted_papers)
            summary.duplicates_skipped += db_dups
            self.trace_logger.log_event(
                run_id, "SAVE_COMPLETE", WorkflowStage.SAVE.value, "db.save_papers",
                f"to_save={len(accepted_papers)}", f"saved={saved_count}, db_dups={db_dups}", "OK",
                duration_ms=(time.monotonic() - t0) * 1000,
            )

            # 9. GENERATE REPORT
            if accepted_papers:
                t0 = time.monotonic()
                notify(WorkflowStage.GENERATE_REPORT, "Generating comparative research briefing...")
                briefing = generate_briefing(run_id, cfg.topic, accepted_papers)
                self.db.save_briefing(briefing)
                summary.reports_generated = 1
                summary.report_id = briefing.report_id
                self.trace_logger.log_event(
                    run_id, "REPORT_GENERATED", WorkflowStage.GENERATE_REPORT.value, "generate_briefing",
                    f"papers={len(accepted_papers)}", f"report_id={briefing.report_id}", "OK",
                    duration_ms=(time.monotonic() - t0) * 1000,
                )

            # 10. VERIFY
            t0 = time.monotonic()
            notify(WorkflowStage.VERIFY, "Verifying persisted papers and briefing in SQLite...")
            verified_papers = all(self.db.has_paper(p.arxiv_id, p.title) for p in accepted_papers)
            verified_report = True
            if briefing:
                verified_report = any(b.report_id == briefing.report_id for b in self.db.get_briefings(limit=10))
            if not (verified_papers and verified_report):
                summary.failed_operations += 1
                errors.append("Verification failed: not all artifacts were persisted.")
                self.trace_logger.log_event(
                    run_id, "VERIFY_FAILED", WorkflowStage.VERIFY.value, "verify_persistence",
                    f"papers_ok={verified_papers}, report_ok={verified_report}", "Persistence check failed", "ERROR"
                )
            else:
                self.trace_logger.log_event(
                    run_id, "VERIFY_COMPLETE", WorkflowStage.VERIFY.value, "verify_persistence",
                    f"papers={len(accepted_papers)}", "All artifacts verified in SQLite", "OK",
                    duration_ms=(time.monotonic() - t0) * 1000,
                )

            # 11. COMPLETE
            summary.final_status = RunStatus.PARTIAL.value if summary.failed_operations > 0 else RunStatus.SUCCESS.value
            notify(WorkflowStage.COMPLETE, f"Run {run_id} finished with status {summary.final_status}.")

        except InterruptedError as exc:
            errors.append(str(exc))
            summary.final_status = RunStatus.CANCELLED.value
            self.trace_logger.log_event(
                run_id, "RUN_CANCELLED", summary.current_stage, "cancellation_check",
                f"stage={summary.current_stage}", str(exc), "CANCELLED"
            )
            # Save any partial accepted papers so work is not silently lost
            if accepted_papers:
                try:
                    self.db.save_papers(accepted_papers)
                except Exception:
                    pass
        except Exception as exc:
            self.logger.exception("Unexpected error in run %s", run_id)
            summary.failed_operations += 1
            errors.append(str(exc))
            summary.final_status = RunStatus.PARTIAL.value if accepted_papers else RunStatus.FAILED.value
            self.trace_logger.log_event(
                run_id, "RUN_ERROR", summary.current_stage, "orchestrator.run",
                f"stage={summary.current_stage}", "Unhandled exception", "ERROR", error_details=str(exc)
            )

        summary.error_summary = "; ".join(errors)
        summary.finished_at = utc_now_iso()
        summary.duration_seconds = round(time.monotonic() - started_mono, 2)
        self.db.save_run_summary(summary)
        self.trace_logger.log_event(
            run_id,
            "RUN_FINISHED",
            WorkflowStage.COMPLETE.value,
            "save_run_summary",
            f"status={summary.final_status}",
            f"discovered={summary.papers_discovered}, accepted={summary.papers_accepted}, "
            f"dups={summary.duplicates_skipped}, failed={summary.failed_operations}",
            "OK" if summary.final_status == RunStatus.SUCCESS.value else "WARN",
            duration_ms=summary.duration_seconds * 1000,
        )
        return RunExecutionResult(summary=summary, accepted_papers=accepted_papers, briefing=briefing)
