# Deliverable 3 · Peer Contribution Log

CS495 · Facilities Department System (After-Hours Access & Visitor Requests) · Release 1.0 (`final`)

> *Review note: Confirm individual D3 contributions and Week 15 defense section assignments with all three teammates before submitting the `final` tag.*

## Mahy Emadeldin

**Evaluation harness, security guardrails, and Visitor Requests**

Owned the Docker evaluation harness, regression gate, and host-side security guardrails (`evaluation/guardrails.py`, `evaluation/test_security.py`, and pre-grade verification). Reviewed the Visitor Requests validation fixes (`DEF-INT-01`, `DEF-INT-02`), regression tests, and Lab 14 red-team threat model.

## Ezzeldin Mohamed

**After-Hours workflows, defect triage, and requirements traceability**

Owned the After-Hours Access service and browser workflows (full editing, reapproval, cancellation, notifications, Facilities history, and CR-18 request versioning), defect triage (`docs/d3/D3-Defect-Log.md`), change-request log maintenance (`docs/d2/D2-Change-Request-Log.md`), and Release 1.0 traceability (`docs/d3/D3-Traceability.md`).

## Magdy Omar

**Live D3 evaluation, cost analysis, legibility, and Final Report**

Executed the live D3 evaluation trial (`d3-trial-01`) and full 50-run final suite (`d3-final`, 38/50 = 0.76, `gate.py` PASS), analyzed D1–D3 cost and efficiency trends, updated `AGENTS.md`, `README.md`, and `RELEASE-NOTES.md` for clean-checkout reproducibility, and prepared the D3 Final Report (`docs/d3/D3-Report.md` / `.pdf`) and Week 15 demo walkthrough.

## Shared Review & Defense Accountability

Every teammate reviews diffs across their area and understands the entire repository — including `app.py`, `after_hours.py`, `visitor_requests.py`, `evaluation/`, and `evaluation/guardrails.py` — so any member can answer questions about both human-written and agent-written code during the Week 15 live defense.
