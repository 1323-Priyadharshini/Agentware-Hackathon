"""Centralized configuration and directory boundaries for ResearchWatch AI."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
EXPORTS_DIR = DATA_DIR / "exports"
LOGS_DIR = BASE_DIR / "logs"

DATA_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "researchwatch.db"
TRACE_LOG_PATH = LOGS_DIR / "agent_traces.jsonl"
APP_LOG_PATH = LOGS_DIR / "researchwatch.log"

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ARXIV_DEFAULT_CATEGORIES = [
    "cs.AI",
    "cs.CL",
    "cs.LG",
    "cs.IR",
    "cs.SE",
    "cs.MA",
    "stat.ML",
]

# Execution and safety limits (configurable via env, bounded by hard caps)
MAX_PAPERS_HARD_CAP = 50
MAX_RUNTIME_HARD_CAP = 600
MAX_RETRIES_HARD_CAP = 5

DEFAULT_MAX_PAPERS = min(int(os.getenv("RESEARCHWATCH_MAX_PAPERS_PER_RUN", "15")), MAX_PAPERS_HARD_CAP)
DEFAULT_MAX_RUNTIME_SECONDS = min(int(os.getenv("RESEARCHWATCH_MAX_RUNTIME_SECONDS", "120")), MAX_RUNTIME_HARD_CAP)
DEFAULT_HTTP_TIMEOUT_SECONDS = int(os.getenv("RESEARCHWATCH_HTTP_TIMEOUT_SECONDS", "15"))
DEFAULT_MAX_RETRIES = min(int(os.getenv("RESEARCHWATCH_MAX_RETRIES", "2")), MAX_RETRIES_HARD_CAP)
DEFAULT_MIN_RELEVANCE = float(os.getenv("RESEARCHWATCH_MIN_RELEVANCE_SCORE", "0.20"))
DEFAULT_MONITOR_INTERVAL_SECONDS = max(30, int(os.getenv("RESEARCHWATCH_MONITOR_INTERVAL_SECONDS", "300")))

# Optional LLM integration (never required for core operation)
LLM_API_KEY = os.getenv("RESEARCHWATCH_LLM_API_KEY", "").strip()
LLM_BASE_URL = os.getenv("RESEARCHWATCH_LLM_BASE_URL", "https://api.openai.com/v1").strip()
LLM_MODEL = os.getenv("RESEARCHWATCH_LLM_MODEL", "gpt-4o-mini").strip()

# Authentication (configured via env vars or Streamlit secrets; never hardcode real passwords)
AUTH_USERNAME = os.getenv("RESEARCHWATCH_USERNAME", "researcher").strip()
AUTH_PASSWORD = os.getenv("RESEARCHWATCH_PASSWORD", "")
AUTH_PASSWORD_HASH = os.getenv("RESEARCHWATCH_PASSWORD_HASH", "").strip().lower()

# Rate limiting for arXiv API (minimum seconds between HTTP requests)
ARXIV_RATE_LIMIT_SECONDS = 3.0
