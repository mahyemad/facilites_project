"""Release review regressions for LK-R04 and GC-R08."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest

import golf_cart
import lockers
from acceptance import gc_t01 as gc, lk_t01 as lk


@pytest.mark.parametrize("concurrent", [False, True])
def test_one_payment_cannot_allocate_two_lockers(tmp_path, concurrent):
    db = tmp_path / "review.sqlite3"
    ids = [lk.add(db, number) for number in ("001", "002")]
    refs = [lockers.reserve_locker(db, locker, student_id=student, reserved_at=lk.NOW)["reference"]
            for locker, student in zip(ids, ("student-a", "student-b"))]

    def verify(ref):
        return lockers.verify_payment(db, ref, payment_reference="DEMO-001", verified_at=lk.NOW, **lk.FINANCE)

    if concurrent:
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(verify, refs))
    else:
        outcomes = list(map(verify, refs))
    assert sorted(outcomes) == ["Flagged", "Verified"]
    blocked = outcomes.index("Flagged")
    state = lk.statuses(db)
    assert state[ids[blocked]] == "Reserved"
    assert state[ids[1 - blocked]] == "Taken"
    [flag] = lockers.list_locker_admin(db, actor_role="facilities", now=lk.NOW)["flagged_payments"]
    assert flag["reference"] == refs[blocked] and flag["finance_status"] == lockers.FLAGGED
    assert lockers.verify_payment(db, refs[blocked], payment_reference="DEMO-002",
                                  verified_at=lk.NOW, **lk.FINANCE) == lockers.VERIFIED


@pytest.mark.parametrize("changes", [
    {},
    {"request_type": "multiple", "legs": [gc.leg(), gc.leg(gc.B, gc.C, "12:00")]},
    {"request_type": "recurring", "trip_date": None, "start_date": gc.DAY,
     "end_date": date(2027, 3, 14), "weekdays": [0, 2]},
])
def test_decline_audits_each_cancelled_trip(tmp_path, changes):
    db = tmp_path / "review.sqlite3"
    ref = gc.single(db, **changes)["reference"]
    assert golf_cart.decline_transport_request(db, ref, decided_at=gc.NOW, **gc.STAFF)
    assert not golf_cart.decline_transport_request(db, ref, decided_at=gc.NOW, **gc.STAFF)
    trips = gc.trips(db, ref)
    assert trips and all(t["status"] == golf_cart.CANCELLED for t in trips)
    history = golf_cart.get_transport_history(db, ref, actor_role="facilities")
    events = [e for e in history if e["to_status"] == golf_cart.CANCELLED]
    assert sorted(e["trip_id"] for e in events) == sorted(t["trip_id"] for t in trips)
    assert all(e["from_status"] == golf_cart.PENDING and e["actor_id"] == gc.STAFF["actor_id"]
               and e["at"] == gc.NOW for e in events)
    assert sum(e["to_status"] == golf_cart.DECLINED for e in history) == 1
