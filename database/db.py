"""SQLite persistence layer for papers, runs, briefings, and monitoring state."""

from __future__ import annotations

import csv
import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

import config
from models import BriefingReport, Paper, PaperAnalysis, RunSummary, utc_now_iso
from safety.guardrails import hash_user_password, safe_resolve_output_path, verify_user_password


def normalize_title(title: str) -> str:
    """Normalize a paper title for reliable cross-run deduplication."""
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


class ResearchDatabase:
    """Thread-safe SQLite storage with explicit transactions and deduplication."""

    def __init__(self, db_path: Path = config.DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS papers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    arxiv_id TEXT NOT NULL UNIQUE,
                    normalized_title TEXT NOT NULL,
                    title TEXT NOT NULL,
                    authors_json TEXT NOT NULL,
                    abstract TEXT NOT NULL,
                    published_date TEXT NOT NULL,
                    categories_json TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    pdf_url TEXT,
                    data_source TEXT NOT NULL DEFAULT 'arxiv_live',
                    relevance_score REAL NOT NULL DEFAULT 0.0,
                    relevance_explanation TEXT DEFAULT '',
                    topic_tags_json TEXT NOT NULL DEFAULT '[]',
                    reading_status TEXT NOT NULL DEFAULT 'unread',
                    is_favorite INTEGER NOT NULL DEFAULT 0,
                    notes TEXT NOT NULL DEFAULT '',
                    discovered_at TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    processing_status TEXT NOT NULL DEFAULT 'processed',
                    error_message TEXT DEFAULT '',
                    analysis_json TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_papers_norm_title ON papers(normalized_title);
                CREATE INDEX IF NOT EXISTS idx_papers_published ON papers(published_date);
                CREATE INDEX IF NOT EXISTS idx_papers_relevance ON papers(relevance_score);

                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    topic TEXT NOT NULL,
                    trigger_source TEXT NOT NULL,
                    data_source TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    current_stage TEXT NOT NULL,
                    final_status TEXT NOT NULL,
                    papers_discovered INTEGER NOT NULL DEFAULT 0,
                    papers_accepted INTEGER NOT NULL DEFAULT 0,
                    duplicates_skipped INTEGER NOT NULL DEFAULT 0,
                    papers_analyzed INTEGER NOT NULL DEFAULT 0,
                    reports_generated INTEGER NOT NULL DEFAULT 0,
                    failed_operations INTEGER NOT NULL DEFAULT 0,
                    duration_seconds REAL NOT NULL DEFAULT 0.0,
                    error_summary TEXT DEFAULT '',
                    report_id TEXT
                );

                CREATE TABLE IF NOT EXISTS briefings (
                    report_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    paper_count INTEGER NOT NULL,
                    data_source TEXT NOT NULL,
                    common_themes_json TEXT NOT NULL,
                    key_differences_json TEXT NOT NULL,
                    research_gap_hypotheses_json TEXT NOT NULL,
                    paper_summaries_json TEXT NOT NULL,
                    markdown_content TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def has_paper(self, arxiv_id: str, title: str) -> bool:
        norm = normalize_title(title)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM papers WHERE arxiv_id = ? OR normalized_title = ? LIMIT 1",
                (arxiv_id.strip(), norm),
            ).fetchone()
            return row is not None

    def save_papers(self, papers: List[Paper]) -> Tuple[int, int]:
        """
        Save new papers inside a single transaction.
        Returns (saved_count, skipped_duplicates_count).
        """
        saved = 0
        skipped = 0
        with self._connect() as conn:
            for paper in papers:
                norm = normalize_title(paper.title)
                existing = conn.execute(
                    "SELECT 1 FROM papers WHERE arxiv_id = ? OR normalized_title = ? LIMIT 1",
                    (paper.arxiv_id.strip(), norm),
                ).fetchone()
                if existing:
                    skipped += 1
                    continue

                analysis_json = None
                if paper.analysis is not None:
                    analysis_json = json.dumps(paper.analysis.__dict__, ensure_ascii=False)

                conn.execute(
                    """
                    INSERT INTO papers (
                        arxiv_id, normalized_title, title, authors_json, abstract,
                        published_date, categories_json, source_url, pdf_url, data_source,
                        relevance_score, relevance_explanation, topic_tags_json,
                        reading_status, is_favorite, notes, discovered_at, run_id,
                        processing_status, error_message, analysis_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        paper.arxiv_id.strip(),
                        norm,
                        paper.title,
                        json.dumps(paper.authors, ensure_ascii=False),
                        paper.abstract,
                        paper.published_date,
                        json.dumps(paper.categories, ensure_ascii=False),
                        paper.source_url,
                        paper.pdf_url,
                        paper.data_source,
                        float(paper.relevance_score),
                        paper.relevance_explanation,
                        json.dumps(paper.topic_tags, ensure_ascii=False),
                        paper.reading_status,
                        1 if paper.is_favorite else 0,
                        paper.notes,
                        paper.discovered_at,
                        paper.run_id,
                        paper.processing_status,
                        paper.error_message,
                        analysis_json,
                    ),
                )
                saved += 1
        return saved, skipped

    def _row_to_paper(self, row: sqlite3.Row) -> Paper:
        analysis = None
        if row["analysis_json"]:
            try:
                analysis = PaperAnalysis(**json.loads(row["analysis_json"]))
            except (json.JSONDecodeError, TypeError):
                analysis = None
        return Paper(
            arxiv_id=row["arxiv_id"],
            title=row["title"],
            authors=json.loads(row["authors_json"]),
            abstract=row["abstract"],
            published_date=row["published_date"],
            categories=json.loads(row["categories_json"]),
            source_url=row["source_url"],
            pdf_url=row["pdf_url"],
            data_source=row["data_source"],
            relevance_score=float(row["relevance_score"]),
            relevance_explanation=row["relevance_explanation"] or "",
            topic_tags=json.loads(row["topic_tags_json"]),
            reading_status=row["reading_status"],
            is_favorite=bool(row["is_favorite"]),
            notes=row["notes"] or "",
            discovered_at=row["discovered_at"],
            run_id=row["run_id"],
            processing_status=row["processing_status"],
            error_message=row["error_message"] or "",
            analysis=analysis,
        )

    def query_papers(
        self,
        search_text: str = "",
        reading_status: Optional[str] = None,
        favorites_only: bool = False,
        tag_filter: Optional[str] = None,
        data_source: Optional[str] = None,
        sort_by: str = "discovered_at",
        descending: bool = True,
        limit: int = 500,
    ) -> List[Paper]:
        allowed_sorts = {
            "discovered_at": "discovered_at",
            "published_date": "published_date",
            "relevance_score": "relevance_score",
            "title": "title",
        }
        sort_col = allowed_sorts.get(sort_by, "discovered_at")
        order = "DESC" if descending else "ASC"

        clauses: List[str] = []
        params: List[Any] = []
        if search_text.strip():
            q = f"%{search_text.strip()}%"
            clauses.append("(title LIKE ? OR abstract LIKE ? OR authors_json LIKE ? OR topic_tags_json LIKE ?)")
            params.extend([q, q, q, q])
        if reading_status and reading_status != "all":
            clauses.append("reading_status = ?")
            params.append(reading_status)
        if favorites_only:
            clauses.append("is_favorite = 1")
        if tag_filter and tag_filter != "all":
            clauses.append("topic_tags_json LIKE ?")
            params.append(f"%{tag_filter}%")
        if data_source and data_source != "all":
            clauses.append("data_source = ?")
            params.append(data_source)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM papers {where_sql} ORDER BY {sort_col} {order} LIMIT ?"
        params.append(int(limit))

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_paper(r) for r in rows]

    def update_paper_metadata(
        self,
        arxiv_id: str,
        reading_status: Optional[str] = None,
        is_favorite: Optional[bool] = None,
        notes: Optional[str] = None,
    ) -> bool:
        updates: List[str] = []
        params: List[Any] = []
        if reading_status is not None:
            updates.append("reading_status = ?")
            params.append(reading_status)
        if is_favorite is not None:
            updates.append("is_favorite = ?")
            params.append(1 if is_favorite else 0)
        if notes is not None:
            updates.append("notes = ?")
            params.append(notes)
        if not updates:
            return False
        params.append(arxiv_id)
        with self._connect() as conn:
            cur = conn.execute(f"UPDATE papers SET {', '.join(updates)} WHERE arxiv_id = ?", params)
            return cur.rowcount > 0

    def get_library_stats(self) -> Dict[str, Any]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0]
            unread = conn.execute("SELECT COUNT(*) FROM papers WHERE reading_status = 'unread'").fetchone()[0]
            favorites = conn.execute("SELECT COUNT(*) FROM papers WHERE is_favorite = 1").fetchone()[0]
            live_count = conn.execute("SELECT COUNT(*) FROM papers WHERE data_source = 'arxiv_live'").fetchone()[0]
            sample_count = conn.execute("SELECT COUNT(*) FROM papers WHERE data_source = 'sample_fixture'").fetchone()[0]
            topics = conn.execute("SELECT DISTINCT topic FROM runs").fetchall()
            return {
                "total_papers": total,
                "unread_papers": unread,
                "favorite_papers": favorites,
                "live_papers": live_count,
                "sample_papers": sample_count,
                "monitored_topics": [r[0] for r in topics],
            }

    def save_run_summary(self, summary: RunSummary) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO runs (
                    run_id, topic, trigger_source, data_source, started_at, finished_at,
                    current_stage, final_status, papers_discovered, papers_accepted,
                    duplicates_skipped, papers_analyzed, reports_generated,
                    failed_operations, duration_seconds, error_summary, report_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    summary.run_id,
                    summary.topic,
                    summary.trigger_source,
                    summary.data_source,
                    summary.started_at,
                    summary.finished_at,
                    summary.current_stage,
                    summary.final_status,
                    summary.papers_discovered,
                    summary.papers_accepted,
                    summary.duplicates_skipped,
                    summary.papers_analyzed,
                    summary.reports_generated,
                    summary.failed_operations,
                    summary.duration_seconds,
                    summary.error_summary,
                    summary.report_id,
                ),
            )

    def get_runs(self, limit: int = 50) -> List[RunSummary]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM runs ORDER BY started_at DESC LIMIT ?", (int(limit),)
            ).fetchall()
            return [RunSummary(**dict(r)) for r in rows]

    def save_briefing(self, report: BriefingReport) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO briefings (
                    report_id, run_id, topic, created_at, paper_count, data_source,
                    common_themes_json, key_differences_json, research_gap_hypotheses_json,
                    paper_summaries_json, markdown_content
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.report_id,
                    report.run_id,
                    report.topic,
                    report.created_at,
                    report.paper_count,
                    report.data_source,
                    json.dumps(report.common_themes, ensure_ascii=False),
                    json.dumps(report.key_differences, ensure_ascii=False),
                    json.dumps(report.research_gap_hypotheses, ensure_ascii=False),
                    json.dumps(report.paper_summaries, ensure_ascii=False),
                    report.markdown_content,
                ),
            )

    def get_briefings(self, limit: int = 30) -> List[BriefingReport]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM briefings ORDER BY created_at DESC LIMIT ?", (int(limit),)
            ).fetchall()
            results: List[BriefingReport] = []
            for r in rows:
                results.append(
                    BriefingReport(
                        report_id=r["report_id"],
                        run_id=r["run_id"],
                        topic=r["topic"],
                        created_at=r["created_at"],
                        paper_count=r["paper_count"],
                        data_source=r["data_source"],
                        common_themes=json.loads(r["common_themes_json"]),
                        key_differences=json.loads(r["key_differences_json"]),
                        research_gap_hypotheses=json.loads(r["research_gap_hypotheses_json"]),
                        paper_summaries=json.loads(r["paper_summaries_json"]),
                        markdown_content=r["markdown_content"],
                    )
                )
            return results

    def export_papers_json(self, papers: List[Paper], filename: str) -> Path:
        target = safe_resolve_output_path(config.EXPORTS_DIR, filename)
        payload = {
            "exported_at": utc_now_iso(),
            "count": len(papers),
            "papers": [p.to_dict() for p in papers],
        }
        target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return target

    def export_papers_csv(self, papers: List[Paper], filename: str) -> Path:
        target = safe_resolve_output_path(config.EXPORTS_DIR, filename)
        fieldnames = [
            "arxiv_id",
            "title",
            "authors",
            "published_date",
            "categories",
            "relevance_score",
            "reading_status",
            "is_favorite",
            "data_source",
            "source_url",
            "notes",
            "discovered_at",
            "run_id",
        ]
        with target.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for p in papers:
                writer.writerow(
                    {
                        "arxiv_id": p.arxiv_id,
                        "title": p.title,
                        "authors": "; ".join(p.authors),
                        "published_date": p.published_date,
                        "categories": "; ".join(p.categories),
                        "relevance_score": p.relevance_score,
                        "reading_status": p.reading_status,
                        "is_favorite": p.is_favorite,
                        "data_source": p.data_source,
                        "source_url": p.source_url,
                        "notes": p.notes,
                        "discovered_at": p.discovered_at,
                        "run_id": p.run_id,
                    }
                )
        return target

    def create_user(
        self,
        username: str,
        password: str,
        reserved_username: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Register a new user with a salted PBKDF2 password hash. Prevents duplicates."""
        clean_user = (username or "").strip()
        if len(clean_user) < 3 or len(clean_user) > 64:
            return False, "Username must be between 3 and 64 characters."
        if not re.match(r"^[A-Za-z0-9_.-]+$", clean_user):
            return False, "Username may only contain letters, digits, '_', '-', and '.'."
        if len(password or "") < 6:
            return False, "Password must be at least 6 characters."
        if reserved_username and clean_user.lower() == reserved_username.strip().lower():
            return False, "That username is already taken."

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT 1 FROM users WHERE LOWER(username) = LOWER(?) LIMIT 1",
                (clean_user,),
            ).fetchone()
            if existing:
                return False, "That username is already registered."

            pw_hash = hash_user_password(password)
            conn.execute(
                "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                (clean_user, pw_hash, utc_now_iso()),
            )
        return True, "Account created successfully. You can now sign in."

    def verify_registered_user(self, username: str, password: str) -> bool:
        """Verify credentials against a registered SQLite user account."""
        clean_user = (username or "").strip()
        if not clean_user or not password:
            return False
        with self._connect() as conn:
            row = conn.execute(
                "SELECT password_hash FROM users WHERE LOWER(username) = LOWER(?) LIMIT 1",
                (clean_user,),
            ).fetchone()
        if row is None:
            return False
        return verify_user_password(password, row["password_hash"])
