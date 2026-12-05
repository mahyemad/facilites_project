# Facilities System · CS495 Deliverable 2 Evidence Pack

**Team:** Mahy Emadeldin, Ezzeldin Mohamed, Magdy Omar · **Release:** D2 Release Candidate 1 · **Evidence dates:** 2–5 December 2026 · **RC1 commit:** `85dd2bf`

## 1. Delivered scope

D2 covers two modules from the Facilities requirements. **After-Hours Access** builds on the D1 demo. **Visitor Requests** is new. All other modules are outside the D2 scope. The instructor confirmed this scope during the requirements course (CR-01). [D2-Traceability.md](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/docs/d2/D2-Traceability.md) maps each requirement to its task, test, and status. [D2-Change-Request-Log.md](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/docs/d2/D2-Change-Request-Log.md) records 24 scope decisions, interpretations, and open questions. None of these were dropped without being recorded.

| Committed requirement | Task | Acceptance or workflow check |
| --- | --- | --- |
| AH-R01 Submit | AH-T01, AH-BROWSER | test_after_hours_app.py |
| AH-R02 Validate | AH-T02, AH-BROWSER | test_after_hours.py, test_after_hours_app.py |
| AH-R03 Review and approve | AH-T03, AH-T12 | test_after_hours_app.py, ah_t12.py |
| AH-R04 View own requests | AH-T04, AH-BROWSER | test_after_hours.py, test_after_hours_app.py |
| AH-R05 Audit decisions | AH-T05, AH-T06, AH-T11 | test_after_hours.py, test_after_hours_changes_app.py |
| AH-R06 Reject | AH-T06, AH-T12 | ah_t06.py, test_after_hours_stale_decision_app.py |
| AH-R07 Acknowledge and notify | AH-T07, AH-T11 | ah_t07.py, test_after_hours_changes_app.py |
| AH-R08 Cancel | AH-T08, AH-T11 | ah_t08.py, test_after_hours_changes_app.py |
| AH-R09 Edit | AH-T09, AH-T11, AH-T12 | ah_t11.py, test_after_hours_changes_app.py |
| VR-R01 Submit | VR-T01, VR-BROWSER | vr_t01.py, test_visitor_app.py |
| VR-R02 Validate | VR-T01, VR-BROWSER | vr_t01.py, test_visitor_app.py |
| VR-R03 View own requests | VR-T02, VR-BROWSER | vr_t02.py, test_visitor_app.py |
| VR-R04 Review and decide | VR-T03, VR-BROWSER | vr_t03.py, test_visitor_app.py |
| VR-R05 Audit decisions | VR-T04, VR-BROWSER | vr_t04.py, test_visitor_app.py |
| VR-R06 Notify the student | VR-T05, VR-BROWSER | vr_t05.py, test_visitor_app.py |

All listed checks pass. The committed workflows are available in the demo within the limits in the traceability table. For VR-R05, the browser records decisions and audit history is exposed through the service. For After-Hours, recurring requests, dashboard data, and approved stays by date are service-only. Filters and overlap or duplicate checks remain outside the demonstrated workflows.

We checked the D1 backlog against each source PDF before building. The D1 backlog allowed only room changes on pending requests. After-Hours §3 confirms that students can edit or cancel requests before a stay begins, so AH-T11 adds full editing. Following the §7C recommendation, changing the date, hours, or location of an approved request returns it for approval. The Facilities head still needs to confirm this policy (CR-03).

Decisions made from the Facilities queue include the request version the reviewer saw. If a student edits the request after the queue opens, the app blocks that decision and asks the reviewer to reload (CR-18). We wrote each acceptance check before implementation and confirmed that it failed for the expected reason. All 175 app and service checks pass, including on a clean copy with a new Windows environment.

## 2. Evaluation harness and regression gate

The harness ([evaluation/README.md](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/evaluation/README.md)) runs our Lab 6 agent on 10 tasks from this repository, 5 times each. Nine tasks are After-Hours service tasks. VR-T01 asks the agent to create the Visitor service. Each task has frozen starting code without the finished feature, the task's spec, and its acceptance and regression tests. Fingerprints detect any change to these inputs. Results from different versions cannot be mixed or compared.

**Agent under test.** The agent is a team member's completed Lab 6 `core.py`, copied without changes. The team has not confirmed that it is the version used in D1. It uses the Lab 9 Gemini adapter, `gemini-3.1-flash-lite`, a 12-step limit, and a $0.25 cost limit. Usage was recorded at the configured free-tier rate of $0, as in D1.

**Controls.** Each run uses two containers. The agent container has no network access, API key, or project files. It can change only the run's workspace. The host makes the Gemini calls, counts tokens, and enforces the limits. It also approves edits only to the task's target file. AGENTS.md was updated so evaluation runs can approve those edits automatically. A separate grading container copies only the target file into a clean folder with the original tests. The run fails if the agent changes any other file, skips tests, or exits early. API and Docker problems are recorded as errors, not failures, and only errors are rerun.

**Baseline results.** The baseline used `gemini-3.1-flash-lite` with 5 graded runs per task. Each approximate 95% interval is a Wilson interval. [Baseline results](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/evaluation/results/baseline/results.json).

| Task | Passed | Pass rate | Standard deviation | Approx. 95% interval | Mean tokens per run |
| --- | --- | --- | --- | --- | --- |
| AH-T04 owner-scoped reads | 5/5 | 1.00 | 0.00 | 0.57–1.00 | 118,893 |
| AH-T06 rejection | 4/5 | 0.80 | 0.45 | 0.38–0.96 | 82,913 |
| AH-T07 notifications | 2/5 | 0.40 | 0.55 | 0.12–0.77 | 88,212 |
| AH-T08 cancellation | 4/5 | 0.80 | 0.45 | 0.38–0.96 | 85,313 |
| AH-T09 room edits | 5/5 | 1.00 | 0.00 | 0.57–1.00 | 74,060 |
| AH-T10 recurring stays | 0/5 | 0.00 | 0.00 | 0.00–0.43 | 98,885 |
| AH-T11 full edits and reapproval | 0/5 | 0.00 | 0.00 | 0.00–0.43 | 158,105 |
| AH-T12 request version | 4/5 | 0.80 | 0.45 | 0.38–0.96 | 130,458 |
| AH-T13 dashboard data | 4/5 | 0.80 | 0.45 | 0.38–0.96 | 94,148 |
| VR-T01 new Visitor service | 5/5 | 1.00 | 0.00 | 0.57–1.00 | 19,040 |

Of the 50 runs, 33 passed (0.66). The five repeats had pass rates of 0.80, 0.70, 0.60, 0.60, and 0.60. Their mean was 0.66, their standard deviation was 0.09, and the difference between the highest and lowest rates was 0.20. Three tasks always passed, two always failed, and five had mixed results. With only five runs, the intervals are wide. For example, 5/5 means a pass rate of at least about 0.57, not that the agent always passes.

**API errors and quota.** The free tier allows 500 requests per day for each model and Google project. The baseline used that allowance by 12:39 on 2 December, so the last four runs used a teammate's key. API problems were recorded as errors, not failures, and only errors were rerun. These included 120-second timeouts, HTTP 503 errors, and HTTP 429 errors after the quota ran out. Getting 50 graded baseline runs took 76 attempts. All 26 earlier error attempts are kept as `run-XX.error-N`, and none were counted as agent failures. Usage recorded for the 50 graded runs was 4.61 million input and 144,000 output tokens.

**Gate.** `gate.py` compares new results with the baseline only when both use the same frozen tasks, number of repeats, and kind of run. Every expected run must also be graded. It fails if the overall pass rate drops by **more than 0.10** or any one task's pass rate drops by **more than 0.40**. We set these limits from the baseline noise before running the comparison. With a standard deviation of 0.09 across repeats, the mean of five repeats has a standard error of about 0.04. A drop of more than 0.10 is therefore more than about two standard errors. For one task, five runs give only 0, 0.2, 0.4, and so on. The 0.40 task limit allows a loss of up to two passes. It fails at three, which is a large drop that the overall rate could hide. A drop of 0.10 or less is treated as noise, so the gate cannot detect smaller regressions with five repeats.

**Gate demonstration.** We introduced a regression by running the same agent and tasks with a 3-step limit instead of 12. All 50 runs were graded, and the gate **failed with exit code 1**. The same gate returned 0 when the baseline was compared with itself. [Three-step results](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/evaluation/results/regression-3-steps/results.json).

| | Baseline (12 steps) | Regression (3 steps) |
| --- | --- | --- |
| Overall pass rate | 0.66 (33/50) | 0.20 (10/50) |
| Gate result | — | **FAIL:** a drop of 0.46, compared with the 0.10 limit |
| Tasks over the 0.40 task limit | — | 6: AH-T04, AH-T06, AH-T08, AH-T09, AH-T12, and AH-T13 (for example, AH-T06 fell from 0.80 to 0.00) |

The 3-step runs used 3 calls each and 1.13 million tokens in total. That was cheaper, but most tasks failed. Before this run, fake-model checks showed that the gate refuses to compare incomplete, mismatched, or invalid results (exit code 2).

## 3. Failure diagnosis

We checked each failure with `evaluation/analyze.py` and the saved transcripts. The table covers all 17 baseline failures and 33 passes. A run can show more than one pattern.

| Pattern | Failed (17) | Passed (33) |
| --- | --- | --- |
| At least one edit failed because its `old` text did not match the file | 16 | 12 |
| `read_file` output was cut off at 6,000 characters | 13 | 18 |
| An applied edit removed a function definition | 11 | 7 |
| **The final file was missing a function from the starting code** | **9** | **0** |
| The agent kept running passing tests until it was stopped as "stuck" | 0 | 24 |

The applied-edit count includes intended replacements.

**Failure 1: new code replaced existing code (prompt).** *Evidence:* in AH-T11 run 2, the agent added `edit_request` with an edit whose `old` text was the whole `submit_request` function and whose `new` text contained only `def edit_request(...)`. That deleted `submit_request`, so the tests that import it failed with `ImportError ... submit_request`. In the full baseline, 9 of 17 failures ended with a function from the starting code missing. None of the 33 passes did. *Why this is a prompt problem:* the D1 launcher told the model to "replace a unique nearby line with that line and the new function". Our D2 runner did not include that instruction. The model had the information and ability it needed, but not instructions for using a snippet-replacement tool to add code. *Fix:* restore the instruction with `--insert-hint`. *Rerun (2 and 5 December):* all six `--insert-hint` runs were graded. Fewer final files were missing a starting function: AH-T11 fell from 5/5 in the baseline to 2/3, and AH-T10 fell from 2/5 to 0/3. Neither task passed, because every AH-T11 run still had failed edits (Failure 2). The insertion fix therefore addresses this failure, but it is not enough on its own. The scripted regression check also confirms that the hint reaches the model when enabled. [Baseline traceback](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/evaluation/results/baseline/AH-T11/run-02/grade.txt) · [Prompt check](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/evaluation/test_fixes.py).

**Failure 2: edits failed because file reads were cut off (context).** *Evidence:* `core.py` shows the model only the first 6,000 characters of each tool result. The After-Hours service has 14,000–23,000 characters. In AH-T11 run 3, the model received `[truncated: 15460 more characters]` and never saw the rest of the file. In the same run, six edits failed with "No change". They targeted `submit_request` code that an earlier edit had deleted. The cut-off reads hid that change. In the full baseline, 16 of 17 failures included an edit that failed, and 13 of 17 included a cut-off read. *Why this is a context problem:* the model could not see the code it was asked to edit. *Fix:* show it up to 30,000 characters with `--output-limit 30000`. *Rerun (5 December):* we ran both fixes together, `--insert-hint --output-limit 30000`, using the same model, tasks, and step and cost caps as the baseline. In an isolated check, a marker beyond character 6,000 was hidden at the original limit and visible at the new limit. The live pass rates below measure the combined changes. [Baseline trace](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/evaluation/results/baseline/AH-T11/run-03/transcript.jsonl) · [AH-T07 reruns](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/evaluation/results/fix-both-ah-t07/results.json) · [AH-T11 reruns](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/evaluation/results/fix-both-ah-t11/results.json).

| Task | Setup | Passed | Edits that failed to apply | Final file missing a starting function | Tokens per run |
| --- | --- | --- | --- | --- | --- |
| AH-T07 | Baseline | 2/5 | 13 of 36 (36%) | 1/5 | 88,212 |
| AH-T07 | **Both fixes** | **4/5** | **4 of 32 (12%)** | 1/5 | 89,502 |
| AH-T11 | Baseline | 0/5 | 19 of 45 (42%) | 5/5 | 158,105 |
| AH-T11 | **Both fixes** | 0/3 | **5 of 27 (19%)** | **1/3** | 213,359 |

The combined changes improved AH-T07. On that task, the pass rate doubled from 0.40 to 0.80, and failed edits fell by two-thirds without extra cost. On AH-T11, both targeted problems became much less common, but the task still failed. The remaining failures were a syntax error, a wrong data conversion, and one deleted function, and every run reached the 12-step limit. AH-T11 is the largest task, so it may need more steps or a stronger model. The context fix added 35% more tokens on AH-T11 because the model reads whole files. These samples are small, with 3–5 runs per setup. The observed improvements are task-specific and their size is uncertain.

**Failure 3: false completion on AH-T06 (context).** On the frozen AH-T06 starting code, the original Lab 6 loop accepted a scripted “Done.” and stopped with `done (tests pass)` while the rejection feature was still absent. Its test command did not discover the task’s acceptance files. The runner now uses the task’s explicit test list for both the test tool and the completion check. With the same task and scripted response, the fixed runner recorded a graded failure and stopped with `gave up (said done twice, tests still fail)`. This offline check verifies the completion rule. The live baseline separately recorded 4/5 passes on AH-T06. [Regression test](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/evaluation/test_core_agent.py#L379).

**Open failure: wrong recurrence logic (model).** *Evidence:* in AH-T10 run 1, the spec says to "Keep recurrence separate from the single-day approval queue". The agent's code still listed recurring requests in that queue. Edits applied, and no function was deleted. The test failed because the pending list was not `[]`. All five baseline runs failed. In runs 2 and 4, other recurrence checks failed, and neither run deleted a function. *Why this is a model problem:* the prompt included the rule and the test, and the context showed the code. The model still did not apply the rule to every query. *Mitigation:* first, we tested whether a planning step that lists the rules the tests check would help. **It did not:** the planner setup also passed 0 of 2 AH-T10 runs (§4). Next, we ran AH-T10 three times with `gemini-3.5-flash`, a stronger model, using the same agent code as the baseline. It also passed 0 of 3, but it failed earlier for a different reason. In every run, it wrote its plan and code as text instead of calling `edit_file`. `core.py` treats a reply with no tool call as a claim of completion, so all three runs stopped without changing the file. Those runs ended before the recurrence rule could be tested. **The recurrence failure remains open.** A stronger model would need prompt or tool changes before it could be compared.

**Inefficiency: the agent did not stop after its tests passed.** This did not cause failures. In 24 of 33 passing runs, the agent reran its passing tests until `core.py` stopped it as "stuck". This used extra model calls. *Fix:* tell the agent to stop once the tests pass, with `--stop-hint`. *Rerun (5 December):* on AH-T09, the agent still passed 3/3. Calls fell slightly from 9.8 to 9.0 per run, and tokens hardly changed (74,060 vs 73,178). Only 1 of 3 runs stopped on its own, compared with 0 of 5 in the baseline. The other two still reran their tests until they were stopped. This is a small, uncertain improvement.

## 4. Architecture comparison

Both setups used the same 10 frozen tasks, model, and 12-step implementation limit. The **single agent** runs the `core.py` loop. The **planner, then implementer** adds one tool-free call that supplies up to eight planning steps to the same loop.

Because of the quota, the planner ran 2 times on each of the 10 tasks. It is compared with the matching baseline runs, repeats 1 and 2, for the same tasks.

| Setup | Pass rate | Calls per run | Tokens per run | Seconds per run | Configured USD per run |
| --- | --- | --- | --- | --- | --- |
| Single agent (baseline repeats 1–2) | 0.75 (15/20) | 10.1 | 97,320 | 55.7 | $0.00 |
| Planner, then implementer | 0.70 (14/20) | 11.0 | 105,955 | 83.7 | $0.00 |

The planner passed one fewer run, used 9% more tokens and one more call per run, and took longer. For each task, the two setups differed by at most one run. The planner did one run better on AH-T07, and one run worse on AH-T06 and AH-T08. Both setups passed 0/2 on AH-T10 and AH-T11. With two runs per task, the one-run difference in pass rate could easily be noise. The planner runs also happened while the laptop was low on memory, so the timing difference may partly reflect machine load. [Planner results](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/evaluation/results/planner/results.json).

**Decision: keep the single agent.** The planner did not improve the pass rate, cost more tokens and calls, and did not fix the tasks that always failed. Its main idea was to list the rules the tests check, but that did not stop the AH-T10 rule error. We would reconsider if a larger run showed the planner improving the pass rate by more than the gate's 0.10 noise limit.

## 5. Cost and AI use

The baseline, planner comparison, regression demonstration, and primary fix reruns used `gemini-3.1-flash-lite` at configured free-tier prices of $0. The three AH-T10 model-comparison runs used `gemini-3.5-flash` with configured prices of $0. The configured dollar limit never stopped a graded run. We compare token and call counts because the configured dollar cost was the same for both architectures.

| Task | D1 tokens (in + out), final logged run* | D2 baseline mean tokens per run (in + out) | D2 mean calls |
| --- | --- | --- | --- |
| AH-T04 | 28,669 + 1,674 | 115,573 + 3,321 | 10.4 |
| AH-T06 | 38,981 + 860 | 80,291 + 2,622 | 10.6 |
| AH-T07 | 52,120 + 1,658 | 85,808 + 2,404 | 11.0 |
| AH-T08 | 38,118 + 548 | 83,696 + 1,617 | 9.4 |
| AH-T09 | 100,690 + 3,245 | 72,369 + 1,692 | 9.8 |
| AH-T10 | 96,935 + 1,969 | 94,260 + 4,625 | 11.4 |

\*From [D1-Agent-Work-Log.md](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/docs/D1-Agent-Work-Log.md). Each D1 task was run once. The AH-T09 run reached the 12-step limit and was finished during review. The other runs listed here passed. The AH-T06 total excludes two earlier failed attempts, which used 49,117 input and 8,130 output tokens.

The D1 and D2 tasks are not directly comparable. D1 started each task from code that had just been written and kept the earlier D1 tests, while D2 starts from frozen code with only the task's tests. D2 also puts the whole starting file and the acceptance tests in the prompt, uses the snippet-edit tool for every task, and checks completion against the task's own tests. Across the 50 baseline runs, the agent made 9.9 calls per run on average and used 4.61 million input and 144,000 output tokens. Failed runs used more tokens than passed runs (118,038 vs 83,136), because many failures reached the 12-step limit. Dividing all baseline tokens by the 33 passes gives **143,943 tokens for each passing run**. This counts the cost of failed attempts against the passes.

**What we changed because of the cost data:**

- **Daily request quota:** one baseline with error reruns used the free tier's 500 requests per project per day. After that, we ran batches in order of priority, reran only errors, reduced the planner comparison to 2 repeats, and limited the fix reruns to the affected tasks. The remaining fix reruns were completed on 5 December with the next day's quota.
- **Extra calls after passing:** 24 of 33 passing runs kept running passed tests until `core.py` stopped them as "stuck". `--stop-hint` tells the agent to stop once the tests pass.
- **Prompt caching:** when we tested Claude Opus 5.5 as an alternative model, we enabled prompt caching. Without it, a single run with that model would cost about $0.40, which is more than the $0.25 limit.
- **Planner cost:** the planner added about 9% more tokens per run without improving the pass rate, so we kept the single agent (§4).
- **Context fix trade-off:** whole-file reads made AH-T11 runs 35% more expensive (213,359 vs 158,105 tokens). AH-T07 cost about the same (89,502 vs 88,212) and passed twice as often. We would keep the fix and also limit how often the agent rereads the file.
- **Stop instruction:** `--stop-hint` saved less than one call per run on AH-T09, so it barely affects cost.

Development sessions with Claude Code (Claude Opus 5.5) are recorded in the work log, with the tool and model for each entry. Token usage was unavailable for the logged Claude Code development sessions. The Visitor service and pages were not written by our own agent, so they are not used as evidence that it works (CR-22).

## 6. Release readiness and known issues

[RELEASE-NOTES.md](https://github.com/mahyemad/facilites_project/blob/85dd2bf12e2a90b8c43c82d0295e2dc901a65713/RELEASE-NOTES.md) gives the run instructions, changes, and known issues. The clean Windows setup passed all 175 app and acceptance checks. A clean export of RC1 also passed all 265 tests, including the 90 evaluation-harness checks, under Python 3.13. Every page heading now starts with its module name, either After-Hours Access or Visitor Requests. The main known issues are synthetic sign-in, open policies waiting for Facilities, and missing filters and duplicate checks. The tagged release contains the saved results and the current harness. Repeating the original live baseline exactly also requires the earlier runner snapshot identified by fingerprint `49d129c1…`. The saved gate demonstration can be rerun from the tagged release.

## 7. Lessons

- Use the source requirements and define task-specific acceptance checks before implementation. AH-T06 showed that a generic test command could approve incomplete work.
- Verify prompt and context changes in isolation before interpreting live pass rates. The combined changes helped AH-T07, while AH-T11 and AH-T10 still need work.
