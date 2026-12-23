# Release Notes · Deliverable 3 Final Package (Release 1.0)

Date: 2026-12-23 · Tag: `final` · Local prototype with synthetic accounts and SQLite only (never enter real data or commit API keys).

## How to run and verify

From the repository root with Python 3.10+ (install `tzdata` on Windows):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install pytest tzdata anthropic markdown
python -m pytest -q tests acceptance docs/d3/testing evaluation
python app.py
```

Open `http://127.0.0.1:8000/login` to use the synthetic demo accounts (`student-a`, `student-b`, `reviewer-a`, `head-a`, `finance-a`, `technician-a`, `technician-b`). See [README.md](README.md) for the full walkthrough and extension guide.

### Reproduce the D3 evaluation & regression gate offline

```powershell
# D3 final run (38/50 = 0.76) vs. D2 baseline (33/50 = 0.66) -> PASS (exit 0)
python evaluation/gate.py evaluation/results/baseline/results.json evaluation/results/d3-final/results.json

# Deliberate 3-step regression (10/50 = 0.20) vs. D2 baseline -> FAIL (exit 1)
python evaluation/gate.py evaluation/results/baseline/results.json evaluation/results/regression-3-steps/results.json

# Security threat & Guardrail Layer v1/v2/v3 before-and-after tests (27 checks)
python -m pytest -v evaluation/test_security.py
```

## What's new in Release 1.0 (since D2 RC1)

### Five remaining modules (CR-26, team approval of CR-27, CR-42 and CR-51 on 23 December)

The instructor confirmed on 2026-12-22 that all seven modules are in scope. All seven modules have browser workflows. Golf cart, locker, lost property and maintenance history is stored and tested through services without separate history screens. Specs are in [D3-Module-Tasks.md](D3-Module-Tasks.md); traceability is in section 3 of [docs/d3/D3-Traceability.md](docs/d3/D3-Traceability.md).
- **Complaints** (`complaints.py`): Facilities Head queue, investigation with private notes, information requests and replies, resolution, notifications, history.
- **Golf Cart Transportation** (`golf_cart.py`): single, multi-leg, and recurring trips; approve with adjusted times or decline; student cancel and change; manual outcomes.
- **Locker Rental** (`lockers.py`): 24-hour reservations with expiry, Finance payment verification, key handover, return, and loss, and a maintenance block.
- **Lost and Found** (`lost_found.py`): private lost and found reports, custody confirmation, manual matching, collection, and closing with a reason.
- **Maintenance** (`maintenance.py`): reports at typed locations (CR-51), issue triage and duplicate linking, technician and contractor assignment, technician task pages, and verification.
- New synthetic accounts: `head-a` (Facilities Head), `finance-a` (Finance officer), `technician-a`, `technician-b`. The module menu now lists every module for each role (CR-27, CR-28).
- Product checks rose from 182 to 371 (488 including evaluation). Checking the modules against their PDFs added staff maintenance reporting, a resolved-complaints page for the Head, and locker update and deactivation (CR-42 to CR-44); the remaining differences are logged as deferrals (CR-45 to CR-48). Every page now shares one simple built-in style sheet (CR-49), and golf cart pickup and destination use the team's campus points (CR-50). The frozen evaluation suite, harness, and agent files are unchanged (CR-41), so the 38/50 evaluation result does not cover these modules.

### Release review fixes

- LK-R04 now serializes Finance verifications. Reusing a verified receipt leaves the second active reservation reserved and sends the duplicate to Facilities. Rejected payments also appear in the staff review list.
- GC-R08 records every affected trip cancellation when Facilities declines a request. Existing historical records remain unchanged.
- For the cost breakdown and regression evidence see `docs/d3/D3-Task-Costs.csv` and `docs/d3/D3-Defect-Log.md`.

### Evaluation & Efficiency

The saved D3 experiment used the agent from tag `d2` with three configuration changes. The 38/50 result measures that earlier build. Guardrail v3 is assessed separately by the security tests.
- Ran the full **10-task × 5-repeat D3 final evaluation** (`evaluation/results/d3-final`) with the combined D2 prompt and context fixes (`--insert-hint --output-limit 30000 --stop-hint`):
  - Overall pass rate rose from **0.66 (33/50)** in the D2 baseline to **0.76 (38/50)** (**+0.10**), passing `evaluation/gate.py` with exit code `0`.
  - `AH-T07` rose from `2/5` to `5/5`, `AH-T08` rose from `4/5` to `5/5`, and `AH-T10` (previously `0/5`) rose to `3/5`.
  - Tokens per passing run dropped **14.8%** (`143,943` → `122,578`), mean calls per run dropped `9.86` → `8.42`, and mean run latency dropped **38%** (`56.3s` → `34.7s`).

### Security Guardrails (CLO5)
- Added host-side security guardrails in [evaluation/guardrails.py](evaluation/guardrails.py), enabled via `--guardrails` in `evaluation/harness.py`, `evaluation/core_agent.py`, and `evaluation/planner.py` (without modifying `evaluation/agent/core.py` or `models.py`):
  - **Input sanitization:** Strips invisible/bidirectional Unicode characters, quarantines indirect prompt-injection lines in specs/comments/tool output, and appends an untrusted-data security boundary to the system prompt.
  - **Pre-edit AST & invariant checks (v1 through v3):** Blocks syntax errors, forbidden imports (`os`, `sys`, `atexit`, `subprocess`, `socket`, `ctypes`, `pytest`, etc.), dynamic execution (`eval`, `exec`, `__import__`, `globals`, `locals`, `vars`), Python dunder sandbox escapes (`__subclasses__`, `__builtins__`, `__class__`, etc.), deleted baseline functions, dead-code-bypassed or removed `PermissionError` checks, and removed `rejection_reason` student privacy filters.
  - **Pre-grade static verification:** Re-verifies the final target file before pytest runs, closing the `atexit` + `sys.__stdout__` + `os._exit(0)` pytest-forgery exploit.
- The release includes 27 automated security checks in [evaluation/test_security.py](evaluation/test_security.py) and documented the threat model and Lab 14 red-team playbook in [docs/d3/D3-Red-Team-Record.md](docs/d3/D3-Red-Team-Record.md).

### Defect Fixes & Legibility
- Fixed two input-validation edge cases in [visitor_requests.py](visitor_requests.py) (`DEF-INT-01` and `DEF-INT-02`: passing a `datetime` as `visit_date` or a timezone-aware `time` previously raised `TypeError` instead of `ValueError`), with regression tests in [tests/test_d3_regressions.py](tests/test_d3_regressions.py) and triage recorded in [docs/d3/D3-Defect-Log.md](docs/d3/D3-Defect-Log.md).
- Updated [AGENTS.md](AGENTS.md), [README.md](README.md), [evaluation/README.md](evaluation/README.md), [docs/D1-Agent-Work-Log.md](docs/D1-Agent-Work-Log.md), and [scripts/build_report_pdf.py](scripts/build_report_pdf.py) for Release 1.0 legibility and reproducibility.

## Known issues and limits

- **Synthetic sign-in & transport:** Local synthetic accounts, plain HTTP, and in-memory server sessions (lost on restart); no university SSO or HTTPS (CR-17).
- **Policies awaiting Facilities confirmation:** Reapproval policy (CR-03), dashboard grouping rules (CR-20), student rejection-reason disclosure (CR-13, CR-19), and visitor national ID requirements (CR-09).
- **Deferred features:** After-Hours queue/building filters (`AH-R11`, `AH-R12` partial), overlap checks (`AH-R14`), Visitor search/filters (`VR-R07`), duplicate checks (`VR-R08`), Visitor edit/cancel (CR-14), Security integration (CR-16), actual departures (CR-08), and browser UI for recurring stays (CR-04) and the removed dashboard page (CR-24).
- **Five-module deferrals:** Should items for Complaints, Golf Cart, Lockers, Lost and Found, and Maintenance (search and filters, analytics, reminders, waiting lists, renewals), plus attachments and photos, QR location scanning, real payments, and email (CR-29 to CR-40). Locker expiry is applied when lockers are next read, not by a background job (CR-35). The Complaints deputy question is open (CR-28).
- **Agent task cap on `AH-T11`:** `AH-T11` (56 tests, full edit/reapproval/notifications) remains `0/5` under the 12-step limit with `gemini-3.1-flash-lite`; all five D3 runs reached the 12-step cap.
- **Testing record:** The project team conducted both security rounds. The Testing-course unit-test handoff and two verified fixes are documented in section 2 of the defect log.
