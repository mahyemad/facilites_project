"""LK-T01 acceptance checks: the Locker Rental service (LK-R01 to LK-R08)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import lockers
import maintenance

CAIRO = ZoneInfo("Africa/Cairo")
NOW = datetime(2027, 3, 1, 10, 0, tzinfo=CAIRO)
STAFF = {"actor_role": "facilities", "actor_id": "reviewer-a"}
FINANCE = {"actor_role": "finance", "actor_id": "finance-a"}


def add(store, number="001", building="Engineering", floor="1"):
    return lockers.add_locker(store, building=building, floor=floor, locker_number=number, at=NOW, **STAFF)


def statuses(store, now=NOW):
    return {l["locker_id"]: l["availability_status"] for l in lockers.list_lockers(store, now=now)}


def test_inventory_lists_lockers_without_student_details(tmp_path):
    store = tmp_path / "l.sqlite3"
    second = add(store, "002")
    first = add(store, "001")
    other = add(store, "001", building="Science", floor="G")
    with pytest.raises(ValueError, match="locker_number"):
        add(store, "001")
    with pytest.raises(PermissionError):
        lockers.add_locker(store, building="X", floor="1", locker_number="9", at=NOW,
                           actor_role="student", actor_id="student-a")
    listed = lockers.list_lockers(store, now=NOW)
    assert [l["locker_id"] for l in listed] == [first, second, other]
    assert set(listed[0]) >= {"locker_id", "building", "floor", "locker_number", "availability_status"}
    assert all(l["availability_status"] == "Available" for l in listed)
    assert lockers.locker_exists(store, first) and not lockers.locker_exists(store, "nope")
    lockers.reserve_locker(store, first, student_id="student-a", reserved_at=NOW)
    assert "student-a" not in repr(lockers.list_lockers(store, now=NOW))


def test_reservation_holds_the_locker_for_24_hours_and_blocks_others(tmp_path):
    store = tmp_path / "l.sqlite3"
    locker = add(store)
    receipt = lockers.reserve_locker(store, locker, student_id="student-a", reserved_at=NOW)
    assert receipt["expires_at"] == NOW + timedelta(hours=24)
    assert lockers.reserve_locker(store, locker, student_id="student-b", reserved_at=NOW) is None
    assert lockers.reserve_locker(store, "unknown", student_id="student-b", reserved_at=NOW) is None
    assert statuses(store)[locker] == "Reserved"
    mine = lockers.get_student_locker_reservation(store, receipt["reference"], student_id="student-a", now=NOW)
    assert mine["status"] == "Active" and mine["locker_id"] == locker
    assert mine["payment_status"] is None and mine["key_status"] is None
    assert lockers.get_student_locker_reservation(store, receipt["reference"], student_id="student-b",
                                                  now=NOW) is None
    assert [n["message"] for n in lockers.list_student_locker_notifications(store, student_id="student-a")] == [
        "Locker reserved; pay before the deadline"]


def test_unpaid_reservation_expires_and_the_locker_is_released(tmp_path):
    store = tmp_path / "l.sqlite3"
    locker = add(store)
    ref = lockers.reserve_locker(store, locker, student_id="student-a", reserved_at=NOW)["reference"]
    almost = NOW + timedelta(hours=23, minutes=59)
    assert statuses(store, almost)[locker] == "Reserved"
    expired = NOW + timedelta(hours=24)
    assert statuses(store, expired)[locker] == "Available"
    seen = lockers.get_student_locker_reservation(store, ref, student_id="student-a", now=expired)
    assert seen["status"] == "Expired"
    assert lockers.reserve_locker(store, locker, student_id="student-b", reserved_at=expired) is not None


def test_only_finance_verifies_and_only_verified_payment_makes_the_locker_taken(tmp_path):
    store = tmp_path / "l.sqlite3"
    locker = add(store)
    ref = lockers.reserve_locker(store, locker, student_id="student-a", reserved_at=NOW)["reference"]
    for role in ("facilities", "student", "facilities_head"):
        with pytest.raises(PermissionError):
            lockers.verify_payment(store, ref, actor_role=role, actor_id="x", payment_reference="PAY-1",
                                   verified_at=NOW)
    with pytest.raises(ValueError, match="payment_reference"):
        lockers.verify_payment(store, ref, payment_reference=" ", verified_at=NOW, **FINANCE)

    pending = lockers.list_finance_reservations(store, actor_role="finance", now=NOW)
    assert [(r["reference"], r["student_id"], r["locker_id"]) for r in pending] == [(ref, "student-a", locker)]

    assert lockers.reject_payment(store, ref, payment_reference="PAY-0", note="Synthetic: wrong amount",
                                  at=NOW + timedelta(hours=1), **FINANCE) is True
    assert statuses(store)[locker] == "Reserved"
    seen = lockers.get_student_locker_reservation(store, ref, student_id="student-a", now=NOW)
    assert seen["payment_status"] == "Rejected / Not Matched"

    assert lockers.verify_payment(store, ref, payment_reference="PAY-1", verified_at=NOW + timedelta(hours=2),
                                  **FINANCE) == "Verified"
    assert lockers.verify_payment(store, "unknown", payment_reference="PAY-1", verified_at=NOW, **FINANCE) is None
    after_deadline = NOW + timedelta(days=3)
    assert statuses(store, after_deadline)[locker] == "Taken"
    seen = lockers.get_student_locker_reservation(store, ref, student_id="student-a", now=after_deadline)
    assert seen["status"] == "Paid" and seen["payment_status"] == "Verified" and seen["key_status"] == "Not Collected"
    messages = [n["message"] for n in lockers.list_student_locker_notifications(store, student_id="student-a")]
    assert messages[-1] == "Payment confirmed; collect your key from Facilities"


def test_late_payment_is_flagged_not_allocated(tmp_path):
    store = tmp_path / "l.sqlite3"
    locker = add(store)
    ref = lockers.reserve_locker(store, locker, student_id="student-a", reserved_at=NOW)["reference"]
    late = NOW + timedelta(hours=25)
    assert lockers.verify_payment(store, ref, payment_reference="PAY-9", verified_at=late, **FINANCE) == "Flagged"
    assert statuses(store, late)[locker] == "Available"
    admin = lockers.list_locker_admin(store, actor_role="facilities", now=late)
    assert [(p["reference"], p["payment_reference"]) for p in admin["flagged_payments"]] == [(ref, "PAY-9")]


def test_key_handover_return_and_loss(tmp_path):
    store = tmp_path / "l.sqlite3"
    first, second = add(store, "001"), add(store, "002")
    rentals = []
    for locker, student in ((first, "student-a"), (second, "student-b")):
        ref = lockers.reserve_locker(store, locker, student_id=student, reserved_at=NOW)["reference"]
        lockers.verify_payment(store, ref, payment_reference=f"PAY-{student}", verified_at=NOW, **FINANCE)
        rentals.append(next(r for r in lockers.list_locker_admin(store, actor_role="facilities", now=NOW)["lockers"]
                            if r["locker_id"] == locker)["rental_id"])

    with pytest.raises(PermissionError):
        lockers.record_key_handover(store, rentals[0], at=NOW, **FINANCE)
    assert lockers.record_key_return(store, rentals[0], at=NOW, **STAFF) is False  # key not collected yet
    assert lockers.record_key_handover(store, rentals[0], at=NOW, **STAFF) is True
    assert lockers.record_key_handover(store, rentals[0], at=NOW, **STAFF) is False
    assert lockers.record_key_return(store, rentals[0], at=NOW + timedelta(days=90), **STAFF) is True
    assert statuses(store)[first] == "Available"

    lockers.record_key_handover(store, rentals[1], at=NOW, **STAFF)
    assert lockers.record_key_lost(store, rentals[1], at=NOW, **STAFF) is True
    reservation = lockers.list_student_locker_reservations(store, student_id="student-b", now=NOW)[0]
    assert reservation["key_status"] == "Lost / Replacement Needed"
    assert lockers.record_key_return(store, rentals[1], at=NOW, damaged=True, **STAFF) is True
    assert statuses(store)[second] == "Under Maintenance"

    history = lockers.get_locker_history(store, first, actor_role="facilities")
    actions = [e["action"] for e in history]
    assert actions == ["Locker added", "Reserved", "Payment verified", "Key collected", "Key returned"]
    assert all(e["at"].utcoffset() is not None for e in history)


def test_maintenance_blocks_and_releases_lockers(tmp_path):
    store = tmp_path / "l.sqlite3"
    locker = add(store)
    assert lockers.set_locker_under_maintenance(store, locker, at=NOW, **STAFF) is True
    assert lockers.reserve_locker(store, locker, student_id="student-a", reserved_at=NOW) is None

    report = maintenance.submit_maintenance_report(
        store, reporter_id="student-a", submitted_at=NOW, building="Engineering Building", floor="Ground",
        room="Corridor", category="Lockers", description="Synthetic: door hinge broken", asset_id=locker)
    issue = maintenance.create_issue(store, report["reference"], at=NOW, priority="Medium", **STAFF)
    assert lockers.return_locker_to_service(store, locker, at=NOW, **STAFF) is False
    maintenance.assign_issue(store, issue, at=NOW, contractor_name="Synthetic Contractor", **STAFF)
    [task] = [t for t in maintenance.list_open_issues(store, actor_role="facilities") if t["issue_id"] == issue]
    maintenance.complete_task(store, task["task_id"], at=NOW, note="Hinge replaced", **STAFF)
    maintenance.verify_issue(store, issue, at=NOW, approved=True, **STAFF)
    assert lockers.return_locker_to_service(store, locker, at=NOW, **STAFF) is True
    assert statuses(store)[locker] == "Available"
    assert lockers.return_locker_to_service(store, locker, at=NOW, **STAFF) is False


# CR-44: Facilities updates and deactivates lockers (Lockers §5).
def test_facilities_update_and_deactivate_lockers(tmp_path):
    store = tmp_path / "l.sqlite3"
    locker, other = add(store, "001"), add(store, "002")
    assert lockers.update_locker(store, locker, building="Science", floor="G", locker_number="010", at=NOW, **STAFF)
    moved = {l["locker_id"]: l for l in lockers.list_lockers(store, now=NOW)}[locker]
    assert (moved["building"], moved["floor"], moved["locker_number"]) == ("Science", "G", "010")
    with pytest.raises(ValueError, match="locker_number"):
        lockers.update_locker(store, other, building="Science", floor="G", locker_number="010", at=NOW, **STAFF)
    with pytest.raises(PermissionError):
        lockers.deactivate_locker(store, locker, at=NOW, actor_role="student", actor_id="student-a")

    assert lockers.deactivate_locker(store, locker, at=NOW, **STAFF) is True
    assert lockers.deactivate_locker(store, locker, at=NOW, **STAFF) is False
    assert locker not in statuses(store) and not lockers.locker_exists(store, locker)
    assert lockers.reserve_locker(store, locker, student_id="student-a", reserved_at=NOW) is None
    admin = lockers.list_locker_admin(store, actor_role="facilities", now=NOW)
    assert [l["locker_id"] for l in admin["deactivated"]] == [locker]
    assert locker not in [l["locker_id"] for l in admin["lockers"]]
    with pytest.raises(ValueError, match="asset_id"):
        maintenance.submit_maintenance_report(
            store, reporter_id="student-a", submitted_at=NOW, building="Engineering Building", floor="First",
            room="F12", category="Lockers", description="Synthetic: door stuck", asset_id=locker)

    # §5 lists create, update, and deactivate only, so there is no reactivation (CR-44).
    assert not hasattr(lockers, "reactivate_locker")
    actions = [h["action"] for h in lockers.get_locker_history(store, locker, actor_role="facilities")]
    assert actions == ["Locker added", "Locker updated", "Locker deactivated"]


def test_reserved_or_taken_lockers_cannot_be_changed(tmp_path):
    store = tmp_path / "l.sqlite3"
    locker = add(store)
    lockers.reserve_locker(store, locker, student_id="student-a", reserved_at=NOW)
    assert lockers.deactivate_locker(store, locker, at=NOW, **STAFF) is False
    assert lockers.update_locker(store, locker, building="X", floor="1", locker_number="9", at=NOW, **STAFF) is False
    assert lockers.deactivate_locker(store, "unknown", at=NOW, **STAFF) is False
    assert statuses(store)[locker] == "Reserved"
