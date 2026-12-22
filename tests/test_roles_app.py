"""NAV-T01 checks: each role signs in to its own home and sees only its modules (CR-26, CR-28)."""

import re

import pytest

from app_helpers import heading, make_demo, send


@pytest.fixture
def demo(tmp_path):
    return make_demo(tmp_path)


def menu(body):
    nav = re.search(r"<nav>(.*?)</nav>", body, re.S).group(1)
    return re.findall(r'<a href="([^"]+)">([^<]+)</a>', nav)


@pytest.mark.parametrize(("account", "home", "name", "links"), [
    # CR-42: staff report maintenance problems too, so these menus gained a Maintenance entry.
    ("head-a", "/head/complaints", "Facilities Head", [("/head/complaints", "Complaints"),
                                                      ("/maintenance", "Maintenance")]),
    ("finance-a", "/finance/lockers", "Finance officer", [("/finance/lockers", "Locker Rental"),
                                                         ("/maintenance", "Maintenance")]),
    ("technician-a", "/technician/tasks", "Technician A", [("/technician/tasks", "Maintenance")]),
])
def test_new_roles_sign_in_to_their_own_module(demo, account, home, name, links):
    _, app, accounts = demo
    signed_in = send(app, "/login", form={"account": account})
    assert signed_in["status"] == 303 and signed_in["headers"]["Location"] == home
    body = send(app, home, cookie=accounts[account])["body"]
    assert f"Signed in as {name}" in body and menu(body) == links


def test_sign_in_page_offers_every_account_and_module(demo):
    _, app, _ = demo
    body = send(app, "/login")["body"]
    for account in ("student-a", "student-b", "reviewer-a", "head-a", "finance-a", "technician-a", "technician-b"):
        assert f'value="{account}"' in body
    for module in ("After-Hours Access", "Visitor Requests", "Complaints", "Golf Cart Transport", "Locker Rental",
                   "Lost and Found", "Maintenance"):
        assert module in body


@pytest.mark.parametrize(("account", "path", "expected"), [
    ("student-a", "/complaints", "Complaints · My complaints"),
    ("student-a", "/transport", "Golf Cart Transport · My requests"),
    ("student-a", "/lockers", "Locker Rental · Lockers"),
    ("student-a", "/lost-found", "Lost and Found · My reports"),
    ("student-a", "/maintenance", "Maintenance · My reports"),
    ("head-a", "/head/complaints", "Complaints · Complaint queue"),
    ("finance-a", "/finance/lockers", "Locker Rental · Payment verification"),
    ("technician-a", "/technician/tasks", "Maintenance · My tasks"),
    ("reviewer-a", "/facilities/transport", "Golf Cart Transport · Requests"),
    ("reviewer-a", "/facilities/lockers", "Locker Rental · Lockers"),
    ("reviewer-a", "/facilities/lost-found", "Lost and Found · Reports"),
    ("reviewer-a", "/facilities/maintenance", "Maintenance · Reports and issues"),
])
def test_new_pages_name_their_module(demo, account, path, expected):
    _, app, accounts = demo
    body = send(app, path, cookie=accounts[account])["body"]
    assert heading(body) == expected
    assert f"<title>{expected} · Facilities Department</title>" in body


@pytest.mark.parametrize(("account", "path"), [
    ("head-a", "/requests"), ("head-a", "/facilities"), ("finance-a", "/facilities/visitors"),
    ("technician-a", "/head/complaints"), ("finance-a", "/technician/tasks"), ("head-a", "/finance/lockers"),
])
def test_roles_cannot_open_other_roles_pages(demo, account, path):
    _, app, accounts = demo
    response = send(app, path, cookie=accounts[account])
    assert response["status"] == 403 and "Access denied" in response["body"]
