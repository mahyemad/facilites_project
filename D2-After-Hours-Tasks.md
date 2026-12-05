# Deliverable 2 · After-Hours task specs

Source: [After-Hours Access Management Requirements](docs/requirements/After_Hours_Access_Management_Requirements.pdf). These tasks add to the [D1 specs](D1-After-Hours-Tasks.md). Scope decisions are in the [change-request log](docs/d2/D2-Change-Request-Log.md), and status is in the [traceability table](docs/d2/D2-Traceability.md).

## Source requirements

| Requirement | What the PDF says | Section and type | Task |
| --- | --- | --- | --- |
| AH-R08, AH-R09 | "Students may edit or cancel requests before the requested stay begins." | §3, confirmed | AH-T11, AH-BROWSER-2 |
| AH-R09 | "changing date, hours, or location returns an already approved request to Pending Approval, and the student must not rely on the earlier approval." | §7C, recommended | AH-T11, AH-BROWSER-2 |
| AH-R09 | "Preserve prior values in the activity history." | §7C, recommended | AH-T11 |
| AH-R09 | "Review edits to approved requests and determine whether a new approval is required." | §6, Facilities function | AH-BROWSER-2 |
| AH-R07 | "Receive submission, approval, rejection, and changed-request notifications." | §5, student feature | AH-T11, AH-BROWSER-2 |
| AH-R07 | "Notify students when a decision is reversed or an approved request requires reapproval." | §11, notification requirement | AH-T11 covers reapproval. Reversing a decision is not supported. |
| AH-R08, AH-R09 | "Store an audit trail of decisions, edits, cancellations, and departure entries." | §13, business rule | AH-T08 and AH-T11 cover cancellations and edits. Departure entries are out of scope (CR-08). |

§16 asks what should happen when an approved request changes, so that policy is still open. These tasks use the §7C recommendation for now (CR-03).

## Tasks

### AH-T11 — Edit a request and send change notifications · AH-R07, AH-R09

- **Goal** — Let owners edit the details of an upcoming single-day request, send approved requests back for review when needed, and add the missing notifications.
- **Likely files** — `after_hours.py`.
- **Out of scope** — Recurring requests, reversed decisions, read status, reminders, email, and recording departures. Keep `edit_request_room` working as described in AH-T09.
- **Acceptance check** — `python3 -m pytest -q acceptance/ah_t11.py`
- **Edit contract** — Add `edit_request(store_path, reference, *, student_id, edited_at, stay_date, start_time, expected_departure_time, building, room, reason)`. It replaces all six editable fields and returns the resulting status. Return `None` if the single-day request does not exist or is not Pending Approval or Approved. Raise `PermissionError` for another student's request. Raise `ValueError("started")` at or after the saved start in Africa/Cairo time. Validate the new values with the submission rules, using the edit date for the past-date check. `edited_at` must be timezone-aware. Failed edits must not change any data.
- **Reapproval** — If the date, start time, departure time, building, or room of an approved request changes, return it to Pending Approval and clear its current decision maker and decision time. Keep the earlier decision in history. Changing only the reason does not affect the status. Saving the same values again returns the current status without adding history or a notification.
- **History** — Save the actor, edit time, old status, and new status. Add `changes` to the staff-only history results. For edits, it maps each changed field to its `old` and `new` text values, using ISO format for dates and times. It is `None` for events without saved changes. Return events in the order they were saved. If the room changed, also set `old_room` and `new_room`.
- **Notifications** — Keep `reference` and `status`, and add `event` and `created_at`. Use the events `Submitted`, `Approved`, `Rejected`, `Changed`, and `Reapproval required`. A single-day submission creates `Submitted`. An edit creates `Reapproval required` if it sends an approved request back to pending, or `Changed` otherwise. `edit_request_room` also creates `Changed`. Use the time of the action for `created_at`, and return notifications in the order they were saved. Notifications saved before this upgrade have no event or time, so return `None` for both. Never include rejection reasons.
- **Transactions and upgrades** — Save each request change with its history and notification in one transaction. A submission has no history event, so save the request and notification together. Keep all existing data when upgrading the database.
- **Helpers for the app** — `cancel_request` returns `True` when it cancels a request and `False` when the request is missing or cannot be cancelled. Its existing errors stay the same. Add `can_change_request(request, now)`, which returns `True` only for a Pending Approval or Approved request before its saved start.

### AH-BROWSER-2 — Add edit, cancel, and notification pages · AH-R07, AH-R08, AH-R09

- **Goal** — Let students edit or cancel upcoming requests and see their notifications. Let Facilities see what changed before deciding.
- **Likely files** — `app.py`.
- **Out of scope** — Recurring request pages, read status, email, queue filters, and the dashboard.
- **Acceptance check** — `python3 -m pytest -q tests/test_after_hours_changes_app.py`
- **Edit page** — Add GET and POST `/requests/<reference>/edit`. Fill the form with the saved values. If the request is approved, explain that changing the date, hours, or location requires a new approval and that the student must not rely on the earlier one. A successful edit returns 303 to the request page. Invalid values return 400 and show the entered values again.
- **Cancel action** — Add POST `/requests/<reference>/cancel`. Success returns 303 to the request page. Other methods return 405 with `Allow: POST`.
- **Access and status** — Use the student ID from the session and the current Africa/Cairo time. Return 403 to Facilities accounts and 404 for an unknown request or another student's request. Return 409 if the request can no longer be changed. Show the edit and cancel controls only when changes are allowed.
- **Notifications** — Add GET `/notifications` for students, with the newest first, and link to it from My Requests. Show each notification's event, status, time, and a link to its request. Return 403 to Facilities accounts.
- **Facilities review** — For each request in the pending queue, show its history, including the old and new values of any changed fields. Do not show this history to students.
- **Safety** — Escape all user-entered text, including text in the history.

### AH-T12 — Block decisions on outdated details · AH-R03, AH-R06, AH-R09 · CR-18

- **Source** — §6 says Facilities should "Open the full request details and approve or reject" and "Review edits to approved requests". A decision must therefore apply to the details Facilities reviewed. The PDF does not say how to do this, so the version check is our design.
- **Goal** — Stop Facilities from approving or rejecting a request whose details changed after they opened the queue.
- **Likely files** — `after_hours.py`, `app.py`.
- **Out of scope** — Live page updates, locking requests during review, and recurring requests.
- **Acceptance check** — `python3 -m pytest -q acceptance/ah_t12.py tests/test_after_hours_stale_decision_app.py`
- **Service contract** — Add a `version` number to each request, starting at 1. Increase it by 1 in the same transaction whenever `edit_request` or `edit_request_room` saves a change. Failed edits, and `edit_request` calls that change nothing, keep the same version. Include `version` in `get_request` and `list_pending_requests` results. Add `expected_version=None` to `approve_request` and `reject_request`. If it is provided, check it in the same database update that saves the decision. If it does not match, return `False` without changing the request, history, or notifications. Calls without a version must still work as before. When upgrading, keep existing requests and give them version 1.
- **Browser** — Include the displayed version as a hidden `version` field in the approve and reject forms. If it is outdated, blank, or invalid, return 409, save nothing, and tell Facilities to review the latest details. If the request has already been decided, keep the existing "no longer pending" message. Form submissions without a `version` field still work because the D1 tests use them. Every form shown in the queue must include it.

## Dashboard (AH-R13)

| What the PDF says | Section | How it is covered |
| --- | --- | --- |
| "Pending, approved, rejected, and cancelled request counts." | §14 | Count single-day requests by status. |
| "Requests grouped by day, building, faculty, and reason." | §14 | Group by stay date, building, and reason. Faculty is missing because requests do not store it (CR-07, CR-20). |
| "Daily list of students with approved after-hours stays." | §14 | List approved single-day stays for the selected date, with student account IDs. |
| "Upcoming recurring occurrences and cancellation changes." | §14 | List upcoming recurring dates and cancelled single-day stays that have not reached their start time. Individual recurring dates cannot be cancelled yet (CR-04). |
| "Optional: departures awaiting confirmation and average approval turnaround." | §14, optional | Left out (CR-20). |
| View operational dashboard: Student "No", Facilities "Yes" | §10 | Facilities only. |
| "Do not show “currently on campus” or imply confirmed exit based solely on scheduled times." | §8 | Describe stays as expected, and say that they do not confirm anyone's presence or departure. |

§15 recommends the dashboard for the core release. The PDF does not define the grouping rules, so the rules below are our interpretation (CR-20).

### AH-T13 — Get dashboard data · AH-R13

- **Goal** — Give Facilities the §14 information in one read-only result.
- **Likely files** — `after_hours.py`.
- **Out of scope** — Faculty, the optional §14 items, charts, exports, and approving or cancelling recurring requests.
- **Acceptance check** — `python3 -m pytest -q acceptance/ah_t13.py`
- **Service contract** — Add `get_dashboard(store_path, *, actor_role, as_of, stay_date)`. Only the `"facilities"` role can use it. Raise `PermissionError` for any other role. `as_of` must be timezone-aware. Read all the data in one transaction and do not change any requests, history, or notifications. Never include rejection reasons. Return Python date, time, and timezone-aware datetime values in these fields:
  - `status_counts`: the number of single-day requests with each status: Pending Approval, Approved, Rejected, and Cancelled. Include statuses with a count of zero.
  - `by_day`, `by_building`, and `by_reason`: lists of `value` and `count` for single-day requests of every status. Sort days by date. Sort buildings and reasons by highest count, then by value. Ignore spaces at the start and end of building and reason values.
  - `approved_stays`: currently approved single-day requests for `stay_date`, sorted by start time. Include `reference`, `student_id`, `stay_date`, `start_time`, `expected_departure_time`, `building`, and `room`.
  - `upcoming_occurrences`: recurring dates that have not reached their start time at `as_of`, sorted by date and start time. Include the `approved_stays` fields plus `parent_reference` and `status`. Do not include the parent request.
  - `upcoming_cancellations`: cancelled single-day requests that had not reached their start time at `as_of`, with the latest cancellation first. Include the `approved_stays` fields plus `from_status` and `cancelled_at`.

### AH-BROWSER-3 — Add the dashboard page · AH-R13 · removed (CR-24)

> On 2026-12-02, the team removed this page from the demo. Its browser checks were deleted, and a check now confirms that `/facilities/dashboard` returns 404. AH-T13 and `get_dashboard()` remain. The spec below records what was built and removed.

- **Goal** — Show the dashboard to Facilities and let them choose a date for the approved stays list.
- **Likely files** — `app.py`.
- **Out of scope** — Student access, live updates, charts, and the building filter (AH-R12).
- **Acceptance check** — `python3 -m pytest -q tests/test_after_hours_dashboard_app.py`
- **Page** — Add GET `/facilities/dashboard` and link to it from the pending queue. Add a date picker that uses the `date` query value. Use today's date in Africa/Cairo if no date is given. Show every section from AH-T13, with a message when a section is empty. Explain that the counts and groups cover single-day requests of every status, that days are stay dates, and that faculty is unavailable.
- **Access and errors** — Return 403 to students. Redirect visitors who are not signed in to `/login`. Return 400 with the date picker and an error message if the date is blank or invalid. Return 405 with `Allow: GET` for any other method.
- **Accuracy and safety** — Say that approved stays are expected and do not confirm that anyone is on campus or has left. Never show "currently on campus". Do not show rejection reasons. Escape all user-entered text.
