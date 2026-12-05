# Deliverable 2 · Visitor Requests task specs

Source: [Visitor Request Management Requirements](docs/requirements/Visitor_Request_Management_Requirements.pdf). The IDs and priorities below are proposed by the project team. Scope decisions and assumptions are in the [change-request log](docs/d2/D2-Change-Request-Log.md). Status is tracked in the [traceability table](docs/d2/D2-Traceability.md).

| Requirement | Priority | Expected behavior | Source section |
| --- | --- | --- | --- |
| VR-R01 | Must | Students submit visitor requests linked to their signed-in account. Each request gets a unique reference and submission time, and starts as Pending Review. | §§3–5 |
| VR-R02 | Must | Missing required details, past dates, and invalid time windows are rejected. | §§3, 9 |
| VR-R03 | Must | Students can view the details and status of their own requests only. | §§2, 4, 7 |
| VR-R04 | Must | Authorized Facilities staff can review pending requests, earliest visit first, and approve or reject them. Students cannot. | §§4–7 |
| VR-R05 | Must | Each decision records the reviewer, time, and status change. Rejections can include a reason. | §§6, 8 |
| VR-R06 | Must | Students receive private in-app notifications on submission and after a decision. | §§4, 8, 9 |
| VR-R07 | To confirm | Facilities can view past requests, search, and filter. No task has been written yet (CR-15). | §§6, 11 |
| VR-R08 | To confirm | Accidental duplicate requests are avoided. No task has been written yet (CR-12). | §9 |

## Rules for all tasks

- **Target file:** Change only `visitor_requests.py`. VR-T01 creates it. Use the Python standard library and a file-backed SQLite database.
- **Out of scope for all tasks:** National ID fields, Security integration, QR passes, and student editing or cancellation. Leave `after_hours.py`, `app.py`, and all tests unchanged. Browser pages will have a separate spec.
- **Data:** Use synthetic data only. Return dates, times, and timezone-aware datetimes as Python values. Callers must get the user ID and role from the server-side session.
- **Database:** Use `visitor_requests` for requests. The module may share a database file with After-Hours, so leave its tables unchanged. Keep existing visitor data when changing the schema. Create or upgrade all tables needed by the current task before each service operation.
- **Transactions:** Save all changes from one action in the same transaction. If any write fails, roll back all of them, close the connection, and let the SQLite error reach the caller.
- **Order:** Complete the tasks in order. After each task, its own check, all earlier VR checks, and the existing project checks must pass.
- **Evaluation:** Before each task is implemented, save its reviewed starting code and confirm that its check fails for the expected reason. VR-T01 starts without `visitor_requests.py`. Each later task starts from the reviewed result of the previous task. Keep completed solutions out of the agent's working copy.

## Tasks

### VR-T01 — Submit and validate a visitor request · VR-R01, VR-R02

- **Goal** — Validate a visitor request and save it with a unique reference.
- **Likely files** — `visitor_requests.py` (new).
- **Out of scope** — Student views, decisions, notifications, overnight visits, notice periods, and duplicate detection.
- **Acceptance check** — `python3 -m pytest -q acceptance/vr_t01.py`
- **Service contract** — Add `submit_visitor_request(store_path, *, student_id, submitted_at, visitor_name, visit_date, expected_arrival_time, expected_departure_time, reason)`. Return a mapping with `reference` and the status `Pending Review`. Add `get_visitor_request(store_path, reference)` for internal use. It returns all submitted fields plus `reference` and `status`, or `None` if the reference is unknown.
- **Validation** — Raise `ValueError` with the invalid field's name in the message, and save nothing. `visitor_name` and `reason` must contain non-whitespace text. `visit_date` must be a `date` or a valid ISO date string, and cannot be before the Africa/Cairo date of `submitted_at`. Same-day requests are allowed. Arrival and departure must be `time` values, and departure must be later than arrival. `submitted_at` must be timezone-aware.
- **Storage** — Create `visitor_requests` with these columns in this order: `reference` (primary key), `student_id`, `submitted_at`, `visitor_name`, `visit_date`, `expected_arrival_time`, `expected_departure_time`, `reason`, and `status`. Store all values as text. Use ISO format for dates and times, and store `submitted_at` in Africa/Cairo time.

### VR-T02 — Show students their own requests · VR-R03

- **Goal** — Let students list and open only their own visitor requests.
- **Likely files** — `visitor_requests.py`.
- **Out of scope** — Facilities views, notifications, search, and filters.
- **Acceptance check** — `python3 -m pytest -q acceptance/vr_t02.py`
- **Service contract** — Add `list_student_visitor_requests(store_path, *, student_id)` and `get_student_visitor_request(store_path, reference, *, student_id)`. Filter by owner in the SQL query for both. Return the saved details and current status. The detail function returns `None` for an unknown reference or another student's request.

### VR-T03 — Review and decide pending requests · VR-R04

- **Goal** — Let Facilities view the pending queue and make one final decision on each request.
- **Likely files** — `visitor_requests.py`.
- **Out of scope** — Saving reviewer details, decision times, rejection reasons, or history (VR-T04), notifications (VR-T05), search, and Security handoff.
- **Acceptance check** — `python3 -m pytest -q acceptance/vr_t03.py`
- **Service contract** — Add `list_pending_visitor_requests(store_path, *, actor_role)`. Return full request mappings ordered by visit date, then arrival time. Add `approve_visitor_request(store_path, reference, *, actor_role, actor_id, decided_at)` and `reject_visitor_request(store_path, reference, *, actor_role, actor_id, decided_at, reason=None)`. Only the `"facilities"` role may use these functions. Raise `PermissionError` for any other role without changing data. Change the status to `Approved` or `Rejected` only if it is still `Pending Review`, and check this in the database update. Return `True` if the status changed. Return `False` if the request is unknown or already decided. VR-T04 will save the reviewer, time, and reason.

### VR-T04 — Audit visitor decisions · VR-R05

- **Goal** — Save who made each decision, when, and the status change, along with any rejection reason.
- **Likely files** — `visitor_requests.py`.
- **Out of scope** — Notifications, audit export, and showing rejection reasons to students.
- **Acceptance check** — `python3 -m pytest -q acceptance/vr_t04.py`
- **Service contract** — Keep the VR-T03 function signatures. `get_visitor_request` must also return `decision_maker_id`, `decided_at`, and `rejection_reason`. Use `None` for values that have not been set, including the rejection reason on approved requests. Student list and detail results must not include the rejection reason. Raise `ValueError` containing `decided_at` if the decision time has no timezone, and leave the request and its history unchanged. Store decision times in Africa/Cairo time. Later decision attempts must return `False`, keep the first decision, and add no history.
- **History** — Use a table named `visitor_request_history`. Add `get_visitor_request_history(store_path, reference, *, actor_role)` for Facilities only. Raise `PermissionError` for any other role. Return events in the order they were saved, with `reference`, `actor_id`, `decided_at`, `from_status`, and `to_status`. Save the request update and its history event in the same transaction.
- **Upgrade** — Add the new request columns to existing VR-T01 databases without losing any requests.

### VR-T05 — Notify the request owner · VR-R06

- **Goal** — Save a private in-app notification when a request is submitted and when it is decided.
- **Likely files** — `visitor_requests.py`.
- **Out of scope** — Email, reminders, read status, Facilities notifications, and showing rejection reasons to students.
- **Acceptance check** — `python3 -m pytest -q acceptance/vr_t05.py`
- **Service contract** — Use a table named `visitor_notifications`. Add `list_student_visitor_notifications(store_path, *, student_id)`. Return only that student's notifications, in the order they were saved. Each has `reference`, `status`, `created_at`, `visit_date`, `expected_arrival_time`, and `expected_departure_time`. Submission creates a `Pending Review` notification with `submitted_at` as its time. A successful decision creates an `Approved` or `Rejected` notification with `decided_at` as its time. Return timezone-aware notification times. Never include the rejection reason. Failed or repeated decisions must not create notifications.
- **Transactions** — Save the submitted request and its notification together. Save the decision, history event, and notification together.

### VR-BROWSER — Add the Visitor pages · VR-R01 to VR-R06

- **Goal** — Add browser pages for the Visitor service to the demo.
- **Likely files** — `app.py`.
- **Out of scope** — National ID fields (CR-09), student edits and cancellation (CR-14), search and filters (VR-R07), duplicate checks (VR-R08), and Security features (CR-16).
- **Acceptance check** — `python3 -m pytest -q tests/test_visitor_app.py`
- **Student pages** — Add GET and POST `/visitors/new` with the fields `visitor_name`, `visit_date`, `expected_arrival_time`, `expected_departure_time`, and `reason`. A successful submission returns 303 to `/visitors/<reference>`. Invalid values return 400, name the invalid field, and show the entered values again. Add GET `/visitors` to list the student's own requests, GET `/visitors/<reference>` to show one of them, and GET `/visitors/notifications` to show their notifications, with the newest first. Link to the Visitor pages from My Requests.
- **Facilities pages** — Add GET `/facilities/visitors` to show the pending queue, with the earliest visit first. Each request has POST forms for `/facilities/visitors/<reference>/approve` and `/facilities/visitors/<reference>/reject`. The rejection reason is optional. A successful decision returns 303 to the queue. A request that has already been decided returns 409. Link to the Visitor queue from the After-Hours queue.
- **Access** — Use the user ID and role from the session. Return 403 to Facilities accounts on student Visitor pages and to students on Facilities Visitor pages. Return 404 for an unknown request or another student's request. Decisions accept only POST, and other methods return 405 with `Allow: POST`.
- **Accuracy and privacy** — On approved requests, say that approval in the app does not mean Security has been told or that the visitor has arrived (§5). Never show rejection reasons to students (CR-13). Escape all user-entered text.
