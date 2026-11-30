"""ResearchWatch AI — Autonomous Research Intelligence Dashboard (Streamlit)."""

from __future__ import annotations

import html
from collections import Counter
from datetime import datetime, timezone
from typing import Dict, List, Tuple

import streamlit as st

import config
from agent.orchestrator import ResearchAgentOrchestrator
from database.db import ResearchDatabase
from logs.trace_logger import TraceLogger
from models import Paper, ReadingStatus, RunConfig, WorkflowStage, format_metric_value
from monitoring.scheduler import MonitoringWorker
from reports.exporter import export_briefing_json, export_briefing_markdown
from safety.guardrails import GLOBAL_CANCELLATION, verify_dashboard_credentials

st.set_page_config(
    page_title="ResearchWatch AI",
    page_icon=":material/science:",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Dark-navy glassmorphism theme & clean layout (zero pandas/plotly dependencies)
st.markdown(
    """
    <style>
    /* Root canvas & natural scrolling */
    [data-testid="stAppViewContainer"] {
        background:
            radial-gradient(circle at 12% 8%, rgba(37, 99, 235, 0.22), transparent 42%),
            radial-gradient(circle at 88% 14%, rgba(6, 182, 212, 0.14), transparent 38%),
            #070B14;
        color: #E2E8F0;
    }
    header[data-testid="stHeader"] {
        background: rgba(7, 11, 20, 0.72);
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        border-bottom: 1px solid rgba(56, 189, 248, 0.10);
    }
    .block-container {
        padding-top: 3.5rem !important;
        padding-bottom: 3rem !important;
        padding-left: 2.4rem !important;
        padding-right: 2.4rem !important;
        max-width: 100% !important;
    }

    /* Full-height glassmorphism sidebar */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, rgba(15, 23, 42, 0.95) 0%, rgba(7, 11, 20, 0.98) 100%);
        backdrop-filter: blur(16px);
        -webkit-backdrop-filter: blur(16px);
        border-right: 1px solid rgba(56, 189, 248, 0.16);
        min-height: 100vh;
    }
    section[data-testid="stSidebar"] > div:first-child {
        padding-top: 0.65rem;
        padding-bottom: 0.85rem;
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {
        padding: 0.5rem 0.75rem 0.2rem 0.75rem;
        min-height: 2rem;
    }
    section[data-testid="stSidebar"] hr {
        margin: 0.6rem 0;
        border-color: rgba(56, 189, 248, 0.14);
    }
    .rw-brand {
        display: flex;
        align-items: center;
        gap: 0.75rem;
        background: linear-gradient(135deg, rgba(30, 58, 138, 0.42), rgba(14, 116, 144, 0.28));
        border: 1px solid rgba(56, 189, 248, 0.26);
        border-radius: 12px;
        padding: 0.75rem 0.9rem;
        margin-bottom: 0.8rem;
        box-shadow: 0 6px 20px rgba(2, 6, 23, 0.38);
    }
    .rw-brand-icon {
        width: 36px;
        height: 36px;
        border-radius: 9px;
        background: rgba(56, 189, 248, 0.14);
        border: 1px solid rgba(56, 189, 248, 0.35);
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .rw-brand-title {
        font-size: 1.25rem;
        font-weight: 700;
        color: #F8FAFC;
        letter-spacing: -0.02em;
        line-height: 1.2;
        margin: 0;
    }
    .rw-brand-sub {
        font-size: 0.78rem;
        color: #94A3B8;
        margin-top: 0.15rem;
        line-height: 1.3;
    }

    /* Compact rectangular glass navigation cards in sidebar (~18% tighter) */
    section[data-testid="stSidebar"] div[data-testid="stButton"] {
        margin-bottom: 0.30rem;
    }
    section[data-testid="stSidebar"] div[data-testid="stButton"] > button {
        width: 100%;
        min-height: 2.45rem;
        padding: 0.45rem 0.85rem;
        border-radius: 10px;
        justify-content: flex-start;
        font-size: 0.92rem;
        font-weight: 600;
        transition: all 0.16s ease;
    }
    section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="secondary"] {
        background: rgba(15, 23, 42, 0.62);
        border: 1px solid rgba(148, 163, 184, 0.18);
        color: #CBD5E1;
        box-shadow: 0 2px 10px rgba(2, 6, 23, 0.25);
    }
    section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="secondary"]:hover {
        background: rgba(30, 41, 59, 0.82);
        border-color: rgba(56, 189, 248, 0.45);
        color: #F8FAFC;
    }
    section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="primary"] {
        background: linear-gradient(135deg, rgba(37, 99, 235, 0.42), rgba(6, 182, 212, 0.30));
        border: 1px solid rgba(56, 189, 248, 0.72);
        color: #F8FAFC;
        box-shadow: 0 4px 18px rgba(56, 189, 248, 0.20);
    }

    /* Natural section headings (no boxed header clutter) */
    .rw-section-title {
        font-size: 1.85rem;
        font-weight: 700;
        color: #F8FAFC;
        margin: 0 0 0.25rem 0;
        line-height: 1.25;
        letter-spacing: -0.02em;
    }
    .rw-section-subtitle {
        font-size: 0.98rem;
        color: #94A3B8;
        margin: 0 0 1.35rem 0;
        line-height: 1.5;
    }

    /* Native Streamlit bordered containers, forms & expanders as glass panels */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: rgba(15, 23, 42, 0.60);
        backdrop-filter: blur(14px);
        -webkit-backdrop-filter: blur(14px);
        border: 1px solid rgba(56, 189, 248, 0.18) !important;
        border-radius: 14px !important;
        box-shadow: 0 8px 28px rgba(2, 6, 23, 0.42);
        padding: 1.05rem 1.2rem;
    }
    div[data-testid="stForm"] {
        background: rgba(15, 23, 42, 0.60);
        backdrop-filter: blur(14px);
        -webkit-backdrop-filter: blur(14px);
        border: 1px solid rgba(56, 189, 248, 0.18);
        border-radius: 14px;
        box-shadow: 0 8px 28px rgba(2, 6, 23, 0.42);
        padding: 1.2rem 1.35rem;
    }
    div[data-testid="stExpander"] {
        background: rgba(15, 23, 42, 0.56);
        border: 1px solid rgba(148, 163, 184, 0.20);
        border-radius: 12px;
        box-shadow: 0 4px 16px rgba(2, 6, 23, 0.3);
        margin-bottom: 0.6rem;
    }

    /* KPI Cards */
    .rw-kpi-card {
        background: linear-gradient(145deg, rgba(17, 24, 39, 0.76), rgba(15, 23, 42, 0.58));
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        border: 1px solid rgba(56, 189, 248, 0.20);
        border-radius: 12px;
        padding: 1.05rem 1.2rem;
        margin-bottom: 1rem;
        box-shadow: 0 6px 22px rgba(2, 6, 23, 0.38);
    }
    .rw-kpi-label {
        font-size: 0.8rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #94A3B8;
        margin-bottom: 0.35rem;
    }
    .rw-kpi-value {
        font-size: 1.65rem;
        font-weight: 700;
        color: #F8FAFC;
        line-height: 1.25;
        word-break: break-word;
    }
    .rw-kpi-sub {
        font-size: 0.84rem;
        color: #94A3B8;
        margin-top: 0.3rem;
    }

    /* Self-contained glass cards */
    .rw-card {
        background: rgba(15, 23, 42, 0.62);
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        border: 1px solid rgba(56, 189, 248, 0.18);
        border-radius: 12px;
        padding: 1rem 1.15rem;
        margin-bottom: 0.9rem;
        box-shadow: 0 6px 22px rgba(2, 6, 23, 0.36);
    }
    .rw-card-title {
        font-size: 1.05rem;
        font-weight: 600;
        color: #F1F5F9;
        margin-bottom: 0.65rem;
    }

    /* Status Pills */
    .rw-pill {
        display: inline-block;
        padding: 0.2rem 0.62rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        letter-spacing: 0.02em;
        border: 1px solid transparent;
        white-space: nowrap;
    }
    .pill-ok { background: rgba(16, 185, 129, 0.16); color: #34D399; border-color: rgba(16, 185, 129, 0.38); }
    .pill-info { background: rgba(56, 189, 248, 0.16); color: #38BDF8; border-color: rgba(56, 189, 248, 0.38); }
    .pill-warn { background: rgba(245, 158, 11, 0.16); color: #FBBF24; border-color: rgba(245, 158, 11, 0.38); }
    .pill-err { background: rgba(239, 68, 68, 0.16); color: #F87171; border-color: rgba(239, 68, 68, 0.38); }
    .pill-muted { background: rgba(148, 163, 184, 0.15); color: #CBD5E1; border-color: rgba(148, 163, 184, 0.28); }

    /* Workflow pipeline strip */
    .rw-pipeline {
        display: flex;
        flex-wrap: wrap;
        gap: 0.42rem;
        margin: 0.25rem 0 1.15rem 0;
    }
    .rw-step {
        background: rgba(15, 23, 42, 0.76);
        border: 1px solid rgba(56, 189, 248, 0.24);
        color: #BAE6FD;
        border-radius: 8px;
        padding: 0.28rem 0.62rem;
        font-size: 0.78rem;
        font-weight: 600;
    }

    /* HTML Tables (zero pandas/pyarrow dependency) */
    .rw-table-wrap {
        overflow-x: auto;
        border: 1px solid rgba(56, 189, 248, 0.18);
        border-radius: 12px;
        background: rgba(15, 23, 42, 0.60);
        margin-bottom: 1rem;
        box-shadow: 0 6px 20px rgba(2, 6, 23, 0.35);
    }
    .rw-table {
        width: 100%;
        border-collapse: collapse;
        font-size: 0.9rem;
    }
    .rw-table th {
        text-align: left;
        padding: 0.75rem 0.95rem;
        background: rgba(7, 11, 20, 0.70);
        color: #94A3B8;
        font-weight: 600;
        font-size: 0.78rem;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        border-bottom: 1px solid rgba(148, 163, 184, 0.18);
    }
    .rw-table td {
        padding: 0.72rem 0.95rem;
        color: #E2E8F0;
        border-bottom: 1px solid rgba(148, 163, 184, 0.10);
        vertical-align: top;
        line-height: 1.45;
    }
    .rw-table tr:last-child td { border-bottom: none; }
    .rw-table tr:hover td { background: rgba(56, 189, 248, 0.07); }

    /* Publication trend bars */
    .rw-bar-row {
        display: flex;
        align-items: center;
        gap: 0.85rem;
        margin-bottom: 0.65rem;
        font-size: 0.9rem;
    }
    .rw-bar-label {
        width: 105px;
        color: #CBD5E1;
        font-family: monospace;
        flex-shrink: 0;
    }
    .rw-bar-track {
        flex-grow: 1;
        height: 12px;
        background: rgba(7, 11, 20, 0.78);
        border: 1px solid rgba(56, 189, 248, 0.18);
        border-radius: 999px;
        overflow: hidden;
    }
    .rw-bar-fill {
        height: 100%;
        background: linear-gradient(90deg, #3B82F6, #22D3EE);
        border-radius: 999px;
    }
    .rw-bar-count {
        width: 40px;
        text-align: right;
        color: #CBD5E1;
        font-weight: 600;
        flex-shrink: 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_shared_services():
    db = ResearchDatabase()
    trace_logger = TraceLogger()
    orchestrator = ResearchAgentOrchestrator(db=db, trace_logger=trace_logger)
    monitor = MonitoringWorker(orchestrator=orchestrator)
    return db, trace_logger, orchestrator, monitor


def _esc(val: object) -> str:
    if val is None:
        return ""
    return html.escape(str(val))


def _status_pill(status: str) -> str:
    s = (status or "").upper()
    if s in {"SUCCESS", "OK", "RUNNING", "ARXIV_LIVE", "READ"}:
        cls = "pill-ok"
    elif s in {"PARTIAL", "WARN", "SAVED", "SAMPLE_FIXTURE"}:
        cls = "pill-warn"
    elif s in {"FAILED", "ERROR", "BLOCKED", "ACTIVE"}:
        cls = "pill-err"
    elif s in {"CANCELLED", "STOPPED"}:
        cls = "pill-muted"
    else:
        cls = "pill-info"
    return f'<span class="rw-pill {cls}">{_esc(status)}</span>'


def _section_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <h1 class="rw-section-title">{_esc(title)}</h1>
        <p class="rw-section-subtitle">{_esc(subtitle)}</p>
        """,
        unsafe_allow_html=True,
    )


def _kpi_card(col, label: str, value: object, sub: str = "") -> None:
    formatted = "—" if (value is None or value == "") else str(value)
    col.markdown(
        f"""
        <div class="rw-kpi-card">
            <div class="rw-kpi-label">{_esc(label)}</div>
            <div class="rw-kpi-value">{_esc(formatted)}</div>
            <div class="rw-kpi-sub">{_esc(sub)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_html_table(rows: List[Dict[str, object]], pill_columns: set[str] | None = None) -> None:
    """Render a responsive, dark-themed HTML table without pandas/pyarrow."""
    if not rows:
        return
    pill_cols = pill_columns or set()
    headers = list(rows[0].keys())
    th_html = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    body_rows = []
    for r in rows:
        tds = []
        for h in headers:
            val = r.get(h, "")
            cell = _status_pill(str(val)) if h in pill_cols else _esc(val)
            tds.append(f"<td>{cell}</td>")
        body_rows.append("<tr>" + "".join(tds) + "</tr>")
    st.markdown(
        f'<div class="rw-table-wrap"><table class="rw-table"><thead><tr>{th_html}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody></table></div>',
        unsafe_allow_html=True,
    )


def _render_date_bars(date_counts: Dict[str, int]) -> None:
    """Render publication trend bars inside a single self-contained HTML block."""
    if not date_counts:
        return
    max_val = max(date_counts.values()) or 1
    bars = []
    for date_str, count in sorted(date_counts.items()):
        pct = max(4, int((count / max_val) * 100))
        bars.append(
            f'<div class="rw-bar-row">'
            f'<div class="rw-bar-label">{_esc(date_str)}</div>'
            f'<div class="rw-bar-track"><div class="rw-bar-fill" style="width:{pct}%;"></div></div>'
            f'<div class="rw-bar-count">{count}</div>'
            f'</div>'
        )
    st.markdown("".join(bars), unsafe_allow_html=True)


def _get_auth_config() -> Tuple[str, str, str]:
    """Read auth credentials from .env (fresh), env vars, or Streamlit secrets."""
    from dotenv import dotenv_values

    env_file = config.BASE_DIR / ".env"
    file_vals = dotenv_values(env_file) if env_file.exists() else {}

    username = str(file_vals.get("RESEARCHWATCH_USERNAME") or config.AUTH_USERNAME).strip()
    password = str(file_vals.get("RESEARCHWATCH_PASSWORD") or config.AUTH_PASSWORD)
    password_hash = str(file_vals.get("RESEARCHWATCH_PASSWORD_HASH") or config.AUTH_PASSWORD_HASH).strip().lower()
    try:
        if "auth" in st.secrets:
            sec = st.secrets["auth"]
            username = str(sec.get("username", username)).strip()
            password = str(sec.get("password", password))
            password_hash = str(sec.get("password_hash", password_hash)).strip().lower()
    except Exception:
        pass
    return username, password, password_hash


db, trace_logger, orchestrator, monitor = get_shared_services()

# Session defaults
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False
if "auth_user" not in st.session_state:
    st.session_state.auth_user = None
if "active_page" not in st.session_state:
    st.session_state.active_page = "Overview"
if "default_topic" not in st.session_state:
    st.session_state.default_topic = "autonomous AI agents"
if "default_keywords" not in st.session_state:
    st.session_state.default_keywords = "tool use, verification, safety"
if "default_categories" not in st.session_state:
    st.session_state.default_categories = ["cs.AI", "cs.LG"]
if "default_max_papers" not in st.session_state:
    st.session_state.default_max_papers = config.DEFAULT_MAX_PAPERS
if "default_min_relevance" not in st.session_state:
    st.session_state.default_min_relevance = config.DEFAULT_MIN_RELEVANCE
if "default_max_runtime" not in st.session_state:
    st.session_state.default_max_runtime = config.DEFAULT_MAX_RUNTIME_SECONDS
if "default_monitor_interval" not in st.session_state:
    st.session_state.default_monitor_interval = config.DEFAULT_MONITOR_INTERVAL_SECONDS
if "last_run_result" not in st.session_state:
    st.session_state.last_run_result = None

NAV_ITEMS = [
    ("Overview", ":material/dashboard:"),
    ("Discover Papers", ":material/travel_explore:"),
    ("Research Library", ":material/library_books:"),
    ("Research Briefings", ":material/description:"),
    ("Monitoring", ":material/monitoring:"),
    ("Run History & Audit", ":material/history:"),
    ("Settings & Safety", ":material/shield:"),
]


def render_login() -> None:
    """Render glassmorphism login gate before granting access to the dashboard."""
    st.markdown(
        "<style>section[data-testid='stSidebar'] { display: none; }</style>",
        unsafe_allow_html=True,
    )
    expected_user, expected_pw, expected_hash = _get_auth_config()
    credentials_configured = bool(expected_pw or expected_hash)

    _, center, _ = st.columns([1.2, 1.8, 1.2])
    with center:
        st.markdown(
            """
            <div style="text-align:center; margin-bottom:1.5rem;">
                <h1 class="rw-section-title" style="font-size:2.1rem; margin-bottom:0.35rem;">ResearchWatch AI</h1>
                <p class="rw-section-subtitle" style="margin-bottom:0;">
                    Autonomous Research Intelligence &amp; Auditable Paper Triage
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if "show_signup" not in st.session_state:
            st.session_state.show_signup = False

        if not st.session_state.show_signup:
            if st.session_state.pop("signup_success_msg", None):
                st.success("Account created successfully. You can now sign in.")

            with st.form("login_form"):
                st.subheader("Sign In")
                username = st.text_input("Username", value=expected_user)
                password = st.text_input("Password", type="password", placeholder="Enter configured password")
                login_submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)

            if login_submitted:
                env_ok = credentials_configured and verify_dashboard_credentials(
                    username, password, expected_user, expected_pw, expected_hash
                )
                db_ok = db.verify_registered_user(username, password)
                if env_ok or db_ok:
                    st.session_state.authenticated = True
                    st.session_state.auth_user = username.strip()
                    st.rerun()
                elif not credentials_configured and username.strip().lower() == expected_user.lower():
                    st.error(
                        "No password is configured in `.env` or `.streamlit/secrets.toml`. "
                        "Set `RESEARCHWATCH_PASSWORD`, sign up for an account, or use Local Demo Access below."
                    )
                else:
                    st.error("Invalid username or password.")

            if st.button("Don't have an account? Sign up", use_container_width=True):
                st.session_state.show_signup = True
                st.rerun()
        else:
            with st.form("signup_form"):
                st.subheader("Create Account")
                new_user = st.text_input("Username", placeholder="Choose a username (3-64 chars)")
                new_pw = st.text_input("Password", type="password", placeholder="At least 6 characters")
                confirm_pw = st.text_input("Confirm Password", type="password", placeholder="Re-enter password")
                signup_submitted = st.form_submit_button("Create Account", type="primary", use_container_width=True)

            if signup_submitted:
                if new_pw != confirm_pw:
                    st.error("Passwords do not match.")
                else:
                    ok, msg = db.create_user(new_user, new_pw, reserved_username=expected_user)
                    if ok:
                        st.session_state.signup_success_msg = msg
                        st.session_state.show_signup = False
                        st.rerun()
                    else:
                        st.error(msg)

            if st.button("Already have an account? Back to Sign In", use_container_width=True):
                st.session_state.show_signup = False
                st.rerun()

        if not credentials_configured and not st.session_state.show_signup:
            st.info(
                "Initial Setup: Copy `.env.example` to `.env` and set `RESEARCHWATCH_USERNAME` and "
                "`RESEARCHWATCH_PASSWORD` (or `RESEARCHWATCH_PASSWORD_HASH`) to enforce password login."
            )
            if st.button("Enter Local Demo Session (No Password Configured)", use_container_width=True):
                st.session_state.authenticated = True
                st.session_state.auth_user = f"{expected_user} (local-demo)"
                st.rerun()


def render_sidebar() -> str:
    with st.sidebar:
        st.markdown(
            """
            <div class="rw-brand">
                <div class="rw-brand-icon">
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#38BDF8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M6 18h8"/>
                        <path d="M3 22h18"/>
                        <path d="M14 22a7 7 0 1 0 0-14h-1"/>
                        <path d="M9 14h2"/>
                        <path d="M9 12a2 2 0 0 1-2-2V6h6v4a2 2 0 0 1-2 2Z"/>
                        <path d="M12 6V3a1 1 0 0 0-1-1H9a1 1 0 0 0-1 1v3"/>
                    </svg>
                </div>
                <div>
                    <div class="rw-brand-title">ResearchWatch AI</div>
                    <div class="rw-brand-sub">Autonomous Research Intelligence</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        for label, icon in NAV_ITEMS:
            is_active = st.session_state.active_page == label
            if st.button(
                label,
                key=f"nav_{label}",
                icon=icon,
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                st.session_state.active_page = label
                st.rerun()

        st.divider()

        # Bottom stack: 1. System Status, 2. Emergency STOP, 3. Logout
        mon_state = monitor.get_state()
        llm_label = f"Optional LLM ({config.LLM_MODEL})" if config.LLM_API_KEY else "Extractive Fallback (No LLM Key)"
        mon_pill = _status_pill("RUNNING" if mon_state.is_running else "STOPPED")
        auth_user = st.session_state.auth_user or "researcher"

        st.markdown(
            f"""
            <div class="rw-card" style="padding:0.75rem 0.9rem; margin-bottom:0.55rem;">
                <div class="rw-kpi-label" style="margin-bottom:0.35rem;">System Status</div>
                <div style="font-size:0.84rem; color:#CBD5E1; margin-bottom:0.25rem;">
                    Monitor: {mon_pill}
                </div>
                <div style="font-size:0.82rem; color:#94A3B8; margin-bottom:0.2rem;">
                    Analysis: <strong style="color:#E2E8F0;">{_esc(llm_label)}</strong>
                </div>
                <div style="font-size:0.8rem; color:#64748B;">
                    Signed in: <strong style="color:#CBD5E1;">{_esc(auth_user)}</strong>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if GLOBAL_CANCELLATION.emergency_stop_active:
            st.error("EMERGENCY STOP ACTIVE")
            if st.button("Reset Emergency STOP", icon=":material/restart_alt:", use_container_width=True):
                GLOBAL_CANCELLATION.clear_emergency_stop()
                st.rerun()
        else:
            if st.button(
                "Emergency STOP",
                icon=":material/stop_circle:",
                type="primary",
                use_container_width=True,
            ):
                GLOBAL_CANCELLATION.trigger_emergency_stop()
                monitor.stop(timeout_seconds=2.0)
                st.rerun()

        if st.button("Logout", icon=":material/logout:", type="secondary", use_container_width=True):
            st.session_state.authenticated = False
            st.session_state.auth_user = None
            st.rerun()

        return st.session_state.active_page


def render_overview():
    _section_header(
        "Overview",
        "Real-time summary of stored research intelligence, publication trends, and recent agent runs.",
    )
    stats = db.get_library_stats()
    runs = db.get_runs(limit=10)
    latest_run = runs[0] if runs else None

    c1, c2, c3, c4 = st.columns(4)
    _kpi_card(
        c1,
        "Total Papers",
        stats["total_papers"],
        f"{stats['live_papers']} live · {stats['sample_papers']} sample",
    )
    _kpi_card(
        c2,
        "Unread Queue",
        stats["unread_papers"],
        f"{stats['favorite_papers']} starred favorite(s)",
    )
    _kpi_card(
        c3,
        "Topics Monitored",
        len(stats["monitored_topics"]),
        "Distinct topics across runs",
    )
    _kpi_card(
        c4,
        "Latest Run Status",
        latest_run.final_status if latest_run else "NO RUNS",
        latest_run.run_id if latest_run else "Trigger a run in Discover Papers",
    )

    if stats["sample_papers"] > 0:
        st.info(
            f"Data Transparency: Library contains {stats['live_papers']} live arXiv paper(s) and "
            f"{stats['sample_papers']} explicitly labelled sample fixture paper(s)."
        )

    col_left, col_right = st.columns([3, 2])
    with col_left:
        with st.container(border=True):
            st.subheader("Publication Trends (Stored Papers)")
            all_papers = db.query_papers(limit=500)
            if all_papers:
                date_counts = Counter(p.published_date for p in all_papers)
                _render_date_bars(dict(date_counts))
            else:
                st.info("No papers in library yet. Run a discovery workflow in 'Discover Papers'.")

    with col_right:
        with st.container(border=True):
            st.subheader("Recent Research Activity")
            if runs:
                run_rows = [
                    {
                        "Run ID": r.run_id,
                        "Topic": r.topic[:26],
                        "Status": r.final_status,
                        "Accepted": r.papers_accepted,
                        "Dups": r.duplicates_skipped,
                    }
                    for r in runs[:6]
                ]
                _render_html_table(run_rows, pill_columns={"Status"})
            else:
                st.info("No execution history recorded yet.")


def render_discover():
    _section_header(
        "Discover Papers",
        "Configure and launch an unattended 11-stage research discovery, validation, and briefing workflow.",
    )

    stages_html = "".join(
        f'<span class="rw-step">{_esc(s.value)}</span>' for s in WorkflowStage
    )
    st.markdown(f'<div class="rw-pipeline">{stages_html}</div>', unsafe_allow_html=True)

    with st.form("discover_form"):
        col1, col2 = st.columns(2)
        with col1:
            topic = st.text_input("Research Topic", value=st.session_state.default_topic)
            keywords_str = st.text_input("Keywords (comma-separated)", value=st.session_state.default_keywords)
            categories = st.multiselect(
                "arXiv Categories",
                options=config.ARXIV_DEFAULT_CATEGORIES + ["cs.CR", "cs.RO", "cs.CY"],
                default=st.session_state.default_categories,
            )
        with col2:
            max_papers = st.slider("Max Papers to Accept", 1, config.MAX_PAPERS_HARD_CAP, st.session_state.default_max_papers)
            min_relevance = st.slider("Minimum Relevance Score", 0.0, 1.0, float(st.session_state.default_min_relevance), 0.05)
            d1, d2 = st.columns(2)
            date_from = d1.text_input("Published From (YYYY-MM-DD)", value="")
            date_to = d2.text_input("Published To (YYYY-MM-DD)", value="")

        adv1, adv2, adv3 = st.columns(3)
        max_runtime = adv1.number_input("Max Runtime (s)", 10, config.MAX_RUNTIME_HARD_CAP, st.session_state.default_max_runtime)
        max_retries = adv2.number_input("Max HTTP Retries", 0, config.MAX_RETRIES_HARD_CAP, config.DEFAULT_MAX_RETRIES)
        use_sample_data = adv3.checkbox("Use Offline Sample Data Mode (Demo)", value=False)

        submitted = st.form_submit_button("Run Autonomous Discovery Workflow", type="primary")

    if submitted:
        if GLOBAL_CANCELLATION.emergency_stop_active:
            st.error("Emergency STOP is active. Reset it in the sidebar or Settings & Safety before starting a run.")
        elif not topic.strip() or len(topic.strip()) < 2:
            st.error("Please enter a research topic with at least 2 characters.")
        else:
            keywords = [k.strip() for k in keywords_str.split(",") if k.strip()]
            cfg = RunConfig(
                topic=topic,
                keywords=keywords,
                categories=categories or ["cs.AI"],
                max_papers=int(max_papers),
                date_from=date_from.strip() or None,
                date_to=date_to.strip() or None,
                min_relevance=float(min_relevance),
                max_runtime_seconds=int(max_runtime),
                max_retries=int(max_retries),
                use_sample_data=use_sample_data,
                trigger_source="manual",
            )
            progress_box = st.status("Executing autonomous research workflow...", expanded=True)

            def on_progress(stage: str, msg: str):
                progress_box.write(f"**[{stage}]** {msg}")

            result = orchestrator.run(cfg, progress_callback=on_progress)
            st.session_state.last_run_result = result
            if result.summary.final_status in {"SUCCESS", "PARTIAL"}:
                progress_box.update(
                    label=f"Run {result.summary.run_id} completed: {result.summary.final_status}",
                    state="complete",
                )
            else:
                progress_box.update(
                    label=f"Run {result.summary.run_id} ended: {result.summary.final_status}",
                    state="error",
                )

    res = st.session_state.last_run_result
    if res is not None:
        s = res.summary
        st.subheader(f"Execution Summary — `{s.run_id}`")
        if s.data_source == "sample_fixture":
            st.warning("Data Source: SAMPLE FIXTURE (offline demonstration mode, not live arXiv data).")
        else:
            st.success("Data Source: Live arXiv Atom API.")

        m1, m2, m3, m4, m5, m6 = st.columns(6)
        _kpi_card(m1, "Discovered", format_metric_value(s.papers_discovered))
        _kpi_card(m2, "Accepted", format_metric_value(s.papers_accepted))
        _kpi_card(m3, "Dups Skipped", format_metric_value(s.duplicates_skipped))
        _kpi_card(m4, "Analyzed", format_metric_value(s.papers_analyzed))
        _kpi_card(m5, "Failed Ops", format_metric_value(s.failed_operations))
        _kpi_card(m6, "Duration", format_metric_value(s.duration_seconds, is_duration=True))

        if s.error_summary:
            st.error(f"Run Errors / Warnings: {s.error_summary}")

        if res.accepted_papers:
            st.subheader("Accepted Papers")
            rows = [
                {
                    "arXiv ID": p.arxiv_id,
                    "Title": p.title,
                    "Published": p.published_date,
                    "Relevance": f"{p.relevance_score:.2f}",
                    "Categories": ", ".join(p.categories),
                    "Source": p.data_source,
                }
                for p in res.accepted_papers
            ]
            _render_html_table(rows, pill_columns={"Source"})

            for p in res.accepted_papers:
                with st.expander(f"{p.title}  ·  Score {p.relevance_score:.2f}"):
                    st.markdown(
                        f"{_status_pill(p.data_source)} &nbsp; "
                        f"`{_esc(p.arxiv_id)}` &nbsp;·&nbsp; Published `{_esc(p.published_date)}` &nbsp;·&nbsp; "
                        f"[Open on arXiv]({p.source_url})",
                        unsafe_allow_html=True,
                    )
                    st.write(f"**Authors:** {', '.join(p.authors)}")
                    st.progress(min(1.0, max(0.0, float(p.relevance_score))))
                    st.write(f"**Relevance Explanation:** {p.relevance_explanation}")
                    if p.analysis:
                        st.info(f"{p.analysis.analysis_basis} (Mode: {p.analysis.analysis_mode})")
                        st.write(f"**Summary:** {p.analysis.summary}")
                        st.write(f"**Research Problem:** {p.analysis.research_problem}")
                        st.write(f"**Main Contribution:** {p.analysis.main_contribution}")
                        st.write("**Key Findings (Source-Supported):**")
                        for f in p.analysis.key_findings:
                            st.write(f"- {f}")
                        st.write("**Limitations / Open Questions:**")
                        for lq in p.analysis.limitations_or_questions:
                            st.write(f"- {lq}")


def render_library():
    _section_header(
        "Research Library",
        "Search, filter, annotate, and export persisted academic papers from SQLite.",
    )
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([3, 1, 1, 1])
        search_text = c1.text_input("Search title, abstract, authors, or tags")
        status_filter = c2.selectbox("Reading Status", ["all", "unread", "saved", "read"])
        source_filter = c3.selectbox("Data Source", ["all", "arxiv_live", "sample_fixture"])
        fav_only = c4.checkbox("Favorites only")

        sort_col, order_col, exp1, exp2 = st.columns([2, 1, 1, 1])
        sort_by = sort_col.selectbox("Sort by", ["discovered_at", "published_date", "relevance_score", "title"])
        descending = order_col.selectbox("Order", ["Descending", "Ascending"]) == "Descending"

        papers: List[Paper] = db.query_papers(
            search_text=search_text,
            reading_status=status_filter,
            favorites_only=fav_only,
            data_source=source_filter,
            sort_by=sort_by,
            descending=descending,
        )

        if exp1.button("Export CSV", use_container_width=True) and papers:
            path = db.export_papers_csv(papers, f"library_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv")
            st.success(f"Exported CSV to `{path}`")
        if exp2.button("Export JSON", use_container_width=True) and papers:
            path = db.export_papers_json(papers, f"library_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json")
            st.success(f"Exported JSON to `{path}`")

    st.caption(f"Showing {len(papers)} paper(s) matching current filters.")
    if not papers:
        st.info("No matching papers found in the library.")
        return

    for p in papers:
        fav_prefix = "[Favorite] " if p.is_favorite else ""
        label = f"{fav_prefix}{p.title}  ·  {p.published_date}  ·  Score {p.relevance_score:.2f}  ·  [{p.reading_status}]"
        with st.expander(label):
            st.markdown(
                f"{_status_pill(p.reading_status)} &nbsp; {_status_pill(p.data_source)} &nbsp; "
                f"`{_esc(p.arxiv_id)}` &nbsp;·&nbsp; Run `{_esc(p.run_id)}` &nbsp;·&nbsp; "
                f"[Original Paper]({p.source_url})",
                unsafe_allow_html=True,
            )
            st.write(f"**Authors:** {', '.join(p.authors)}")
            st.write(f"**Tags:** {', '.join(p.topic_tags) or 'none'}")
            st.write(f"**Abstract:** {p.abstract}")
            if p.analysis:
                st.write(f"**Extracted Summary ({p.analysis.analysis_mode}):** {p.analysis.summary}")

            u1, u2, u3 = st.columns([1, 1, 3])
            status_opts = [s.value for s in ReadingStatus]
            new_status = u1.selectbox(
                "Status",
                status_opts,
                index=status_opts.index(p.reading_status) if p.reading_status in status_opts else 0,
                key=f"status_{p.arxiv_id}",
            )
            new_fav = u2.checkbox("Favorite", value=p.is_favorite, key=f"fav_{p.arxiv_id}")
            new_notes = u3.text_input("Notes", value=p.notes, key=f"notes_{p.arxiv_id}")
            if st.button("Save Changes", key=f"save_{p.arxiv_id}"):
                db.update_paper_metadata(p.arxiv_id, reading_status=new_status, is_favorite=new_fav, notes=new_notes)
                st.success("Updated paper metadata.")
                st.rerun()


def render_briefings():
    _section_header(
        "Research Briefings",
        "Evidence-grounded comparative briefings with source links and hypothesis-labelled research gaps.",
    )
    briefings = db.get_briefings(limit=30)
    if not briefings:
        st.info("No briefings generated yet. Run a discovery workflow first.")
        return

    options = {f"{b.report_id} — {b.topic} ({b.paper_count} papers, {b.created_at})": b for b in briefings}
    selected_label = st.selectbox("Select Briefing", list(options.keys()))
    report = options[selected_label]

    c1, c2, c3, c4 = st.columns(4)
    _kpi_card(c1, "Report ID", report.report_id, f"Run: {report.run_id}")
    _kpi_card(c2, "Topic", report.topic[:28], report.created_at)
    _kpi_card(c3, "Papers Covered", report.paper_count, "Abstract-only analysis")
    _kpi_card(c4, "Data Source", report.data_source, "Verified in SQLite")

    b1, b2, _ = st.columns([1, 1, 3])
    if b1.button("Export Markdown", use_container_width=True):
        path = export_briefing_markdown(report)
        st.success(f"Saved Markdown briefing to `{path}`")
    if b2.button("Export JSON", use_container_width=True):
        path = export_briefing_json(report)
        st.success(f"Saved JSON briefing to `{path}`")

    with st.container(border=True):
        display_md = report.markdown_content
        if display_md.startswith("# "):
            display_md = "### " + display_md[2:]
        st.markdown(display_md)


def render_monitoring():
    _section_header(
        "Autonomous Monitoring",
        "Bounded background scheduler for periodic arXiv checks. Disabled by default until explicitly started.",
    )
    state = monitor.get_state()

    m1, m2, m3, m4 = st.columns(4)
    _kpi_card(m1, "Worker Status", "RUNNING" if state.is_running else "STOPPED", f"Interval: {state.interval_seconds}s")
    _kpi_card(m2, "Bounded Iterations", f"{state.iterations_completed}/{state.max_iterations}", "Auto-stops at cap")
    _kpi_card(m3, "New Papers Found", state.total_new_papers, f"{state.total_duplicates_skipped} duplicates skipped")
    _kpi_card(m4, "Failure Count", state.failure_count, f"Last run: {state.last_run_id or 'None'}")

    st.markdown(
        f"""
        <div class="rw-card">
            <div class="rw-card-title">Schedule &amp; Health Details</div>
            <div style="font-size:0.92rem; color:#CBD5E1; line-height:1.85;">
                <strong>Last Check (UTC):</strong> <code>{_esc(state.last_check_at or 'Never')}</code><br/>
                <strong>Last Success (UTC):</strong> <code>{_esc(state.last_success_at or 'Never')}</code><br/>
                <strong>Next Scheduled Check (UTC):</strong> <code>{_esc(state.next_check_at or 'Not scheduled')}</code>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if state.recent_errors:
        st.error("Recent Monitoring Errors:")
        for err in state.recent_errors:
            st.write(f"- {err}")

    with st.form("monitor_form"):
        c1, c2, c3 = st.columns([2, 1, 1])
        topic = c1.text_input("Monitored Topic", value=st.session_state.default_topic)
        interval = c2.number_input("Check Interval (s)", min_value=15, max_value=86400, value=int(st.session_state.default_monitor_interval))
        max_iters = c3.number_input("Max Iterations", min_value=1, max_value=200, value=10)
        use_sample = st.checkbox("Use Sample Data for Monitoring Demo", value=False)
        start_clicked = st.form_submit_button("Start Monitoring", type="primary")

    if start_clicked:
        if GLOBAL_CANCELLATION.emergency_stop_active:
            st.error("Cannot start monitoring while Emergency STOP is active.")
        elif not topic.strip() or len(topic.strip()) < 2:
            st.error("Monitored topic must be at least 2 characters.")
        else:
            cfg = RunConfig(
                topic=topic,
                keywords=[k.strip() for k in st.session_state.default_keywords.split(",") if k.strip()],
                categories=st.session_state.default_categories,
                max_papers=st.session_state.default_max_papers,
                min_relevance=st.session_state.default_min_relevance,
                use_sample_data=use_sample,
                trigger_source="monitor",
            )
            started = monitor.start(cfg, interval_seconds=int(interval), max_iterations=int(max_iters))
            if started:
                st.success("Monitoring worker started.")
                st.rerun()
            else:
                st.warning("Monitoring worker is already running.")

    if st.button("Stop Monitoring"):
        monitor.stop(timeout_seconds=3.0)
        st.success("Monitoring worker stopped gracefully.")
        st.rerun()


def render_history():
    _section_header(
        "Run History & Audit Traces",
        "Inspect autonomous run outcomes, stage-by-stage JSONL execution traces, and blocked security events.",
    )
    runs = db.get_runs(limit=50)
    if not runs:
        st.info("No runs recorded yet.")
        return

    run_rows = [
        {
            "Run ID": r.run_id,
            "Topic": r.topic,
            "Trigger": r.trigger_source,
            "Source": r.data_source,
            "Status": r.final_status,
            "Discovered": format_metric_value(r.papers_discovered),
            "Accepted": format_metric_value(r.papers_accepted),
            "Dups": format_metric_value(r.duplicates_skipped),
            "Failed": format_metric_value(r.failed_operations),
            "Duration": format_metric_value(r.duration_seconds, is_duration=True),
            "Started (UTC)": r.started_at,
        }
        for r in runs
    ]
    _render_html_table(run_rows, pill_columns={"Status", "Source"})

    c1, c2 = st.columns([3, 1])
    selected_run_id = c1.selectbox("Inspect Trace Events for Run", [r.run_id for r in runs])
    events = trace_logger.read_events(run_id=selected_run_id, limit=500)
    if c2.button("Export Run Trace (JSONL)", use_container_width=True):
        out = trace_logger.export_run_trace(selected_run_id, f"trace_{selected_run_id}.jsonl")
        st.success(f"Exported trace to `{out}`")

    if events:
        event_rows = [
            {
                "Timestamp": e.timestamp,
                "Stage": e.stage,
                "Event": e.event_type,
                "Action": e.action,
                "Status": e.status,
                "Result": e.result,
                "Duration (ms)": e.duration_ms if e.duration_ms is not None else "-",
                "Retries": e.retry_count,
            }
            for e in events
        ]
        _render_html_table(event_rows, pill_columns={"Status"})
    else:
        st.info("No trace events found for this run.")


def render_settings():
    _section_header(
        "Settings & Safety",
        "Configure default agent limits, inspect safety guardrails, and review storage boundaries.",
    )
    col1, col2 = st.columns([1.05, 0.95], gap="large")
    with col1:
        with st.container(border=True):
            st.subheader("Default Agent Configuration")
            new_topic = st.text_input("Default Topic", value=st.session_state.default_topic)
            new_keywords = st.text_input("Default Keywords (comma-separated)", value=st.session_state.default_keywords)

            n1, n2, n3 = st.columns(3)
            new_max_papers = n1.number_input(
                "Max Papers", 1, config.MAX_PAPERS_HARD_CAP, int(st.session_state.default_max_papers)
            )
            new_max_runtime = n2.number_input(
                "Max Runtime (s)", 10, config.MAX_RUNTIME_HARD_CAP, int(st.session_state.default_max_runtime)
            )
            new_interval = n3.number_input(
                "Monitor Interval (s)", 30, 86400, int(st.session_state.default_monitor_interval)
            )

            if st.button("Apply Default Settings", type="primary", use_container_width=True):
                if not new_topic.strip() or len(new_topic.strip()) < 2:
                    st.error("Default Topic must be at least 2 characters.")
                else:
                    st.session_state.default_topic = new_topic.strip()
                    st.session_state.default_keywords = new_keywords.strip()
                    st.session_state.default_max_papers = int(new_max_papers)
                    st.session_state.default_max_runtime = int(new_max_runtime)
                    st.session_state.default_monitor_interval = int(new_interval)
                    st.success("Default settings updated for this session.")

    with col2:
        stop_state = "ACTIVE" if GLOBAL_CANCELLATION.emergency_stop_active else "INACTIVE"
        llm_mode = f"Optional LLM ({config.LLM_MODEL})" if config.LLM_API_KEY else "Extractive Fallback (No LLM Key)"
        st.markdown(
            f"""
            <div class="rw-card" style="margin-bottom:0.85rem;">
                <div class="rw-card-title">Safety Guardrails &amp; Storage Boundaries</div>
                <div style="font-size:0.92rem; color:#CBD5E1; line-height:1.85;">
                    <div style="display:flex; justify-content:space-between; align-items:center; padding:0.3rem 0; border-bottom:1px solid rgba(148,163,184,0.12);">
                        <span><strong>Emergency STOP</strong></span>
                        <span>{_status_pill(stop_state)}</span>
                    </div>
                    <div style="display:flex; justify-content:space-between; align-items:center; padding:0.35rem 0; border-bottom:1px solid rgba(148,163,184,0.12);">
                        <span><strong>Analysis Mode</strong></span>
                        <span><code>{_esc(llm_mode)}</code></span>
                    </div>
                    <div style="display:flex; justify-content:space-between; align-items:center; padding:0.35rem 0; border-bottom:1px solid rgba(148,163,184,0.12);">
                        <span><strong>Hard Caps</strong></span>
                        <span>{config.MAX_PAPERS_HARD_CAP} papers · {config.MAX_RUNTIME_HARD_CAP}s · {config.MAX_RETRIES_HARD_CAP} retries</span>
                    </div>
                    <div style="padding-top:0.4rem;">
                        <strong>Untrusted Data &amp; Prompt-Injection Protection:</strong>
                        <span style="color:#94A3B8;">Abstracts &amp; titles are sanitized, scanned for injection patterns, and never executed as instructions.</span>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.expander("Storage Details", expanded=False):
            st.markdown(
                f"""
                - **Database Path:** `{config.DB_PATH}`
                - **JSONL Trace Log Path:** `{config.TRACE_LOG_PATH}`
                - **Exports Directory:** `{config.EXPORTS_DIR}`
                """
            )


if not st.session_state.authenticated:
    render_login()
else:
    selected_page = render_sidebar()
    if selected_page == "Overview":
        render_overview()
    elif selected_page == "Discover Papers":
        render_discover()
    elif selected_page == "Research Library":
        render_library()
    elif selected_page == "Research Briefings":
        render_briefings()
    elif selected_page == "Monitoring":
        render_monitoring()
    elif selected_page == "Run History & Audit":
        render_history()
    elif selected_page == "Settings & Safety":
        render_settings()
