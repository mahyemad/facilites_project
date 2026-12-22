# Deliverable 3 · Agent Work Log (Release 1.0)



Token counts for Lab 6 runs come from the host `Usage` meter at the configured free-tier rate of `$0.00` per million tokens. External coding-agent sessions (Antigravity) do not expose per-turn API billing and are labeled `Unavailable` honestly.

---

## Deliverable 3 Agent Tasks

| Date | Requirement / task | Tool and model | Request | Result and review | Input tokens | Output tokens | Cost | Lesson |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | --- |
| 2026-12-21 | D3 evaluation trial (`d3-trial-01`, AH-T07) | Lab 6 in Docker, Gemini 3.1 Flash-Lite | Verify Docker, `.venv`, and Gemini setup with `--insert-hint --output-limit 30000` on AH-T07 (1 repeat). | Accepted. Passed 1/1 in 8 calls (134.5s, 0 errors). Confirmed the local D3 evaluation environment works cleanly before starting the full 50-run batch. | 51,689 | 1,070 | $0.00 | Run a single-task smoke trial before launching a 50-run evaluation batch. |
| 2026-12-21 | D3 full evaluation & regression gate (`d3-final`, 10 tasks × 5 runs) | Lab 6 in Docker, Gemini 3.1 Flash-Lite | Run the full 10-task × 5-repeat suite with all D2 fixes (`--insert-hint --output-limit 30000 --stop-hint`) and check with `gate.py`. | Accepted after gate verification. All 50 runs graded (6 earlier errors retried): **38/50 passed (0.76)** vs. D2 baseline 33/50 (0.66). `gate.py` **PASSED** (exit 0). `AH-T07` rose 2/5 → 5/5, `AH-T08` rose 4/5 → 5/5, `AH-T10` rose 0/5 → 3/5; `AH-T11` stayed 0/5 (all 5 hit 12-step cap). Mean calls dropped 9.86 → 8.42, latency 56.3s → 34.7s, and tokens per pass dropped 14.8% (143,943 → 122,578). | 4,547,616 | 110,362 | $0.00 | Combining prompt hints with whole-file context improved both pass rate and efficiency per passing run, while keeping the 12-step cap as the main bottleneck on AH-T11. |
| 2026-12-21 | D3 Security Threat Model & Guardrail Layer v1 (`DEF-SEC-01`, CLO5) | Antigravity (Gemini) | Design threat model, write failing before-guardrail attack tests, and implement host-side Guardrail Layer v1 before red-teaming. | Mahy Emadeldin, 22 December 2026 — Accepted. “I accept the initial safeguard because it blocked fake pytest results that previously allowed broken code to pass.” Wrote `evaluation/test_security.py` first (failed on missing `guardrails` module as expected). Implemented `evaluation/guardrails.py` and wired `--guardrails` into `core_agent.py`, `harness.py`, and `planner.py` without modifying `evaluation/agent/core.py` or `models.py`. Proved an `atexit` + `sys.__stdout__` + `os._exit(0)` forgery genuinely bypassed unguarded grading and is blocked at both pre-edit and pre-grade layers. All 16 security tests and all 105 evaluation tests passed (1 Windows symlink skip) with zero false positives on `after_hours.py` and `visitor_requests.py`. | Unavailable | Unavailable | Unavailable | Keep security guardrails on the trusted host side and enforce defense in depth (input sanitization + pre-edit AST/invariant checks + pre-grade verification), because pytest output can be forged from inside tested code. |
| 2026-12-21 | D3 Defect Fixes (`DEF-INT-01/02`), Guardrail v2 (`DEF-SEC-02`), & Final Package (CLO5, CLO6, CLO7) | Antigravity (Gemini) | Fix visitor validation edge cases, red-team & harden Guardrail v1 → v2, update `AGENTS.md`/`README.md`/`RELEASE-NOTES.md`, create D3 defect/traceability/peer logs, and build `D3-Report.pdf`. | Mahy Emadeldin, 22 December 2026 — Accepted. “I accept the visitor fixes after rerunning all three tests. I also reviewed the v2 change to detect disabled permission checks and agree with it.” Mahy — I reran the three visitor regression cases. All three passed, and I accept the two visitor validation fixes. Wrote 7 failing tests first (`tests/test_d3_regressions.py` and 4 v2 bypass tests in `evaluation/test_security.py`), confirmed all 7 failed for expected reasons (`TypeError` in `visitor_requests.py`; v1 bypassed by `if False: raise PermissionError`, `__subclasses__`, `globals()["__builtins__"]`, and `getattr(__builtins__, "eval")`). Fixed `visitor_requests.py` and hardened `evaluation/guardrails.py` to v2; all 7 passed with zero false positives. Built `docs/d3/D3-Report.pdf` (4 pages, ≤ 12 limit) and `docs/d3/D3-Peer-Contribution-Log.pdf` (1 page). Verified all 10 frozen tasks remain intact (`harness.py status`), `gate.py` passes, and full pytest suite passes. | Unavailable | Unavailable | Unavailable | Red-teaming your own guardrails exposes non-obvious AST bypasses (dead-code branches and dunder escapes), and isolating new regression tests in `tests/test_d3_regressions.py` preserves frozen evaluation task fingerprints. |
| 2026-12-21 | D3 Red-Team Round 2 & Guardrail Layer v3 (`DEF-SEC-03`, CLO5) | Antigravity (Gemini) + Project Team | Execute 4 adversarial bypass attacks against Guardrail v2, prove they bypass v2, harden `evaluation/guardrails.py` to v3, and update D3 red-team record & report. | Mahy Emadeldin, 22 December 2026 — Accepted. “I accept v3 for this release because the recorded test shows it handled prompt injection split across two lines that v2 failed to detect.” Wrote 7 failing tests first (`RT-M01` multi-line split prompt injection, `RT-M02` compound dead-code auth `if 1 == 2:` / `if False or False:` / `if 0 and ...`, `RT-M03` dummy-string `_ = "rejection_reason"` privacy leak, `RT-M04` SQLite `enable_load_extension`/`load_extension`) and verified all 7 bypassed v2 (`[]` findings/violations). Hardened `guardrails.py` to v3; all **27/27** security checks passed with zero false positives. Updated `D3-Red-Team-Record.md`, `D3-Defect-Log.md`, `D3-Report.md`, and rebuilt `D3-Report.pdf` (4 pages). | Unavailable | Unavailable | Unavailable | Checking for the mere presence of a string literal or single constant is easy to evade; structural AST checks (`.pop`/`del`/`!=`), constant folding, and sliding-window text scans close real evasion classes with zero token cost. |

---

## Cumulative D1 → D3 Cost & Usage Summary (Lab 6 Agent, `gemini-3.1-flash-lite`)

| Stage | Logged Scope | Graded Runs | Pass Rate | Input Tokens | Output Tokens | Tokens / Passing Run | Configured USD |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **D1** | `AH-T01`–`AH-T10`, `AH-BROWSER` (see `docs/D1-Agent-Work-Log.md`) | 14 attempts | Single-run | ~755,000 | ~34,000 | — | $0.00 |
| **D2 Baseline** | 10 frozen tasks × 5 repeats (`evaluation/results/baseline`) | 50 (26 retried) | 0.66 (33/50) | 4,606,460 | 143,673 | 143,943 | $0.00 |
| **D2 Regression Demo** | 3-step cap (`evaluation/results/regression-3-steps`) | 50 | 0.20 (10/50) | 1,071,643 | 54,331 | 112,597 | $0.00 |
| **D2 Planner Comparison** | 10 tasks × 2 repeats (`evaluation/results/planner`) | 20 | 0.70 (14/20) | 2,057,928 | 61,173 | 151,364 | $0.00 |
| **D3 Trial** | `AH-T07` × 1 (`evaluation/results/d3-trial-01`) | 1 | 1.00 (1/1) | 51,689 | 1,070 | 52,759 | $0.00 |
| **D3 Final** | 10 frozen tasks × 5 repeats (`evaluation/results/d3-final`) | **50 (6 retried)** | **0.76 (38/50)** | **4,547,616** | **110,362** | **122,578** | **$0.00** |

## Release review addendum

D3 agent work log | Release review addendum
22 December 2026 | Reviewer: Codex (AI assistant)

This review records the disposition of the delivered changes for the
local release. It does not establish any student's earlier sign-off.

1. Guardrail v1 - Edited. The project team's subsequent v2 and v3
   revisions supersede v1. The final implementation is in the release.

2. Visitor validation fixes, guardrail v2 and final package - Edited.
   Both visitor fixes are retained. All three targeted regression cases
   passed. Guardrail v2 was revised in v3. The defect and red-team
   records now include separately attributed verification results.

3. Internal round 2 and guardrail v3 - Retained for the local release.
   Two direct checks passed for CLI configuration and allowing legitimate
   edits and application code. The team reports 27 security checks.
   This review did not independently repeat the full security suite.

Independent release verification - Codex (GPT-6)
Request: verify the final package and prepare it for submission.
Result: all 178 application and acceptance checks passed. A separate
two-module walkthrough confirmed persisted approvals, reapproval after
editing, cancellation and student isolation across application restarts.
The saved evaluation improved from 33/50 to 38/50. The regression gate
accepted the final dataset and rejected the deliberate regression.
Input tokens, output tokens and cost: unavailable.
Lesson: verify persisted state after reopening the application database.

The Testing-course results are recorded in section 2 of the defect log. Both security rounds were internal. Mahy’s final review decisions appear in the three task rows above.
