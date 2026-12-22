"""CM-BROWSER checks: Complaints pages for students and the Facilities Head."""

import pytest

import complaints
from app_helpers import content, heading, location_of, make_demo, past, send


@pytest.fixture
def demo(tmp_path):
    return make_demo(tmp_path)


def complaint_form(**changes):
    values = {"complaint_type": "Cafeteria|Food quality", "other_detail": "", "location": "Main <cafeteria>",
              "incident_date": past(), "incident_time": "13:30", "description": "Synthetic <cold> meal",
              "staff_involved": ""}
    values.update(changes)
    return values


def submit(app, student, **changes):
    return location_of(send(app, "/complaints/new", cookie=student, form=complaint_form(**changes)))


def test_student_submits_and_sees_only_their_own_complaints(demo):
    store, app, accounts = demo
    student, other = accounts["student-a"], accounts["student-b"]
    form = send(app, "/complaints/new", cookie=student)
    assert form["status"] == 200 and heading(form["body"]) == "Complaints · New complaint"
    for field in ("complaint_type", "location", "incident_date", "incident_time", "description", "staff_involved"):
        assert f'name="{field}"' in form["body"]
    assert "Cafeteria — Food quality" in form["body"] and "Not Applicable" in form["body"]

    detail = submit(app, student)
    reference = detail.rsplit("/", 1)[1]
    page = send(app, detail, cookie=student)["body"]
    assert "Pending Review" in page and "Main &lt;cafeteria&gt;" in page and "Synthetic &lt;cold&gt; meal" in page
    assert "<cold>" not in page
    assert reference in send(app, "/complaints", cookie=student)["body"]
    assert send(app, detail, cookie=other)["status"] == 404
    assert reference not in send(app, "/complaints", cookie=other)["body"]
    assert complaints.get_student_complaint(store, reference, student_id="student-a")["location"] == "Main <cafeteria>"


@pytest.mark.parametrize(("changes", "message"), [
    ({"complaint_type": "Cafeteria|Dirty bathrooms"}, "Check subcategory"),
    ({"complaint_type": "nonsense"}, "Check category"),
    ({"description": " "}, "Check description"),
    ({"incident_date": "2999-01-01"}, "Check incident date"),
    ({"complaint_type": "Housekeeping|Other"}, "Check other detail"),
])
def test_invalid_complaint_is_shown_again(demo, changes, message):
    store, app, accounts = demo
    response = send(app, "/complaints/new", cookie=accounts["student-a"], form=complaint_form(**changes))
    assert response["status"] == 400 and message in response["body"]
    assert "Main &lt;cafeteria&gt;" in response["body"]
    assert complaints.list_student_complaints(store, student_id="student-a") == []


def test_head_investigates_and_student_replies(demo):
    store, app, accounts = demo
    student, head = accounts["student-a"], accounts["head-a"]
    detail = submit(app, student)
    reference = detail.rsplit("/", 1)[1]

    queue = send(app, "/head/complaints", cookie=head)
    assert queue["status"] == 200 and heading(queue["body"]) == "Complaints · Complaint queue"
    assert reference in queue["body"] and "New complaint" in queue["body"]
    base = f"/head/complaints/{reference}"
    assert send(app, f"{base}/start", cookie=head)["status"] == 405
    assert location_of(send(app, f"{base}/start", cookie=head, form={})) == "/head/complaints"
    assert send(app, f"{base}/start", cookie=head, form={})["status"] == 409
    location_of(send(app, f"{base}/note", cookie=head, form={"note": "Synthetic private note"}))
    location_of(send(app, f"{base}/request-info", cookie=head, form={"question": "Which <counter>?"}))

    page = send(app, detail, cookie=student)["body"]
    assert "Awaiting Student Response" in page and "Which &lt;counter&gt;?" in page
    assert 'name="reply"' in page and "Synthetic private note" not in page
    assert send(app, f"{detail}/reply", cookie=accounts["student-b"], form={"reply": "x"})["status"] == 404
    assert send(app, f"{detail}/reply", cookie=student, form={"reply": " "})["status"] == 400
    assert location_of(send(app, f"{detail}/reply", cookie=student, form={"reply": "Counter 2"})) == detail
    assert send(app, f"{detail}/reply", cookie=student, form={"reply": "again"})["status"] == 409

    queue = send(app, "/head/complaints", cookie=head)["body"]
    assert "Counter 2" in queue and "Synthetic private note" in queue and "Student replied" in queue
    assert send(app, f"{base}/resolve", cookie=head, form={"response": " "})["status"] == 400
    location_of(send(app, f"{base}/resolve", cookie=head, form={"response": "Synthetic: staff retrained"}))
    resolved = send(app, detail, cookie=student)["body"]
    assert "Resolved" in resolved and "Synthetic: staff retrained" in resolved and 'name="reply"' not in resolved
    notes = send(app, "/complaints/notifications", cookie=student)["body"]
    assert notes.index("Resolved") < notes.index("Pending Review")
    open_section = send(app, "/head/complaints", cookie=head)["body"].split("<h2>Open complaints</h2>", 1)[1]
    assert reference not in open_section

    # CR-43: the Head still sees resolved complaints (Complaints §§7, 9).
    done = send(app, "/head/complaints/resolved", cookie=head)
    assert done["status"] == 200 and heading(done["body"]) == "Complaints · Resolved complaints"
    assert reference in done["body"] and "Synthetic: staff retrained" in done["body"]
    assert "Synthetic private note" in done["body"] and '<a href="/head/complaints/resolved">' in done["body"]
    assert 'action="/head/complaints/' not in done["body"]
    for account in ("student-a", "reviewer-a"):
        assert send(app, "/head/complaints/resolved", cookie=accounts[account])["status"] == 403


@pytest.mark.parametrize("account", ["reviewer-a", "finance-a", "technician-a", "student-a"])
def test_only_the_head_opens_the_queue(demo, account):
    _, app, accounts = demo
    assert send(app, "/head/complaints", cookie=accounts[account])["status"] == 403


@pytest.mark.parametrize("account", ["reviewer-a", "head-a"])
def test_staff_cannot_use_student_complaint_pages(demo, account):
    _, app, accounts = demo
    for path in ("/complaints", "/complaints/new", "/complaints/notifications"):
        assert send(app, path, cookie=accounts[account])["status"] == 403


def test_complaint_pages_have_the_module_links(demo):
    _, app, accounts = demo
    page = content(send(app, "/complaints", cookie=accounts["student-a"])["body"])
    assert page.startswith("<h1>Complaints · My complaints</h1><p><a href=\"/complaints\">My complaints</a>")
    assert "<p>No complaints.</p>" in page
