# Release notes · D2 Release Candidate 1

Date: 2026-12-02. This release is for the Testing course. It uses synthetic accounts and local SQLite only, so do not enter real data.

## How to run

Use the [D2 release at commit `85dd2bf`](https://github.com/mahyemad/facilites_project/tree/85dd2bf12e2a90b8c43c82d0295e2dc901a65713) and run commands from the repository root. Start the demo with `python3 app.py` on macOS or Linux, or `py app.py` on Windows. On Windows, first run `py -m pip install tzdata`. Open [the local sign-in page](http://127.0.0.1:8000/login) and use the synthetic accounts.

With pytest installed, run `python3 -m pytest -q tests acceptance` on macOS or Linux, or `py -m pytest -q tests acceptance` on Windows. A clean copy passes all 175 app and acceptance checks. The tagged README includes a [demo walkthrough](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/README.md#run-the-demo) and [test setup](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/README.md#run-the-checks).

## Reproduce the evaluation checks

Use Python 3.10 or newer. Install the test dependencies with `python -m pip install pytest anthropic`, adding `tzdata` on Windows. From the tagged repository root, run `python -m pytest -q tests acceptance evaluation`. The clean Python 3.13 export passed 265 tests. Use the command for your installed interpreter, such as `python3` or `py`.

The saved gate demonstration runs offline and returns exit code 1 because the reduced step limit causes a regression.

```sh
python evaluation/gate.py evaluation/results/baseline/results.json evaluation/results/regression-3-steps/results.json
```

The evaluation README documents live Docker runs. The archived results identify the earlier runner by fingerprint; an exact live rerun requires that snapshot.

## What's new since D1

**After-Hours Access**

- Students can edit every field of an upcoming request before it starts (AH-R09, §3). Changing the date, hours, or location of an approved request sends it back for approval (§7C, CR-03).
- Students can cancel upcoming requests in the browser (AH-R08).
- In-app notifications cover submissions, decisions, changes, and reapproval (AH-R07, §§5, 11).
- Facilities can see each pending request's history, including old and new values (§6).
- If a request changes after the Facilities queue is opened, decisions on that request are blocked until Facilities reviews the latest details (CR-18).
- The After-Hours service can produce Facilities dashboard data (`get_dashboard()`, AH-R13, §14). The team removed the dashboard page, so this data is not available in the demo (CR-24).
- Fixed: if saving a rejection failed partway through, the database could stay locked.

**Visitor Requests (new)**

- Students submit visitor requests and see their own requests, statuses, and notifications (VR-R01 to VR-R03, VR-R06).
- Facilities reviews pending requests, earliest visit first, and approves or rejects them. Rejection reasons are optional and visible only to staff. Each decision records the reviewer and time (VR-R04, VR-R05).

## Known issues and limits

- **Sign-in:** the demo uses synthetic local accounts, plain HTTP, and server-side sessions that are lost when the server restarts. There is no university sign-in or HTTPS (CR-17).
- **Policies waiting for Facilities:** the reapproval rule (CR-03), dashboard rules and faculty grouping (CR-20), when students can see rejection reasons (CR-13, CR-19), and visitor ID details (CR-09) are interpretations or open questions.
- **Not included yet:** After-Hours queue filters and the building filter for approved stays (AH-R11, AH-R12), overlapping-request checks (AH-R14), Visitor search and filters (VR-R07), and duplicate checks (VR-R08).
- **Recurring requests:** the service can save recurring stays, but there are no browser pages for them. Recurring dates cannot be approved, rejected, or cancelled (CR-04).
- **Visitor Requests:** students cannot edit or cancel visitor requests (CR-14). Decision history is not shown in the browser. Approval does not notify Security (CR-16).
- **Decisions without a version:** the app accepts approve and reject requests that have no version, so the D1 tests keep working. The queue's approve and reject forms always include a version (CR-18).
- **Departures:** actual departures are not recorded (CR-08).
- **Dashboard:** no dashboard page is available. The service data is kept for evaluation task AH-T13 (CR-24).
