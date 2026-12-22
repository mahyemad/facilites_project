"""MT-BROWSER checks: Maintenance pages for reporters, Facilities, and technicians."""

import pytest

import maintenance
from app_helpers import heading, location_of, make_demo, send


@pytest.fixture
def demo(tmp_path):
    return make_demo(tmp_path)


def report_form(**changes):
    values = {"building": "Engineering Building", "floor": "First", "room": "F12", "category": "Electrical issues",
              "description": "Synthetic <flicker>", "asset_id": ""}
    values.update(changes)
    return values


def submit(app, student, **changes):
    return location_of(send(app, "/maintenance/new", cookie=student, form=report_form(**changes)))


def test_report_repair_and_verification_through_the_pages(demo):
    store, app, accounts = demo
    student, other, staff = accounts["student-a"], accounts["student-b"], accounts["reviewer-a"]
    tech_a, tech_b = accounts["technician-a"], accounts["technician-b"]

    form = send(app, "/maintenance/new", cookie=student)
    assert form["status"] == 200 and heading(form["body"]) == "Maintenance · Report a problem"
    # CR-51: the location is typed, not chosen from a list.
    for name in ("building", "floor", "room"):
        assert f'<input type="text" name="{name}"' in form["body"]
    assert 'name="location"' not in form["body"] and "emergency" in form["body"].lower()
    assert 'name="priority"' not in form["body"]
    blank = send(app, "/maintenance/new", cookie=student, form=report_form(building=" "))
    assert blank["status"] == 400 and 'value="F12"' in blank["body"]
    # The first location box is labelled Location, not Building, and its error says so too.
    assert '<label>Location <input type="text" name="building"' in form["body"]
    assert "<label>Building" not in form["body"]
    assert "Check location and try again." in blank["body"] and "Check building" not in blank["body"]
    submit(app, student, building="Main <Hall>", floor="", room="Courtyard")
    mine = send(app, "/maintenance", cookie=student)["body"]
    assert "Main &lt;Hall&gt; / Courtyard" in mine and "<Hall>" not in mine
    staff_queue = send(app, "/facilities/maintenance", cookie=staff)["body"]
    assert "Main &lt;Hall&gt;" in staff_queue and "<Hall>" not in staff_queue
    detail = submit(app, student)
    reference = detail.rsplit("/", 1)[1]
    duplicate = submit(app, other, description="Synthetic: lamp buzzing").rsplit("/", 1)[1]
    page = send(app, detail, cookie=student)["body"]
    assert "Pending Review" in page and "Synthetic &lt;flicker&gt;" in page and "<flicker>" not in page
    assert send(app, detail, cookie=other)["status"] == 404
    assert duplicate not in send(app, "/maintenance", cookie=student)["body"]

    queue = send(app, "/facilities/maintenance", cookie=staff)
    assert queue["status"] == 200 and heading(queue["body"]) == "Maintenance · Reports and issues"
    assert reference in queue["body"] and duplicate in queue["body"]
    create = f"/facilities/maintenance/reports/{reference}/create-issue"
    assert send(app, create, cookie=staff)["status"] == 405
    assert send(app, create, cookie=staff, form={"priority": "Whenever"})["status"] == 400
    location_of(send(app, create, cookie=staff, form={"priority": "High"}))
    [issue] = maintenance.list_open_issues(store, actor_role="facilities")
    location_of(send(app, f"/facilities/maintenance/reports/{duplicate}/link", cookie=staff,
                     form={"issue_id": str(issue["issue_id"])}))
    assign = f"/facilities/maintenance/issues/{issue['issue_id']}/assign"
    assert send(app, assign, cookie=tech_a, form={"technician_id": "technician-a"})["status"] == 403
    location_of(send(app, assign, cookie=staff, form={"technician_id": "technician-a", "contractor_name": ""}))
    assert "Assigned" in send(app, detail, cookie=student)["body"]

    tasks = send(app, "/technician/tasks", cookie=tech_a)
    assert tasks["status"] == 200 and heading(tasks["body"]) == "Maintenance · My tasks"
    assert "F12" in tasks["body"] and "student-a" not in tasks["body"] and "Task assigned" in tasks["body"]
    assert "F12" not in send(app, "/technician/tasks", cookie=tech_b)["body"]
    [task] = maintenance.list_technician_tasks(store, actor_role="technician", technician_id="technician-a")
    update = f"/technician/tasks/{task['task_id']}/update"
    assert send(app, update, cookie=tech_b, form={"note": "x"})["status"] == 409
    location_of(send(app, update, cookie=tech_a, form={"note": "Replacing ballast"}))
    location_of(send(app, f"/technician/tasks/{task['task_id']}/complete", cookie=tech_a, form={"note": "Done"}))
    assert "Awaiting Verification" in send(app, detail, cookie=student)["body"]

    verify = f"/facilities/maintenance/issues/{issue['issue_id']}/verify"
    assert send(app, verify, cookie=staff, form={"decision": "rework", "reason": ""})["status"] == 400
    location_of(send(app, verify, cookie=staff, form={"decision": "approve", "reason": ""}))
    for cookie, path in ((student, detail), (other, f"/maintenance/{duplicate}")):
        assert "Resolved" in send(app, path, cookie=cookie)["body"]
    notes = send(app, "/maintenance/notifications", cookie=other)["body"]
    assert "Resolved" in notes and "Replacing ballast" not in notes


def test_rejection_reason_is_staff_only_and_contractor_updates(demo):
    store, app, accounts = demo
    student, staff = accounts["student-a"], accounts["reviewer-a"]
    rejected = submit(app, student)
    ref = rejected.rsplit("/", 1)[1]
    location_of(send(app, f"/facilities/maintenance/reports/{ref}/reject", cookie=staff,
                     form={"reason": "Synthetic: duplicate prank"}))
    page = send(app, rejected, cookie=student)["body"]
    assert "Rejected" in page and "Synthetic: duplicate prank" not in page

    other = submit(app, student).rsplit("/", 1)[1]
    location_of(send(app, f"/facilities/maintenance/reports/{other}/create-issue", cookie=staff,
                     form={"priority": "Low"}))
    [issue] = maintenance.list_open_issues(store, actor_role="facilities")
    base = f"/facilities/maintenance/issues/{issue['issue_id']}"
    location_of(send(app, f"{base}/assign", cookie=staff,
                     form={"technician_id": "", "contractor_name": "Synthetic <Cooling> Co"}))
    assert "Synthetic &lt;Cooling&gt; Co" in send(app, "/facilities/maintenance", cookie=staff)["body"]
    location_of(send(app, f"{base}/update", cookie=staff, form={"note": "Contractor visited"}))
    location_of(send(app, f"{base}/complete", cookie=staff, form={"note": "Contractor finished"}))
    assert maintenance.get_student_maintenance_report(store, other, reporter_id="student-a")["status"] == (
        "Awaiting Verification")


def test_invalid_report_is_shown_again(demo):
    store, app, accounts = demo
    response = send(app, "/maintenance/new", cookie=accounts["student-a"],
                    form=report_form(category="Lockers", asset_id="LK-9999"))
    assert response["status"] == 400 and "Check asset id" in response["body"]
    assert "Synthetic &lt;flicker&gt;" in response["body"]
    assert maintenance.list_student_maintenance_reports(store, reporter_id="student-a") == []


# CR-42: the earlier cases ("reviewer-a", "/maintenance") and ("technician-a", "/maintenance") expected 403.
# Maintenance §§2 and 10 say university staff report problems too, so those cases now live in
# test_staff_accounts_report_problems below.
@pytest.mark.parametrize(("account", "path"), [
    ("student-a", "/facilities/maintenance"), ("student-a", "/technician/tasks"), ("reviewer-a", "/technician/tasks"),
    ("technician-a", "/facilities/maintenance"), ("head-a", "/facilities/maintenance"), ("finance-a", "/technician/tasks"),
])
def test_role_boundaries(demo, account, path):
    _, app, accounts = demo
    assert send(app, path, cookie=accounts[account])["status"] == 403


@pytest.mark.parametrize("account", ["reviewer-a", "head-a", "finance-a", "technician-a"])
def test_staff_accounts_report_problems(demo, account):
    store, app, accounts = demo
    staff = accounts[account]
    form = send(app, "/maintenance/new", cookie=staff)
    assert form["status"] == 200 and heading(form["body"]) == "Maintenance · Report a problem"
    detail = submit(app, staff, description="Synthetic: staff report")
    assert "Pending Review" in send(app, detail, cookie=staff)["body"]
    assert detail.rsplit("/", 1)[1] in send(app, "/maintenance", cookie=staff)["body"]
    assert send(app, detail, cookie=accounts["student-a"])["status"] == 404
    assert detail.rsplit("/", 1)[1] not in send(app, "/maintenance", cookie=accounts["student-a"])["body"]


def test_staff_menus_reach_the_report_form(demo):
    _, app, accounts = demo
    for account, home in (("reviewer-a", "/facilities/maintenance"), ("technician-a", "/technician/tasks")):
        page = send(app, home, cookie=accounts[account])["body"]
        assert '<a href="/maintenance/new">Report a problem</a>' in page
        assert '<a href="/maintenance">My reports</a>' in page
    for account in ("head-a", "finance-a"):
        assert '<a href="/maintenance">Maintenance</a>' in send(app, "/maintenance", cookie=accounts[account])["body"]


def test_technician_report_notifications_link_to_reports(demo):
    store, app, accounts = demo
    tech, staff = accounts["technician-a"], accounts["reviewer-a"]
    reference = submit(app, tech).rsplit("/", 1)[1]
    location_of(send(app, f"/facilities/maintenance/reports/{reference}/create-issue", cookie=staff,
                     form={"priority": "Low"}))
    [issue] = maintenance.list_open_issues(store, actor_role="facilities")
    location_of(send(app, f"/facilities/maintenance/issues/{issue['issue_id']}/assign", cookie=staff,
                     form={"technician_id": "technician-a", "contractor_name": ""}))
    notes = send(app, "/maintenance/notifications", cookie=tech)["body"]
    assert f"/maintenance/{reference}" in notes and "/maintenance/None" not in notes and "Task assigned" not in notes
