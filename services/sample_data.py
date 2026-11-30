"""Explicitly labelled offline sample-data fixtures for demonstrations when network is unavailable."""

from __future__ import annotations

from typing import List
from models import Paper


def get_sample_papers() -> List[Paper]:
    """
    Return explicitly labelled sample papers for offline demonstrations.
    All entries use data_source='sample_fixture' so they are never confused with live arXiv results.
    """
    return [
        Paper(
            arxiv_id="sample-2401.00001",
            title="[SAMPLE] Autonomous Tool-Using Agents for Literature Triage and Verification",
            authors=["A. Researcher", "B. Scientist"],
            abstract=(
                "We study autonomous literature triage agents that query academic repositories, "
                "validate metadata, and generate structured summaries. Our main contribution is a "
                "bounded multi-stage pipeline with deterministic deduplication and audit logging. "
                "Experiments on 120 curated abstracts show a 34% reduction in duplicate screening time. "
                "However, abstract-only evaluation cannot verify full experimental reproducibility."
            ),
            published_date="2026-10-15",
            categories=["cs.AI", "cs.IR"],
            source_url="https://arxiv.org/abs/2401.00001",
            pdf_url="https://arxiv.org/pdf/2401.00001",
            data_source="sample_fixture",
        ),
        Paper(
            arxiv_id="sample-2401.00002",
            title="[SAMPLE] Defending Research Agents Against Indirect Prompt Injection in Abstracts",
            authors=["C. Security", "D. Guard"],
            abstract=(
                "Indirect prompt injection embedded in external documents poses a major risk to "
                "autonomous research assistants. We propose a dual-layer sanitization and policy "
                "isolation architecture that treats retrieved abstracts strictly as untrusted data. "
                "Evaluations on 50 adversarial abstracts demonstrate 98% injection containment without "
                "degrading extractive summarization quality. A limitation is that subtle semantic "
                "misleading claims remain difficult to detect automatically."
            ),
            published_date="2026-11-02",
            categories=["cs.AI", "cs.CR"],
            source_url="https://arxiv.org/abs/2401.00002",
            pdf_url="https://arxiv.org/pdf/2401.00002",
            data_source="sample_fixture",
        ),
        Paper(
            arxiv_id="sample-2401.00003",
            title="[SAMPLE] Extractive vs. Neural Summarization for Evidence-Grounded Briefings",
            authors=["E. Ling", "F. Analyst"],
            abstract=(
                "Generating reliable scientific briefings without hallucinated citations remains "
                "challenging for neural models. We compare deterministic extractive summarization "
                "against LLM-assisted synthesis across computer science preprints. Results indicate "
                "that extractive baselines achieve zero citation fabrication while maintaining high "
                "factual precision, though cross-paper thematic synthesis benefits from structured "
                "keyword clustering."
            ),
            published_date="2026-11-18",
            categories=["cs.CL", "cs.LG"],
            source_url="https://arxiv.org/abs/2401.00003",
            pdf_url="https://arxiv.org/pdf/2401.00003",
            data_source="sample_fixture",
        ),
    ]
