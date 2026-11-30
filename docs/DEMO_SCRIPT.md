# ResearchWatch AI — 3-Minute Demo Script & Submission Checklist

## 3-Minute Live Demo Script

### Minute 0:00 – 0:45 | Problem & Architecture
- Introduce **ResearchWatch AI** (Track C — Research & Study): an autonomous, auditable research intelligence agent that discovers, validates, deduplicates, analyzes, and monitors academic papers without requiring paid LLM API keys.
- Open the **Overview** page in Streamlit (`streamlit run app.py`) showing real stored metrics from SQLite (`researchwatch.db`) and the publication timeline chart.

### Minute 0:45 – 1:45 | Unattended End-to-End Execution
- Navigate to **Discover Papers**.
- Enter topic (e.g., `autonomous AI agents`), keywords (`verification, safety`), categories (`cs.AI`, `cs.LG`), and click **Run Autonomous Discovery Workflow**.
- Point out the live stage progression:
  `TRIGGER → PLAN → DISCOVER → VALIDATE → FILTER → DEDUPLICATE → ANALYZE → SAVE → GENERATE REPORT → VERIFY → COMPLETE`.
- Note the explicit data-source badge (`Live arXiv Atom API` vs. `SAMPLE FIXTURE` if offline mode is toggled).
- Expand an accepted paper to show the relevance score explanation, abstract-only disclaimer, source-supported key findings, and original arXiv link.

### Minute 1:45 – 2:30 | Briefings, Library & Safety
- Open **Research Briefings** to show the comparative briefing (Common Themes, Key Differences, `[HYPOTHESIS]` research gaps) and export to Markdown/JSON.
- Open **Research Library** to demonstrate search, reading status updates, notes, and CSV/JSON export.
- Open **Run History & Audit** to show the structured JSONL trace (`logs/agent_traces.jsonl`) with UTC timestamps, stage durations, and `BLOCKED` events for any prompt-injection patterns.

### Minute 2:30 – 3:00 | Bounded Monitoring & Emergency STOP
- Open **Monitoring**, show that it is **stopped by default**, and demonstrate Start/Stop controls, next scheduled check, and bounded iterations.
- Click **EMERGENCY STOP** in the sidebar to demonstrate immediate cancellation of active workers and runs.

---

## Pre-Submission Checklist

- [ ] Verify `.env` is NOT committed (only `.env.example` is tracked).
- [ ] Run `.\.venv\Scripts\python.exe -m pytest -v` and confirm all tests pass.
- [ ] Clear any temporary test artifacts in `data/exports/` or `logs/` if desired before tagging release.
- [ ] Confirm `README.md` setup commands work in a fresh PowerShell terminal.
- [ ] Record 3-minute demo video following the script above.
- [ ] Push repository to GitHub and verify public visibility and MIT `LICENSE`.
