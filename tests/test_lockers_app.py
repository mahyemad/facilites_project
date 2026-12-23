"""LK-BROWSER checks: Locker Rental pages for students, Finance, and Facilities."""

from datetime import datetime

import pytest

import lockers
from facilities_common import CAMPUS_TIME
from app_helpers import heading, location_of, make_demo, send


@pytest.fixture
def demo(tmp_path):
    return make_demo(tmp_path)


def add_locker(app, staff, number="001"):
    location_of(send(app, "/facilities/lockers/new", cookie=staff,
                     form={"building": "Engineering", "floor": "1", "locker_number": number}))


def test_full_rental_through_the_pages(demo):
    store, app, accounts = demo
    student, other = accounts["student-a"], accounts["student-b"]
    staff, finance = accounts["reviewer-a"], accounts["finance-a"]

    admin = send(app, "/facilities/lockers", cookie=staff)
    assert admin["status"] == 200 and heading(admin["body"]) == "Locker Rental · Lockers"
    add_locker(app, staff)
    assert send(app, "/facilities/lockers/new", cookie=staff,
                form={"building": "Engineering", "floor": "1", "locker_number": "001"})["status"] == 400
    [locker] = [l["locker_id"] for l in lockers.list_lockers(store, now=lockers_now())]

    page = send(app, "/lockers", cookie=student)
    assert page["status"] == 200 and heading(page["body"]) == "Locker Rental · Lockers"
    assert "Available" in page["body"] and f"/lockers/{locker}/reserve" in page["body"]
    assert send(app, f"/lockers/{locker}/reserve", cookie=student)["status"] == 405
    detail = location_of(send(app, f"/lockers/{locker}/reserve", cookie=student, form={}))
    assert detail.startswith("/lockers/reservations/")
    reference = detail.rsplit("/", 1)[1]
    assert send(app, f"/lockers/{locker}/reserve", cookie=other, form={})["status"] == 409
    mine = send(app, detail, cookie=student)["body"]
    assert "Reservation status: Active" in mine and "Pay before" in mine
    assert send(app, detail, cookie=other)["status"] == 404
    assert "student-a" not in send(app, "/lockers", cookie=other)["body"]

    queue = send(app, "/finance/lockers", cookie=finance)
    assert queue["status"] == 200 and heading(queue["body"]) == "Locker Rental · Payment verification"
    assert reference in queue["body"]
    assert send(app, f"/finance/lockers/{reference}/verify", cookie=staff, form={})["status"] == 403
    assert send(app, f"/finance/lockers/{reference}/verify", cookie=finance,
                form={"payment_reference": " "})["status"] == 400
    location_of(send(app, f"/finance/lockers/{reference}/verify", cookie=finance,
                     form={"payment_reference": "PAY-<1>"}))
    assert "Taken" in send(app, "/lockers", cookie=other)["body"]
    mine = send(app, detail, cookie=student)["body"]
    assert "Verified" in mine and "Not Collected" in mine
    assert "collect your key" in send(app, "/lockers/notifications", cookie=student)["body"]

    admin = send(app, "/facilities/lockers", cookie=staff)["body"]
    rental = next(l for l in lockers.list_locker_admin(store, actor_role="facilities", now=lockers_now())["lockers"]
                  if l["locker_id"] == locker)["rental_id"]
    assert f"/facilities/lockers/rentals/{rental}/collect" in admin
    location_of(send(app, f"/facilities/lockers/rentals/{rental}/collect", cookie=staff, form={}))
    assert send(app, f"/facilities/lockers/rentals/{rental}/collect", cookie=staff, form={})["status"] == 409
    location_of(send(app, f"/facilities/lockers/rentals/{rental}/return", cookie=staff, form={"damaged": "yes"}))
    assert "Under Maintenance" in send(app, "/lockers", cookie=student)["body"]
    location_of(send(app, f"/facilities/lockers/{locker}/service", cookie=staff, form={}))
    assert "Available" in send(app, "/lockers", cookie=student)["body"]


def test_finance_can_reject_a_payment(demo):
    store, app, accounts = demo
    add_locker(app, accounts["reviewer-a"])
    [locker] = [l["locker_id"] for l in lockers.list_lockers(store, now=lockers_now())]
    reference = location_of(send(app, f"/lockers/{locker}/reserve", cookie=accounts["student-a"],
                                 form={})).rsplit("/", 1)[1]
    location_of(send(app, f"/finance/lockers/{reference}/reject", cookie=accounts["finance-a"],
                     form={"payment_reference": "PAY-X", "note": "Synthetic: amount wrong"}))
    page = send(app, f"/lockers/reservations/{reference}", cookie=accounts["student-a"])["body"]
    assert "Rejected / Not Matched" in page and "Synthetic: amount wrong" not in page
    staff = send(app, "/facilities/lockers", cookie=accounts["reviewer-a"])["body"]
    assert "PAY-X" in staff and "Rejected / Not Matched" in staff and "Synthetic: amount wrong" in staff


def test_facilities_update_and_deactivate_through_the_page(demo):
    # CR-44: Lockers §5 asks Facilities to create, update, and deactivate locker records (no reactivation).
    store, app, accounts = demo
    staff, student = accounts["reviewer-a"], accounts["student-a"]
    add_locker(app, staff)
    [locker] = [l["locker_id"] for l in lockers.list_lockers(store, now=lockers_now())]
    base = f"/facilities/lockers/{locker}"
    admin = send(app, "/facilities/lockers", cookie=staff)["body"]
    assert f'action="{base}/update"' in admin and f'action="{base}/deactivate"' in admin
    assert send(app, f"{base}/deactivate", cookie=staff)["status"] == 405
    assert send(app, f"{base}/update", cookie=staff,
                form={"building": "", "floor": "1", "locker_number": "001"})["status"] == 400
    location_of(send(app, f"{base}/update", cookie=staff,
                     form={"building": "Science <Hall>", "floor": "G", "locker_number": "007"}))
    assert "Science &lt;Hall&gt;" in send(app, "/lockers", cookie=student)["body"]

    location_of(send(app, f"{base}/deactivate", cookie=staff, form={}))
    assert locker not in send(app, "/lockers", cookie=student)["body"]
    assert send(app, f"/lockers/{locker}/reserve", cookie=student, form={})["status"] == 409
    admin = send(app, "/facilities/lockers", cookie=staff)["body"]
    assert "<h2>Deactivated lockers</h2>" in admin and "reactivate" not in admin.lower()
    assert send(app, f"{base}/deactivate", cookie=staff, form={})["status"] == 409
    assert send(app, f"{base}/reactivate", cookie=staff, form={})["status"] == 404
    assert f"/lockers/{locker}/reserve" not in send(app, "/lockers", cookie=student)["body"]
    assert send(app, f"{base}/deactivate", cookie=student, form={})["status"] == 403


@pytest.mark.parametrize(("account", "path"), [
    ("student-a", "/finance/lockers"), ("reviewer-a", "/finance/lockers"), ("finance-a", "/facilities/lockers"),
    ("finance-a", "/lockers"), ("student-a", "/facilities/lockers"),
])
def test_role_boundaries(demo, account, path):
    _, app, accounts = demo
    assert send(app, path, cookie=accounts[account])["status"] == 403


def lockers_now():
    return datetime.now(CAMPUS_TIME)
