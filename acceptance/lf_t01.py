"""LF-T01 acceptance checks: the Lost & Found service (LF-R01 to LF-R08)."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import lost_found

CAIRO = ZoneInfo("Africa/Cairo")
NOW = datetime(2027, 3, 1, 10, 0, tzinfo=CAIRO)
STAFF = {"actor_role": "facilities", "actor_id": "reviewer-a"}


def lost(store, **changes):
    values = {"student_id": "student-a", "submitted_at": NOW, "category": "Wallet", "item_name": "Brown wallet",
              "description": "Synthetic: brown leather, two cards", "date_lost": date(2027, 2, 28),
              "location": "Library, first floor"}
    values.update(changes)
    return lost_found.submit_lost_report(store, **values)


def found(store, **changes):
    values = {"student_id": "student-b", "submitted_at": NOW, "category": "Wallet", "item_name": "Wallet",
              "description": "Synthetic: brown wallet", "date_found": date(2027, 3, 1),
              "location": "Library entrance", "disposition": "handed_over"}
    values.update(changes)
    return lost_found.submit_found_report(store, **values)


def later(minutes):
    return NOW + timedelta(minutes=minutes)


def test_lost_report_starts_pending_and_allows_unknown_location(tmp_path):
    store = tmp_path / "lf.sqlite3"
    receipt = lost(store, location=lost_found.UNKNOWN_LOCATION)
    assert receipt["status"] == "Pending Review"
    report = lost_found.get_student_report(store, receipt["reference"], student_id="student-a")
    assert report["kind"] == "Lost" and report["location"] == "Unknown"
    assert report["date_lost"] == date(2027, 2, 28) and report["submitted_at"] == NOW


@pytest.mark.parametrize(("disposition", "status"), [
    ("handed_over", "Pending Review"), ("will_hand_over", "Awaiting Handover"), ("left_in_place", "Needs Retrieval"),
])
def test_found_report_status_follows_disposition(tmp_path, disposition, status):
    store = tmp_path / "lf.sqlite3"
    receipt = found(store, disposition=disposition)
    assert receipt["status"] == status
    assert lost_found.get_student_report(store, receipt["reference"], student_id="student-b")["kind"] == "Found"


@pytest.mark.parametrize(("changes", "field"), [
    ({"category": "Spaceship"}, "category"),
    ({"item_name": " "}, "item_name"),
    ({"description": ""}, "description"),
    ({"date_lost": date(2027, 3, 2)}, "date_lost"),
    ({"date_lost": "yesterday"}, "date_lost"),
    ({"location": ""}, "location"),
    ({"submitted_at": datetime(2027, 3, 1, 10, 0)}, "submitted_at"),
])
def test_invalid_lost_reports_are_rejected(tmp_path, changes, field):
    store = tmp_path / "lf.sqlite3"
    with pytest.raises(ValueError, match=field):
        lost(store, **changes)
    assert lost_found.list_student_reports(store, student_id="student-a") == []


@pytest.mark.parametrize(("changes", "field"), [
    ({"disposition": "kept_it"}, "disposition"),
    ({"date_found": date(2027, 3, 2)}, "date_found"),
    ({"location": "  "}, "location"),
])
def test_invalid_found_reports_are_rejected(tmp_path, changes, field):
    with pytest.raises(ValueError, match=field):
        found(tmp_path / "lf.sqlite3", **changes)


def test_students_see_only_their_own_reports_and_never_the_finder(tmp_path):
    store = tmp_path / "lf.sqlite3"
    lost_ref = lost(store)["reference"]
    found_ref = found(store)["reference"]
    assert [r["reference"] for r in lost_found.list_student_reports(store, student_id="student-a")] == [lost_ref]
    assert lost_found.get_student_report(store, found_ref, student_id="student-a") is None
    assert lost_found.get_student_report(store, lost_ref, student_id="student-b") is None
    lost_found.confirm_found_custody(store, found_ref, at=later(1), **STAFF)
    lost_found.match_reports(store, lost_ref, found_ref, at=later(2), **STAFF)
    owner_view = lost_found.get_student_report(store, lost_ref, student_id="student-a")
    assert "student-b" not in repr(owner_view) and found_ref not in repr(owner_view)


@pytest.mark.parametrize("role", ["student", "finance", "facilities_head"])
def test_only_facilities_manages_reports(tmp_path, role):
    store = tmp_path / "lf.sqlite3"
    ref = lost(store)["reference"]
    with pytest.raises(PermissionError):
        lost_found.list_lost_queue(store, actor_role=role)
    with pytest.raises(PermissionError):
        lost_found.mark_not_yet_found(store, ref, actor_role=role, actor_id="x", at=NOW)
    assert lost_found.get_student_report(store, ref, student_id="student-a")["status"] == "Pending Review"


def test_match_requires_custody_then_owner_is_notified_and_collects(tmp_path):
    store = tmp_path / "lf.sqlite3"
    lost_ref = lost(store)["reference"]
    found_ref = found(store, disposition="left_in_place")["reference"]
    assert [r["reference"] for r in lost_found.list_lost_queue(store, actor_role="facilities")] == [lost_ref]
    assert [r["reference"] for r in lost_found.list_found_queue(store, actor_role="facilities")] == [found_ref]
    assert lost_found.list_found_queue(store, actor_role="facilities")[0]["finder_id"] == "student-b"

    assert lost_found.mark_not_yet_found(store, lost_ref, at=later(1), note="Checked shelf", **STAFF) is True
    assert lost_found.mark_not_yet_found(store, lost_ref, at=later(2), **STAFF) is False
    assert lost_found.match_reports(store, lost_ref, found_ref, at=later(3), **STAFF) is False  # not in custody
    assert lost_found.record_collection(store, lost_ref, collected_at=later(3), **STAFF) is False
    assert lost_found.list_student_lf_notifications(store, student_id="student-a") == []

    assert lost_found.confirm_found_custody(store, found_ref, at=later(4), note="Retrieved", **STAFF) is True
    assert lost_found.confirm_found_custody(store, found_ref, at=later(5), **STAFF) is False
    assert lost_found.match_reports(store, lost_ref, found_ref, at=later(6), note="Cards match", **STAFF) is True
    assert lost_found.get_student_report(store, lost_ref, student_id="student-a")["status"] == "Ready for Collection"
    [note] = lost_found.list_student_lf_notifications(store, student_id="student-a")
    assert note["reference"] == lost_ref and note["status"] == "Ready for Collection"
    assert "Facilities office" in note["message"] and lost_ref in note["message"]
    assert lost_found.list_student_lf_notifications(store, student_id="student-b") == []

    assert lost_found.record_collection(store, lost_ref, collected_at=later(60), note="ID checked", **STAFF) is True
    collected = lost_found.get_student_report(store, lost_ref, student_id="student-a")
    assert collected["status"] == "Collected" and collected["collected_at"] == later(60)
    assert lost_found.list_lost_queue(store, actor_role="facilities") == []
    assert lost_found.list_found_queue(store, actor_role="facilities") == []

    history = lost_found.get_report_history(store, lost_ref, actor_role="facilities")
    assert [(e["from_status"], e["to_status"]) for e in history] == [
        (None, "Pending Review"), ("Pending Review", "Not Yet Found"),
        ("Not Yet Found", "Ready for Collection"), ("Ready for Collection", "Collected")]
    assert history[1]["note"] == "Checked shelf" and history[1]["actor_id"] == "reviewer-a"


def test_found_reports_can_be_closed_with_a_reason(tmp_path):
    store = tmp_path / "lf.sqlite3"
    ref = found(store, disposition="will_hand_over")["reference"]
    with pytest.raises(ValueError, match="reason"):
        lost_found.close_found_report(store, ref, at=NOW, reason=" ", **STAFF)
    assert lost_found.close_found_report(store, ref, at=NOW, reason="Finder never delivered", **STAFF) is True
    assert lost_found.close_found_report(store, ref, at=NOW, reason="Again", **STAFF) is False
    history = lost_found.get_report_history(store, ref, actor_role="facilities")
    assert history[-1]["to_status"] == "Closed" and history[-1]["note"] == "Finder never delivered"


def test_staff_are_alerted_with_retrieval_first(tmp_path):
    store = tmp_path / "lf.sqlite3"
    lost(store)
    found(store, disposition="left_in_place")
    alerts = lost_found.list_staff_lf_notifications(store, actor_role="facilities")
    assert [a["message"] for a in alerts] == ["Found item needs retrieval", "New lost report"]
    assert alerts[0]["location"] == "Library entrance"
