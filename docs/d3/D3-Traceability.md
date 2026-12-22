# Deliverable 3 · Traceability (Release 1.0)

The team confirmed the two-module D3 scope on 2026-12-22 (CR-25). Maps every committed requirement, D3 defect regression, and D3 security control to its task/ID, runnable test, and Release 1.0 status. See also [D2-Change-Request-Log.md](../d2/D2-Change-Request-Log.md), [D3-Defect-Log.md](D3-Defect-Log.md), and [D3-Red-Team-Record.md](D3-Red-Team-Record.md).

**Status legend:** **Demo** = working in browser with passing tests · **Service only** = implemented & tested in service layer, no browser UI · **Verified** = security/evaluation control with automated before/after checks · **Needs spec** = deferred pending stakeholder policy.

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

## 3. D3 Agent Workflow Security & Evaluation Controls

| Control / CLO | Artifact | Automated Checks | Release 1.0 Status | Notes |
| --- | --- | --- | --- | --- |
| CLO1 Evaluation harness & regression gate | `evaluation/harness.py`, `evaluation/gate.py`, `evaluation/results/d3-final/` | `evaluation/test_harness.py`, `evaluation/test_core_agent.py`, `evaluation/test_planner.py`, `evaluation/test_fixes.py` | Verified | Pre-v3 experiment, 10 frozen tasks × 5 repeats: **38/50 (0.76)** vs. 0.66 baseline; `gate.py` **PASS (exit 0)**. |
| CLO5 Host-side Security Guardrails (v1 → v3) | `evaluation/guardrails.py`, `docs/d3/D3-Red-Team-Record.md` | `evaluation/test_security.py` (27 checks) | Verified (Rounds 1–2) | Blocks pytest forgery, single/multi-line prompt injection, unsafe imports/calls, SQLite extension loading, dunder escapes, compound dead-code auth bypass, dummy-string privacy leaks, and function deletion. |
| CLO6 Legibility & reproducibility | `AGENTS.md`, `README.md`, `RELEASE-NOTES.md`, `scripts/build_report_pdf.py` | `python -m pytest -q tests acceptance evaluation` | Verified | Clean-checkout run & extend instructions verified. |
