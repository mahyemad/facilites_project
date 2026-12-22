"""GC-T01 acceptance checks: the Golf Cart Transportation service (GC-R01 to GC-R08)."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

import golf_cart

CAIRO = ZoneInfo("Africa/Cairo")
NOW = datetime(2027, 3, 1, 8, 0, tzinfo=CAIRO)  # a Monday
DAY = date(2027, 3, 2)
STAFF = {"actor_role": "facilities", "actor_id": "reviewer-a"}
A, B, C = golf_cart.CAMPUS_POINTS[:3]


def leg(pickup=A, destination=B, at="09:00"):
    return {"pickup": pickup, "destination": destination, "pickup_time": at}


def single(store, **changes):
    values = {"student_id": "student-a", "submitted_at": NOW, "request_type": "single",
              "reason": "Synthetic: injured ankle", "legs": [leg()], "trip_date": DAY}
    values.update(changes)
    return golf_cart.submit_transport_request(store, **values)


def trips(store, ref, student="student-a"):
    return golf_cart.get_student_transport_request(store, ref, student_id=student)["trips"]


def test_single_request_creates_one_pending_trip(tmp_path):
    store = tmp_path / "g.sqlite3"
    receipt = single(store)
    assert receipt["status"] == "Pending Review" and receipt["trip_count"] == 1
    request = golf_cart.get_student_transport_request(store, receipt["reference"], student_id="student-a")
    assert request["request_type"] == "single" and request["reason"] == "Synthetic: injured ankle"
    assert request["submitted_at"] == NOW
    [trip] = request["trips"]
    assert (trip["trip_date"], trip["pickup"], trip["destination"]) == (DAY, A, B)
    assert trip["requested_time"] == time(9, 0) and trip["confirmed_time"] is None
    assert trip["status"] == "Pending Review"


def test_multiple_and_recurring_requests_create_separate_trips(tmp_path):
    store = tmp_path / "g.sqlite3"
    multi = golf_cart.submit_transport_request(
        store, student_id="student-a", submitted_at=NOW, request_type="multiple", reason="Lectures",
        legs=[leg(A, B, "09:00"), leg(B, C, "12:00"), leg(C, A, "16:00")], trip_date=DAY)
    assert multi["trip_count"] == 3
    recurring = golf_cart.submit_transport_request(
        store, student_id="student-a", submitted_at=NOW, request_type="recurring", reason="Weekly lab",
        legs=[leg(A, C, "10:00")], start_date=date(2027, 3, 1), end_date=date(2027, 3, 14),
        weekdays=[0, 2])
    # Monday 1 March 10:00 is still after 08:00 submission; then Wed 3, Mon 8, Wed 10.
    dates = [t["trip_date"] for t in trips(store, recurring["reference"])]
    assert dates == [date(2027, 3, 1), date(2027, 3, 3), date(2027, 3, 8), date(2027, 3, 10)]
    assert recurring["trip_count"] == 4
    request = golf_cart.get_student_transport_request(store, recurring["reference"], student_id="student-a")
    assert request["weekdays"] == [0, 2] and request["end_date"] == date(2027, 3, 14)


@pytest.mark.parametrize(("changes", "field"), [
    ({"request_type": "taxi"}, "request_type"),
    ({"reason": " "}, "reason"),
    ({"legs": []}, "legs"),
    ({"legs": [leg(), leg(B, C, "10:00")]}, "legs"),
    ({"legs": [leg(pickup="Moon base")]}, "pickup"),
    ({"legs": [leg(destination="Moon base")]}, "destination"),
    ({"legs": [leg(A, A)]}, "destination"),
    ({"legs": [leg(at="nine")]}, "pickup_time"),
    ({"trip_date": None}, "trip_date"),
    ({"trip_date": date(2027, 2, 28)}, "trip_date"),
    ({"trip_date": date(2027, 3, 1), "legs": [leg(at="07:00")]}, "pickup_time"),
    ({"submitted_at": datetime(2027, 3, 1, 8, 0)}, "submitted_at"),
])
def test_invalid_single_requests_are_rejected(tmp_path, changes, field):
    store = tmp_path / "g.sqlite3"
    with pytest.raises(ValueError, match=field):
        single(store, **changes)
    assert golf_cart.list_student_transport_requests(store, student_id="student-a") == []


@pytest.mark.parametrize(("changes", "field"), [
    ({"legs": [leg(A, B, "12:00"), leg(B, C, "09:00")]}, "pickup_time"),
    ({"legs": [leg()]}, "legs"),
])
def test_invalid_multiple_requests_are_rejected(tmp_path, changes, field):
    with pytest.raises(ValueError, match=field):
        single(tmp_path / "g.sqlite3", request_type="multiple", **changes)


@pytest.mark.parametrize(("changes", "field"), [
    ({"start_date": None}, "start_date"),
    ({"start_date": date(2027, 2, 1)}, "start_date"),
    ({"end_date": date(2027, 2, 27)}, "end_date"),
    ({"end_date": date(2027, 3, 1) + timedelta(days=golf_cart.MAX_RECURRING_DAYS + 1)}, "end_date"),
    ({"weekdays": []}, "weekdays"),
    ({"weekdays": [7]}, "weekdays"),
    ({"start_date": date(2027, 3, 2), "end_date": date(2027, 3, 2), "weekdays": [0]}, "weekdays"),
])
def test_invalid_recurring_requests_are_rejected(tmp_path, changes, field):
    values = {"student_id": "student-a", "submitted_at": NOW, "request_type": "recurring", "reason": "Lab",
              "legs": [leg()], "start_date": date(2027, 3, 1), "end_date": date(2027, 3, 14), "weekdays": [0]}
    values.update(changes)
    with pytest.raises(ValueError, match=field):
        golf_cart.submit_transport_request(tmp_path / "g.sqlite3", **values)


def test_students_see_only_their_own_requests(tmp_path):
    store = tmp_path / "g.sqlite3"
    ref = single(store)["reference"]
    assert golf_cart.get_student_transport_request(store, ref, student_id="student-b") is None
    assert golf_cart.list_student_transport_requests(store, student_id="student-b") == []
    trip_id = trips(store, ref)[0]["trip_id"]
    assert golf_cart.cancel_transport_trip(store, trip_id, student_id="student-b", cancelled_at=NOW) is False
    assert trips(store, ref)[0]["status"] == "Pending Review"


@pytest.mark.parametrize("role", ["student", "facilities_head", "finance"])
def test_only_facilities_reviews_requests(tmp_path, role):
    store = tmp_path / "g.sqlite3"
    ref = single(store)["reference"]
    with pytest.raises(PermissionError):
        golf_cart.list_transport_queue(store, actor_role=role)
    with pytest.raises(PermissionError):
        golf_cart.approve_transport_request(store, ref, actor_role=role, actor_id="x", decided_at=NOW)
    assert trips(store, ref)[0]["status"] == "Pending Review"


def test_approval_confirms_or_adjusts_times_and_declines_hide_reasons(tmp_path):
    store = tmp_path / "g.sqlite3"
    ref = golf_cart.submit_transport_request(
        store, student_id="student-a", submitted_at=NOW, request_type="multiple", reason="Lectures",
        legs=[leg(A, B, "09:00"), leg(B, C, "12:00")], trip_date=DAY)["reference"]
    declined = single(store)["reference"]
    queue = golf_cart.list_transport_queue(store, actor_role="facilities")
    assert [r["reference"] for r in queue["requests"]] == [ref, declined]

    first, second = trips(store, ref)
    assert golf_cart.approve_transport_request(
        store, ref, decided_at=NOW, adjusted_times={second["trip_id"]: time(12, 15)}, **STAFF) is True
    assert golf_cart.approve_transport_request(store, ref, decided_at=NOW, **STAFF) is False
    request = golf_cart.get_student_transport_request(store, ref, student_id="student-a")
    assert request["status"] == "Approved"
    assert [(t["status"], t["confirmed_time"]) for t in request["trips"]] == [
        ("Scheduled", time(9, 0)), ("Scheduled", time(12, 15))]

    assert golf_cart.decline_transport_request(store, declined, decided_at=NOW, reason="Synthetic: no cart",
                                               **STAFF) is True
    seen = golf_cart.get_student_transport_request(store, declined, student_id="student-a")
    assert seen["status"] == "Declined" and "Synthetic: no cart" not in repr(seen)
    assert seen["trips"][0]["status"] == "Cancelled"
    assert golf_cart.get_transport_request(store, declined)["decline_reason"] == "Synthetic: no cart"
    assert golf_cart.list_transport_queue(store, actor_role="facilities")["requests"] == []

    notes = golf_cart.list_student_transport_notifications(store, student_id="student-a")
    assert [n["message"] for n in notes] == [
        "Request submitted", "Request submitted", "Approved; pickup times adjusted", "Declined"]
    assert "Synthetic: no cart" not in repr(notes)
    staff = golf_cart.list_facilities_transport_notifications(store, actor_role="facilities")
    assert [n["message"] for n in staff] == ["New request awaits review", "New request awaits review"]


def test_students_change_or_cancel_before_pickup_and_changes_are_reconfirmed(tmp_path):
    store = tmp_path / "g.sqlite3"
    ref = golf_cart.submit_transport_request(
        store, student_id="student-a", submitted_at=NOW, request_type="multiple", reason="Lectures",
        legs=[leg(A, B, "09:00"), leg(B, C, "12:00")], trip_date=DAY)["reference"]
    golf_cart.approve_transport_request(store, ref, decided_at=NOW, **STAFF)
    first, second = trips(store, ref)

    pickup = datetime.combine(DAY, time(9, 0), CAIRO)
    assert golf_cart.cancel_transport_trip(store, first["trip_id"], student_id="student-a",
                                           cancelled_at=pickup) is False
    with pytest.raises(ValueError, match="destination"):
        golf_cart.change_transport_trip(store, second["trip_id"], student_id="student-a", changed_at=NOW,
                                        pickup=B, destination=B, pickup_time="13:00")
    assert golf_cart.change_transport_trip(store, second["trip_id"], student_id="student-a", changed_at=NOW,
                                           pickup=B, destination=A, pickup_time="13:00") is True
    changed = trips(store, ref)[1]
    assert (changed["status"], changed["destination"], changed["requested_time"], changed["confirmed_time"]) == (
        "Pending Review", A, time(13, 0), None)
    queue = golf_cart.list_transport_queue(store, actor_role="facilities")
    assert [t["trip_id"] for t in queue["changed_trips"]] == [second["trip_id"]]

    assert golf_cart.confirm_trip_change(store, second["trip_id"], decided_at=NOW, confirmed_time=time(13, 30),
                                         **STAFF) is True
    assert trips(store, ref)[1]["status"] == "Scheduled" and trips(store, ref)[1]["confirmed_time"] == time(13, 30)

    assert golf_cart.cancel_transport_trip(store, first["trip_id"], student_id="student-a", cancelled_at=NOW) is True
    assert trips(store, ref)[0]["status"] == "Cancelled"
    assert golf_cart.cancel_transport_request(store, ref, student_id="student-a", cancelled_at=NOW) == 1
    request = golf_cart.get_student_transport_request(store, ref, student_id="student-a")
    assert request["status"] == "Cancelled"
    assert [t["status"] for t in request["trips"]] == ["Cancelled", "Cancelled"]
    staff = [n["message"] for n in golf_cart.list_facilities_transport_notifications(store, actor_role="facilities")]
    assert "Trip change awaits confirmation" in staff and "Trip cancelled by student" in staff


def test_outcomes_are_recorded_manually_after_pickup(tmp_path):
    store = tmp_path / "g.sqlite3"
    ref = golf_cart.submit_transport_request(
        store, student_id="student-a", submitted_at=NOW, request_type="multiple", reason="Lectures",
        legs=[leg(A, B, "09:00"), leg(B, C, "12:00")], trip_date=DAY)["reference"]
    first, second = trips(store, ref)
    after = datetime.combine(DAY, time(18, 0), CAIRO)
    assert golf_cart.record_trip_outcome(store, first["trip_id"], outcome="Completed", recorded_at=after,
                                         **STAFF) is False  # not scheduled yet
    golf_cart.approve_transport_request(store, ref, decided_at=NOW, **STAFF)
    assert [t["trip_id"] for t in golf_cart.list_scheduled_trips(store, actor_role="facilities")] == [
        first["trip_id"], second["trip_id"]]
    with pytest.raises(ValueError, match="recorded_at"):
        golf_cart.record_trip_outcome(store, first["trip_id"], outcome="Completed", recorded_at=NOW, **STAFF)
    with pytest.raises(ValueError, match="outcome"):
        golf_cart.record_trip_outcome(store, first["trip_id"], outcome="Done", recorded_at=after, **STAFF)
    assert golf_cart.record_trip_outcome(store, first["trip_id"], outcome="Completed", recorded_at=after, **STAFF)
    assert golf_cart.record_trip_outcome(store, second["trip_id"], outcome="Not Fulfilled", recorded_at=after,
                                         reason="Cart broke down", **STAFF)
    assert golf_cart.record_trip_outcome(store, second["trip_id"], outcome="Completed", recorded_at=after,
                                         **STAFF) is False
    done = trips(store, ref)
    assert [t["status"] for t in done] == ["Completed", "Not Fulfilled"]
    assert done[1]["outcome_reason"] == "Cart broke down"

    history = golf_cart.get_transport_history(store, ref, actor_role="facilities")
    assert ("Scheduled", "Completed") in [(e["from_status"], e["to_status"]) for e in history]
    assert all(e["at"].utcoffset() is not None for e in history)
    with pytest.raises(PermissionError):
        golf_cart.get_transport_history(store, ref, actor_role="student")
