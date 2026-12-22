"""CM-T01 acceptance checks: the Complaints service (CM-R01 to CM-R09)."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

import complaints

CAIRO = ZoneInfo("Africa/Cairo")
NOW = datetime(2027, 3, 1, 10, 0, tzinfo=CAIRO)
HEAD = {"actor_role": "facilities_head", "actor_id": "head-a"}


def fields(**changes):
    values = {
        "student_id": "student-a",
        "submitted_at": NOW,
        "category": "Cafeteria",
        "subcategory": "Food quality",
        "location": "Main cafeteria",
        "incident_date": date(2027, 2, 28),
        "incident_time": time(13, 30),
        "description": "Synthetic: the meal was served cold.",
        "staff_involved": "",
    }
    values.update(changes)
    return values


def submit(store, **changes):
    return complaints.submit_complaint(store, **fields(**changes))["reference"]


def later(minutes):
    return NOW + timedelta(minutes=minutes)


def test_submit_creates_a_pending_complaint_for_its_owner(tmp_path):
    store = tmp_path / "c.sqlite3"
    receipt = complaints.submit_complaint(store, **fields(staff_involved="Synthetic cashier"))
    assert receipt["status"] == "Pending Review"
    saved = complaints.get_student_complaint(store, receipt["reference"], student_id="student-a")
    assert saved["category"] == "Cafeteria" and saved["subcategory"] == "Food quality"
    assert saved["incident_date"] == date(2027, 2, 28) and saved["incident_time"] == time(13, 30)
    assert saved["submitted_at"] == NOW and saved["submitted_at"].utcoffset() is not None
    assert saved["staff_involved"] == "Synthetic cashier"
    assert saved["information_requests"] == [] and saved["resolution_response"] is None
    assert "notes" not in saved
    other = complaints.submit_complaint(store, **fields())["reference"]
    assert other != receipt["reference"]


def test_location_may_be_not_applicable_and_other_needs_detail(tmp_path):
    store = tmp_path / "c.sqlite3"
    ref = submit(store, category="Staff conduct", subcategory="Other",
                 other_detail="Synthetic: ignored a question", location=complaints.NOT_APPLICABLE)
    saved = complaints.get_student_complaint(store, ref, student_id="student-a")
    assert saved["location"] == "Not Applicable" and saved["other_detail"] == "Synthetic: ignored a question"


@pytest.mark.parametrize(("changes", "field"), [
    ({"category": "Parking"}, "category"),
    ({"subcategory": "Dirty bathrooms"}, "subcategory"),
    ({"subcategory": "Other", "other_detail": "  "}, "other_detail"),
    ({"location": " "}, "location"),
    ({"incident_date": "not a date"}, "incident_date"),
    ({"incident_date": date(2027, 3, 2)}, "incident_date"),
    ({"incident_date": date(2027, 3, 1), "incident_time": time(11, 0)}, "incident_time"),
    ({"incident_time": "25:00"}, "incident_time"),
    ({"description": ""}, "description"),
    ({"submitted_at": datetime(2027, 3, 1, 10, 0)}, "submitted_at"),
])
def test_invalid_complaints_are_rejected_and_not_saved(tmp_path, changes, field):
    store = tmp_path / "c.sqlite3"
    with pytest.raises(ValueError, match=field):
        complaints.submit_complaint(store, **fields(**changes))
    assert complaints.list_student_complaints(store, student_id="student-a") == []


def test_students_see_only_their_own_complaints(tmp_path):
    store = tmp_path / "c.sqlite3"
    ref = submit(store)
    assert complaints.get_student_complaint(store, ref, student_id="student-b") is None
    assert complaints.list_student_complaints(store, student_id="student-b") == []
    assert [c["reference"] for c in complaints.list_student_complaints(store, student_id="student-a")] == [ref]
    assert complaints.get_student_complaint(store, "unknown", student_id="student-a") is None


@pytest.mark.parametrize("role", ["student", "facilities", "finance", "technician"])
def test_only_the_facilities_head_handles_complaints(tmp_path, role):
    store = tmp_path / "c.sqlite3"
    ref = submit(store)
    actor = {"actor_role": role, "actor_id": "someone"}
    with pytest.raises(PermissionError):
        complaints.list_complaint_queue(store, actor_role=role)
    with pytest.raises(PermissionError):
        complaints.get_complaint(store, ref, actor_role=role)
    with pytest.raises(PermissionError):
        complaints.start_investigation(store, ref, at=later(1), **actor)
    with pytest.raises(PermissionError):
        complaints.add_investigation_note(store, ref, note="x", at=later(1), **actor)
    with pytest.raises(PermissionError):
        complaints.list_head_complaint_notifications(store, actor_role=role)
    assert complaints.get_student_complaint(store, ref, student_id="student-a")["status"] == "Pending Review"


def test_full_investigation_workflow(tmp_path):
    store = tmp_path / "c.sqlite3"
    older = submit(store, submitted_at=NOW - timedelta(hours=1))
    ref = submit(store)
    assert [c["reference"] for c in complaints.list_complaint_queue(store, actor_role="facilities_head")] == [older, ref]

    assert complaints.resolve_complaint(store, ref, response="Too early", at=later(1), **HEAD) is False
    assert complaints.start_investigation(store, ref, at=later(1), **HEAD) is True
    assert complaints.start_investigation(store, ref, at=later(2), **HEAD) is False
    assert complaints.add_investigation_note(store, ref, note="Synthetic private note", at=later(3), **HEAD)
    assert complaints.request_information(store, ref, question="Which counter?", at=later(4), **HEAD)
    assert complaints.request_information(store, ref, question="Second?", at=later(5), **HEAD) is False

    student_view = complaints.get_student_complaint(store, ref, student_id="student-a")
    assert student_view["status"] == "Awaiting Student Response"
    assert student_view["information_requests"][0]["question"] == "Which counter?"
    assert "Synthetic private note" not in repr(student_view)

    assert complaints.reply_to_information_request(store, ref, student_id="student-b", reply="x", at=later(6)) is False
    with pytest.raises(ValueError, match="reply"):
        complaints.reply_to_information_request(store, ref, student_id="student-a", reply=" ", at=later(6))
    assert complaints.reply_to_information_request(store, ref, student_id="student-a", reply="Counter 2",
                                                   at=later(7)) is True
    assert complaints.reply_to_information_request(store, ref, student_id="student-a", reply="Again",
                                                   at=later(8)) is False

    full = complaints.get_complaint(store, ref, actor_role="facilities_head")
    assert full["status"] == "Under Investigation"
    assert full["description"] == "Synthetic: the meal was served cold."
    assert full["information_requests"][0]["reply"] == "Counter 2"
    assert [n["note"] for n in full["notes"]] == ["Synthetic private note"]

    with pytest.raises(ValueError, match="response"):
        complaints.resolve_complaint(store, ref, response="  ", at=later(9), **HEAD)
    assert complaints.resolve_complaint(store, ref, response="Synthetic: staff retrained.", at=later(10), **HEAD)
    assert complaints.resolve_complaint(store, ref, response="Again", at=later(11), **HEAD) is False
    assert complaints.add_investigation_note(store, ref, note="late", at=later(12), **HEAD) is False

    resolved = complaints.get_student_complaint(store, ref, student_id="student-a")
    assert resolved["status"] == "Resolved"
    assert resolved["resolution_response"] == "Synthetic: staff retrained."
    assert resolved["resolved_at"] == later(10)
    assert ref not in [c["reference"] for c in complaints.list_complaint_queue(store, actor_role="facilities_head")]
    assert not hasattr(complaints, "reject_complaint")

    history = complaints.get_complaint_history(store, ref, actor_role="facilities_head")
    assert [(e["from_status"], e["to_status"]) for e in history] == [
        (None, "Pending Review"),
        ("Pending Review", "Under Investigation"),
        ("Under Investigation", "Under Investigation"),
        ("Under Investigation", "Awaiting Student Response"),
        ("Awaiting Student Response", "Under Investigation"),
        ("Under Investigation", "Resolved"),
    ]
    assert [e["actor_id"] for e in history] == ["student-a", "head-a", "head-a", "head-a", "student-a", "head-a"]
    assert all(e["at"].utcoffset() is not None for e in history)


def test_notifications_follow_the_workflow(tmp_path):
    store = tmp_path / "c.sqlite3"
    ref = submit(store)
    complaints.start_investigation(store, ref, at=later(1), **HEAD)
    complaints.request_information(store, ref, question="When?", at=later(2), **HEAD)
    complaints.reply_to_information_request(store, ref, student_id="student-a", reply="Noon", at=later(3))
    complaints.add_investigation_note(store, ref, note="Synthetic secret", at=later(4), **HEAD)
    complaints.resolve_complaint(store, ref, response="Done", at=later(5), **HEAD)

    student = complaints.list_student_complaint_notifications(store, student_id="student-a")
    assert [n["status"] for n in student] == ["Pending Review", "Awaiting Student Response", "Resolved"]
    assert all(n["reference"] == ref for n in student)
    assert "Synthetic secret" not in repr(student)
    assert complaints.list_student_complaint_notifications(store, student_id="student-b") == []

    head = complaints.list_head_complaint_notifications(store, actor_role="facilities_head")
    assert [n["event"] for n in head] == ["New complaint", "Student replied"]


def test_reply_is_only_possible_while_awaiting_a_response(tmp_path):
    store = tmp_path / "c.sqlite3"
    ref = submit(store)
    assert complaints.reply_to_information_request(store, ref, student_id="student-a", reply="x", at=later(1)) is False
    assert complaints.request_information(store, ref, question="Details?", at=later(2), **HEAD) is True
    assert complaints.get_complaint(store, ref, actor_role="facilities_head")["status"] == "Awaiting Student Response"


# CR-43: the Head still sees resolved complaints (Complaints §§7, 9).
def test_head_lists_resolved_complaints_newest_first(tmp_path):
    store = tmp_path / "c.sqlite3"
    first, second, still_open = submit(store), submit(store), submit(store)
    for minutes, ref in ((1, first), (5, second)):
        complaints.start_investigation(store, ref, at=later(minutes), **HEAD)
        complaints.resolve_complaint(store, ref, response=f"Synthetic response {ref}", at=later(minutes + 1), **HEAD)
    resolved = complaints.list_resolved_complaints(store, actor_role="facilities_head")
    assert [c["reference"] for c in resolved] == [second, first]
    assert resolved[0]["resolution_response"] == f"Synthetic response {second}"
    assert resolved[0]["resolved_at"] == later(6) and resolved[0]["student_id"] == "student-a"
    assert still_open not in [c["reference"] for c in resolved]
    for role in ("facilities", "student", "finance"):
        with pytest.raises(PermissionError):
            complaints.list_resolved_complaints(store, actor_role=role)
