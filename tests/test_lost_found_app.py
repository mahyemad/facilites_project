"""LF-BROWSER checks: Lost and Found pages for students and Facilities."""

import pytest

import lost_found
from app_helpers import heading, location_of, make_demo, past, send, today


@pytest.fixture
def demo(tmp_path):
    return make_demo(tmp_path)


def lost_form(**changes):
    values = {"category": "Wallet", "item_name": "Brown <wallet>", "description": "Synthetic: two cards",
              "date_lost": past(), "location": "Library"}
    values.update(changes)
    return values


def found_form(**changes):
    values = {"category": "Wallet", "item_name": "Wallet", "description": "Synthetic: brown wallet",
              "date_found": today().isoformat(), "location": "Library entrance", "disposition": "left_in_place"}
    values.update(changes)
    return values


def test_reports_matching_and_collection_through_the_pages(demo):
    store, app, accounts = demo
    owner, finder, staff = accounts["student-a"], accounts["student-b"], accounts["reviewer-a"]

    form = send(app, "/lost-found/lost/new", cookie=owner)
    assert form["status"] == 200 and heading(form["body"]) == "Lost and Found · Report a lost item"
    assert 'name="date_lost"' in form["body"] and "Unknown" in form["body"]
    lost_detail = location_of(send(app, "/lost-found/lost/new", cookie=owner, form=lost_form()))
    lost_ref = lost_detail.rsplit("/", 1)[1]
    found_form_page = send(app, "/lost-found/found/new", cookie=finder)["body"]
    assert 'name="disposition"' in found_form_page and "Left at the found location" in found_form_page
    found_ref = location_of(send(app, "/lost-found/found/new", cookie=finder, form=found_form())).rsplit("/", 1)[1]

    page = send(app, lost_detail, cookie=owner)["body"]
    assert "Pending Review" in page and "Brown &lt;wallet&gt;" in page and "<wallet>" not in page
    assert send(app, lost_detail, cookie=finder)["status"] == 404
    assert "Needs Retrieval" in send(app, f"/lost-found/{found_ref}", cookie=finder)["body"]
    assert found_ref not in send(app, "/lost-found", cookie=owner)["body"]

    queue = send(app, "/facilities/lost-found", cookie=staff)
    assert queue["status"] == 200 and heading(queue["body"]) == "Lost and Found · Reports"
    body = queue["body"]
    assert lost_ref in body and found_ref in body and "Found item needs retrieval" in body
    assert send(app, "/facilities/lost-found/match", cookie=staff,
                form={"lost_reference": lost_ref, "found_reference": found_ref, "note": ""})["status"] == 409
    location_of(send(app, f"/facilities/lost-found/{found_ref}/custody", cookie=staff, form={"note": "Retrieved"}))
    location_of(send(app, "/facilities/lost-found/match", cookie=staff,
                     form={"lost_reference": lost_ref, "found_reference": found_ref, "note": "Cards match"}))

    ready = send(app, lost_detail, cookie=owner)["body"]
    assert "Ready for Collection" in ready and "student-b" not in ready
    notes = send(app, "/lost-found/notifications", cookie=owner)["body"]
    assert "Facilities office" in notes and lost_ref in notes
    assert "Ready for Collection" not in send(app, "/lost-found/notifications", cookie=finder)["body"]

    location_of(send(app, f"/facilities/lost-found/{lost_ref}/collect", cookie=staff, form={"note": "ID checked"}))
    assert "Collected" in send(app, lost_detail, cookie=owner)["body"]
    assert send(app, f"/facilities/lost-found/{lost_ref}/collect", cookie=staff, form={"note": ""})["status"] == 409


def test_invalid_reports_are_shown_again(demo):
    store, app, accounts = demo
    response = send(app, "/lost-found/lost/new", cookie=accounts["student-a"],
                    form=lost_form(item_name=" "))
    assert response["status"] == 400 and "Check item name" in response["body"]
    response = send(app, "/lost-found/found/new", cookie=accounts["student-a"], form=found_form(disposition="x"))
    assert response["status"] == 400 and "Check disposition" in response["body"]
    assert lost_found.list_student_reports(store, student_id="student-a") == []


def test_staff_actions_need_post_and_reasons(demo):
    _, app, accounts = demo
    staff = accounts["reviewer-a"]
    ref = location_of(send(app, "/lost-found/found/new", cookie=accounts["student-b"],
                           form=found_form(disposition="will_hand_over"))).rsplit("/", 1)[1]
    assert send(app, f"/facilities/lost-found/{ref}/close", cookie=staff)["status"] == 405
    assert send(app, f"/facilities/lost-found/{ref}/close", cookie=staff, form={"reason": ""})["status"] == 400
    location_of(send(app, f"/facilities/lost-found/{ref}/close", cookie=staff, form={"reason": "Never delivered"}))


@pytest.mark.parametrize(("account", "path"), [
    ("reviewer-a", "/lost-found"), ("student-a", "/facilities/lost-found"), ("head-a", "/facilities/lost-found"),
])
def test_role_boundaries(demo, account, path):
    _, app, accounts = demo
    assert send(app, path, cookie=accounts[account])["status"] == 403
