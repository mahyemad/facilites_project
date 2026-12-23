# Agent instructions for the Facilities project (Release 1.0)

## Before editing

- Read the assigned task and its acceptance check in [D1-After-Hours-Tasks.md](D1-After-Hours-Tasks.md), [D2-After-Hours-Tasks.md](D2-After-Hours-Tasks.md), [D2-Visitor-Tasks.md](D2-Visitor-Tasks.md), or [D3-Module-Tasks.md](D3-Module-Tasks.md), and check [docs/d2/D2-Change-Request-Log.md](docs/d2/D2-Change-Request-Log.md) and [docs/d3/D3-Defect-Log.md](docs/d3/D3-Defect-Log.md). Use requirement, task, or defect IDs in work logs and review notes.
- Run the task's acceptance or regression check **before** implementation and record the result. For a missing feature or defect fix, confirm that the check fails for the expected reason first.
- Keep changes within the assigned task. Preserve existing request data, status rules, version checks, privacy rules (never leak internal `rejection_reason` to students), and role/ownership boundaries.

## Codebase map and conventions

- `app.py` — Local WSGI demo for all seven modules: **After-Hours Access**, **Visitor Requests**, and the five CR-26 modules (Python standard library only; one built-in style sheet, no external files, CR-49). Always derive the acting user ID and role from the server-side session cookie, escape all user-supplied HTML, enforce POST-only state changes, and include the hidden `version` field in After-Hours decision forms.
- `after_hours.py` — SQLite service for After-Hours Access (single-day requests, full edits + reapproval, optimistic `version` check, cancellations, notifications, history, service-only recurring stays, and service-only `get_dashboard()`).
- `visitor_requests.py` — SQLite service for Visitor Requests (submission/validation, owner-scoped reads, staff queue/decisions, audit history, and notifications).
- `complaints.py`, `golf_cart.py`, `lockers.py`, `lost_found.py`, `maintenance.py` — SQLite services for the five modules added under CR-26 (specs in [D3-Module-Tasks.md](D3-Module-Tasks.md)). They share helpers in `facilities_common.py`. Invalid input raises `ValueError(field)`, a wrong role raises `PermissionError`, and a wrong state returns `False` or `None`. Each uses its own table names in the shared SQLite file. Staff-only reasons and notes (complaint notes, golf cart decline reasons, maintenance rejection reasons, lost-and-found finder IDs) never reach students.
- Pages for all seven modules live in `app.py`, one section per module, with shared helpers (`layout`, `input_field`, `select`, `button_form`, `Request`) at the top. Each new module's names start with its module name (for example `COMPLAINTS_STUDENT`, `lockers_finance`). `app.py` derives the role from the session, refuses wrong-role path prefixes (`PATH_ROLES`) with 403, and passes each request to the role's `HANDLERS`.
- Acceptance files are named after their task ID, as before: `acceptance/cm_t01.py`, `gc_t01.py`, `lk_t01.py`, `lf_t01.py`, and `mt_t01.py` for the five CR-26 services.
- Roles: `student`, `facilities`, `facilities_head` (Complaints), `finance` (locker payments), `technician` (own maintenance tasks). Every role can also report maintenance problems at `/maintenance` (CR-42).
- All timestamps use `Africa/Cairo` (`zoneinfo.ZoneInfo("Africa/Cairo")`); on Windows, install `tzdata`. Save status changes, audit entries, and notifications in a single SQLite transaction, and preserve existing databases when migrating schemas.
- `evaluation/` — Docker-sandboxed evaluation harness (`harness.py`), regression gate (`gate.py`), host-side security guardrails (`guardrails.py`), host broker (`core_agent.py`), planner comparison (`planner.py`), failure analyzer (`analyze.py`), and the unchanged Lab 6 / Lab 9 agent files in `evaluation/agent/`.

## Verification commands

Run all commands from the repository root (use `python` on Windows inside `.venv`, or `python3` on macOS/Linux):

| Action | Command |
| --- | --- |
| Start the local demo | `python app.py` (open `http://127.0.0.1:8000/login`) |
| Run app, service, and acceptance checks (371 checks) | `python -m pytest -q tests acceptance docs/d3/testing` |
| Run all checks including evaluation & security (488 checks; one symlink check skips on Windows without symlink permission) | `python -m pytest -q tests acceptance docs/d3/testing evaluation` |
| Check frozen evaluation tasks | `python evaluation/harness.py status` |
| Run the regression gate against the D2 baseline | `python evaluation/gate.py evaluation/results/baseline/results.json evaluation/results/d3-final/results.json` |
| Run the security before/after suite | `python -m pytest -v evaluation/test_security.py` |

Every assigned check and existing regression check must pass before a change is ready for review. Never alter or weaken an acceptance test to make code pass; if a check is wrong, report the evidence to the human reviewer.

## Agent controls and security guardrails

- Run the Lab 6 agent (`evaluation/agent/core.py`) only inside Docker (`facilities-eval:1`) with `--network none`, `--read-only`, `--cap-drop ALL`, memory/PID/CPU caps, and no API keys or project solutions mounted.
- Keep `evaluation/agent/core.py` and `evaluation/agent/models.py` unchanged so evaluation runs exercise the team's Lab 6 / Lab 9 code.
- **Allow:** listing files, reading task files, and running the task's configured pytest files.
- **Ask:** human approval before any write to the assigned target file (`after_hours.py`, `visitor_requests.py`, or `app.py`).
- **Evaluation auto-edit rule (CR-23):** Evaluation runs may automatically approve edits to the assigned target file inside the agent container. Ezzeldin Mohamed approved this on 2026-12-02 for the D2 baseline and comparison. The harness blocks changes to other files, and a teammate reviews the transcripts and changes. See [evaluation/README.md](evaluation/README.md).
- **Security guardrails (`--guardrails`, CLO5):** Use `evaluation/guardrails.py` on the trusted host side to sanitize untrusted specs/comments/tool output (stripping invisible Unicode and quarantining prompt-injection directives), block unsafe imports/calls/dunder escapes and security-invariant downgrades (`PermissionError`, `rejection_reason` filtering, deleted baseline functions) before approval, and re-verify the target file before grading. See [docs/d3/D3-Red-Team-Record.md](docs/d3/D3-Red-Team-Record.md).
- **Deny:** all other tools and writes, including acceptance test edits, arbitrary shell commands, and modifying frozen starting files without team review and re-freezing.
- **Data safety:** Use only synthetic or anonymized data. Never commit or paste API keys, credentials, auth tokens, or personal information into prompts, output, files, or Git.
- **Caps:** 12 model calls and `$0.25` estimated cost per run (`PRICE_IN` / `PRICE_OUT` in USD per million tokens).

## Defect workflow, human review, and work log

- Log every defect (from the Testing course or internal audit) in [docs/d3/D3-Defect-Log.md](docs/d3/D3-Defect-Log.md) with a triage decision (`Fixed`, `Deferred`, or `Rejected` with reason). Every fix must include a regression test written first.
- A teammate reviews every agent-generated diff and reruns all checks before merge.
- Record every non-trivial agent run in [docs/D1-Agent-Work-Log.md](docs/D1-Agent-Work-Log.md) with date, requirement/task/defect ID, tool and model, request, review outcome, input/output tokens, configured cost, and one lesson. Include failed attempts and label missing usage honestly as `Unavailable`.
