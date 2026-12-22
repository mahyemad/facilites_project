"""MT-T01 acceptance checks: the Maintenance service (MT-R01 to MT-R08)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import lockers
import maintenance

CAIRO = ZoneInfo("Africa/Cairo")
NOW = datetime(2027, 3, 1, 10, 0, tzinfo=CAIRO)
STAFF = {"actor_role": "facilities", "actor_id": "reviewer-a"}
TECH_A = {"actor_role": "technician", "actor_id": "technician-a"}
TECH_B = {"actor_role": "technician", "actor_id": "technician-b"}


def report(store, reporter="student-a", **changes):
    values = {"reporter_id": reporter, "submitted_at": NOW, "building": "Engineering Building", "floor": "First",
              "room": "F12", "category": "Electrical issues", "description": "Synthetic: lights flicker"}
    values.update(changes)
    return maintenance.submit_maintenance_report(store, **values)["reference"]


def later(minutes):
    return NOW + timedelta(minutes=minutes)


def mine(store, ref, reporter="student-a"):
    return maintenance.get_student_maintenance_report(store, ref, reporter_id=reporter)


def test_report_starts_pending_and_reporters_cannot_set_priority(tmp_path):
    store = tmp_path / "m.sqlite3"
    ref = report(store)
    saved = mine(store, ref)
    assert saved["status"] == "Pending Review" and saved["submitted_at"] == NOW
    assert (saved["building"], saved["floor"], saved["room"]) == ("Engineering Building", "First", "F12")
    assert "priority" not in saved
    with pytest.raises(TypeError):
        maintenance.submit_maintenance_report(
            store, reporter_id="student-a", submitted_at=NOW, building="Engineering Building", floor="First",
            room="F12", category="Electrical issues", description="x", priority="Emergency")
    assert len(maintenance.CATEGORIES) == 8


def test_reporters_type_any_location(tmp_path):
    # CR-51: the campus locations are not known yet, so reporters type the building, floor, and room or
    # area instead of choosing from a list. The floor may be left blank (for example, outdoor areas).
    store = tmp_path / "m.sqlite3"
    assert not hasattr(maintenance, "LOCATIONS")
    report(store, building="  Main Building ", floor="", room="Courtyard")
    report(store, building="NTI", floor="Roof", room="Z99")
    saved = [(r["building"], r["floor"], r["room"])
             for r in maintenance.list_student_maintenance_reports(store, reporter_id="student-a")]
    assert sorted(saved) == [("Main Building", "", "Courtyard"), ("NTI", "Roof", "Z99")]


@pytest.mark.parametrize(("changes", "field"), [
    ({"building": "  "}, "building"),
    ({"room": ""}, "room"),
    ({"category": "Gardening"}, "category"),
    ({"description": "  "}, "description"),
    ({"category": "Lockers"}, "asset_id"),
    ({"category": "Lockers", "asset_id": "no-such-locker"}, "asset_id"),
    ({"submitted_at": datetime(2027, 3, 1, 10, 0)}, "submitted_at"),
])
def test_invalid_reports_are_rejected(tmp_path, changes, field):
    store = tmp_path / "m.sqlite3"
    with pytest.raises(ValueError, match=field):
        report(store, **changes)
    assert maintenance.list_student_maintenance_reports(store, reporter_id="student-a") == []


def test_locker_reports_link_to_an_existing_locker(tmp_path):
    store = tmp_path / "m.sqlite3"
    locker = lockers.add_locker(store, building="Engineering", floor="1", locker_number="001", at=NOW, **STAFF)
    ref = report(store, category="Lockers", asset_id=locker, description="Synthetic: lock jammed")
    assert mine(store, ref)["asset_id"] == locker
    assert maintenance.has_open_locker_issue(store, locker) is False
    maintenance.create_issue(store, ref, at=later(1), priority="Low", **STAFF)
    assert maintenance.has_open_locker_issue(store, locker) is True


def test_reporters_see_only_their_own_reports(tmp_path):
    store = tmp_path / "m.sqlite3"
    ref = report(store)
    assert mine(store, ref, "student-b") is None
    assert maintenance.list_student_maintenance_reports(store, reporter_id="student-b") == []


@pytest.mark.parametrize("role", ["student", "technician", "finance", "facilities_head"])
def test_only_facilities_triages_assigns_and_verifies(tmp_path, role):
    store = tmp_path / "m.sqlite3"
    ref = report(store)
    actor = {"actor_role": role, "actor_id": "x"}
    with pytest.raises(PermissionError):
        maintenance.list_maintenance_queue(store, actor_role=role)
    with pytest.raises(PermissionError):
        maintenance.create_issue(store, ref, at=NOW, priority="High", **actor)
    issue = maintenance.create_issue(store, ref, at=NOW, priority="High", **STAFF)
    with pytest.raises(PermissionError):
        maintenance.assign_issue(store, issue, at=NOW, technician_id="technician-a", **actor)
    with pytest.raises(PermissionError):
        maintenance.verify_issue(store, issue, at=NOW, approved=True, **actor)


def test_rejection_needs_a_reason_that_reporters_do_not_see(tmp_path):
    store = tmp_path / "m.sqlite3"
    ref = report(store)
    with pytest.raises(ValueError, match="reason"):
        maintenance.reject_maintenance_report(store, ref, at=NOW, reason="", **STAFF)
    assert maintenance.reject_maintenance_report(store, ref, at=NOW, reason="Synthetic: test report", **STAFF)
    assert maintenance.reject_maintenance_report(store, ref, at=NOW, reason="Again", **STAFF) is False
    seen = mine(store, ref)
    assert seen["status"] == "Rejected" and "Synthetic: test report" not in repr(seen)
    with pytest.raises(ValueError, match="priority"):
        maintenance.create_issue(store, report(store), at=NOW, priority="Whenever", **STAFF)


def test_full_repair_workflow_with_duplicate_reports(tmp_path):
    store = tmp_path / "m.sqlite3"
    first = report(store, "student-a")
    duplicate = report(store, "student-b", description="Synthetic: lamp buzzing")
    queue = maintenance.list_maintenance_queue(store, actor_role="facilities")
    assert [r["reference"] for r in queue] == [first, duplicate]

    issue = maintenance.create_issue(store, first, at=later(1), priority="High", **STAFF)
    assert maintenance.create_issue(store, first, at=later(1), priority="High", **STAFF) is None
    assert maintenance.link_report_to_issue(store, duplicate, issue, at=later(2), **STAFF) is True
    assert maintenance.link_report_to_issue(store, duplicate, issue, at=later(2), **STAFF) is False
    assert maintenance.list_maintenance_queue(store, actor_role="facilities") == []

    with pytest.raises(ValueError, match="technician_id"):
        maintenance.assign_issue(store, issue, at=later(3), technician_id="nobody", **STAFF)
    with pytest.raises(ValueError, match="assignee"):
        maintenance.assign_issue(store, issue, at=later(3), **STAFF)
    assert maintenance.assign_issue(store, issue, at=later(3), technician_id="technician-a", **STAFF) is True
    assert mine(store, first)["status"] == "Assigned" and mine(store, duplicate, "student-b")["status"] == "Assigned"

    assert maintenance.list_technician_tasks(store, actor_role="technician", technician_id="technician-b") == []
    [task] = maintenance.list_technician_tasks(store, actor_role="technician", technician_id="technician-a")
    assert task["priority"] == "High" and task["room"] == "F12"
    assert "student-a" not in repr(task) and "student-b" not in repr(task)
    with pytest.raises(PermissionError):
        maintenance.list_technician_tasks(store, actor_role="student", technician_id="technician-a")

    assert maintenance.add_task_update(store, task["task_id"], at=later(4), note="Wrong tech", **TECH_B) is False
    assert maintenance.add_task_update(store, task["task_id"], at=later(5), note="Replacing ballast", **TECH_A)
    assert mine(store, first)["status"] == "In Progress"
    assert maintenance.complete_task(store, task["task_id"], at=later(6), note="Done", **TECH_A) is True
    assert mine(store, duplicate, "student-b")["status"] == "Awaiting Verification"
    with pytest.raises(PermissionError):
        maintenance.verify_issue(store, issue, at=later(7), approved=True, **TECH_A)

    with pytest.raises(ValueError, match="reason"):
        maintenance.verify_issue(store, issue, at=later(7), approved=False, **STAFF)
    assert maintenance.verify_issue(store, issue, at=later(7), approved=False, reason="Still flickers", **STAFF)
    assert mine(store, first)["status"] == "In Progress"
    assert maintenance.complete_task(store, task["task_id"], at=later(8), note="Fixed wiring", **TECH_A)
    assert maintenance.verify_issue(store, issue, at=later(9), approved=True, **STAFF) is True
    assert maintenance.verify_issue(store, issue, at=later(9), approved=True, **STAFF) is False
    assert mine(store, first)["status"] == "Resolved" and mine(store, duplicate, "student-b")["status"] == "Resolved"
    assert maintenance.list_technician_tasks(store, actor_role="technician", technician_id="technician-a") == []
    assert maintenance.add_task_update(store, task["task_id"], at=later(10), note="late", **TECH_A) is False

    for reporter, ref in (("student-a", first), ("student-b", duplicate)):
        notes = maintenance.list_student_maintenance_notifications(store, reporter_id=reporter)
        assert [n["status"] for n in notes] == [
            "Assigned", "In Progress", "Awaiting Verification", "In Progress", "Awaiting Verification", "Resolved"]
        assert all(n["reference"] == ref for n in notes)
        assert "Replacing ballast" not in repr(notes) and "Still flickers" not in repr(notes)
    assert "student-b" not in repr(maintenance.list_student_maintenance_notifications(store, reporter_id="student-a"))

    tech_notes = maintenance.list_technician_notifications(store, actor_role="technician",
                                                            technician_id="technician-a")
    assert [n["message"] for n in tech_notes] == ["Task assigned", "Rework requested"]

    history = maintenance.get_issue_history(store, issue, actor_role="facilities")
    assert [(e["from_status"], e["to_status"]) for e in history] == [
        (None, "Pending Review"), ("Pending Review", "Assigned"), ("Assigned", "In Progress"),
        ("In Progress", "Awaiting Verification"), ("Awaiting Verification", "In Progress"),
        ("In Progress", "Awaiting Verification"), ("Awaiting Verification", "Resolved")]
    assert history[4]["note"] == "Still flickers" and history[4]["actor_id"] == "reviewer-a"


def test_contractor_work_is_recorded_by_facilities_and_issues_can_be_reassigned(tmp_path):
    store = tmp_path / "m.sqlite3"
    issue = maintenance.create_issue(store, report(store), at=NOW, priority="Emergency", **STAFF)
    assert maintenance.assign_issue(store, issue, at=later(1), contractor_name="Synthetic Cooling Co", **STAFF)
    [open_issue] = maintenance.list_open_issues(store, actor_role="facilities")
    assert open_issue["assignee"] == "Synthetic Cooling Co" and open_issue["assignee_type"] == "contractor"
    assert open_issue["report_count"] == 1
    task_id = open_issue["task_id"]
    assert maintenance.add_task_update(store, task_id, at=later(2), note="Visited", **TECH_A) is False
    assert maintenance.add_task_update(store, task_id, at=later(2), note="Contractor visited", **STAFF) is True

    assert maintenance.assign_issue(store, issue, at=later(3), technician_id="technician-b", **STAFF) is True
    [reassigned] = maintenance.list_open_issues(store, actor_role="facilities")
    assert reassigned["assignee"] == "technician-b" and reassigned["task_id"] != task_id
    assert maintenance.add_task_update(store, task_id, at=later(4), note="old task", **STAFF) is False
    [task] = maintenance.list_technician_tasks(store, actor_role="technician", technician_id="technician-b")
    assert task["task_id"] == reassigned["task_id"]


# CR-42: university staff report problems too (Maintenance §§2, 10).
@pytest.mark.parametrize("reporter", ["reviewer-a", "head-a", "finance-a", "technician-a"])
def test_staff_accounts_report_problems_and_see_only_their_own(tmp_path, reporter):
    store = tmp_path / "m.sqlite3"
    ref = report(store, reporter=reporter)
    other = report(store)
    assert mine(store, ref, reporter)["status"] == "Pending Review"
    assert [r["reference"] for r in maintenance.list_student_maintenance_reports(store, reporter_id=reporter)] == [ref]
    assert mine(store, other, reporter) is None
    assert ref in [r["reference"] for r in maintenance.list_maintenance_queue(store, actor_role="facilities")]


def test_technician_report_updates_and_task_alerts_stay_apart(tmp_path):
    store = tmp_path / "m.sqlite3"
    own = report(store, reporter="technician-a")
    issue = maintenance.create_issue(store, own, at=later(1), priority="Medium", **STAFF)
    assert maintenance.assign_issue(store, issue, at=later(2), technician_id="technician-a", **STAFF)
    reporter_updates = maintenance.list_student_maintenance_notifications(store, reporter_id="technician-a")
    assert [n["reference"] for n in reporter_updates] == [own]
    assert [n["message"] for n in reporter_updates] == ["Report is now Assigned"]
    tasks = maintenance.list_technician_notifications(store, actor_role="technician", technician_id="technician-a")
    assert [n["message"] for n in tasks] == ["Task assigned"]
