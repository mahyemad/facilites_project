# Deliverable 3 · Defect Log (Release 1.0)

**System:** Facilities Department System, all seven modules (CR-26)
**Baseline Release Tested:** Local D2 baseline (`88d53d9`, GitHub tag `d2` points to `adf5862`) → **Target Release:** D3 Release 1.0 (`final`)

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

A coding agent reran all 178 product and acceptance checks on Python 3.13. All passed, including the three regression cases for DEF-INT-01 and DEF-INT-02. A separate walkthrough exercised the WSGI application with a fresh SQLite database. A student submitted one request in each module and a reviewer approved both. After restarting the application, both approvals persisted and a second student received 404 on both detail pages. Editing the approved after-hours request returned it to review. After reapproval, cancellation and a second restart, the after-hours request remained cancelled and the visitor request remained approved. No new defect was observed in these checks. Section 2 records the Testing-course comparison.

## 2. Testing Course Defects (Handoff Against D2 RC1)

**Testing-course handoff, 22 December 2026.** The project member responsible for Testing requested unit testing. A coding agent executed the following checks on their behalf using Python 3.13. The same test inputs were run against clean exports of the local D2 baseline (`88d53d9`) and D3 application code (`3ede161`, rechecked against the current working tree). The visitor cases were copied into the temporary D2 checkout. Both defects were previously logged internally and are counted once.

| Checks | D2 RC1 | D3 | Finding and disposition |
| --- | --- | --- | --- |
| Four isolated unit cases for `can_change_request` | 4 passed | 4 passed | Approved requests can change one second before the Cairo start time. Changes are denied exactly at start, after start, and for a cancelled request before start. No database or server used. |
| Existing after-hours service checks | 11 passed | 11 passed | Baseline service behavior retained. |
| DEF-INT-01, datetime supplied as visitor date | 1 failed | 1 passed | **Fixed.** D2 raised TypeError. D3 raises the expected field-specific ValueError and saves no request. |
| DEF-INT-02, timezone-aware arrival or departure time | 2 failed | 2 passed | **Fixed.** D2 raised TypeError. Both D3 cases raise the expected field-specific ValueError and save no request. |

Reproduce from the repository root with `python -m pytest -q docs/d3/testing/test_change_window.py tests/test_after_hours.py tests/test_d3_regressions.py`. Expected D3 result: **18 passed**. No additional defect was observed in this focused run.


---

## 3. Seven-module release review, 23 December 2026

These findings came from internal checks after the two-module RC1 handoff. Testing-course results remain in section 2.

| ID | Requirement and impact | Decision and evidence |
| --- | --- | --- |
| DEF-MT-01 | MT-R01, CR-42. Technician task alerts appeared as personal reports without a report link. | Fixed during CR-42. Separate the lists. See `tests/test_maintenance_app.py::test_technician_report_notifications_link_to_reports`. |
| DEF-LK-01 | LK-R04, high. One receipt could allocate two lockers across distinct reservations. | Fixed. A write transaction checks for a verified reference before allocation. A duplicate goes to Pending Review and leaves the other active reservation intact. See `tests/test_release_regressions.py::test_one_payment_cannot_allocate_two_lockers` for sequential and simultaneous attempts. |
| DEF-LK-02 | LK-R04, medium. Rejected payments were missing from Facilities follow-up. | Fixed. Show both rejected and pending payments with their status and staff-only note. See `tests/test_lockers_app.py::test_finance_can_reject_a_payment`. |
| DEF-GC-01 | GC-R08, medium. Declines cancelled trips without individual audit entries. | Fixed. Save a cancellation per pending trip alongside the decline. See `tests/test_release_regressions.py::test_decline_audits_each_cancelled_trip` for single, multi-leg and recurring cases. |

The five new cases and the strengthened rejection check failed before the fixes. All six passed afterwards. The service returns the existing action result Flagged and stores Pending Review as the payment status. Staff must review any older duplicate allocations separately. The release does not reconstruct past events.

## 4. Known Deferred Scope Items (Cross-Referenced to Change-Request Log)

Items intentionally left outside Release 1.0 scope are tracked transparently in [D2-Change-Request-Log.md](../d2/D2-Change-Request-Log.md) rather than silently dropped:
- **Deferred pending Facilities policy:** Reapproval confirmation (CR-03), overlap/duplicate rules (`AH-R14` CR-05, `VR-R08` CR-12), national ID fields (CR-09), student rejection-reason visibility (CR-13, CR-19), dashboard grouping rules (CR-20), and recurring approval policy (CR-04).
- **Deferred as non-core / out of prototype scope:** Queue/building/visitor filters (`AH-R11`, `AH-R12` building filter, `VR-R07`, CR-06, CR-15), visitor edit/cancel (CR-14), Security integration (CR-16), university SSO & HTTPS (CR-17), actual departures (CR-08), and dashboard browser page (CR-24). CR-26 superseded CR-25 and brought all seven modules into scope. See CR-29 through CR-51 for module-specific decisions.
