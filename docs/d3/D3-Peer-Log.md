# Deliverable 3 · Peer Contribution Log

CS495 · Facilities Department System (all seven modules, CR-26) · Release 1.0 (`final`)

The project team conducted both internal security rounds. Mahy reviewed the three agent changes and reran all three visitor regression cases. On 23 December 2026 the team approved the exact role menus (CR-27) and staff maintenance reporting with private reports and separate technician alerts (CR-42). The team also approved typed maintenance locations with a required building and room or area and an optional floor (CR-51). Mahy communicated all three decisions.

## Mahy Emadeldin

**Evaluation harness, security guardrails, and Visitor Requests**

Owned the Docker evaluation harness, regression gate, and host-side security guardrails (`evaluation/guardrails.py`, `evaluation/test_security.py`, and pre-grade verification). Reviewed the Visitor Requests validation fixes (`DEF-INT-01`, `DEF-INT-02`), regression tests, and Lab 14 red-team threat model.

## Ezzeldin Mohamed

**After-Hours workflows, the five CR-26 modules, defect triage, and requirements traceability**

Owned the After-Hours Access service and browser workflows (full editing, reapproval, cancellation, notifications, Facilities history, and CR-18 request versioning), defect triage (`docs/d3/D3-Defect-Log.md`), change-request log maintenance (`docs/d2/D2-Change-Request-Log.md`), and Release 1.0 traceability (`docs/d3/D3-Traceability.md`).

Directed the agent-assisted build of the five modules the instructor added under CR-26: Complaints, Golf Cart Transportation, Locker Rental, Lost and Found, and Maintenance. Wrote the specs from the module PDFs (`D3-Module-Tasks.md`, 46 requirements), had failing acceptance and browser tests written before the code, and reviewed the resulting services and pages. Re-checked the finished modules against their PDFs, which led to CR-42 to CR-48 (staff maintenance reporting, the resolved complaints page, locker update and deactivation, and a fixed notification bug). Updated the D3 report, work log, change-request log, `README.md`, `AGENTS.md`, and `RELEASE-NOTES.md` for all seven modules.

## Magdy Omar

**Live D3 evaluation, cost analysis, legibility, and Final Report**

Executed the live D3 evaluation trial (`d3-trial-01`) and 50-run pre-v3 experiment (`d3-final`, 38/50 = 0.76, `gate.py` PASS), analyzed D1–D3 cost and efficiency trends, updated `AGENTS.md`, `README.md`, and `RELEASE-NOTES.md` for clean-checkout reproducibility, and prepared the D3 Final Report (`docs/d3/D3-Report.md` / `.pdf`) and Week 15 demo walkthrough.

## Shared Review & Defense Accountability

Every teammate reviews diffs across their area and understands the entire repository — including `app.py`, `after_hours.py`, `visitor_requests.py`, the five CR-26 service files, `facilities_common.py`, `evaluation/`, and `evaluation/guardrails.py` — so any member can answer questions about both human-written and agent-written code during the Week 15 live defense.
