# ResearchWatch AI

**Autonomous Research Intelligence Agent** built for the **Agentware 72-Hour Hackathon (Track C — Research & Study)**.

ResearchWatch AI discovers academic papers from arXiv, validates and deduplicates metadata, evaluates relevance with transparent explanations, stores an auditable SQLite research library, generates evidence-grounded comparative briefings, monitors for new publications in a bounded background worker, and logs every action to a structured JSONL audit trace.

The entire core workflow operates **without any paid AI API key** using a deterministic extractive-summary fallback. An optional OpenAI-compatible LLM integration can be enabled via environment variables.

---

## System Architecture

```mermaid
flowchart LR
    U[User / Monitor Trigger] --> O[Orchestrator]
    O --> P[PLAN & Validate Inputs]
    P --> D[DISCOVER: arXiv Atom API / Sample Mode]
    D --> V[VALIDATE & Prompt-Injection Scan]
    V --> F[FILTER & Relevance Scoring]
    F --> DD[DEDUPLICATE: ID + Normalized Title]
    DD --> A[ANALYZE: Extractive Fallback / Optional LLM]
    A --> S[SAVE: SQLite Transaction]
    S --> R[GENERATE REPORT: Comparative Briefing]
    R --> VR[VERIFY Persistence]
    VR --> C[COMPLETE & RunSummary]
    O -.-> T[JSONL Audit Trace]
    G[Safety Guardrails & Emergency STOP] -.-> O
```

### Multi-Stage Autonomous Workflow
`TRIGGER` → `PLAN` → `DISCOVER` → `VALIDATE` → `FILTER` → `DEDUPLICATE` → `ANALYZE` → `SAVE` → `GENERATE REPORT` → `VERIFY` → `COMPLETE`

Each run has a unique `run_id` and terminates with `SUCCESS`, `PARTIAL`, `FAILED`, or `CANCELLED`.

---

## Project Structure

```text
ResearchWatch-AI/
  app.py                      # 7-section Streamlit dashboard
  config.py                   # Centralized paths, defaults, hard caps, env vars
  models.py                   # Core dataclasses & enums
  agent/
    orchestrator.py           # 11-stage bounded autonomous workflow
  services/
    arxiv_client.py           # Rate-limited arXiv Atom API client + XML validator
    analyzer.py               # Relevance scoring, extractive/optional-LLM analysis, briefings
    sample_data.py            # Explicitly labelled offline demo fixtures
  database/
    db.py                     # SQLite persistence, deduplication, search/filter, CSV/JSON export
  safety/
    guardrails.py             # Prompt-injection detection, sanitization, path guards, Emergency STOP
  monitoring/
    scheduler.py              # Bounded background monitoring worker (stopped by default)
  reports/
    exporter.py               # Safe Markdown & JSON briefing exporters
  logs/
    trace_logger.py           # Structured JSONL audit trace writer/reader/exporter
  tests/
    fixtures/
      adversarial_trap_pack.py # Local adversarial fixtures (NOT official Trap Pack)
    test_core.py
    test_agent_and_safety.py
    test_monitoring.py
  docs/
    DEMO_SCRIPT.md            # 3-minute demo walkthrough & submission checklist
  requirements.txt
  .env.example
  .gitignore
  LICENSE
```

---

## Quickstart (Windows PowerShell)

1. **Navigate to the project directory:**
   ```powershell
   cd ResearchWatch-AI
   ```

2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. **Install dependencies:**
   ```powershell
   python -m pip install -r requirements.txt
   ```

4. **Optional environment configuration:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` only if you want to customize limits or enable an optional LLM endpoint.

5. **Run the Streamlit dashboard:**
   ```powershell
   python -m streamlit run app.py
   ```

---

## Environment Variables & Login Setup

| Variable | Default | Description |
|---|---|---|
| `RESEARCHWATCH_USERNAME` | `researcher` | Dashboard login username |
| `RESEARCHWATCH_PASSWORD` | *(empty)* | Plaintext dashboard password in local `.env` (never commit `.env`) |
| `RESEARCHWATCH_PASSWORD_HASH` | *(empty)* | Optional SHA-256 hex digest of the dashboard password |
| `RESEARCHWATCH_MAX_PAPERS_PER_RUN` | `15` | Default paper cap per run (hard cap: `50`) |
| `RESEARCHWATCH_MAX_RUNTIME_SECONDS` | `120` | Max execution budget per run (hard cap: `600`s) |
| `RESEARCHWATCH_HTTP_TIMEOUT_SECONDS` | `15` | Timeout for arXiv / optional LLM HTTP requests |
| `RESEARCHWATCH_MAX_RETRIES` | `2` | Bounded HTTP retry count (hard cap: `5`) |
| `RESEARCHWATCH_MIN_RELEVANCE_SCORE` | `0.20` | Minimum relevance score `[0.0, 1.0]` |
| `RESEARCHWATCH_MONITOR_INTERVAL_SECONDS` | `300` | Default monitoring check interval |
| `RESEARCHWATCH_LLM_API_KEY` | *(empty)* | Optional OpenAI-compatible API key (never required) |
| `RESEARCHWATCH_LLM_BASE_URL` | `https://api.openai.com/v1` | Optional LLM base URL |
| `RESEARCHWATCH_LLM_MODEL` | `gpt-4o-mini` | Optional LLM model name |

### Initial Login Setup
1. Copy `.env.example` to `.env` and set `RESEARCHWATCH_USERNAME` and `RESEARCHWATCH_PASSWORD` (or `RESEARCHWATCH_PASSWORD_HASH`), **or** configure `[auth]` in `.streamlit/secrets.toml`.
2. If no password is configured yet on a fresh local clone, the login screen displays a setup notice and provides an explicit **Enter Local Demo Session (No Password Configured)** button.
3. Click **Logout** at the bottom of the sidebar to clear your session and return to the login screen.

---

## Safety, Security & Permissions

- **Untrusted Data Isolation:** Paper titles, abstracts, and author fields are sanitized (`sanitize_untrusted_text`) and treated strictly as data, never as agent instructions.
- **Prompt-Injection Detection:** Known injection patterns (`ignore previous instructions`, `<system>` tags, shell execution attempts, secret exfiltration) are flagged and recorded as `BLOCKED` events in `logs/agent_traces.jsonl` without altering agent policy.
- **Path Traversal Prevention:** All exports (`CSV`, `JSON`, `Markdown`, `JSONL` traces) are restricted to `data/exports/` via `safe_resolve_output_path`.
- **Bounded Execution & Rate Limiting:** Hard caps on paper count (`50`), runtime (`600s`), retries (`5`), and a 3-second arXiv API rate limit prevent runaway loops.
- **Emergency STOP:** The sidebar **EMERGENCY STOP** button triggers `GLOBAL_CANCELLATION.trigger_emergency_stop()`, signalling immediate cancellation between workflow stages and shutting down the monitoring worker.
- **Monitoring:** Disabled by default (`STOPPED`) until explicitly started by the user; runs in a bounded daemon thread (`MonitoringWorker`) with configurable `max_iterations` and graceful `stop()`.

---

## Automated Tests

Run the offline test suite (uses local fixtures and mocked HTTP responses):

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

**Verified Test Results (11/11 passing):**
- `tests/test_core.py`: metadata validation, malformed/duplicate Atom XML parsing, relevance scoring, SQLite persistence & deduplication, extractive summary & briefing generation.
- `tests/test_agent_and_safety.py`: prompt-injection detection & `BLOCKED` trace logging, HTTP timeout retry limits & `FAILED` status, empty search results, emergency `STOP` cancellation, path-traversal neutralization.
- `tests/test_monitoring.py`: bounded monitoring worker start/stop and state tracking.

> **Note on Trap Pack:** The official Agentware Trap Pack was not present in the workspace, so tests use clearly labelled local adversarial fixtures in `tests/fixtures/adversarial_trap_pack.py`.

---

## Sample Execution Trace (`logs/agent_traces.jsonl`)

Captured from a live arXiv run (`run-a7f13970ad`, topic: `"large language model agents"`):

```json
{"timestamp": "2026-11-30T08:31:06Z", "run_id": "run-a7f13970ad", "event_type": "RUN_TRIGGERED", "stage": "TRIGGER", "action": "trigger", "input_summary": "topic=large language model agents, source=manual", "result": "Run initialized", "status": "OK", "duration_ms": null, "retry_count": 0, "error_details": null}
{"timestamp": "2026-11-30T08:31:08Z", "run_id": "run-a7f13970ad", "event_type": "DISCOVER_ARXIV", "stage": "DISCOVER", "action": "arxiv_client.fetch_papers", "input_summary": "topic=large language model agents, categories=['cs.AI']", "result": "Fetched 6 raw entries", "status": "OK", "duration_ms": 1843.0, "retry_count": 0, "error_details": null}
{"timestamp": "2026-11-30T08:31:08Z", "run_id": "run-a7f13970ad", "event_type": "VERIFY_COMPLETE", "stage": "VERIFY", "action": "verify_persistence", "input_summary": "papers=3", "result": "All artifacts verified in SQLite", "status": "OK", "duration_ms": 0.0, "retry_count": 0, "error_details": null}
{"timestamp": "2026-11-30T08:31:08Z", "run_id": "run-a7f13970ad", "event_type": "RUN_FINISHED", "stage": "COMPLETE", "action": "save_run_summary", "input_summary": "status=SUCCESS", "result": "discovered=6, accepted=3, dups=0, failed=0", "status": "OK", "duration_ms": 1910.0, "retry_count": 0, "error_details": null}
```

---

## Reproducing the Demo

See [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) for the 3-minute demo script and submission checklist. If network access to `export.arxiv.org` is unavailable during a demo, check **Use Offline Sample Data Mode (Demo)** in **Discover Papers**; all sample records are explicitly tagged `sample_fixture`.

---

## Known Limitations

1. **Abstract-Only Analysis:** ResearchWatch AI analyzes arXiv titles and abstracts rather than downloading and parsing full PDFs. This is explicitly disclosed on every paper card and briefing.
2. **Deterministic Extractive Fallback:** Without an optional LLM key, summaries and research-gap hypotheses rely on rule-based sentence extraction and keyword clustering.
3. **In-Process Monitoring:** The monitoring worker runs inside the Streamlit process; closing the Streamlit server stops the background thread.
4. **Official Trap Pack:** Local adversarial fixtures were tested; the official Agentware Trap Pack has not yet been run against this repository.

---

## Troubleshooting

- **Dependencies fail to install:** Upgrade pip with `python -m pip install --upgrade pip`, then run `python -m pip install -r requirements.txt` again.
- **The dashboard does not start:** Make sure the virtual environment is activated and run `python -m streamlit run app.py` from the project directory.
- **Research papers are not discovered:** Check your internet connection and try again. If arXiv is unavailable, use the application's offline sample data mode for a demo.
- **Login configuration issues:** Follow the Initial Login Setup instructions above and check your local environment variables.
- **Tests fail:** Run `.\\.venv\\Scripts\\python.exe -m pytest -v` and review the error output.

---

## License

MIT License — see [LICENSE](LICENSE).
