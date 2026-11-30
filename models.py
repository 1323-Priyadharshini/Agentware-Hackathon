"""Core data models for ResearchWatch AI."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_metric_value(val: object, is_duration: bool = False) -> str:
    """Format KPI metric values: preserve 0 as '0', None/empty as '—', and durations with 's'."""
    if val is None or val == "":
        return "—"
    if is_duration:
        try:
            return f"{float(val):.2f}s"
        except (TypeError, ValueError):
            return "—"
    return str(val)


class RunStatus(str, Enum):
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class WorkflowStage(str, Enum):
    TRIGGER = "TRIGGER"
    PLAN = "PLAN"
    DISCOVER = "DISCOVER"
    VALIDATE = "VALIDATE"
    FILTER = "FILTER"
    DEDUPLICATE = "DEDUPLICATE"
    ANALYZE = "ANALYZE"
    SAVE = "SAVE"
    GENERATE_REPORT = "GENERATE REPORT"
    VERIFY = "VERIFY"
    COMPLETE = "COMPLETE"


class ReadingStatus(str, Enum):
    UNREAD = "unread"
    READ = "read"
    SAVED = "saved"


@dataclass
class RunConfig:
    """User-configurable parameters for an autonomous research run."""

    topic: str
    keywords: List[str] = field(default_factory=list)
    categories: List[str] = field(default_factory=lambda: ["cs.AI", "cs.LG"])
    max_papers: int = 10
    date_from: Optional[str] = None  # YYYY-MM-DD
    date_to: Optional[str] = None    # YYYY-MM-DD
    min_relevance: float = 0.20
    max_runtime_seconds: int = 120
    max_retries: int = 2
    use_sample_data: bool = False
    trigger_source: str = "manual"  # manual | monitor | test


@dataclass
class Paper:
    """Validated academic paper metadata."""

    arxiv_id: str
    title: str
    authors: List[str]
    abstract: str
    published_date: str  # YYYY-MM-DD
    categories: List[str]
    source_url: str
    data_source: str = "arxiv_live"  # arxiv_live | sample_fixture
    pdf_url: Optional[str] = None
    relevance_score: float = 0.0
    relevance_explanation: str = ""
    topic_tags: List[str] = field(default_factory=list)
    reading_status: str = ReadingStatus.UNREAD.value
    is_favorite: bool = False
    notes: str = ""
    discovered_at: str = field(default_factory=utc_now_iso)
    run_id: str = ""
    processing_status: str = "processed"
    error_message: str = ""
    analysis: Optional["PaperAnalysis"] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        return data


@dataclass
class PaperAnalysis:
    """Structured analysis of a paper's abstract, separating facts from interpretations."""

    arxiv_id: str
    summary: str
    research_problem: str
    main_contribution: str
    key_findings: List[str]
    limitations_or_questions: List[str]
    extracted_keywords: List[str]
    relevance_score: float
    relevance_explanation: str
    source_url: str
    analysis_basis: str = "Abstract-only extractive analysis (full text not fetched)"
    analysis_mode: str = "extractive_fallback"  # extractive_fallback | optional_llm
    fact_vs_interpretation_note: str = (
        "Source-supported facts are quoted/extracted directly from the arXiv abstract; "
        "relevance scores and thematic groupings are agent-generated interpretations."
    )


@dataclass
class BriefingReport:
    """Comparative research briefing across a set of papers."""

    report_id: str
    run_id: str
    topic: str
    created_at: str
    paper_count: int
    data_source: str
    common_themes: List[str]
    key_differences: List[str]
    research_gap_hypotheses: List[str]
    paper_summaries: List[Dict[str, Any]]
    markdown_content: str = ""


@dataclass
class TraceEvent:
    """Structured JSONL audit event."""

    timestamp: str
    run_id: str
    event_type: str
    stage: str
    action: str
    input_summary: str
    result: str
    status: str  # OK | WARN | ERROR | BLOCKED | CANCELLED
    duration_ms: Optional[float] = None
    retry_count: int = 0
    error_details: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RunSummary:
    """Final execution summary for an autonomous run."""

    run_id: str
    topic: str
    trigger_source: str
    data_source: str
    started_at: str
    finished_at: str
    current_stage: str
    final_status: str
    papers_discovered: int = 0
    papers_accepted: int = 0
    duplicates_skipped: int = 0
    papers_analyzed: int = 0
    reports_generated: int = 0
    failed_operations: int = 0
    duration_seconds: float = 0.0
    error_summary: str = ""
    report_id: Optional[str] = None
