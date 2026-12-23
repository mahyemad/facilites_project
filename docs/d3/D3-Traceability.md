# Deliverable 3 · Traceability (Release 1.0)

The team first confirmed a two-module D3 scope on 2026-12-22 (CR-25). The instructor then confirmed all seven modules the same day (CR-26), so section 3 adds the five remaining modules. Maps every committed requirement, D3 defect regression, and D3 security control to its task/ID, runnable test, and Release 1.0 status. See also [D2-Change-Request-Log.md](../d2/D2-Change-Request-Log.md), [D3-Defect-Log.md](D3-Defect-Log.md), and [D3-Red-Team-Record.md](D3-Red-Team-Record.md).

**Status legend:** **Demo** = working in browser with passing tests · **Service only** = implemented & tested in service layer, no browser UI · **Verified** = security/evaluation control with automated before/after checks · **Needs spec** = deferred pending stakeholder policy · **Deferred** = Should item logged as a change request, not built.

## 1. After-Hours Access

| Requirement | Priority | Task | Automated Checks | Release 1.0 Status | Notes / Limits |
| --- | --- | --- | --- | --- | --- |
| AH-R01 Submit a request | Must | AH-T01, AH-BROWSER | `tests/test_after_hours.py`, `tests/test_after_hours_app.py` | Demo | Synthetic accounts only (CR-07, CR-17). |
| AH-R02 Validate a request | Must | AH-T02, AH-BROWSER | `tests/test_after_hours.py`, `tests/test_after_hours_app.py` | Demo | Overlap policy open (CR-05). |
| AH-R03 Review and approve | Must | AH-T03, AH-T12, AH-BROWSER | `tests/test_after_hours.py`, `tests/test_after_hours_app.py`, `acceptance/ah_t12.py`, `tests/test_after_hours_stale_decision_app.py` | Demo | Stale decisions blocked via version check (CR-18). Queue filters open (CR-06). |
| AH-R04 View own requests | Must | AH-T04, AH-BROWSER | `tests/test_after_hours.py`, `tests/test_after_hours_app.py`, `tests/test_page_layout_app.py` | Demo | Owner-scoped SQL + 404 isolation. |
| AH-R05 Audit decisions | Must | AH-T05, AH-T06, AH-T11, AH-BROWSER-2 | `tests/test_after_hours.py`, `acceptance/ah_t06.py`, `acceptance/ah_t11.py`, `tests/test_after_hours_changes_app.py` | Demo | History shown in Facilities pending queue; atomic rollback verified. |
| AH-R06 Reject a request | Must | AH-T06, AH-T12 | `acceptance/ah_t06.py`, `tests/test_after_hours_app.py`, `acceptance/ah_t12.py`, `tests/test_after_hours_stale_decision_app.py` | Demo | Rejection reasons internal to staff (CR-19). |
| AH-R07 Acknowledge & notify | Must | AH-T07, AH-T11, AH-BROWSER-2 | `acceptance/ah_t07.py`, `acceptance/ah_t11.py`, `tests/test_after_hours_changes_app.py` | Demo | In-app notifications for submit, decision, edit, reapproval. |
| AH-R08 Cancel a request | Must | AH-T08, AH-T11, AH-BROWSER-2 | `docs/d3/testing/test_change_window.py`, `acceptance/ah_t08.py`, `acceptance/ah_t11.py`, `tests/test_after_hours_changes_app.py` | Demo | Single-day requests before start in Cairo time (CR-04). |
| AH-R09 Edit a request | Must | AH-T09, AH-T11, AH-T12, AH-BROWSER-2 | `acceptance/ah_t09.py`, `acceptance/ah_t11.py`, `acceptance/ah_t12.py`, `tests/test_after_hours_changes_app.py`, `tests/test_after_hours_stale_decision_app.py` | Demo | Full edits; date/hours/location changes on approved stays trigger reapproval (CR-03). |
| AH-R10 Recurring requests | Should | AH-T10 | `acceptance/ah_t10.py` | Service only | Save/retrieve works; approval policy & UI deferred (CR-04). |
| AH-R11 Filter pending queue | To confirm | — | — | Needs spec | Deferred (CR-06). |
| AH-R12 Approved stays by date/building | To confirm | AH-T13 (date only) | `acceptance/ah_t13.py` | Service only | Date list in `get_dashboard()`; page removed (CR-24), building filter open (CR-06). |
| AH-R13 Dashboard | Should | AH-T13 | `acceptance/ah_t13.py` | Service only | Service retained for frozen task `AH-T13`; browser page removed (CR-24). |
| AH-R14 Prevent overlaps | To confirm | — | — | Needs spec | Deferred (CR-05). |

## 2. Visitor Requests

| Requirement | Priority | Task | Automated Checks | Release 1.0 Status | Notes / Limits |
| --- | --- | --- | --- | --- | --- |
| VR-R01 Submit a request | Must | VR-T01, VR-BROWSER | `acceptance/vr_t01.py`, `tests/test_visitor_app.py` | Demo | Synthetic accounts; no national IDs (CR-09, CR-10). |
| VR-R02 Validate a request | Must | VR-T01, VR-BROWSER, DEF-INT-01, DEF-INT-02 | `acceptance/vr_t01.py`, `tests/test_visitor_app.py`, `tests/test_d3_regressions.py` | Demo | D3 fixed `datetime` date & tz-aware time edge cases (`DEF-INT-01/02`). |
| VR-R03 View own requests | Must | VR-T02, VR-BROWSER | `acceptance/vr_t02.py`, `tests/test_visitor_app.py`, `tests/test_navigation_app.py`, `tests/test_page_layout_app.py` | Demo | Owner-scoped SQL + 404 isolation; Security notice shown on approved stays (CR-16). |
| VR-R04 Review and decide | Must | VR-T03, VR-BROWSER | `acceptance/vr_t03.py`, `tests/test_visitor_app.py` | Demo | Earliest-first queue; search/filters deferred (CR-15). |
| VR-R05 Audit decisions | Must | VR-T04, VR-BROWSER | `acceptance/vr_t04.py`, `tests/test_visitor_app.py` | Demo | History recorded atomically; rejection reasons staff-only (CR-13). |
| VR-R06 Notify the student | Must | VR-T05, VR-BROWSER | `acceptance/vr_t05.py`, `tests/test_visitor_app.py` | Demo | Private in-app notifications on submission and decision. |
| VR-R07 Past requests, search & filter | To confirm | — | — | Needs spec | Deferred (CR-15). |
| VR-R08 Duplicate prevention | To confirm | — | — | Needs spec | Deferred (CR-12). |

## 3. Five modules added after the D3 review (CR-26, branch `seven-modules`)

The instructor confirmed on 2026-12-22 that all seven modules are in scope (CR-26 replaces CR-25). Specs and service contracts are in [D3-Module-Tasks.md](../../D3-Module-Tasks.md). All five have browser workflows. Four history requirements are service only; Should items are deferred change requests. Every module's role and ownership boundaries are also checked in `tests/test_roles_app.py`, and the shared menu in `tests/test_navigation_app.py` (NAV-T01, CR-27).

### 3.1 Complaints (Facilities Head only)

| Requirement | Priority | Task | Automated Checks | Release 1.0 Status | Notes / Limits |
| --- | --- | --- | --- | --- | --- |
| CM-R01 Submit a complaint | Must | CM-T01, CM-BROWSER | `acceptance/cm_t01.py`, `tests/test_complaints_app.py` | Demo | Category, subcategory or Other, Not Applicable location allowed. No separate department field (CR-45). |
| CM-R02 Validate, no edits | Must | CM-T01, CM-BROWSER | same | Demo | Future incidents rejected; no student edit route. |
| CM-R03 Own complaints only | Must | CM-T01, CM-BROWSER | same | Demo | Internal notes never shown to students (CR-30). |
| CM-R04 Head-only queue | Must | CM-T01, CM-BROWSER | same, `tests/test_roles_app.py` | Demo | Facilities reviewer gets 403 (CR-28). Resolved complaints stay visible on a Head-only page (CR-43). |
| CM-R05 Investigate with private notes | Must | CM-T01, CM-BROWSER | same | Demo | No Rejected status. |
| CM-R06 Request information | Must | CM-T01, CM-BROWSER | same | Demo | Original complaint unchanged by replies. |
| CM-R07 Resolve | Must | CM-T01, CM-BROWSER | same | Demo | General student-facing response. |
| CM-R08 Notifications | Must | CM-T01, CM-BROWSER | same | Demo | In-app only. |
| CM-R09 History | Must | CM-T01 | `acceptance/cm_t01.py` | Demo | Shown on the Head's complaint page. |
| CM-R10 Attachments, search, analytics | Should | — | — | Deferred | CR-29. |

### 3.2 Golf Cart Transportation

| Requirement | Priority | Task | Automated Checks | Release 1.0 Status | Notes / Limits |
| --- | --- | --- | --- | --- | --- |
| GC-R01 Single, multiple, recurring requests | Must | GC-T01, GC-BROWSER | `acceptance/gc_t01.py`, `tests/test_golf_cart_app.py` | Demo | Synthetic campus points; recurring range capped at 120 days (CR-32). |
| GC-R02 Validation | Must | GC-T01, GC-BROWSER | same | Demo | |
| GC-R03 Own requests only | Must | GC-T01, GC-BROWSER | same | Demo | |
| GC-R04 Approve (adjust times) or decline | Must | GC-T01, GC-BROWSER | same | Demo | Decline reason staff-only (CR-32). |
| GC-R05 Student cancel or change | Must | GC-T01, GC-BROWSER | same | Demo | Changed trips return for confirmation. |
| GC-R06 Manual outcomes | Must | GC-T01, GC-BROWSER | same | Demo | Completed or Not Fulfilled with reason. |
| GC-R07 Notifications | Must | GC-T01, GC-BROWSER | same | Demo | In-app only. |
| GC-R08 History | Must | GC-T01, DEF-GC-01 | `acceptance/gc_t01.py`, `tests/test_release_regressions.py` | Service only | Each decline records the cancelled trips. |
| GC-R09 Search, calendar, statistics, reminders | Should | — | — | Deferred | CR-31, CR-46 (Facilities creating requests). |

### 3.3 Locker Rental

| Requirement | Priority | Task | Automated Checks | Release 1.0 Status | Notes / Limits |
| --- | --- | --- | --- | --- | --- |
| LK-R01 Locker list with status | Must | LK-T01, LK-BROWSER | `acceptance/lk_t01.py`, `tests/test_lockers_app.py` | Demo | |
| LK-R02 24-hour reservation | Must | LK-T01, LK-BROWSER | same | Demo | Server prevents double reservation. |
| LK-R03 Expiry | Must | LK-T01, LK-BROWSER | same | Demo | Released when lockers are next read (CR-35). |
| LK-R04 Finance verification | Must | LK-T01, LK-BROWSER, DEF-LK-01/02 | `tests/test_release_regressions.py`, `tests/test_lockers_app.py`, `acceptance/lk_t01.py` | Demo | Late, duplicate and rejected payments go to staff review. No real payments. |
| LK-R05 Keys | Must | LK-T01, LK-BROWSER | same | Demo | Damaged returns go Under Maintenance. |
| LK-R06 Inventory and maintenance block | Must | LK-T01, LK-BROWSER | same, `acceptance/mt_t01.py` | Demo | Return to service blocked while a Lockers maintenance issue is open. Unrented lockers can be updated and deactivated; there is no reactivation (CR-44). |
| LK-R07 Notifications | Must | LK-T01, LK-BROWSER | same | Demo | In-app only. |
| LK-R08 History | Must | LK-T01 | `acceptance/lk_t01.py` | Service only | No history page. |
| LK-R09 Reminders, limits, waiting list, renewals | Should | — | — | Deferred | CR-33, CR-34. |

### 3.4 Lost & Found

| Requirement | Priority | Task | Automated Checks | Release 1.0 Status | Notes / Limits |
| --- | --- | --- | --- | --- | --- |
| LF-R01 Lost report | Must | LF-T01, LF-BROWSER | `acceptance/lf_t01.py`, `tests/test_lost_found_app.py` | Demo | Location may be Unknown. |
| LF-R02 Found report with disposition | Must | LF-T01, LF-BROWSER | same | Demo | |
| LF-R03 Private reports | Must | LF-T01, LF-BROWSER | same | Demo | No public listing; finder never shown to owner. |
| LF-R04 Separate queues | Must | LF-T01, LF-BROWSER | same | Demo | |
| LF-R05 Manual match | Must | LF-T01, LF-BROWSER | same | Demo | Only Received items can be matched. |
| LF-R06 Collection and closing | Must | LF-T01, LF-BROWSER | same | Demo | Closing needs a reason. |
| LF-R07 Notifications | Must | LF-T01, LF-BROWSER | same | Demo | Needs Retrieval alerts first. |
| LF-R08 History, no deletion | Must | LF-T01 | `acceptance/lf_t01.py` | Service only | No delete function exists; no history page. |
| LF-R09 Search, suggestions, analytics | Should | — | — | Deferred | CR-36, CR-37, CR-47 (staff reports on a student's behalf). |

### 3.5 Maintenance

| Requirement | Priority | Task | Automated Checks | Release 1.0 Status | Notes / Limits |
| --- | --- | --- | --- | --- | --- |
| MT-R01 Report with location | Must | MT-T01, MT-BROWSER | `acceptance/mt_t01.py`, `tests/test_maintenance_app.py` | Demo | Students and every staff account can report (CR-42, DEF-MT-01). Typed location because no registry exists yet (CR-51); no QR or separate confirmation step (CR-38, CR-48); no reporter priority. |
| MT-R02 Own reports only | Must | MT-T01, MT-BROWSER | same | Demo | No shared list or "me too". |
| MT-R03 Reject, create issue, link | Must | MT-T01, MT-BROWSER | same | Demo | Rejection reason staff-only (CR-40). |
| MT-R04 Assign and reassign | Must | MT-T01, MT-BROWSER | same | Demo | Technician or named contractor. |
| MT-R05 Technician tasks | Must | MT-T01, MT-BROWSER | same | Demo | Own tasks only; Facilities records contractor progress. |
| MT-R06 Verification | Must | MT-T01, MT-BROWSER | same | Demo | Rework needs a reason. |
| MT-R07 Linked reports follow the issue | Must | MT-T01, MT-BROWSER | same | Demo | Reporters never see each other. |
| MT-R08 History | Must | MT-T01 | `acceptance/mt_t01.py` | Service only | No history page. |
| MT-R09 QR, photos, search, analytics, email | Should | — | — | Deferred | CR-38, CR-39. |

## 4. D3 Agent Workflow Security & Evaluation Controls

| Control / CLO | Artifact | Automated Checks | Release 1.0 Status | Notes |
| --- | --- | --- | --- | --- |
| CLO1 Evaluation harness & regression gate | `evaluation/harness.py`, `evaluation/gate.py`, `evaluation/results/d3-final/` | `evaluation/test_harness.py`, `evaluation/test_core_agent.py`, `evaluation/test_planner.py`, `evaluation/test_fixes.py` | Verified | Pre-v3 experiment, 10 frozen tasks × 5 repeats: **38/50 (0.76)** vs. 0.66 baseline; `gate.py` **PASS (exit 0)**. |
| CLO5 Host-side Security Guardrails (v1 → v3) | `evaluation/guardrails.py`, `docs/d3/D3-Red-Team-Record.md` | `evaluation/test_security.py` (27 checks) | Verified (Rounds 1–2) | Blocks pytest forgery, single/multi-line prompt injection, unsafe imports/calls, SQLite extension loading, dunder escapes, compound dead-code auth bypass, dummy-string privacy leaks, and function deletion. |
| CLO6 Legibility & reproducibility | `AGENTS.md`, `README.md`, `RELEASE-NOTES.md`, `scripts/build_report_pdf.py` | `python -m pytest -q tests acceptance docs/d3/testing evaluation` | Verified | Clean-checkout run & extend instructions verified. |
