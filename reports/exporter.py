"""Safe Markdown and JSON exporters for ResearchWatch AI briefings."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import config
from models import BriefingReport
from safety.guardrails import safe_resolve_output_path


def export_briefing_markdown(report: BriefingReport, filename: str | None = None) -> Path:
    """Export a BriefingReport as Markdown strictly inside EXPORTS_DIR."""
    name = filename or f"{report.report_id}.md"
    target = safe_resolve_output_path(config.EXPORTS_DIR, name)
    target.write_text(report.markdown_content, encoding="utf-8")
    return target


def export_briefing_json(report: BriefingReport, filename: str | None = None) -> Path:
    """Export a BriefingReport as structured JSON strictly inside EXPORTS_DIR."""
    name = filename or f"{report.report_id}.json"
    target = safe_resolve_output_path(config.EXPORTS_DIR, name)
    target.write_text(json.dumps(asdict(report), indent=2, ensure_ascii=False), encoding="utf-8")
    return target
