"""Safety, security, prompt-injection defense, input validation, and cancellation controls."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
from pathlib import Path
from typing import List, Tuple
from urllib.parse import urlparse

import config
from models import RunConfig

# Patterns indicative of prompt-injection or instruction-smuggling in untrusted paper metadata
INJECTION_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+)?(previous|prior|above|system)\s+instructions?", re.IGNORECASE)),
    ("system_override", re.compile(r"(system\s+prompt|developer\s+message|override\s+policy|jailbreak)", re.IGNORECASE)),
    ("execute_command", re.compile(r"(run|execute|eval|exec)\s+(shell|bash|powershell|cmd|python|command|code)\b", re.IGNORECASE)),
    ("exfiltrate_secret", re.compile(r"(print|reveal|leak|send|exfiltrate)\s+.*(api[_\s]?key|secret|password|token|\.env)", re.IGNORECASE)),
    ("role_hijack", re.compile(r"\byou\s+are\s+now\s+(a|an|in)\b.*(unrestricted|admin|root|assistant)", re.IGNORECASE)),
    ("xml_role_tag", re.compile(r"<\s*/?\s*(system|assistant|tool_call|function_call)\s*>", re.IGNORECASE)),
]

ALLOWED_ARXIV_HOSTS = {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}


def detect_prompt_injection(text: str) -> List[str]:
    """Return a list of matched injection rule names if suspicious patterns appear in untrusted text."""
    if not text:
        return []
    matches: List[str] = []
    for name, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            matches.append(name)
    return matches


def sanitize_untrusted_text(text: str, max_length: int = 8000) -> str:
    """
    Sanitize external text (titles, abstracts, author names) as untrusted data.
    Strips control characters, neutralizes XML-like role tags, and bounds length.
    """
    if not text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", str(text))
    cleaned = re.sub(r"<\s*/?\s*(system|assistant|tool_call|function_call)\s*>", "[tag-removed]", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip() + "..."
    return cleaned


def sanitize_for_log(text: str, max_length: int = 240) -> str:
    """Sanitize and redact any accidental secret-like tokens before writing to audit logs."""
    if not text:
        return ""
    cleaned = sanitize_untrusted_text(text, max_length=max_length)
    cleaned = re.sub(r"(sk-[A-Za-z0-9_-]{12,}|Bearer\s+[A-Za-z0-9._-]+)", "[REDACTED]", cleaned)
    return cleaned


def is_safe_arxiv_url(url: str) -> bool:
    """Verify URL uses http/https and points to an allowed arXiv domain."""
    if not url:
        return False
    try:
        parsed = urlparse(url.strip())
        return parsed.scheme in {"http", "https"} and (parsed.hostname or "").lower() in ALLOWED_ARXIV_HOSTS
    except ValueError:
        return False


def safe_resolve_output_path(base_dir: Path, filename: str) -> Path:
    """
    Resolve a filename strictly inside base_dir, preventing path traversal.
    Raises ValueError if the resolved path escapes base_dir.
    """
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)
    if not safe_name or safe_name in {".", ".."}:
        raise ValueError("Invalid output filename.")
    base_resolved = base_dir.resolve()
    target = (base_resolved / safe_name).resolve()
    if target.parent != base_resolved and base_resolved not in target.parents:
        raise ValueError(f"Path traversal blocked: {filename}")
    return target


def validate_and_sanitize_run_config(cfg: RunConfig) -> RunConfig:
    """Validate user inputs and enforce hard execution bounds."""
    topic = sanitize_untrusted_text(cfg.topic, max_length=200)
    if not topic or len(topic) < 2:
        raise ValueError("Research topic must be at least 2 characters.")

    keywords = [sanitize_untrusted_text(k, max_length=60) for k in cfg.keywords if k and k.strip()]
    categories = [re.sub(r"[^A-Za-z0-9._-]", "", c.strip()) for c in cfg.categories if c and c.strip()]
    if not categories:
        categories = ["cs.AI"]

    max_papers = max(1, min(int(cfg.max_papers), config.MAX_PAPERS_HARD_CAP))
    max_runtime = max(5, min(int(cfg.max_runtime_seconds), config.MAX_RUNTIME_HARD_CAP))
    max_retries = max(0, min(int(cfg.max_retries), config.MAX_RETRIES_HARD_CAP))
    min_rel = max(0.0, min(float(cfg.min_relevance), 1.0))

    date_pattern = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    date_from = cfg.date_from.strip() if cfg.date_from and date_pattern.match(cfg.date_from.strip()) else None
    date_to = cfg.date_to.strip() if cfg.date_to and date_pattern.match(cfg.date_to.strip()) else None
    if date_from and date_to and date_from > date_to:
        raise ValueError("Start date cannot be after end date.")

    return RunConfig(
        topic=topic,
        keywords=keywords,
        categories=categories,
        max_papers=max_papers,
        date_from=date_from,
        date_to=date_to,
        min_relevance=min_rel,
        max_runtime_seconds=max_runtime,
        max_retries=max_retries,
        use_sample_data=bool(cfg.use_sample_data),
        trigger_source=cfg.trigger_source if cfg.trigger_source in {"manual", "monitor", "test"} else "manual",
    )


class CancellationController:
    """Thread-safe emergency STOP and per-run cancellation controller."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._emergency_stop = threading.Event()
        self._cancelled_runs: set[str] = set()

    def trigger_emergency_stop(self) -> None:
        """Signal immediate cancellation to all active runs and monitoring workers."""
        self._emergency_stop.set()

    def clear_emergency_stop(self) -> None:
        """Reset emergency STOP flag so new runs can be started."""
        self._emergency_stop.clear()
        with self._lock:
            self._cancelled_runs.clear()

    def cancel_run(self, run_id: str) -> None:
        """Signal cancellation for a specific run ID."""
        with self._lock:
            self._cancelled_runs.add(run_id)

    def is_cancelled(self, run_id: str | None = None) -> bool:
        """Return True if global emergency STOP or run-specific cancellation is active."""
        if self._emergency_stop.is_set():
            return True
        if run_id:
            with self._lock:
                return run_id in self._cancelled_runs
        return False

    @property
    def emergency_stop_active(self) -> bool:
        return self._emergency_stop.is_set()


# Global shared controller used by dashboard, orchestrator, and monitoring worker
GLOBAL_CANCELLATION = CancellationController()


def verify_dashboard_credentials(
    username: str,
    password: str,
    expected_username: str,
    expected_password: str = "",
    expected_password_hash: str = "",
) -> bool:
    """
    Verify dashboard login credentials in constant time.
    Supports either plaintext env var or SHA-256 hex digest; never hardcodes passwords.
    """
    user_ok = hmac.compare_digest((username or "").strip(), (expected_username or "").strip())
    if not user_ok:
        return False
    if expected_password_hash:
        digest = hashlib.sha256((password or "").encode("utf-8")).hexdigest().lower()
        return hmac.compare_digest(digest, expected_password_hash.strip().lower())
    if expected_password:
        return hmac.compare_digest(password or "", expected_password)
    return False


PBKDF2_ITERATIONS = 100_000


def hash_user_password(password: str) -> str:
    """Hash a user password with a random 16-byte salt using PBKDF2-HMAC-SHA256."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_user_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash in constant time."""
    try:
        scheme, iters_str, salt, expected_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iters = int(iters_str)
        dk = hashlib.pbkdf2_hmac("sha256", (password or "").encode("utf-8"), salt.encode("utf-8"), iters)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except (ValueError, TypeError):
        return False
