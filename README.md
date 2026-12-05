# Facilities Project · After-Hours Access and Visitor Requests

The demo covers two modules from the Facilities requirements: single-day after-hours requests and visitor requests. For after-hours requests, A student submits a request, a Facilities reviewer approves it, and the student sees the saved decision in My Requests. Students can also edit or cancel upcoming requests and read their notifications. For visitor requests, a student submits the request, Facilities approves or rejects it, and the student sees the decision. The local demo uses synthetic accounts and SQLite.

## Run the demo

From the repository root, run the following with Python 3.9 or newer. The app uses only the standard library on macOS and Linux. On Windows, first install `tzdata` with `py -m pip install tzdata`, because the app needs the Africa/Cairo time zone and Windows Python does not include it.

```sh
python3 app.py      # macOS and Linux
py app.py           # Windows
```

Open [After-Hours Access](http://127.0.0.1:8000/login). The server listens on your computer and saves requests to `demo.sqlite3` in the current directory. A fresh checkout starts with an empty database. Use **Ctrl+C** to stop the server.

Each page starts with the **Facilities Department** header. After you sign in, the menu shows the two modules side by side, **After-Hours Access** and **Visitor Requests**. Each module's own pages are linked at the top of its pages. Each page heading starts with its module name.

1. Sign in as **Student A** and select **New request** under **After-Hours Access**. Enter a future date, start and departure times, a building, a room, and a reason. Submit the form and confirm the status is **Pending Approval**.
2. Select **Switch account**, sign in as **Facilities reviewer**, and expand the request in the pending queue, review the details, and approve it.
3. Switch back to **Student A** and open the request from **My requests** under **After-Hours Access**. Confirm the status is **Approved**.
4. Select **Edit request**, change the room, and save. The status returns to **Pending Approval**. As the **Facilities reviewer**, expand the request to see its history and approve it again.
5. As **Student A**, select **Notifications** under **After-Hours Access** to see the updates. Open the request and select **Cancel request**. Confirm the status is **Cancelled**.
6. As **Student A**, select **New request** under **Visitor Requests**. Enter a visitor name, a future date, arrival and departure times, and a reason. Submit the form and confirm the status is **Pending Review**.
7. As the **Facilities reviewer**, select **Pending requests** under **Visitor Requests**, expand the request, and approve it. As **Student A**, confirm the request shows **Approved**, along with a note that this does not mean Security has been told. Open **Notifications** under **Visitor Requests** to see the updates.
8. Switch to **Student B** to check that the request is absent from their list. Opening Student A's request URL as Student B returns **404**.

## Run the checks

From the repository root, install pytest in a virtual environment and run the checks.

```sh
# macOS and Linux
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install pytest
python3 -m pytest -q tests acceptance
```

```powershell
# Windows PowerShell
py -m venv .venv
.venv\Scripts\Activate.ps1
py -m pip install pytest tzdata
py -m pytest -q tests acceptance
```

The full command runs 175 checks. To run the checks for the browser demo and its supporting service, use:

```sh
python3 -m pytest -q tests
```

Both suites use temporary SQLite databases and synthetic records. The browser workflow check exercises the app's HTTP interface without starting a server.

## Scope and project files

- The browser demo covers submission, validation, review, approval, rejection, editing, cancellation, notifications, and owner-only request access. To reject a pending request, expand it in the Facilities queue, enter a rejection reason, and select **Reject**. The student sees **Rejected** in My Requests. The reason is recorded internally.
- Changing the date, hours, or location of an approved request sends it back for approval. This follows a recommendation in the requirements and still needs confirmation from Facilities. Facilities can see earlier decisions and changes in the pending queue. If a request is edited while the queue is open, the app blocks the decision until Facilities reviews the latest details.
- The Facilities dashboard page was removed at the team's request (CR-24). Its service function, `get_dashboard()`, remains because evaluation task AH-T13 uses it.
- The service also supports recurring stays. Their browser controls are pending. The approval policy for recurring requests and the same-day submission policy are open. The demo rejects past calendar dates and uses Africa/Cairo for campus schedules and newly recorded timestamps.
- Visitor requests follow the Visitor requirements PDF. There are no national ID fields until Facilities decides which details are needed (CR-09). Rejection reasons are visible only to staff, and students cannot edit or cancel visitor requests yet (CR-13, CR-14).
- `app.py` contains the local demo. `after_hours.py` and `visitor_requests.py` handle the SQLite services.
- The [D1 task specs](D1-After-Hours-Tasks.md) trace each task to a requirement and list its acceptance check. The [D1 agent work log](docs/D1-Agent-Work-Log.md) records agent work, review outcomes, and usage.
- For D2, see the [After-Hours specs](D2-After-Hours-Tasks.md), [Visitor specs](D2-Visitor-Tasks.md), [traceability table](docs/d2/D2-Traceability.md), and [change-request log](docs/d2/D2-Change-Request-Log.md). The [release notes](RELEASE-NOTES.md) list what changed in this release and the known issues. To rebuild `docs/d2/D2-Report.pdf` from `docs/d2/D2-Report.md`, run `py -m pip install markdown`, then `py scripts/build_report_pdf.py`. This needs Chrome or Edge, and the script prints the page count.
- The [evaluation harness](evaluation/README.md) runs repeated agent tests and checks for regressions. It runs the team's Lab 6 agent on 10 tasks and checks for regressions. Results are in `evaluation/results/`.
