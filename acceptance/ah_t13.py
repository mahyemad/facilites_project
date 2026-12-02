"""AH-T13 acceptance checks: Facilities dashboard data."""

from datetime import date, datetime, time, timedelta, timezone

import pytest

import after_hours as service


CAMPUS_TIME = timezone(timedelta(hours=2))
SUBMITTED_AT = datetime(2026, 12, 1, 10, tzinfo=CAMPUS_TIME)
DECIDED_AT = datetime(2026, 12, 1, 12, tzinfo=CAMPUS_TIME)
CANCELLED_AT = datetime(2026, 12, 2, 9, tzinfo=CAMPUS_TIME)
AS_OF = datetime(2026, 12, 5, 12, tzinfo=CAMPUS_TIME)
STAY_DATE = date(2026, 12, 7)
REVIEWER = {"actor_role": "facilities", "actor_id": "reviewer-a", "decided_at": DECIDED_AT}
REJECTION_REASON = "Synthetic internal reason"


def fields(**changes):
    return {
        "stay_date": STAY_DATE,
        "start_time": time(18),
        "expected_departure_time": time(20),
        "building": "Science",
        "room": "Room 101",
        "reason": "Study",
        **changes,
    }


def submit(store, student_id="student-a", **changes):
    return service.submit_request(
        store, student_id=student_id, submitted_at=SUBMITTED_AT, **fields(**changes)
    )["reference"]


def cancel(store, reference, cancelled_at=CANCELLED_AT):
    assert service.cancel_request(
        store, reference, student_id="student-a", cancelled_at=cancelled_at
    )


def dashboard(store, *, actor_role="facilities", as_of=AS_OF, stay_date=STAY_DATE):
    return service.get_dashboard(
        store, actor_role=actor_role, as_of=as_of, stay_date=stay_date
    )


def pairs(groups):
    return [(group["value"], group["count"]) for group in groups]


@pytest.fixture
def populated(tmp_path):
    store = tmp_path / "dashboard.sqlite3"
    refs = {
        "pending": submit(store, stay_date=date(2026, 12, 8), building=" Library "),
        "late": submit(store, start_time=time(18)),
        "early": submit(store, "student-b", start_time=time(17), building="Library", reason=" Lab "),
        "rejected": submit(store),
        "cancelled": submit(store, stay_date=date(2026, 12, 9)),
        "cancelled_later": submit(store, stay_date=date(2026, 12, 8)),
        "past_cancelled": submit(store, stay_date=date(2026, 12, 3)),
        "other_day": submit(store, stay_date=date(2026, 12, 8)),
    }
    for name in ("late", "early", "cancelled", "other_day"):
        assert service.approve_request(store, refs[name], **REVIEWER)
    assert service.reject_request(store, refs["rejected"], reason=REJECTION_REASON, **REVIEWER)
    cancel(store, refs["cancelled"])
    cancel(store, refs["cancelled_later"], CANCELLED_AT + timedelta(hours=1))
    cancel(store, refs["past_cancelled"])
    refs["series"] = service.submit_recurring_request(
        store,
        student_id="student-b",
        submitted_at=SUBMITTED_AT,
        start_date=date(2026, 12, 2),
        end_date=date(2026, 12, 9),
        weekdays=(0, 2),
        start_time=time(18),
        expected_departure_time=time(20),
        building="Recurring Hall",
        room="Room 5",
        reason="Recurring reason",
    )["reference"]
    return store, refs


def test_counts_and_groups_cover_single_day_requests(populated):
    store, _ = populated
    result = dashboard(store)

    assert result["status_counts"] == {
        "Pending Approval": 1, "Approved": 3, "Rejected": 1, "Cancelled": 3,
    }
    assert pairs(result["by_day"]) == [
        (date(2026, 12, 3), 1), (date(2026, 12, 7), 3),
        (date(2026, 12, 8), 3), (date(2026, 12, 9), 1),
    ]
    assert pairs(result["by_building"]) == [("Science", 6), ("Library", 2)]
    assert pairs(result["by_reason"]) == [("Study", 7), ("Lab", 1)]


def test_equal_groups_are_sorted_by_value(tmp_path):
    store = tmp_path / "ties.sqlite3"
    for value in ("Beta", "Alpha"):
        submit(store, building=value, reason=value)
    result = dashboard(store)
    for group in ("by_building", "by_reason"):
        assert pairs(result[group]) == [("Alpha", 1), ("Beta", 1)]


def test_approved_stays_match_the_selected_date(populated):
    store, refs = populated
    stays = dashboard(store)["approved_stays"]

    assert [stay["reference"] for stay in stays] == [refs["early"], refs["late"]]
    expected = {
        "student_id": "student-b",
        "stay_date": STAY_DATE,
        "start_time": time(17),
        "expected_departure_time": time(20),
        "building": "Library",
        "room": "Room 101",
    }
    assert {name: stays[0][name] for name in expected} == expected
    other = dashboard(store, stay_date=date(2026, 12, 8))["approved_stays"]
    assert [stay["reference"] for stay in other] == [refs["other_day"]]


def test_stay_needing_reapproval_is_not_listed_as_approved(populated):
    store, refs = populated
    service.edit_request(
        store, refs["late"], student_id="student-a", edited_at=AS_OF, **fields(room="Room 204")
    )
    result = dashboard(store)
    assert [stay["reference"] for stay in result["approved_stays"]] == [refs["early"]]
    assert result["status_counts"]["Pending Approval"] == 2
    assert result["status_counts"]["Approved"] == 2


def test_upcoming_recurring_dates_stop_at_their_start_time(populated):
    store, refs = populated
    items = dashboard(store)["upcoming_occurrences"]

    assert [item["stay_date"] for item in items] == [date(2026, 12, 7), date(2026, 12, 9)]
    for item in items:
        assert item["reference"] != refs["series"]
        assert item["parent_reference"] == refs["series"]
        assert item["student_id"] == "student-b"
        assert item["status"] == "Pending Approval"
        assert item["start_time"] == time(18)
        assert item["expected_departure_time"] == time(20)
        assert (item["building"], item["room"]) == ("Recurring Hall", "Room 5")

    start = datetime(2026, 12, 7, 18, tzinfo=CAMPUS_TIME)
    just_before = dashboard(store, as_of=start - timedelta(minutes=1))["upcoming_occurrences"]
    at_start = dashboard(store, as_of=start)["upcoming_occurrences"]
    assert [item["stay_date"] for item in just_before] == [date(2026, 12, 7), date(2026, 12, 9)]
    assert [item["stay_date"] for item in at_start] == [date(2026, 12, 9)]


def test_upcoming_cancellations_show_the_latest_first(populated):
    store, refs = populated
    items = dashboard(store)["upcoming_cancellations"]

    assert [
        (item["reference"], item["from_status"], item["cancelled_at"]) for item in items
    ] == [
        (refs["cancelled_later"], "Pending Approval", CANCELLED_AT + timedelta(hours=1)),
        (refs["cancelled"], "Approved", CANCELLED_AT),
    ]
    assert items[1]["student_id"] == "student-a"
    assert items[1]["stay_date"] == date(2026, 12, 9)
    assert items[1]["start_time"] == time(18)
    assert items[1]["expected_departure_time"] == time(20)
    assert (items[1]["building"], items[1]["room"]) == ("Science", "Room 101")
    at_start = dashboard(store, as_of=datetime(2026, 12, 8, 18, tzinfo=CAMPUS_TIME))
    assert [item["reference"] for item in at_start["upcoming_cancellations"]] == [refs["cancelled"]]


def test_dashboard_is_read_only_and_hides_rejection_reasons(populated):
    store, refs = populated

    def saved_data():
        return (
            [service.get_request(store, ref) for ref in refs.values()],
            [service.get_request_history(store, ref, actor_role="facilities")
             for ref in refs.values()],
            [service.list_student_notifications(store, student_id=student)
             for student in ("student-a", "student-b")],
        )

    before = saved_data()
    assert REJECTION_REASON not in repr(dashboard(store))
    assert saved_data() == before


def test_empty_dashboard_includes_zero_counts(tmp_path):
    result = dashboard(tmp_path / "empty.sqlite3")
    assert result["status_counts"] == {
        "Pending Approval": 0, "Approved": 0, "Rejected": 0, "Cancelled": 0,
    }
    for name in (
        "by_day", "by_building", "by_reason", "approved_stays",
        "upcoming_occurrences", "upcoming_cancellations",
    ):
        assert result[name] == []


def test_dashboard_requires_facilities_and_a_timezone(tmp_path):
    store = tmp_path / "access.sqlite3"
    with pytest.raises(PermissionError):
        dashboard(store, actor_role="student")
    with pytest.raises(ValueError):
        dashboard(store, as_of=datetime(2026, 12, 5, 12))
