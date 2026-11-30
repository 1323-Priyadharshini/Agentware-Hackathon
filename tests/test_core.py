"""Core unit tests: scoring, deduplication, metadata validation, DB persistence, and summaries."""

from __future__ import annotations

import pytest

from database.db import ResearchDatabase
from models import Paper, RunConfig
from services.analyzer import analyze_paper_extractive, generate_briefing, score_paper_relevance
from services.arxiv_client import parse_arxiv_atom_feed, validate_paper_record
from tests.fixtures.adversarial_trap_pack import MALFORMED_AND_DUPLICATE_ATOM_XML


def test_metadata_validation_rejects_bad_records():
    bad = Paper(
        arxiv_id="",
        title="Hi",
        authors=[],
        abstract="Short",
        published_date="2026-99-99",
        categories=["cs.AI"],
        source_url="http://evil.example.com/paper",
    )
    ok, reason = validate_paper_record(bad)
    assert not ok
    assert "arXiv ID" in reason


def test_parse_malformed_and_duplicate_atom_xml():
    papers, warnings = parse_arxiv_atom_feed(MALFORMED_AND_DUPLICATE_ATOM_XML)
    assert len(papers) == 3
    assert warnings == []
    valid = [p for p in papers if validate_paper_record(p)[0]]
    assert len(valid) == 2
    assert valid[0].arxiv_id == valid[1].arxiv_id == "2601.10002"


def test_relevance_scoring_orders_relevant_higher():
    cfg = RunConfig(topic="autonomous AI agents", keywords=["verification", "triage"], categories=["cs.AI"])
    relevant = Paper(
        arxiv_id="2601.0001",
        title="Autonomous AI Agents for Verification",
        authors=["A. Smith"],
        abstract="We propose autonomous AI agents for literature triage and verification.",
        published_date="2026-11-20",
        categories=["cs.AI"],
        source_url="https://arxiv.org/abs/2601.0001",
    )
    unrelated = Paper(
        arxiv_id="2601.0002",
        title="Quantum Optics in Cold Atoms",
        authors=["B. Jones"],
        abstract="We measure photon scattering in optical lattices at microkelvin temperatures.",
        published_date="2020-01-01",
        categories=["physics.atom-ph"],
        source_url="https://arxiv.org/abs/2601.0002",
    )
    s1, exp1, _ = score_paper_relevance(relevant, cfg)
    s2, _, _ = score_paper_relevance(unrelated, cfg)
    assert s1 > s2
    assert s1 >= 0.6
    assert "Score" in exp1


def test_database_persistence_and_deduplication(tmp_path):
    db = ResearchDatabase(db_path=tmp_path / "test.db")
    p1 = Paper(
        arxiv_id="2601.5555",
        title="Deduplication Test Paper",
        authors=["A. One"],
        abstract="This paper tests SQLite persistence and deduplication across repeated runs.",
        published_date="2026-11-15",
        categories=["cs.AI"],
        source_url="https://arxiv.org/abs/2601.5555",
        run_id="run-1",
    )
    saved, skipped = db.save_papers([p1])
    assert saved == 1 and skipped == 0

    # Duplicate by title normalization with different ID
    p1_dup = Paper(
        arxiv_id="2601.5556",
        title="deduplication test paper!",
        authors=["A. One"],
        abstract="Duplicate title test.",
        published_date="2026-11-15",
        categories=["cs.AI"],
        source_url="https://arxiv.org/abs/2601.5556",
        run_id="run-2",
    )
    saved2, skipped2 = db.save_papers([p1, p1_dup])
    assert saved2 == 0 and skipped2 == 2

    db.update_paper_metadata("2601.5555", reading_status="read", is_favorite=True, notes="Checked")
    rows = db.query_papers(search_text="Deduplication", favorites_only=True)
    assert len(rows) == 1
    assert rows[0].reading_status == "read"
    assert rows[0].notes == "Checked"


def test_extractive_summary_and_briefing_generation():
    p = Paper(
        arxiv_id="2601.7777",
        title="Grounded Extractive Briefings",
        authors=["C. Lee"],
        abstract=(
            "Hallucinated citations remain a major challenge in scientific summarization. "
            "We propose an extractive baseline for abstract-only briefings. "
            "Experiments show 100% citation grounding. However, full-text details are not covered."
        ),
        published_date="2026-11-10",
        categories=["cs.CL"],
        source_url="https://arxiv.org/abs/2601.7777",
    )
    p.analysis = analyze_paper_extractive(p)
    assert "Abstract-only" in p.analysis.analysis_basis
    assert p.analysis.analysis_mode == "extractive_fallback"
    assert len(p.analysis.key_findings) >= 1

    brief = generate_briefing("run-test", "scientific summarization", [p])
    assert brief.paper_count == 1
    assert "[HYPOTHESIS]" in brief.research_gap_hypotheses[0]
    assert "Grounded Extractive Briefings" in brief.markdown_content


def test_metric_formatting_zero_and_missing():
    from models import format_metric_value

    assert format_metric_value(0) == "0"
    assert format_metric_value(5) == "5"
    assert format_metric_value(None) == "—"
    assert format_metric_value("") == "—"
    assert format_metric_value(1.9234, is_duration=True) == "1.92s"
    assert format_metric_value(0.0, is_duration=True) == "0.00s"
    assert format_metric_value(None, is_duration=True) == "—"
