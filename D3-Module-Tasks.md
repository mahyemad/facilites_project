# Deliverable 3 · Remaining five modules: task specs

The instructor required all seven Facilities modules in Release 1.0 (CR-26, replacing CR-25). This file specifies the five modules that were not in the D2 scope. The IDs and priorities below are proposed by the project team from the requirements PDFs. Scope decisions and assumptions are CR-26 to CR-51 in the [change-request log](docs/d2/D2-Change-Request-Log.md). Status is tracked in the [traceability table](docs/d3/D3-Traceability.md).

Sources:

- [Complaints Management Requirements](docs/requirements/Complaints_Management_Requirements.pdf) (CM)
- [Golf Cart Transportation Management Requirements](docs/requirements/Golf_Cart_Transportation_Management_Requirements.pdf) (GC)
- [Locker Rental Management Requirements](docs/requirements/Locker_Rental_Management_Requirements.pdf) (LK)
- [Lost and Found Management Requirements](docs/requirements/Lost_and_Found_Management_Requirements.pdf) (LF)
- [University Maintenance Module Requirements](docs/requirements/University_Maintenance_Module_Requirements.pdf) (MT)

## Rules for all tasks

- **Target files:** Each service task changes only its own service file (`complaints.py`, `golf_cart.py`, `lockers.py`, `lost_found.py`, `maintenance.py`) and the shared helpers in `facilities_common.py`. Each browser task changes only its own section of `app.py`, as After-Hours and Visitor pages do. Leave `after_hours.py`, `visitor_requests.py`, the evaluation suite, and existing tests unchanged, except for documented scope corrections in CR-27 and CR-42 and added regression assertions.
- **Out of scope for all tasks:** Real university sign-in, HTTPS, email or push notifications, file uploads (photos, receipts, evidence), and analytics dashboards. See CR-28 to CR-40 for each module.
- **Data:** Synthetic data only. Callers get the user ID and role from the server-side session. Return dates, times, and timezone-aware datetimes as Python values. Store event times in Africa/Cairo time and reject event times without a timezone with `ValueError` naming the field.
- **Validation:** Invalid input raises `ValueError` whose message is the invalid field's name, and saves nothing.
- **Roles:** Staff functions take `actor_role` and raise `PermissionError` without changing data when the role is wrong. Students are identified by `student_id` (Maintenance: `reporter_id`), and owner checks are made in the SQL query. A student function returns `None` or `False` for another student's record.
- **State changes:** A function that changes a status checks the current status in the database update and returns `False` (or `None`) if the record is unknown or not in the required status. Save the status change, its history event, and its notifications in one transaction.
- **Database:** Each module uses its own table names in the shared SQLite file, creates or upgrades its tables before each operation, and never changes other modules' tables.
- **Privacy:** Internal notes and staff-only reasons are never returned by student functions or shown on student pages. A student never sees another student's identity.
- **Pages:** Follow the existing layout: heading `<Module> · <Page>`, the module's own links, then the content. Escape all user-entered text. State changes are POST only; other methods return 405 with an `Allow` header. Wrong role returns 403, an unknown or another student's record returns 404, and a request in the wrong state returns 409.

## Complaints (CM)

| Requirement | Priority | Expected behavior | Source section |
| --- | --- | --- | --- |
| CM-R01 | Must | Signed-in students submit a complaint with category, subcategory (or Other with detail), location (Not Applicable allowed), incident date and time, description, and optional staff member. It gets a unique reference, submission time, and Pending Review status. | §§3–5 |
| CM-R02 | Must | Missing or invalid details and incidents in the future are rejected. Students cannot edit a complaint after submission. | §§4, 7 |
| CM-R03 | Must | Students see only their own complaints, with status, information requests, and the general resolution response. Never internal notes. | §§1, 7 |
| CM-R04 | Must | Only the Facilities Head can see the complaint queue and change complaints. Other staff have no access. | §§2, 7, 9 |
| CM-R05 | Must | The Head starts an investigation and records private notes. There is no Rejected status. | §§5, 6 |
| CM-R06 | Must | The Head requests information; the owner replies; the original complaint stays unchanged. | §§5, 6, 8 |
| CM-R07 | Must | The Head resolves an investigated complaint with a general student-facing response. | §§5, 6 |
| CM-R08 | Must | In-app notifications: submission (student and Head), information request (student), reply (Head), resolution (student). | §8 |
| CM-R09 | Must | Timestamped history of every status change and action with the responsible actor. | §§7, 9 |
| CM-R10 | Should | Attachments, search and filters, basic analytics, and reference to a prior complaint. Deferred (CR-29). | §§9, 11 |

### CM-T01 — Complaints service · CM-R01 to CM-R09

- **Goal** — Save complaints and run the Facilities Head investigation workflow.
- **Likely files** — `complaints.py` (new), `facilities_common.py`.
- **Acceptance check** — `python -m pytest -q acceptance/cm_t01.py`
- **Submission** — `submit_complaint(store, *, student_id, submitted_at, category, subcategory, location, incident_date, incident_time, description, staff_involved="", other_detail="")`. `category` must be a key of `CATEGORIES` and `subcategory` one of its values. `other_detail` is required when the subcategory is `Other`. `location` must contain text (`Not Applicable` is allowed). `incident_date` is a `date` or ISO string, `incident_time` a naive `time` or `HH:MM` string, and together they cannot be later than `submitted_at`. Returns `{"reference", "status": "Pending Review"}`.
- **Student reads** — `list_student_complaints(store, *, student_id)` and `get_student_complaint(store, reference, *, student_id)` return the submitted fields, `status`, `information_requests` (each with `question`, `asked_at`, `reply`, `replied_at`), `resolution_response`, and `resolved_at`. They never include `notes` or actor IDs.
- **Head functions** (role `facilities_head`) — `list_complaint_queue(store, *, actor_role)` returns unresolved complaints, oldest first. `list_resolved_complaints(store, *, actor_role)` returns resolved complaints, most recently resolved first, so the Head can still see every complaint (§§7, 9; CR-43). `get_complaint(store, reference, *, actor_role)` also returns `notes` and `history`. `start_investigation(... reference, *, actor_role, actor_id, at)` moves Pending Review to Under Investigation. `request_information(..., question, at)` moves Pending Review or Under Investigation to Awaiting Student Response. `add_investigation_note(..., note, at)` works on any unresolved complaint. `resolve_complaint(..., response, at)` moves Under Investigation to Resolved.
- **Student reply** — `reply_to_information_request(store, reference, *, student_id, reply, at)` answers the open request on the student's own complaint and moves it back to Under Investigation.
- **History and notifications** — `get_complaint_history(store, reference, *, actor_role)`; `list_student_complaint_notifications(store, *, student_id)`; `list_head_complaint_notifications(store, *, actor_role)`.

### CM-BROWSER — Complaints pages

- **Acceptance check** — `python -m pytest -q tests/test_complaints_app.py`
- **Student pages** — `/complaints`, `/complaints/new`, `/complaints/<reference>` (with a reply form while Awaiting Student Response), POST `/complaints/<reference>/reply`, `/complaints/notifications`.
- **Facilities Head pages** — `/head/complaints` shows the queue, notifications, and each complaint's details, thread, private notes, and history, with POST forms to `/head/complaints/<reference>/start`, `/request-info`, `/note`, and `/resolve`. `/head/complaints/resolved` lists resolved complaints with their response, history, and private notes (CR-43).

## Golf Cart Transportation (GC)

| Requirement | Priority | Expected behavior | Source section |
| --- | --- | --- | --- |
| GC-R01 | Must | Students request a single trip, multiple trips in one day, or recurring trips on selected weekdays, between predefined campus points, with a reason. Each trip is stored separately with Pending Review status. | §§3–5, 7, 12 |
| GC-R02 | Must | Invalid points, same pickup and destination, past pickups, wrong leg counts, and invalid recurring ranges are rejected. | §§4, 8 |
| GC-R03 | Must | Students see only their own requests and trips. | §§8, 9 |
| GC-R04 | Must | Facilities approves a request (confirming or adjusting each pickup time, which schedules its trips) or declines it. | §§5, 6, 9 |
| GC-R05 | Must | Before pickup, students cancel a trip or the whole request, or change a trip. A changed trip returns to Facilities for confirmation. | §§1, 5, 8 |
| GC-R06 | Must | Facilities manually marks scheduled trips Completed or Not Fulfilled (with reason), never automatically. | §§1, 6, 7 |
| GC-R07 | Must | In-app notifications to the student (submission, approval or decline, confirmed or adjusted times, changes, cancellations) and to Facilities (new or modified requests). | §10 |
| GC-R08 | Must | History of every request and trip status change, including individual trip cancellations on decline. | §§7, 11 |
| GC-R09 | Should | Search and filters, schedule calendar, conflict warnings, demand statistics, and pickup reminders. Deferred (CR-31). | §§6, 8, 10, 13 |

### GC-T01 — Golf Cart service · GC-R01 to GC-R08

- **Goal** — Save transportation requests with separate trips and run the Facilities scheduling workflow.
- **Likely files** — `golf_cart.py` (new), `facilities_common.py`.
- **Acceptance check** — `python -m pytest -q acceptance/gc_t01.py`
- **Submission** — `submit_transport_request(store, *, student_id, submitted_at, request_type, reason, legs, trip_date=None, start_date=None, end_date=None, weekdays=(), lecture_schedule="", notes="")`. `request_type` is `single` (exactly one leg), `multiple` (two or more legs with increasing times), or `recurring` (one or more legs). Each leg is a mapping with `pickup`, `destination` (both from `CAMPUS_POINTS`: Main Building, NTI, NAID, Quick, Bus Stop, and Madinet El Maarefa Main Gate (CR-50); different), and `pickup_time`. Single and multiple requests need `trip_date`; recurring requests need `start_date`, `end_date` (at most `MAX_RECURRING_DAYS` after the start), and `weekdays` (Monday is 0). Every created trip must be after `submitted_at`. Returns `{"reference", "status": "Pending Review", "trip_count"}`.
- **Student functions** — `list_student_transport_requests`, `get_student_transport_request` (each request has `trips`; the decline reason is staff-only), `cancel_transport_trip(store, trip_id, *, student_id, cancelled_at)`, `cancel_transport_request(store, reference, *, student_id, cancelled_at)` (returns the number of trips cancelled), and `change_transport_trip(store, trip_id, *, student_id, changed_at, pickup, destination, pickup_time, trip_date=None)`. Changes and cancellations are allowed only before the trip's pickup time.
- **Facilities functions** (role `facilities`) — `list_transport_queue` (pending requests and changed trips), `approve_transport_request(..., decided_at, adjusted_times=None)` where `adjusted_times` maps trip IDs to times, `decline_transport_request(..., decided_at, reason=None)`, `confirm_trip_change(store, trip_id, *, actor_role, actor_id, decided_at, confirmed_time=None)`, `list_scheduled_trips`, `record_trip_outcome(store, trip_id, *, actor_role, actor_id, outcome, recorded_at, reason=None)` (only for Scheduled trips at or after pickup), `get_transport_history`, and `list_facilities_transport_notifications`.

### GC-BROWSER — Golf Cart pages

- **Acceptance check** — `python -m pytest -q tests/test_golf_cart_app.py`
- **Student pages** — `/transport`, `/transport/new` (up to three legs), `/transport/<reference>` with cancel and change forms, POST `/transport/<reference>/cancel`, POST `/transport/trips/<trip_id>/cancel` and `/change`, `/transport/notifications`.
- **Facilities pages** — `/facilities/transport` with approve (with per-trip time adjustment), decline, confirm-change, and outcome forms.

## Locker Rental (LK)

| Requirement | Priority | Expected behavior | Source section |
| --- | --- | --- | --- |
| LK-R01 | Must | Students see lockers by building, floor, and number with status Available, Reserved, Taken, or Under Maintenance. | §§2–4 |
| LK-R02 | Must | Students reserve one Available locker. It is held for 24 hours with a visible deadline, and the server prevents two reservations of the same locker. | §§2, 4, 7 |
| LK-R03 | Must | Unpaid reservations expire after 24 hours and the locker becomes Available again. | §§2, 7 |
| LK-R04 | Must | Only Finance verifies a payment against a reservation and payment reference; only a verified payment makes the locker Taken. Duplicate, late and rejected payments go to staff review. | §§6–7 |
| LK-R05 | Must | Facilities records key handover, return, and loss. Returned undamaged lockers become Available; damaged ones go Under Maintenance. | §§3, 5, 9 |
| LK-R06 | Must | Facilities maintains the locker inventory, blocks damaged lockers, and returns them to service only when no maintenance issue is open and no rental is active. | §§5, 8 |
| LK-R07 | Must | Notifications: reservation deadline and payment confirmation (collect the key). | §4 |
| LK-R08 | Must | Audit history of locker, reservation, payment, and key actions. | §§6, 10 |
| LK-R09 | Should | End-of-semester key reminders, one-locker limit, cancellations, waiting list, renewals, dashboards. Deferred (CR-33, CR-34). | §§4, 9, 11, 12 |

### LK-T01 — Locker service · LK-R01 to LK-R08

- **Goal** — Run the reservation, Finance verification, and key workflow.
- **Likely files** — `lockers.py` (new), `facilities_common.py`.
- **Acceptance check** — `python -m pytest -q acceptance/lk_t01.py`
- **Inventory** — `add_locker(store, *, actor_role, actor_id, building, floor, locker_number, at)` returns a new `locker_id`; a duplicate building, floor, and number raises `ValueError("locker_number")`. `list_lockers(store, *, now)` releases expired reservations, then lists active lockers without student details. `locker_exists(store, locker_id)`.
- **Student functions** — `reserve_locker(store, locker_id, *, student_id, reserved_at)` returns `{"reference", "expires_at"}` or `None` if the locker is not Available. `list_student_locker_reservations` and `get_student_locker_reservation(store, reference, *, student_id, now)` return the locker, deadline, reservation status, latest payment status, and key status.
- **Finance functions** (role `finance`) — `list_finance_reservations(store, *, actor_role, now)`, `verify_payment(store, reference, *, actor_role, actor_id, payment_reference, verified_at)` returns `Verified` (locker Taken, rental created with key Not Collected), `Flagged` (reservation no longer active; payment saved as Pending Review), or `None` (unknown). `reject_payment(..., payment_reference, note, at)` saves Rejected / Not Matched.
- **Facilities functions** (role `facilities`) — `list_locker_admin`, `record_key_handover(store, rental_id, ...)`, `record_key_return(store, rental_id, ..., damaged=False)`, `record_key_lost`, `set_locker_under_maintenance(store, locker_id, ...)` (Available lockers only), `return_locker_to_service(store, locker_id, ...)`, and `get_locker_history(store, locker_id, *, actor_role)`. Inventory upkeep (§5, CR-44): `update_locker(store, locker_id, *, actor_role, actor_id, building, floor, locker_number, at)` corrects the location of an active Available or Under Maintenance locker (duplicate raises `ValueError("locker_number")`); `deactivate_locker(store, locker_id, *, actor_role, actor_id, at)` removes an Available or Under Maintenance locker from use. There is no reactivation, because §5 lists create, update, and deactivate only. Each returns `False` when the locker is reserved, taken, unknown, or already deactivated. `list_locker_admin` also returns `deactivated` lockers. Deactivated lockers are hidden from students, cannot be reserved, and are not accepted as maintenance asset IDs.
- **Notifications** — `list_student_locker_notifications(store, *, student_id)`.

### LK-BROWSER — Locker pages

- **Acceptance check** — `python -m pytest -q tests/test_lockers_app.py`
- **Student pages** — `/lockers` (availability and own reservations), POST `/lockers/<locker_id>/reserve`, `/lockers/reservations/<reference>`, `/lockers/notifications`.
- **Finance page** — `/finance/lockers` with verify and reject forms.
- **Facilities page** — `/facilities/lockers` with add-locker, key, and maintenance forms, plus POST `/facilities/lockers/<locker_id>/update` and `/deactivate` (CR-44).

## Lost & Found (LF)

| Requirement | Priority | Expected behavior | Source section |
| --- | --- | --- | --- |
| LF-R01 | Must | Students report a lost item (category, name, description, approximate date, location or Unknown). It starts as Pending Review. | §3 |
| LF-R02 | Must | Students report a found item with a disposition. Handed over starts Pending Review, will hand over starts Awaiting Handover, and left in place starts Needs Retrieval. | §4 |
| LF-R03 | Must | Students see only their own reports. Finder identities and other students' reports are never shown. There is no public listing. | §§1, 7 |
| LF-R04 | Must | Facilities sees separate lost and found queues and marks lost reports Not Yet Found and found items Received. | §§3, 4, 6 |
| LF-R05 | Must | Facilities manually links a Received found report to a lost report, which becomes Ready for Collection, and the owner is notified. | §§3, 4, 6, 8 |
| LF-R06 | Must | Facilities records collection (staff member, time, note) and closes found reports with a reason. | §§3, 5, 8 |
| LF-R07 | Must | Notify Facilities of new reports (Needs Retrieval first). Notify students only when their item is Ready for Collection. | §8 |
| LF-R08 | Must | History of who changed each status, when, and why. Unresolved cases are never deleted. | §§6, 8 |
| LF-R09 | Should | Search and filters, duplicate suggestions, Found Independently, exceptional closure of lost reports, analytics. Deferred (CR-36). | §§5, 6, 10, 11 |

### LF-T01 — Lost & Found service · LF-R01 to LF-R08

- **Goal** — Save lost and found reports and run manual matching and collection.
- **Likely files** — `lost_found.py` (new), `facilities_common.py`.
- **Acceptance check** — `python -m pytest -q acceptance/lf_t01.py`
- **Student functions** — `submit_lost_report(store, *, student_id, submitted_at, category, item_name, description, date_lost, location)`, `submit_found_report(store, *, student_id, submitted_at, category, item_name, description, date_found, location, disposition)` where `disposition` is a key of `DISPOSITIONS`, `list_student_reports(store, *, student_id)`, `get_student_report(store, reference, *, student_id)`, and `list_student_lf_notifications(store, *, student_id)`. Each report has `kind` (`Lost` or `Found`). Dates cannot be after the submission date.
- **Facilities functions** (role `facilities`) — `list_lost_queue`, `list_found_queue`, `mark_not_yet_found(store, reference, *, actor_role, actor_id, at, note=None)`, `confirm_found_custody(...)`, `match_reports(store, lost_reference, found_reference, *, actor_role, actor_id, at, note=None)`, `record_collection(store, lost_reference, *, actor_role, actor_id, collected_at, note=None)`, `close_found_report(..., reason)`, `get_report_history`, and `list_staff_lf_notifications`.

### LF-BROWSER — Lost & Found pages

- **Acceptance check** — `python -m pytest -q tests/test_lost_found_app.py`
- **Student pages** — `/lost-found`, `/lost-found/lost/new`, `/lost-found/found/new`, `/lost-found/<reference>`, `/lost-found/notifications`.
- **Facilities page** — `/facilities/lost-found` with not-found, custody, match, collection, and close forms.

## Maintenance (MT)

| Requirement | Priority | Expected behavior | Source section |
| --- | --- | --- | --- |
| MT-R01 | Must | Signed-in reporters (students and every university staff account: Facilities, Facilities Head, Finance, and technicians; CR-42) type the Building, Floor (optional), and Room/Area (CR-51), one of the eight categories, and a description, with an optional asset ID. Lockers require an existing locker ID. Reporters cannot set priority. | §3 |
| MT-R02 | Must | Reporters see only their own reports and statuses. No shared list and no "me too". | §§2, 6 |
| MT-R03 | Must | Facilities rejects invalid reports with a reason, or creates an issue with a priority (Low, Medium, High, Emergency), or links the report to an existing open issue. | §§4–7 |
| MT-R04 | Must | Facilities assigns an issue to an internal technician or a named external contractor, and can reassign. | §§2, 4 |
| MT-R05 | Must | Technicians see only their own tasks, add progress notes, and mark work complete. They cannot assign, verify, or close. Facilities records contractor progress. | §§2, 4 |
| MT-R06 | Must | Only Facilities verifies completed work: close it, or return it to In Progress with a reason. | §§4, 5 |
| MT-R07 | Must | Linked reports follow their issue's status, and every reporter is notified without seeing the others. | §§6, 8 |
| MT-R08 | Must | History of every status change and decision. | §§7, 8 |
| MT-R09 | Should | QR location scanning, photos, search and filters, analytics, email. Deferred (CR-38, CR-39). | §§3, 8 |

### MT-T01 — Maintenance service · MT-R01 to MT-R08

- **Goal** — Keep reports, issues, and tasks separate and run triage, assignment, repair, and verification.
- **Likely files** — `maintenance.py` (new), `facilities_common.py`.
- **Acceptance check** — `python -m pytest -q acceptance/mt_t01.py`
- **Reporter functions** — `submit_maintenance_report(store, *, reporter_id, submitted_at, building, floor, room, category, description, asset_id=None)` requires a building and a room or area (the floor may be blank) and accepts any typed text (CR-51); `list_student_maintenance_reports`, `get_student_maintenance_report(store, reference, *, reporter_id)` (no rejection reason, notes, or other reporters), and `list_student_maintenance_notifications` (report updates only). Any account may be a reporter (CR-42); a technician's report updates and task notifications stay in separate lists.
- **Facilities functions** (role `facilities`) — `list_maintenance_queue`, `list_open_issues`, `reject_maintenance_report(..., at, reason)`, `create_issue(store, reference, *, actor_role, actor_id, at, priority)` (returns the issue ID), `link_report_to_issue(store, reference, issue_id, ...)`, `assign_issue(store, issue_id, *, actor_role, actor_id, at, technician_id=None, contractor_name=None)`, `verify_issue(store, issue_id, *, actor_role, actor_id, at, approved, reason=None)`, `get_issue_history`, and `list_facilities_maintenance_notifications`.
- **Task updates** — `list_technician_tasks(store, *, actor_role, technician_id)`, `add_task_update(store, task_id, *, actor_role, actor_id, at, note)` and `complete_task(...)`. Technicians may update only their own tasks; Facilities may update contractor tasks.
- **Locker link** — `has_open_locker_issue(store, locker_id)` tells `lockers.return_locker_to_service` whether a repair is still open.

### MT-BROWSER — Maintenance pages

- **Acceptance check** — `python -m pytest -q tests/test_maintenance_app.py`
- **Reporter pages** — `/maintenance`, `/maintenance/new` (with the emergency-contact notice from §5), `/maintenance/<reference>`, `/maintenance/notifications`. Every signed-in account can open them (CR-42). Facilities and technicians reach them through "Report a problem" and "My reports" links added after their own Maintenance link, so their menus stay the same. The Facilities Head and Finance menus gain a Maintenance entry that opens `/maintenance`.
- **Facilities page** — `/facilities/maintenance` with reject, create-issue, link, assign, contractor-update, and verify forms.
- **Technician page** — `/technician/tasks` with update and complete forms.

## Shared navigation · NAV-T01

- **Goal** — Show every module the signed-in role can use, side by side, and add synthetic accounts for the new roles: `head-a` (Facilities Head), `finance-a` (Finance), `technician-a` and `technician-b` (technicians).
- **Acceptance check** — `python -m pytest -q tests/test_navigation_app.py tests/test_page_layout_app.py tests/test_roles_app.py`
