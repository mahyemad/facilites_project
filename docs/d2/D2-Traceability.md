# Deliverable 2 · Traceability

Checked on 2026-12-02. This table covers the D2 scope, which the instructor confirmed on 2026-12-02 (CR-01). Update it whenever a feature or test changes. See the After-Hours specs for [D1](../../D1-After-Hours-Tasks.md) and [D2](../../D2-After-Hours-Tasks.md), [Visitor specs](../../D2-Visitor-Tasks.md), and [change-request log](D2-Change-Request-Log.md).

**Status**

- **Demo:** Works in the browser and has a passing check. The note lists any limits.
- **Service only:** Works in the service layer and has a passing check, but is not available in the browser.
- **Partial:** Only part of the requirement works.
- **Not started:** The service spec and checks are ready, but the feature has not been built.
- **Needs spec:** The item is in the source PDF, but its priority, spec, and checks still need to be agreed.

## After-Hours Access

| Requirement | Priority | Task | Test | Status | Remaining work or limits |
| --- | --- | --- | --- | --- | --- |
| AH-R01 Submit a request | Must | AH-T01, AH-BROWSER | `tests/test_after_hours.py`, `tests/test_after_hours_app.py` | Demo | Uses synthetic accounts and stores only the account ID (CR-07, CR-17). |
| AH-R02 Validate a request | Must | AH-T02, AH-BROWSER | `tests/test_after_hours.py`, `tests/test_after_hours_app.py` | Demo | The browser test covers past dates. Service tests cover a missing room, blank reason, nonexistent date, and reversed times. Overlap rules are undecided (CR-05). |
| AH-R03 Review and approve | Must | AH-T03, AH-T12, AH-BROWSER | `tests/test_after_hours.py`, `tests/test_after_hours_app.py`, `acceptance/ah_t12.py`, `tests/test_after_hours_stale_decision_app.py` | Demo | Decisions on outdated details are blocked (CR-18). Queue filters are undecided (CR-06). |
| AH-R04 View own requests | Must | AH-T04, AH-BROWSER | `tests/test_after_hours.py`, `tests/test_after_hours_app.py` | Demo | — |
| AH-R05 Audit decisions | Must | AH-T05, AH-T06, AH-T11, AH-BROWSER, AH-BROWSER-2 | `tests/test_after_hours.py`, `tests/test_after_hours_app.py`, `tests/test_after_hours_changes_app.py`, `acceptance/ah_t06.py`, `acceptance/ah_t11.py` | Demo | Facilities can see the history of pending requests. There is no history page for decided requests. Tests check that failed approvals and rejections are fully undone. Add a direct check of the rejection history event. |
| AH-R06 Reject a request | Must | AH-T06, AH-T12 | `acceptance/ah_t06.py`, `tests/test_after_hours_app.py`, `acceptance/ah_t12.py`, `tests/test_after_hours_stale_decision_app.py` | Demo | Rejection reasons are visible only to staff (CR-19). Decisions on outdated details are blocked (CR-18). |
| AH-R07 Acknowledge and notify | Must | AH-T07, AH-T11, AH-BROWSER, AH-BROWSER-2 | `acceptance/ah_t07.py`, `acceptance/ah_t11.py`, `tests/test_after_hours_app.py`, `tests/test_after_hours_changes_app.py` | Demo | In-app notifications cover submissions, decisions, changes, and reapproval for single-day requests. Reversing a decision is not supported. Rejection reasons are visible only to staff (CR-19). |
| AH-R08 Cancel a request | Must | AH-T08, AH-T11, AH-BROWSER-2 | `acceptance/ah_t08.py`, `acceptance/ah_t11.py`, `tests/test_after_hours_changes_app.py` | Demo | Single-day requests only (CR-04). |
| AH-R09 Edit a request | Must | AH-T09, AH-T11, AH-T12, AH-BROWSER-2 | `acceptance/ah_t09.py`, `acceptance/ah_t11.py`, `tests/test_after_hours_changes_app.py`, `acceptance/ah_t12.py`, `tests/test_after_hours_stale_decision_app.py` | Demo | Single-day requests only (CR-04). Reapproval follows the §7C recommendation and still needs confirmation (CR-03). If a request changes while the queue is open, Facilities must review the latest details before deciding (CR-18). |
| AH-R10 Recurring requests | Should | AH-T10 | `acceptance/ah_t10.py` | Service only | The service can save and retrieve requests, but not approve or reject them. Browser pages and decisions are left out of D2 for now (CR-04). |
| AH-R11 Filter pending requests (§6) | To confirm | — | — | Needs spec | CR-06 |
| AH-R12 View approved stays by date or building (§§6, 14) | To confirm | AH-T13 (date only) | `acceptance/ah_t13.py` | Service only | `get_dashboard()` lists approved single-day stays for a selected date. The dashboard page was removed (CR-24). There is no building filter (CR-06). |
| AH-R13 Dashboard (§§10, 14, 15) | Should | AH-T13 | `acceptance/ah_t13.py` | Service only | The team removed the dashboard page (CR-24). `get_dashboard()` and its checks remain because evaluation task AH-T13 uses them. Faculty grouping is not available (CR-07, CR-20). |
| AH-R14 Prevent overlapping requests (§13) | To confirm | — | — | Needs spec | Facilities may allow exceptions (CR-05). |

## Visitor Requests

The Visitor service and pages were written with an external coding agent, not with the team's agent (CR-22).

| Requirement | Priority | Task | Test | Status | Remaining work or limits |
| --- | --- | --- | --- | --- | --- |
| VR-R01 Submit a request | Must | VR-T01, VR-BROWSER | `acceptance/vr_t01.py`, `tests/test_visitor_app.py` | Demo | Uses synthetic accounts. No national ID fields (CR-09, CR-10). |
| VR-R02 Validate a request | Must | VR-T01, VR-BROWSER | `acceptance/vr_t01.py`, `tests/test_visitor_app.py` | Demo | Some rules need confirmation (CR-11). Duplicate checks are not included (VR-R08). |
| VR-R03 View own requests | Must | VR-T02, VR-BROWSER | `acceptance/vr_t02.py`, `tests/test_visitor_app.py` | Demo | — |
| VR-R04 Review and decide | Must | VR-T03, VR-BROWSER | `acceptance/vr_t03.py`, `tests/test_visitor_app.py` | Demo | Search and filters are not included (VR-R07, CR-15). Approval does not tell Security (CR-16). |
| VR-R05 Audit decisions | Must | VR-T04, VR-BROWSER | `acceptance/vr_t04.py`, `tests/test_visitor_app.py` | Demo | History is available in the service but not shown in the browser. Rejection reasons are visible only to staff (CR-13). |
| VR-R06 Notify the student | Must | VR-T05, VR-BROWSER | `acceptance/vr_t05.py`, `tests/test_visitor_app.py` | Demo | In-app only (CR-13). |
| VR-R07 View past requests, search, and filter (§§6, 11) | To confirm | — | — | Needs spec | CR-15 |
| VR-R08 Avoid accidental duplicate requests (§9) | To confirm | — | — | Needs spec | CR-12 |

## Source items without requirement IDs

The change-request log also covers source items that do not have their own requirement ID. Add an ID, task, and test for any item that becomes part of the scope.

- **After-Hours:** profile fields and notes (CR-07), and actual departure times (CR-08).
- **Visitor Requests:** national ID information (CR-09), other form fields (CR-10), editing, cancellation, and expiry (CR-14), analytics (CR-15), and Security features (CR-16).
- **Both modules:** university sign-in. Visitor Requests also requires HTTPS, secure storage, and personal data access logs (CR-17).

## Test results

Run on Windows with Python 3.12.0 on 2026-12-01. These commands use `py` because `python3` points to a different Python without pytest on the machine used. Run the commands in Git Bash from the repository root because PowerShell does not expand `*` in these paths.

| Check | Command | Result |
| --- | --- | --- |
| All app and service checks | `py -m pytest -q tests acceptance` | 175 passed on 2026-12-02 after the dashboard page was removed (CR-24) |
| Visitor page checks before implementation | `py -m pytest -q tests/test_visitor_app.py` | 11 failed because the pages did not exist yet |
| AH-T11 and AH-BROWSER-2 checks before implementation | `py -m pytest -q acceptance/ah_t11.py tests/test_after_hours_changes_app.py` | 29 failed and 5 passed. The 5 covered existing behavior. |
| AH-T12 checks before implementation | `py -m pytest -q acceptance/ah_t12.py tests/test_after_hours_stale_decision_app.py` | 20 failed and 2 passed. The 2 checked that decisions without a version still work. |
| AH-T13 and AH-BROWSER-3 checks before implementation | `py -m pytest -q acceptance/ah_t13.py tests/test_after_hours_dashboard_app.py` | 16 failed because the dashboard did not exist yet. |
| Dashboard page removal (CR-24) | `py -m pytest -q tests acceptance` | After the tests were updated, 3 failed before the page was removed. After removal, 175 passed. |
| Visitor service checks before implementation | `py -m pytest -q acceptance/vr_t*.py` | 32 expected setup errors on 2026-12-01 because `visitor_requests.py` did not exist yet |
