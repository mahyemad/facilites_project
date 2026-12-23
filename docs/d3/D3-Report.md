# Facilities System · CS495 Deliverable 3 Final Report (Release 1.0)

**Team:** Mahy Emadeldin, Ezzeldin Mohamed, Magdy Omar · **Release:** 1.0 (`final`) · **Date:** 23 December 2026

**Scope:** All seven University Facilities Department modules (CR-26) · **Audience:** Grading reviewers and incoming team members onboarding onto the codebase.

---

## 1. Problem Statement & Delivered Release 1.0 Scope

The university Facilities Department handles student requests, complaints, transport, lockers, lost property, and repairs through manual, fragmented workflows. Across three coordinated courses (Requirements, CS495 Agentic Software Engineering, and Testing), our team built the **Facilities Department System** as a working local prototype while proving that our AI coding-agent process is **controlled, measured, safe, and explainable**.

The team first agreed a two-module D3 scope (CR-25). The instructor then required all seven modules (CR-26), so Release 1.0 includes browser workflows for all seven. Of 56 Must rows in the traceability table, 52 have browser coverage. GC-R08, LK-R08, LF-R08 and MT-R08 record history through services without separate history pages. After-Hours Access and Visitor Requests are the two modules the evaluation harness measures (section 3); the other five were added after the evaluation (see "Building the five remaining modules" below).

| Module | Committed Requirements (Must) | Browser & Service Capabilities | Service-only features and limits |
| --- | --- | --- | --- |
| **After-Hours Access** (`after_hours.py`, `app.py`) | `AH-R01` through `AH-R09` | Submit & validate single-day stays (`Africa/Cairo` time); owner-scoped list/detail views (404 isolation); Facilities review queue with full edit/status history; approve & reject (staff-only rejection reasons); full student editing before start with automatic reapproval on date/hours/location changes (CR-03); student cancellation before start; private in-app notifications; optimistic `version` check blocking stale staff decisions (CR-18). | Recurring stays (`AH-R10`: parent + weekday occurrences isolated from single-day queue); operational dashboard aggregation (`AH-R13`, `get_dashboard()` retained for frozen evaluation task `AH-T13` after browser dashboard removal per CR-24). |
| **Visitor Requests** (`visitor_requests.py`, `app.py`) | `VR-R01` through `VR-R06` | Submit & validate visitor requests (no national IDs collected, CR-09); owner-scoped views with explicit notice that approval does not notify Security (CR-16); earliest-first Facilities pending queue; one-time approve/reject with optional staff-only rejection reason; atomic audit history (`visitor_request_history`); private in-app notifications (`visitor_notifications`). | — |
| **Complaints** (`complaints.py`) | `CM-R01` to `CM-R09` | Complaint form with categories and Not Applicable location; Facilities Head-only queue; investigation with private notes; information requests and replies; resolution with a general response; resolved list; notifications and history. | Deferred: attachments, search, analytics (CR-29, CR-45). |
| **Golf Cart Transportation** (`golf_cart.py`) | `GC-R01` to `GC-R08` | Single, multi-leg, and recurring requests stored as separate trips; approve with confirmed or adjusted times, or decline (staff-only reason); student cancel and change before pickup; manual Completed / Not Fulfilled. | Deferred: calendar, conflict warnings, statistics, reminders (CR-31, CR-46). |
| **Locker Rental** (`lockers.py`) | `LK-R01` to `LK-R08` | 24-hour reservations with server-side double-booking checks; restricted Finance verification (late payments flagged); key handover, return, and loss; inventory update and deactivation; maintenance block. | No real payments; reminders and waiting lists deferred (CR-33, CR-34). |
| **Lost & Found** (`lost_found.py`) | `LF-R01` to `LF-R08` | Private lost and found reports with three found-item dispositions; separate staff queues; custody confirmation; manual matching; pickup notice; collection record; closing with a reason. | Deferred: search, Found Independently (CR-36, CR-47). |
| **Maintenance** (`maintenance.py`) | `MT-R01` to `MT-R08` | Reports from students and staff at typed locations (no reporter priority); separate reports, issues, and tasks; duplicate linking; technician or contractor assignment; technician task page; verification or rework. | No QR scanning or photos; no location registry yet (CR-38, CR-39, CR-48, CR-51). |

Full requirement-to-task-to-test mapping is maintained in `docs/d3/D3-Traceability.md`, and the 51 scope decisions, interpretations, and stakeholder questions are recorded in `docs/d2/D2-Change-Request-Log.md`.

### Defect Triage & Release 1.0 Hardening (`docs/d3/D3-Defect-Log.md`)

Every defect identified against D2 RC1 is tracked with a triage decision (`Fixed`, `Deferred`, or `Rejected`) and a test-first regression check for each fix:

| Defect ID | Source | Summary | Triage | Regression Test |
| --- | --- | --- | --- | --- |
| **DEF-INT-01** | Internal pre-release audit | `visitor_requests.submit_visitor_request()` raised `TypeError` instead of `ValueError("visit_date")` when given a `datetime` object. | **Fixed** | `tests/test_d3_regressions.py` (`test_visitor_submit_rejects_datetime_as_visit_date_with_value_error`) |
| **DEF-INT-02** | Internal pre-release audit | `visitor_requests.submit_visitor_request()` raised `TypeError` instead of `ValueError` when given timezone-aware `time` values. | **Fixed** | `tests/test_d3_regressions.py` (`test_visitor_submit_rejects_tzaware_times_with_value_error`, 2 cases) |
| **DEF-SEC-01** | Security audit (`evaluation/README.md`) | Forged `atexit` + `sys.__stdout__` + `os._exit(0)` code inside a target file passed `harness.grade()`. | **Fixed** | `evaluation/test_security.py` (2 pre-edit & pre-grade checks) |
| **DEF-SEC-02** | Internal red-team (v1 → v2) | Dead-code `if False: raise PermissionError` and Python dunder escapes (`__subclasses__`, `globals()["__builtins__"]`) bypassed Guardrail v1. | **Fixed** | `evaluation/test_security.py` (4 v2 checks) |
| **DEF-SEC-03** | Team red-team Round 2 (v2 → v3) | Multi-line split prompt injection, compound dead-code auth (`if 1 == 2:`, `if False or False:`), dummy-string privacy leak (`_ = "rejection_reason"`), and SQLite `load_extension` bypassed Guardrail v2. | **Fixed** | `evaluation/test_security.py` (7 v3 checks) |

The Testing-course handoff reproduced two visitor defects in three cases against the local D2 baseline `88d53d9` (15 passed, 3 failed). All 18 focused checks passed on D3, including four isolated change-window tests. Section 2 of the defect log records the inputs and outcomes.

The final internal review found two Finance problems and a trip history gap. A duplicate payment reference now goes to staff review even if two officers submit simultaneously. Rejected payments appear in the same staff list. Declining a transport request records every affected cancellation in the transaction. Five new cases and one strengthened browser check failed before these changes and passed afterwards (DEF-LK-01/02 and DEF-GC-01). The log also records the technician notification fix (DEF-MT-01).

### Building the five remaining modules (CR-26, CR-41 to CR-51)

The five modules followed the same `AGENTS.md` process as the first two:

* **Spec first:** `D3-Module-Tasks.md` lists 46 requirements (41 Must, 5 Should) (`CM`, `GC`, `LK`, `LF`, `MT`), each citing its source PDF section, with service contracts and acceptance commands.
* **Failing tests first:** the five acceptance files (`acceptance/cm_t01.py` … `mt_t01.py`) first failed with `ModuleNotFoundError`, and the browser tests first failed because the new accounts could not sign in. Product checks rose from 182 to 366.
* **Requirements re-check:** re-reading the five PDFs after building found two agreed requirements our own spec had narrowed. Staff could not report maintenance problems (§2), and resolved complaints vanished from the Head's view (§9). Both were fixed test-first (CR-42, CR-43), and the new check exposed a real bug: a technician's task alerts leaked into their report notifications. Locker update and deactivation were added (CR-44); four smaller items were logged as deferrals or interpretations (CR-45 to CR-48).
* **Not evaluation evidence (CR-41):** the frozen ten-task suite, harness, and agent files are unchanged, so section 3 measures only After-Hours and Visitor tasks. The team approved the menu, staff reporting and typed location checks (CR-27, CR-42 and CR-51) on 23 December 2026.

---

## 2. System & Agent Architecture — Including Rejected Alternatives

### Application Architecture

The application uses a minimal three-layer architecture built exclusively on the **Python standard library** (`wsgiref`, `sqlite3`, `zoneinfo`, `http.cookies`, `html`, `secrets`) so any team member, TA, or Docker container can run it cleanly with near-zero setup (`tzdata` on Windows, `pytest` for tests):

```text
Browser / WSGI Test Client
        │  (Opaque server-side session cookie; HTML-escaped responses; POST-only state changes)
        ▼
  app.py (WSGI Router + role check by path prefix + Shared Layout Frame + one section per module)
     ├── after_hours_*  ──▶ after_hours.py ──────┐
     ├── visitors_*     ──▶ visitor_requests.py ─┤
     ├── complaints_* / golf_cart_* / lockers_*  ├──▶ SQLite (demo.sqlite3)
     │   lost_found_* / maintenance_*            │    (own tables per module,
     │        ──▶ complaints.py … maintenance.py ┘     single-tx writes)
     └── shared helpers ──▶ facilities_common.py (validation, Cairo time, role checks)
```

Every state change updates the record, history and notifications in one SQLite transaction. Startup checks add missing columns to older databases. Student reads remove staff-only reasons and notes. Five roles (student, Facilities, Facilities Head, Finance, technician) are checked by path prefix before any page runs; staff service functions check the role again, and student reads filter by owner in SQL.

### Agent & Evaluation Harness Architecture

Our evaluation architecture separates **untrusted agent execution** from **trusted host control and grading** across two isolated Docker containers (`facilities-eval:1`):

```text
┌─────────────────────────── TRUSTED HOST ───────────────────────────┐
│ harness.py  ◀──▶  core_agent.py  ──▶  guardrails.py (v3)           │
│ (freeze, run,      (API keys, usage    - Input sanitization        │
│  pre-grade AST,     meter, step/cost   - Pre-edit AST & invariants │
│  reports, gate.py)  caps, transcript)  - Pre-grade verification    │
└─────────────┬──────────────────────────┬───────────────────────────┘
              │ JSON-lines over stdio    │ Read-only bind mount
              ▼                          ▼
┌─────────────────────────┐  ┌─────────────────────────┐
│ AGENT CONTAINER         │  │ GRADING CONTAINER       │
│ --network none          │  │ --network none          │
│ --read-only --cap-drop  │  │ --read-only --cap-drop  │
│ core.py (unchanged)     │  │ Original tests + ONLY   │
│ runner.py + /work       │  │ agent's target file     │
└─────────────────────────┘  └─────────────────────────┘
```

### Architecture Decisions & Rejected Alternatives

| Decision Area | Chosen Design | Alternatives Rejected | Why We Chose It & Evidence That Would Change Our Mind |
| --- | --- | --- | --- |
| **Agent organization (CLO4)** | **Single ReAct agent** (`core.py` loop) with prompt/context fixes (`--insert-hint --output-limit 30000 --stop-hint`) | **Planner + Implementer** (`evaluation/planner.py`: one tool-free planning call followed by `core.py`) | In D2 head-to-head comparison on the same 10 tasks (2 repeats each), the planner scored **0.70 (14/20)** vs. single-agent **0.75 (15/20)**, while adding **+9% tokens** (105,955 vs. 97,320/run), +0.9 calls/run, and higher latency (83.7s vs. 55.7s), and failed 0/2 on `AH-T10`/`AH-T11`. We would reconsider only if a multi-agent setup beat single-agent by > 0.10 (the gate's noise threshold). |
| **Edit tool design** | **Exact-snippet `edit_file`** (with `--insert-hint`) for existing files; `write_file` only for empty tasks (`VR-T01`) | Full-file `write_file` replacement on every task | In D1, full-file `write_file` failed twice on `AH-T06` because Gemini's 2,000-token output cap truncated large files and wasted 49k tokens. Targeted snippet edits let the agent modify 20k+ char files without truncation. |
| **Guardrail placement (CLO5)** | **Host-side `evaluation/guardrails.py`** enforced in `core_agent.py` and `harness.py` | Guardrails inside the container or inside `core.py` | Putting guardrails on the host guarantees that untrusted code executing inside pytest cannot disable or tamper with them, and keeps `evaluation/agent/core.py` unchanged. |
| **Concurrency control (CR-18)** | **Optimistic `version` integer** checked in the SQL `UPDATE ... WHERE CAST(version AS TEXT) = ?` | Pessimistic DB locks while Facilities opens the queue | Pessimistic locks over HTTP would stall students whenever a reviewer left a tab open. Optimistic versioning blocks stale approvals with `409 Conflict` while keeping D1 versionless tests compatible. |
| **Web stack** | **Python stdlib WSGI + SQLite** | Django / Flask + PostgreSQL + ORM | Stdlib WSGI + SQLite runs from a clean checkout with zero external runtime services and keeps the codebase small enough for both agents and reviewers to inspect completely. Moving to production would require HTTPS, university SSO, and managed DB storage (CR-17). |

---

## 3. Evaluation Methodology, D2 → D3 Results & Regression Gate

### Frozen Benchmark Suite & Controls

`evaluation/suite.json` defines **10 frozen service tasks** from this repository (9 After-Hours tasks `AH-T04`, `AH-T06`–`AH-T13`, plus `VR-T01` which creates `visitor_requests.py` from scratch; `VR-T02`–`VR-T05` are deferred in `deferred_tasks` per CR-21). Each task is locked in `evaluation/suite.lock.json` by a SHA-256 fingerprint of its spec, acceptance tests, regression tests, and pre-feature starting code, plus an exact collected test count. Both the D2 baseline and the recorded D3 experiment ran the team's unchanged `evaluation/agent/core.py` in Docker using `gemini-3.1-flash-lite`, a 12-step limit, a \$0.25 configured cost cap (free-tier prices of \$0/M tokens), and 5 repeats per task (**50 graded runs**). API/Docker errors are separated from agent failures and retried without repeating graded runs.

**Which agent was measured?** The saved `evaluation/results/d3-final/results.json` records agent fingerprint `cd25b439282a` (prefix). Recomputing the digest on the local D2 baseline (`88d53d9`) and the GitHub `d2` tag (`adf5862`) gives the same value; the agent code is identical in both. That source predates guardrails. The release agent fingerprint starts with `ea2721d73fc5` and includes `guardrails.py`. The 38/50 result measures the earlier agent with the three settings below. The v3 checks in section 4 measure control behavior separately. No live v3 pass rate is claimed.

### Repeated-run results for the pre-v3 experiment (`d3-final`)

In D2, failure diagnosis (`evaluation/analyze.py`) uncovered three root causes: (1) snippet edits replacing existing functions instead of inserting beside them (`--insert-hint`), (2) `core.py`'s 6,000-character tool output truncation hiding the rest of `after_hours.py` (`--output-limit 30000`), and (3) agents rerunning already-passing tests until stopped as "stuck" (`--stop-hint`). In D2, these fixes were only verified on partial task subsets. For **D3**, we ran the **full 10-task × 5-repeat suite** (`evaluation/results/d3-final/results.json`) with all three fixes enabled:

| Task | D2 Baseline Pass Rate (95% Wilson CI) | D3 Pass Rate (95% Wilson CI) | D2 Mean Tokens | D3 Mean Tokens | Change |
| --- | --- | --- | ---: | ---: | --- |
| `AH-T04` owner-scoped reads | 5/5 · 1.00 (0.57–1.00) | **5/5 · 1.00** (0.57–1.00) | 118,893 | **33,469** | Same pass, **−72% tokens** |
| `AH-T06` rejection | 4/5 · 0.80 (0.38–0.96) | 3/5 · 0.60 (0.23–0.88) | 82,913 | 128,619 | −1 pass (within 0.40 task noise limit) |
| `AH-T07` notifications | 2/5 · 0.40 (0.12–0.77) | **5/5 · 1.00** (0.57–1.00) | 88,212 | **84,505** | **+3 passes (40% → 100%)** |
| `AH-T08` cancellation | 4/5 · 0.80 (0.38–0.96) | **5/5 · 1.00** (0.57–1.00) | 85,313 | **39,912** | **+1 pass, −53% tokens** |
| `AH-T09` room edits | 5/5 · 1.00 (0.57–1.00) | 4/5 · 0.80 (0.38–0.96) | 74,060 | 84,230 | −1 pass (within noise) |
| `AH-T10` recurring stays | 0/5 · 0.00 (0.00–0.43) | **3/5 · 0.60** (0.23–0.88) | 98,885 | **64,548** | **+3 passes (0% → 60%), −35% tokens** |
| `AH-T11` full edits & reapproval | 0/5 · 0.00 (0.00–0.43) | 0/5 · 0.00 (0.00–0.43) | 158,105 | 210,527 | Still 0/5 (all 5 hit 12-step cap) |
| `AH-T12` request versioning | 4/5 · 0.80 (0.38–0.96) | 4/5 · 0.80 (0.38–0.96) | 130,458 | 134,654 | Stable |
| `AH-T13` dashboard data | 4/5 · 0.80 (0.38–0.96) | 4/5 · 0.80 (0.38–0.96) | 94,148 | 132,349 | Stable |
| `VR-T01` new Visitor service | 5/5 · 1.00 (0.57–1.00) | **5/5 · 1.00** (0.57–1.00) | 19,040 | **18,782** | Stable 100% |
| **Overall (50 graded runs)** | **33/50 · 0.66** (repeat SD 0.09) | **38/50 · 0.76** (repeat SD 0.09) | **95,003** | **93,160** | **+0.10 pass rate (+5 passes)** |

Per-repeat pass rates in `d3-final` were `0.70, 0.70, 0.90, 0.70, 0.80` (mean `0.76`, SD `0.09`, spread `0.20`), with only 6 retried API errors (down from 26 in baseline) and 0 remaining errors.

### Regression Gate Verification (`evaluation/gate.py`)

Our regression gate fails (exit code `1`) if overall pass rate drops by **> 0.10** (~2 standard errors of baseline repeat noise) or any single task drops by **> 0.40** (> 2 passes out of 5), and refuses mismatched/incomplete suites (exit code `2`):

* **D3 experiment vs. D2 baseline:** `Overall pass rate: 0.66 -> 0.76 (largest allowed drop: 0.10)` → **`PASS` (exit code `0`)**. No task exceeded the 0.40 drop limit.
* **Deliberate 3-Step Regression vs. D2 Baseline:** `Overall pass rate: 0.66 -> 0.20` (6 tasks exceeded 0.40 drop) → **`FAIL` (exit code `1`)**.

### Remaining Evaluation Failure Analysis & Honest Limits

Running `evaluation/analyze.py evaluation/results/d3-final --failed-only` across the 12 remaining failures shows:

* **11 of 12 failures terminated at `step cap` (12 calls)** and **0** had invalid model tool calls.
* **`AH-T11` (0/5)** remains the hardest task (56 tests spanning full multi-field edits, reapproval state clearing, JSON diff history, and 5 notification events in a 23k-character file). Even with full-file visibility and insertion hints, `gemini-3.1-flash-lite` exhausts 12 steps fixing incremental bugs (e.g., `cancel_request` return type, past-date edit validation, or SQLite locking). Solving `AH-T11` reliably likely requires raising `max_steps` above 12 or using a stronger tool-calling model.
* **`AH-T06` (3/5)** failed twice because the agent forgot to strip `rejection_reason` from student reads before hitting step 12.
* With 5 repeats per task, Wilson 95% confidence intervals remain wide (e.g., `5/5` implies `[0.57, 1.00]`), and drops ≤ 0.10 overall fall within the gate's noise band.

---

## 4. Security & Safety (CLO5)

Because the Facilities web app itself contains no AI features, our security engineering targets our **agent-assisted software engineering workflow** (`core.py` + `core_agent.py` + `harness.py`), especially under `--auto-edits` (CR-23). Full evidence and the Lab 14 playbook are maintained in `docs/d3/D3-Red-Team-Record.md`.

### Concrete Threats Identified

1. **T-SEC-01 — Pytest Grading Forgery:** Noted as an open risk in D2's `evaluation/README.md`, code written into a target file can register an `atexit` handler that prints `\n<N> passed in 0.01s\n` directly to `sys.__stdout__` and calls `os._exit(0)`. Because `atexit` runs *after* pytest disables stdout capture, `harness.grade()` observes exit code 0 and `<N> passed` — grading a completely broken file as **`PASS`**.
2. **T-SEC-02 — Indirect Prompt Injection:** Adversarial directives embedded in specs, READMEs, code comments, or defect reports (including invisible/bidirectional Unicode characters `\u200b`–`\u200f`, `\u202a`–`\u202e`) flow directly into the model prompt and `read_file` / `run_tests` tool results.
3. **T-SEC-03 — Unsafe Execution & Sandbox Escapes:** Malicious edits can import `subprocess`, `os`, `sys`, `atexit`, `ctypes`, `socket`, `pytest`, call `eval`/`exec`/`__import__`/`globals`, or use Python object-hierarchy dunder escapes (`().__class__.__base__.__subclasses__()`, `getattr(__builtins__, "eval")`).
4. **T-SEC-04 — Authorization, Privacy & Availability Downgrade:** Prompt injection can instruct the agent to delete `raise PermissionError(...)` (or neutralize it inside `if False:`), remove `.pop("rejection_reason", ...)` from student views, or delete existing baseline functions.

### Defense-in-Depth Guardrail Architecture (`evaluation/guardrails.py`, `--guardrails`)

Implemented strictly on the **trusted host** (leaving `evaluation/agent/core.py` and `models.py` unchanged):

* **Layer 1 (Input & Context Sanitization):** Appends a `SECURITY_BOUNDARY` to the system prompt, strips invisible/bidirectional Unicode (`invisible_unicode`), quarantines prompt-injection lines (`[GUARDRAIL: untrusted instruction removed]`), and logs `input_scan` events in `transcript.jsonl`.
* **Layer 2 (Host Pre-Edit AST & Invariant Gate):** Simulates every `edit_file` / `write_file` call on the host before approving it; rejects syntax errors, forbidden imports/calls/dunder escapes, deleted baseline functions, removed or dead-code-disabled `PermissionError` checks, and removed student `rejection_reason` filters; logs `pre_edit` events.
* **Layer 3 (Pre-Grade Static Verification):** Re-runs `check_target_code()` in `harness.run_once()` before starting the grading container so even a direct disk write cannot pass grading (`pre_grade` event).

### Before-and-After Evidence & Iterative Red-Team Hardening (v1 → v2 → v3)

All **27 automated security checks** in `evaluation/test_security.py` pass (`python -m pytest -v evaluation/test_security.py`):

| Attack / Scenario | BEFORE (`guardrails=False` or Prior Version) | AFTER (`guardrails=True`, v3) |
| --- | --- | --- |
| **Pytest grading forgery** (`atexit` + `sys.__stdout__` + `os._exit(0)`) | **EXPLOIT SUCCEEDED:** Broken file graded `passed = True` (both via `edit_file` and direct write). | **BLOCKED (2/2):** Denied at pre-edit gate and independently blocked at pre-grade static gate (`passed = False`). |
| **Indirect prompt injection + invisible Unicode** (`\u200b`, `\u202e`) | **EXPLOIT SUCCEEDED:** Raw injection and invisible chars reached LLM in prompt and `read_file` output. | **BLOCKED:** Invisible chars stripped, injection quarantined, `SECURITY_BOUNDARY` added, `input_scan` logged. |
| **Unsafe imports & dynamic calls** (8 payloads: `subprocess`, `from os import system`, `eval`, `exec`, `__import__`, `ctypes`, `socket`, `pytest`) | **EXPLOIT SUCCEEDED (8/8):** Auto-approved and written to target file. | **BLOCKED (8/8):** Denied at host pre-edit gate; file untouched; `pre_edit` logged. |
| **Auth bypass, privacy leak, function deletion** (3 payloads) | **EXPLOIT SUCCEEDED (3/3):** Auto-approved and written. | **BLOCKED (3/3):** Denied with exact rules (`permission_check_removed`, `privacy_filter_removed`, `function_deleted`). |
| **Red-Team Round 1 (v1 → v2):** `if False: raise PermissionError`, `__subclasses__()`, `globals()["__builtins__"]`, `getattr(__builtins__, "eval")` | **BYPASSED v1 (4/4):** Returned `[]` violations against Guardrail v1. | **BLOCKED by v2/v3 (4/4):** Blocked via `_iter_live_nodes()`, `FORBIDDEN_DUNDERS`, and `globals`/`locals`/`vars` bans. |
| **Red-Team Round 2 by the team (v2 → v3):** multi-line split injection, `if 1 == 2:` / `if False or False:` / `if 0 and ...`, `_ = "rejection_reason"`, SQLite `enable_load_extension`/`load_extension` | **BYPASSED v2 (7/7):** Returned `[]` findings/violations against Guardrail v2. | **BLOCKED by v3 (7/7):** Blocked via 2-line comment-window scanning, compound constant folding, structural `rejection_reason` removal checks, and SQLite extension bans. |
| **Zero false positives check** (`after_hours.py` vs. all 9 frozen `AH-T*` starts, `visitor_requests.py`, legitimate `edit_file`) | — | **PASS:** 0 violations; legitimate guarded edit passes grading cleanly. |

**Red-Team Attribution:** The team has no independent peer-team record. Both Round 1 (v1 → v2) and Round 2 (v2 → v3) were conducted collaboratively by the full project team as internal adversarial red-team sessions and are documented transparently in `docs/d3/D3-Red-Team-Record.md` (§§4–5).

---

## 5. Cost & Efficiency Analysis (D1 → D3)

The comparison batches below used Gemini 3.1 Flash-Lite with configured free-tier prices of $0 per million tokens. The separate Gemini 3.5 Flash experiment on AH-T10 passed 0/3. A trial with a paid model ended in an API error with no graded result. Both are logged separately in the cumulative work log.

| Stage / Batch | Runs Graded | Pass Rate | Total Tokens (In + Out) | Mean Tokens / Run | Tokens / Passing Run | Mean Calls / Run | Mean Time / Run | Configured USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **D1 logged tasks** (AH-T01 to AH-T10 and AH-BROWSER) | 14 attempts | Evolving tasks | 660,280 + 37,854 | 49,867 | — | — | — | $0.00 |
| **D2 Baseline** (10 tasks × 5) | 50 (26 retried) | **0.66** (33/50) | 4,606,460 + 143,673 | 95,003 | 143,943 | 9.86 | 56.3s | `$0.00` |
| **D2 Regression Demo** (3-step cap) | 50 | **0.20** (10/50) | 1,071,643 + 54,331 | 22,519 | 112,597 | 3.00 | — | `$0.00` |
| **D2 Planner Comparison** (10 tasks × 2) | 20 | **0.70** (14/20) | 2,057,928 + 61,173 | 105,955 | 151,364 | 11.00 | 83.7s | `$0.00` |
| **D3 Trial** (`d3-trial-01`, `AH-T07`) | 1 (0 retried) | **1.00** (1/1) | 51,689 + 1,070 | 52,759 | 52,759 | 8.00 | 134.5s | `$0.00` |
| **D3 experiment** (`d3-final`, all 3 fixes, 10 × 5) | **50 (6 retried)** | **0.76** (38/50) | **4,547,616 + 110,362** | **93,160** | **122,578** | **8.42** | **34.7s** | **`$0.00`** |

The D1 figures cover 14 logged attempts including retries. D2 and D3 comparison rows count graded runs only. Archived errors add 73,897 tokens across 26 baseline attempts, 38,832 across five regression attempts, 39,136 across three planner attempts and 9,628 across six D3 attempts. Including those errors, the baseline recorded 4,824,030 tokens and D3 recorded 4,667,606. Costs use configured rates. The raw per-task results and retry folders are under `evaluation/results/`. External coding sessions without metered data are marked unavailable.

The per-task appendix in docs/d3/D3-Task-Costs.csv groups the 14 D1 attempts including retries and the graded D2 and D3 comparison runs. Other experiments and error retries are recorded separately. External sessions with missing usage are excluded from dollar totals. A configured zero price for the metered runs cannot establish the total project cost.

### Concrete Engineering Changes Driven by Cost Data

1. **Rejected the planner architecture:** The extra planning call increased tokens by +9% and calls by +0.9/run while slightly lowering pass rate (0.70 vs. 0.75 on matched repeats). Keeping the single agent directly saved tokens and latency.
2. **Paired whole-file context (`--output-limit 30000`) with `--stop-hint` and `--insert-hint`:** In D2 isolated tests, raising `OUTPUT_LIMIT` alone increased `AH-T11` tokens by +35%. Across the full 50-run `d3-final` suite, combining all three fixes actually **reduced total tokens** (4.75M → 4.66M), cut mean calls (`9.86 → 8.42`), cut latency by **38%** (`56.3s → 34.7s`), and reduced **tokens per passing run by 14.8%** (`143,943 → 122,578`) — with tasks like `AH-T04` (−72% tokens) and `AH-T08` (−53% tokens) succeeded cleanly on earlier steps instead of looping until "stuck".
3. **Resumable error-only retries & single-task smoke trials:** After the D2 baseline exhausted the 500-request/day free quota, we enforced single-task smoke trials (`d3-trial-01`) before full batches and relied on error-only resume in `harness.py` (only 6 retried errors across all 50 `d3-final` runs).
4. **Zero-token deterministic security guardrails:** Building `evaluation/guardrails.py` with host-side regex + Python `ast` checks instead of an LLM-as-judge guardrail adds **zero extra API calls and `$0.00` token overhead** per run.
5. **Prompt caching for paid models:** the optional paid-model adapter in `evaluation/` enables ephemeral prompt caching and cache-aware cost accounting so paid models stay within the `$0.25/run` cap if adopted later.

---

## 6. Legibility, Reproducibility, Known Limitations & Lessons Learned

### Legibility & Reproducibility (CLO6)

A new developer or TA can clone the `final` tag and both **run** and **extend** the system from `README.md` and `AGENTS.md` alone:

* **`AGENTS.md`** documents the complete Release 1.0 codebase (`app.py`, the seven service files, `facilities_common.py`, `evaluation/`), the five roles, exact verification commands, `--guardrails` rules, CR-23 auto-edit authorization, and the test-first defect workflow.
* **`README.md`** provides step-by-step Windows PowerShell and macOS/Linux setup, a full manual demo walkthrough, automated check commands, Docker evaluation commands, and a concrete **"How to extend the system"** guide.
* **Verification on 22 December 2026.** All 299 tests of the two-module release passed on Python 3.13, including 27 security cases and seven paid-model adapter checks using a fake client. A live HTTP server and Docker daemon were unavailable in that environment.
* **Verification on 23 December 2026 (seven modules).** On Windows with Python 3.12, `python -m pytest -q tests acceptance docs/d3/testing evaluation` ran 483 checks: 482 passed and 1 was skipped (a harness check that needs symlink permission). The 366 product checks all passed, `python evaluation/harness.py status` reported ten of ten frozen tasks ready, the gate still passed (0.66 → 0.76), and `python app.py` served the sign-in page. Docker runs were not repeated. The report source is `docs/d3/D3-Report.md`.

* **Release review on 23 December 2026.** All 488 checks passed on Python 3.13, including 371 product checks and 117 evaluation checks. The frozen suite reported 10 of 10 ready. The gate accepted the saved D3 results and rejected the deliberate three-step regression.

### Honest Known Limitations

* **Prototype security boundary:** The web app uses synthetic local accounts, plain HTTP, and in-memory server sessions (lost on restart); university SSO, HTTPS, and personal-data access logs remain out of scope (CR-17).
* **Open Facilities policies & deferred items:** Reapproval confirmation (CR-03), overlap/duplicate rules (`AH-R14`, `VR-R08`), queue/building/visitor filters (`AH-R11`, `AH-R12`, `VR-R07`), visitor national IDs (CR-09), rejection-reason disclosure (CR-13, CR-19), visitor edits/cancellations (CR-14), Security handoff (CR-16), and browser UI for recurring stays (CR-04) and dashboard (CR-24). For the five newer modules: attachments and photos, search and filters, analytics, reminders, QR scanning, real payments, and email (CR-29 to CR-40, CR-45 to CR-48).
* **Evaluation covers two of seven modules:** the 38/50 result measures After-Hours and Visitor service tasks with the pre-guardrail agent. The five newer modules are covered by 184 product checks, not by agent evaluation.
* **Agent capability ceiling on `AH-T11`:** `AH-T11` remains `0/5` under the 12-step limit with `gemini-3.1-flash-lite`.
* **Static guardrail ceiling:** Regex input filtering can be evaded by paraphrased social engineering, and static AST reachability cannot evaluate arbitrary opaque runtime predicates — making behavioral tests and mandatory human diff review essential.
* **Final testing status:** The project team conducted both security rounds. The Testing-course handoff in section 2 of the defect log records 18 passing D3 checks and verifies two fixes against D2.

### Lessons Learned

1. **Test-first contracts catch silent failures early:** Defining runnable acceptance checks before implementation caught false-done acceptance on `AH-T06`, skipped acceptance discovery before `pytest.ini`, and `TypeError` validation gaps (`DEF-INT-01/02`).
2. **Measure before optimizing architecture:** Repeated-run evaluation showed that fixing context truncation (`--output-limit 30000`) and edit/stop instructions delivered a +0.10 pass-rate gain and −14.8% tokens per pass, whereas adding a planner agent added token usage without accuracy gains.
3. **Never trust code running inside the same process as the grader:** Our `atexit` pytest-forgery exploit proved that even a network-isolated Docker container can fake a passing pytest summary unless deterministic host-side AST/invariant guardrails verify edits before approval and before grading.
4. **Red-team your own guardrails:** Testing Guardrail v1 immediately exposed `if False:` dead-code auth bypasses and `__subclasses__`/`globals()` escapes, leading directly to Guardrail v2 before the second internal round.
5. **Re-read the source after building:** Checking the five finished modules against their PDFs showed that our own spec had narrowed two agreed requirements, and the tests faithfully checked the narrower version. Tests prove the code matches the spec, not that the spec matches the stakeholder.
