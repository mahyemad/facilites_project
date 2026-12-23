# Facilities Project · Release 1.0 (seven Facilities modules)

This repository contains the CS495 Release 1.0 Facilities Department system and its Docker-sandboxed coding-agent evaluation and security harness.

The local web application implements all seven modules from the Facilities requirements using only the Python standard library, synthetic demo accounts, and local SQLite (`demo.sqlite3`). The instructor confirmed the seven-module scope on 2026-12-22 (CR-26). The first two modules are the ones the evaluation harness measures:

1. **After-Hours Access** ([after_hours.py](after_hours.py)) — Students submit single-day after-hours stay requests, edit or cancel upcoming requests before start time, and read private notifications. Editing date, hours, or location on an approved request returns it to `Pending Approval`. Facilities staff review pending requests with full edit history, approve or reject (with internal-only reasons), and are protected against stale decisions via request versioning (CR-18). Recurring stays and dashboard data (`get_dashboard()`) are supported at the service layer.
2. **Visitor Requests** ([visitor_requests.py](visitor_requests.py)) — Students submit visitor requests and track their status and private notifications (with an explicit notice that approval does not notify Security). Facilities staff review pending visits earliest-first and approve or reject them with audit history and optional staff-only rejection reasons.
3. **Complaints** ([complaints.py](complaints.py)) — Students submit complaints and answer information requests. Only the Facilities Head sees the queue, investigates with private notes, and resolves with a general response.
4. **Golf Cart Transportation** ([golf_cart.py](golf_cart.py)) — Students request single, multi-leg, or recurring trips between campus points, and cancel or change trips before pickup. Facilities approves (confirming or adjusting times) or declines, confirms changes, and records trip outcomes.
5. **Locker Rental** ([lockers.py](lockers.py)) — Students reserve an available locker for 24 hours. Finance verifies the payment reference, which makes the locker Taken. Facilities manages the inventory and key handover, return, and loss.
6. **Lost and Found** ([lost_found.py](lost_found.py)) — Students privately report lost or found items. Facilities confirms custody, links a found item to a lost report, and records collection.
7. **Maintenance** ([maintenance.py](maintenance.py)) — Students and staff report problems, typing the building, floor, and room or area. Facilities rejects, creates, or links issues and assigns them to a technician or contractor. Technicians update their own tasks, and Facilities verifies the work.

Specs for modules 3–7 are in [D3-Module-Tasks.md](D3-Module-Tasks.md). Should items, attachments, QR scanning, and real payments are deferred (CR-29 to CR-40).

---

## 1. Quick Start (Clean Checkout)

Requires **Python 3.10+** (tested on Python 3.12 and 3.13). Run all commands from the repository root.

### Setup virtual environment & dependencies

**Windows PowerShell:**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install pytest tzdata anthropic markdown
```
*(If PowerShell blocks script activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first. `tzdata` is required on Windows for the `Africa/Cairo` timezone.)*

**macOS / Linux:**
```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install pytest anthropic markdown
```

### Run the web demo

```sh
python app.py        # Windows (inside .venv)
python3 app.py       # macOS / Linux
```

Open `http://127.0.0.1:8000/login`. A fresh checkout starts with an empty `demo.sqlite3`. Press **Ctrl+C** to stop.

### Demo walkthrough

1. Sign in as **Student A** → **After-Hours Access** → **New request**. Submit a future date, valid hours, building, room, and reason (`Pending Approval`).
2. **Switch account** → **Facilities reviewer** → expand the pending request, review its details, and **Approve**.
3. Switch back to **Student A** → **My requests** → confirm `Approved`. Select **Edit request**, change the room, and save → status returns to `Pending Approval`. As **Facilities reviewer**, expand the request to view old → new history and approve again.
4. As **Student A**, open **Notifications** to view updates, then open the request and **Cancel request** (`Cancelled`).
5. Under **Visitor Requests**, submit a visitor request as **Student A** (`Pending Review`), approve it as **Facilities reviewer**, and confirm **Student A** sees `Approved` plus the Security notice and notification.
6. Switch to **Student B** and verify Student A's requests are absent and direct URLs return **404**.

The demo accounts are **Student A** and **Student B** (students), **Facilities reviewer**, **Facilities Head** (Complaints), **Finance officer** (locker payments), and **Technician A** and **Technician B** (maintenance tasks). Every account can also report a maintenance problem (CR-42). Each account sees only its own modules; other pages return **403**.

7. **Complaints:** As **Student A**, submit a complaint. As **Facilities Head**, start the investigation, request information, and add a private note. Reply as **Student A**, then resolve as **Facilities Head**. Student A sees the response but never the note.
8. **Golf Cart Transport:** As **Student A**, request a trip. As **Facilities reviewer**, approve it (optionally adjusting the pickup time). Once the pickup time has passed, record the outcome (**Completed** or **Not Fulfilled**).
9. **Locker Rental:** As **Facilities reviewer**, add a locker. As **Student A**, reserve it and note the 24-hour deadline. As **Finance officer**, verify the reservation with a payment reference. As **Facilities reviewer**, record the key handover.
10. **Lost and Found:** As **Student A**, report a lost item. As **Student B**, report a found item left in place. As **Facilities reviewer**, confirm custody and link the two reports. Student A then sees **Ready for Collection** without seeing who found it.
11. **Maintenance:** As **Student A**, report a problem. As **Facilities reviewer**, create an issue with a priority and assign it to Technician A. As **Technician A**, add an update and mark the work finished. As **Facilities reviewer**, verify it; Student A sees **Resolved**.

---

## 2. Run Automated Checks, Security Tests & Regression Gate

```sh
# App, SQLite services, acceptance, and D3 regression checks (371 checks)
python -m pytest -q tests acceptance docs/d3/testing

# Full suite including evaluation harness & security before/after tests (488 checks)
python -m pytest -q tests acceptance docs/d3/testing evaluation

# Security threat & guardrail before/after checks only (27 checks)
python -m pytest -v evaluation/test_security.py

# Verify all 10 frozen evaluation tasks
python evaluation/harness.py status

# Offline regression gate checks (exit 0 = PASS, exit 1 = REGRESSION)
python evaluation/gate.py evaluation/results/baseline/results.json evaluation/results/d3-final/results.json
python evaluation/gate.py evaluation/results/baseline/results.json evaluation/results/regression-3-steps/results.json
```

The 371 product checks include four change-window unit tests in `docs/d3/testing` and 184 checks for the five modules added under CR-26. The complete suite adds 117 evaluation checks. On Windows without symlink permission, one harness check is skipped (487 expected passes, 1 skip). The saved D3 experiment used the D2 agent with prompt and context changes. Its 38/50 result predates v3. See [evaluation provenance](docs/d3/D3-Report.md) for the version comparison.

### Run the Lab 6 Agent in Docker (Evaluation & Guardrails)

Start Docker Desktop, build the sandbox image once, and test offline first:

```sh
docker build -t facilities-eval:1 evaluation
python evaluation/harness.py run --agent core-fake --tasks AH-T06 VR-T01 --repeats 1 --out evaluation/practice/core-fake
```

For live Gemini runs (never store `GEMINI_API_KEY` in the repository):
```powershell
$env:GEMINI_API_KEY = "<your-key>"
$env:AGENT_MODEL = "gemini-3.1-flash-lite"
$env:PRICE_IN = "0"
$env:PRICE_OUT = "0"
python evaluation/harness.py run --agent core --auto-edits --insert-hint --output-limit 30000 --stop-hint --guardrails --tasks AH-T07 --repeats 1 --out evaluation/results/guarded-trial
```

---

## 3. How to Extend the System (For New Team Members / TAs)

1. **Read the agent rules & specs first:** [AGENTS.md](AGENTS.md), [D1-After-Hours-Tasks.md](D1-After-Hours-Tasks.md), [D2-After-Hours-Tasks.md](D2-After-Hours-Tasks.md), [D2-Visitor-Tasks.md](D2-Visitor-Tasks.md), and [docs/d2/D2-Change-Request-Log.md](docs/d2/D2-Change-Request-Log.md).
2. **Add a new feature or fix a defect (test-first):**
   - Record scope changes in [docs/d2/D2-Change-Request-Log.md](docs/d2/D2-Change-Request-Log.md) or defects in [docs/d3/D3-Defect-Log.md](docs/d3/D3-Defect-Log.md).
   - Write a failing pytest check in `acceptance/` (service contract) or `tests/` (WSGI routes / regressions) and verify it fails for the expected reason.
   - Implement service logic in `after_hours.py`, `visitor_requests.py`, or a new `<module>.py` (sharing the same SQLite file cleanly with non-colliding table names and backward-compatible `ALTER TABLE` migrations).
   - Wire routes in `app.py` using the shared `layout()`, `form()`, `details()`, and `menu()` helpers, enforcing session-derived role checks and HTML escaping. For a new module, add a section to `app.py` with a handler that takes a `Request`, register it in `HANDLERS` and `MENUS`, and add its path prefix to `PATH_ROLES`. Name the acceptance file after its task ID (for example `acceptance/cm_t01.py`) and add its pattern to `pytest.ini`. Shared validation helpers are in `facilities_common.py`.
   - Run `python -m pytest -q tests acceptance docs/d3/testing evaluation` and log non-trivial agent runs in [docs/D1-Agent-Work-Log.md](docs/D1-Agent-Work-Log.md).
3. **Add a new frozen task to the evaluation harness:**
   - Save the pre-feature starting code under `evaluation/starts/<TASK_ID>/<target>.py`.
   - Register the task in [evaluation/suite.json](evaluation/suite.json) with its spec section, acceptance test, regression tests, and `expected_failure` string.
   - Run `python evaluation/harness.py freeze <TASK_ID>` to verify the acceptance test fails as expected, existing tests pass, and `evaluation/suite.lock.json` records the SHA-256 fingerprint.
4. **Rebuild the PDF report:**
   - `python scripts/build_report_pdf.py` builds `docs/d3/D3-Report.pdf` from `docs/d3/D3-Report.md` (requires Chrome or Edge and `markdown`; verifies the ≤ 12-page limit). Pass `--d2` to rebuild the D2 report.

---

## 4. Repository Map

| Path | Purpose |
| --- | --- |
| `app.py`, `after_hours.py`, `visitor_requests.py` | Local WSGI demo (pages for all seven modules) and the two original SQLite services |
| `complaints.py`, `golf_cart.py`, `lockers.py`, `lost_found.py`, `maintenance.py`, `facilities_common.py` | SQLite services for the five CR-26 modules and their shared helpers |
| `tests/`, `acceptance/` | Unit, browser-workflow, acceptance, and D3 regression test suites |
| `evaluation/` | Docker evaluation harness, regression gate, host-side guardrails (`guardrails.py`), security tests (`test_security.py`), frozen `starts/`, and saved `results/` |
| `AGENTS.md`, `RELEASE-NOTES.md` | Agent governance rules and Release 1.0 notes |
| `D1-After-Hours-Tasks.md`, `D2-After-Hours-Tasks.md`, `D2-Visitor-Tasks.md`, `D3-Module-Tasks.md` | Requirement-traced task specifications |
| `docs/D1-Agent-Work-Log.md` | Complete D1–D3 agent work log (tokens, costs, review outcomes, lessons) |
| `docs/d3/` | D3 Final Package: `D3-Report.md`/`.pdf`, `D3-Red-Team-Record.md`, `D3-Defect-Log.md`, `D3-Traceability.md`, `D3-Agent-Work-Log.md`/`.pdf`, `D3-Peer-Log.md` and `D3-Peer-Contribution-Log.pdf` |
| `docs/d2/`, `docs/d1/`, `docs/requirements/` | D1/D2 evidence packs, change-request log (CR-01–CR-41), and source requirement PDFs |
| `scripts/build_report_pdf.py` | Markdown → A4 PDF report builder with page-count verification |
