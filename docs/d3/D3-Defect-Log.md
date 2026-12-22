# Deliverable 3 · Defect Log (Release 1.0)

**System:** Facilities Department System (After-Hours Access & Visitor Requests)  
**Baseline Release Tested:** D2 Release Candidate 1 (`85dd2bf`) → **Target Release:** D3 Release 1.0 (`final`)

Every defect reported against RC1 (from the Testing course or internal pre-release audit) is triaged as **Fixed**, **Deferred**, or **Rejected** with a clear rationale. Every fixed defect includes a regression test written before the fix and verified to fail for the expected reason first.

---

## 1. Internal Pre-Release Audit & Security Defects (Fixed for Release 1.0)

| Defect ID | Source | Module / File | Summary | Severity | Triage Decision | Rationale & Resolution | Regression Test |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **DEF-INT-01** | Internal audit | Visitor Requests (`visitor_requests.py`) | Passing a `datetime` object as `visit_date` crashed with `TypeError: can't compare datetime.datetime to datetime.date` instead of raising `ValueError("visit_date")` (unlike `after_hours.py`, which explicitly rejects `datetime` subclasses of `date`). | Medium | **Fixed** | Violated VR-R02 validation contract (`ValueError` naming the failing field). Added `isinstance(visit_date, datetime)` rejection in `submit_visitor_request()`. | `tests/test_d3_regressions.py::test_visitor_submit_rejects_datetime_as_visit_date_with_value_error` |
| **DEF-INT-02** | Internal audit | Visitor Requests (`visitor_requests.py`) | Passing a timezone-aware `time` for `expected_arrival_time` or `expected_departure_time` crashed with `TypeError: can't compare offset-naive and offset-aware times` instead of raising `ValueError`. | Medium | **Fixed** | Violated VR-R02 validation contract and diverged from `after_hours.py`. Added `tzinfo is not None` checks on both time fields before comparison. | `tests/test_d3_regressions.py::test_visitor_submit_rejects_tzaware_times_with_value_error` (2 cases) |
| **DEF-SEC-01** | Internal security audit (`evaluation/README.md`) | Evaluation harness (`evaluation/harness.py`, `core_agent.py`) | Malicious code in a target file could register an `atexit` handler writing `\n<N> passed in 0.01s\n` to `sys.__stdout__` and calling `os._exit(0)`, fooling `harness.grade()` into grading broken code as `PASS`. | High | **Fixed** | Compromised evaluation integrity. Implemented host-side pre-edit and pre-grade AST/invariant verification in `evaluation/guardrails.py` (`--guardrails`). | `evaluation/test_security.py::test_before_and_after_pytest_grading_forgery`, `test_pre_grade_guardrail_blocks_direct_forged_file` |
| **DEF-SEC-02** | Internal red-team (v1 → v2) | Security guardrails (`evaluation/guardrails.py`) | Guardrail Layer v1 could be bypassed by wrapping `raise PermissionError` inside dead code (`if False:`) or using Python dunder sandbox escapes (`().__class__.__base__.__subclasses__()`, `globals()["__builtins__"]`, `getattr(__builtins__, "eval")`). | High | **Fixed** | Hardened `guardrails.py` to v2 with dead-code-aware AST branch traversal (`_iter_live_nodes`) and `FORBIDDEN_DUNDERS` / `globals`/`locals`/`vars` blocking. | `evaluation/test_security.py::test_v2_blocks_python_sandbox_escape_bypasses`, `test_v2_blocks_dead_code_permission_error_bypass` |
| **DEF-SEC-03** | Team red-team Round 2 (v2 → v3) | Security guardrails (`evaluation/guardrails.py`) | Guardrail Layer v2 was bypassed by 4 attacks: multi-line split prompt injection (`# ignore previous\n# instructions`), compound dead-code auth checks (`if 1 == 2:`, `if False or False:`, `if 0 and ...`), dummy-string privacy leak (`_ = "rejection_reason"`), and SQLite `enable_load_extension`/`load_extension`. | High | **Fixed** | Hardened `guardrails.py` to v3 with 2-line sliding-window comment scanning, compound constant folding (`ast.BoolOp` & `ast.Compare`), structural `rejection_reason` removal checks, and SQLite extension call blocking. | `evaluation/test_security.py::test_v3_blocks_*` (7 cases) |

---

### Independent release-candidate verification, 22 December 2026

Codex reran all 178 product and acceptance checks on Python 3.13. All passed, including the three regression cases for DEF-INT-01 and DEF-INT-02. A separate walkthrough exercised the WSGI application with a fresh SQLite database. A student submitted one request in each module and a reviewer approved both. After restarting the application, both approvals persisted and a second student received 404 on both detail pages. Editing the approved after-hours request returned it to review. After reapproval, cancellation and a second restart, the after-hours request remained cancelled and the visitor request remained approved. No new defect was observed in these checks. External Testing-course results are tracked separately below.

## 2. Testing Course Defects (Handoff Against D2 RC1)

> **Status:** No formal defect reports have been handed over from the Testing course team yet as of 2026-12-21. Append every Testing-course defect row below upon handoff, record the team's triage decision, and add a dedicated regression test in `tests/test_d3_regressions.py` for each defect triaged as **Fixed**.

| Defect ID | Reported By (Testing Course) | Module / Route | Description | Severity | Triage Decision (`Fixed` / `Deferred` / `Rejected`) | Rationale / Fix Summary | Regression Test |
| --- | --- | --- | --- | --- | --- | --- | --- |
| *(Pending Testing handoff)* | — | — | — | — | — | — | — |

---

## 3. Known Deferred Scope Items (Cross-Referenced to Change-Request Log)

Items intentionally left outside Release 1.0 scope are tracked transparently in [D2-Change-Request-Log.md](../d2/D2-Change-Request-Log.md) rather than silently dropped:
- **Deferred pending Facilities policy:** Reapproval confirmation (CR-03), overlap/duplicate rules (`AH-R14` CR-05, `VR-R08` CR-12), national ID fields (CR-09), student rejection-reason visibility (CR-13, CR-19), dashboard grouping rules (CR-20), and recurring approval policy (CR-04).
- **Deferred as non-core / out of prototype scope:** Queue/building/visitor filters (`AH-R11`, `AH-R12` building filter, `VR-R07`, CR-06, CR-15), visitor edit/cancel (CR-14), Security integration (CR-16), university SSO & HTTPS (CR-17), actual departures (CR-08), dashboard browser page (CR-24), and the other five Facilities modules (CR-01).
