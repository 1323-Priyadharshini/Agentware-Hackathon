"""arXiv Atom API client with rate limiting, bounded retries, timeouts, and strict validation."""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Callable, List, Optional, Tuple
from urllib.parse import urlencode

import requests

import config
from models import Paper, RunConfig
from safety.guardrails import is_safe_arxiv_url, sanitize_untrusted_text

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


class ArxivFetchError(Exception):
    """Raised when arXiv API fails after bounded retries."""


def build_arxiv_query(cfg: RunConfig) -> str:
    """Build an arXiv search_query string from topic, keywords, and categories."""
    terms: List[str] = []
    topic_clean = re.sub(r"[^\w\s-]", " ", cfg.topic).strip()
    if topic_clean:
        terms.append(f'all:"{topic_clean}"')
    for kw in cfg.keywords[:6]:
        kw_clean = re.sub(r"[^\w\s-]", " ", kw).strip()
        if kw_clean:
            terms.append(f'all:"{kw_clean}"')

    topic_expr = " OR ".join(terms) if terms else "all:artificial intelligence"
    if len(terms) > 1:
        topic_expr = f"({topic_expr})"

    cats = [c.strip() for c in cfg.categories if c.strip()]
    if cats:
        cat_expr = " OR ".join(f"cat:{c}" for c in cats)
        if len(cats) > 1:
            cat_expr = f"({cat_expr})"
        return f"{topic_expr} AND {cat_expr}"
    return topic_expr


def extract_canonical_arxiv_id(raw_id: str) -> str:
    """Extract canonical arXiv ID without version suffix (e.g., 2401.12345v2 -> 2401.12345)."""
    if not raw_id:
        return ""
    tail = raw_id.strip().rstrip("/").split("/")[-1]
    return re.sub(r"v\d+$", "", tail)


def validate_paper_record(paper: Paper) -> Tuple[bool, str]:
    """Validate required fields on a Paper record."""
    if not paper.arxiv_id or len(paper.arxiv_id.strip()) < 3:
        return False, "Missing or invalid arXiv ID"
    if not paper.title or len(paper.title.strip()) < 5:
        return False, "Missing or too-short title"
    if not paper.abstract or len(paper.abstract.strip()) < 20:
        return False, "Missing or too-short abstract"
    if not paper.authors:
        return False, "Missing authors"
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", paper.published_date or ""):
        return False, f"Invalid publication date: {paper.published_date}"
    if not is_safe_arxiv_url(paper.source_url):
        return False, f"Untrusted or invalid source URL: {paper.source_url}"
    return True, "OK"


def parse_arxiv_atom_feed(xml_text: str) -> Tuple[List[Paper], List[str]]:
    """
    Parse arXiv Atom XML into Paper objects.
    Returns (valid_or_raw_papers, parse_warnings) without crashing on malformed entries.
    """
    warnings: List[str] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ArxivFetchError(f"Malformed XML from arXiv API: {exc}") from exc

    papers: List[Paper] = []
    entries = root.findall("atom:entry", ATOM_NS)
    for idx, entry in enumerate(entries):
        try:
            raw_id = entry.findtext("atom:id", default="", namespaces=ATOM_NS)
            arxiv_id = extract_canonical_arxiv_id(raw_id)
            title = sanitize_untrusted_text(entry.findtext("atom:title", default="", namespaces=ATOM_NS), max_length=500)
            abstract = sanitize_untrusted_text(entry.findtext("atom:summary", default="", namespaces=ATOM_NS), max_length=6000)

            authors = []
            for author_el in entry.findall("atom:author", ATOM_NS):
                name = sanitize_untrusted_text(author_el.findtext("atom:name", default="", namespaces=ATOM_NS), max_length=120)
                if name:
                    authors.append(name)

            published_raw = entry.findtext("atom:published", default="", namespaces=ATOM_NS).strip()
            published_date = published_raw[:10] if len(published_raw) >= 10 else ""

            categories = []
            for cat_el in entry.findall("atom:category", ATOM_NS):
                term = cat_el.attrib.get("term", "").strip()
                if term:
                    categories.append(term)

            source_url = f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else raw_id.strip()
            pdf_url = None
            for link_el in entry.findall("atom:link", ATOM_NS):
                if link_el.attrib.get("title") == "pdf" or link_el.attrib.get("type") == "application/pdf":
                    href = link_el.attrib.get("href", "").strip()
                    if is_safe_arxiv_url(href):
                        pdf_url = href
                        break

            papers.append(
                Paper(
                    arxiv_id=arxiv_id,
                    title=title,
                    authors=authors,
                    abstract=abstract,
                    published_date=published_date,
                    categories=categories,
                    source_url=source_url,
                    pdf_url=pdf_url,
                    data_source="arxiv_live",
                )
            )
        except Exception as exc:
            warnings.append(f"Skipped malformed entry #{idx}: {exc}")
    return papers, warnings


class ArxivClient:
    """Rate-limited, retry-bounded client for the public arXiv Atom API."""

    def __init__(
        self,
        api_url: str = config.ARXIV_API_URL,
        timeout_seconds: int = config.DEFAULT_HTTP_TIMEOUT_SECONDS,
        rate_limit_seconds: float = config.ARXIV_RATE_LIMIT_SECONDS,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.api_url = api_url
        self.timeout_seconds = timeout_seconds
        self.rate_limit_seconds = rate_limit_seconds
        self.session = session or requests.Session()
        self._last_request_ts: float = 0.0

    def _respect_rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if self._last_request_ts > 0 and elapsed < self.rate_limit_seconds:
            time.sleep(self.rate_limit_seconds - elapsed)

    def fetch_papers(
        self,
        cfg: RunConfig,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> Tuple[List[Paper], List[str], int]:
        """
        Query arXiv API with bounded retries and timeout.
        Returns (papers, warnings, retry_count_used).
        """
        query = build_arxiv_query(cfg)
        params = {
            "search_query": query,
            "start": 0,
            "max_results": min(cfg.max_papers * 2, config.MAX_PAPERS_HARD_CAP),
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        url = f"{self.api_url}?{urlencode(params)}"
        headers = {"User-Agent": "ResearchWatch-AI/1.0 (Agentware Hackathon; academic research agent)"}

        last_error: Optional[Exception] = None
        retries_used = 0

        for attempt in range(cfg.max_retries + 1):
            if cancel_check and cancel_check():
                raise ArxivFetchError("Cancelled before HTTP request.")

            self._respect_rate_limit()
            self._last_request_ts = time.monotonic()

            try:
                resp = self.session.get(url, headers=headers, timeout=self.timeout_seconds)
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise requests.HTTPError(f"HTTP {resp.status_code} from arXiv API", response=resp)
                resp.raise_for_status()
                papers, warnings = parse_arxiv_atom_feed(resp.text)
                return papers, warnings, retries_used
            except (requests.Timeout, requests.ConnectionError, requests.HTTPError, ArxivFetchError) as exc:
                last_error = exc
                if attempt < cfg.max_retries:
                    retries_used += 1
                    backoff = min(2 ** attempt, 8)
                    time.sleep(backoff)
                    continue
                break

        raise ArxivFetchError(f"arXiv API request failed after {retries_used} retries: {last_error}")


def is_within_date_range(published_date: str, date_from: Optional[str], date_to: Optional[str]) -> bool:
    """Check whether YYYY-MM-DD falls within optional inclusive bounds."""
    if not published_date:
        return False
    if date_from and published_date < date_from:
        return False
    if date_to and published_date > date_to:
        return False
    return True


def days_since_published(published_date: str) -> int:
    """Return non-negative days since published_date."""
    try:
        dt = datetime.strptime(published_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        delta = (datetime.now(timezone.utc) - dt).days
        return max(0, delta)
    except ValueError:
        return 365
