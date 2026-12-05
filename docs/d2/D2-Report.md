# Facilities System · CS495 Deliverable 2 Evidence Pack

**Team:** Mahy Emadeldin, Ezzeldin Mohamed, Magdy Omar · **Release:** D2 Release Candidate 1 · **Date:** 2 December 2026

## 1. Delivered scope

D2 covers two modules from the Facilities requirements. **After-Hours Access** builds on the D1 demo. **Visitor Requests** is new. All other modules are outside the D2 scope. The instructor confirmed this scope during the requirements course (CR-01). [D2-Traceability.md](D2-Traceability.md) maps each requirement to its task, test, and status. [D2-Change-Request-Log.md](D2-Change-Request-Log.md) records 24 scope decisions, interpretations, and open questions. None of these were dropped without being recorded.

| Module | Must-haves | Status |
| --- | --- | --- |
| After-Hours Access | AH-R01 to AH-R09 | All work in the browser demo and have passing checks. Their limits are recorded in the traceability table. |
| Visitor Requests | VR-R01 to VR-R06 | All work in the browser demo and have passing checks. |
| Other source items | AH-R10 to AH-R14, VR-R07, VR-R08 | The service provides the dashboard data (AH-R13) and approved stays by date (AH-R12). The team removed the dashboard page from the demo (CR-24). Recurring stays (AH-R10) are saved by the service only. Filters and duplicate checks are not included. |

We checked the D1 backlog against each source PDF before building. The D1 backlog allowed only room changes on pending requests. After-Hours §3 confirms that students can edit or cancel requests before a stay begins, so AH-T11 adds full editing. Following the §7C recommendation, changing the date, hours, or location of an approved request returns it for approval. The Facilities head still needs to confirm this policy (CR-03).

Two changes improved safety. First, decisions now include the request version Facilities reviewed. If a student edits the request after the queue is opened, the decision is blocked (CR-18). We wrote each acceptance check before implementation and confirmed that it failed for the expected reason. All 175 app and service checks pass, including on a clean copy with a new Windows environment.

## 2. Evaluation harness and regression gate

The harness ([evaluation/README.md](../../evaluation/README.md)) runs our Lab 6 agent on 10 tasks from this repository, 5 times each. Nine tasks are After-Hours service tasks. VR-T01 asks the agent to create the Visitor service. Each task has frozen starting code without the finished feature, the task's spec, and its acceptance and regression tests. Fingerprints detect any change to these inputs. Results from different versions cannot be mixed or compared.

**Agent under test.** The agent is a team member's completed Lab 6 `core.py`, copied without changes. The team has not confirmed that it is the version used in D1. It uses the Lab 9 Gemini adapter, `gemini-3.1-flash-lite`, a 12-step limit, and a $0.25 cost limit. Usage was recorded at the configured free-tier rate of $0, as in D1.

**Controls.** Each run uses two containers. The agent container has no network access, API key, or project files. It can change only the run's workspace. The host makes the Gemini calls, counts tokens, and enforces the limits. It also approves edits only to the task's target file. AGENTS.md was updated so evaluation runs can approve those edits automatically. A separate grading container copies only the target file into a clean folder with the original tests. The run fails if the agent changes any other file, skips tests, or exits early. API and Docker problems are recorded as errors, not failures, and only errors are rerun.

**Connection problem found before live runs.** On its own, `core.py` runs plain `pytest`. That command skips our `acceptance/ah_t*.py` files. With a fake model, `core.py` accepted "done" on AH-T06 although the feature was missing. Our runner now gives both the test tool and the final "done" check the task's own tests.

**Baseline results.** The baseline used `gemini-3.1-flash-lite` with 5 runs per task, and all 50 runs were graded. Each approximate 95% interval is a Wilson interval.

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

**Gate demonstration.** We introduced a regression by running the same agent and tasks with a 3-step limit instead of 12. All 50 runs were graded, and the gate **failed with exit code 1**:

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

The function count includes every applied edit that removed a function definition, including intended replacements. Missing starting functions appeared only in failed runs.

**Failure 1: new code replaced existing code (prompt).** *Evidence:* in AH-T11 run 2, the agent added `edit_request` with an edit whose `old` text was the whole `submit_request` function and whose `new` text contained only `def edit_request(...)`. That deleted `submit_request`, so the tests that import it failed with `ImportError ... submit_request`. In the full baseline, 9 of 17 failures ended with a function from the starting code missing. None of the 33 passes did. *Why this is a prompt problem:* the D1 launcher told the model to "replace a unique nearby line with that line and the new function". Our D2 runner did not include that instruction. The model had the information and ability it needed, but not instructions for using a snippet-replacement tool to add code. *Fix:* restore the instruction with `--insert-hint`. *Rerun (2 and 5 December):* all six `--insert-hint` runs were graded. Fewer final files were missing a starting function: AH-T11 fell from 5/5 in the baseline to 2/3, and AH-T10 fell from 2/5 to 0/3. Neither task passed, because every AH-T11 run still had failed edits (Failure 2). The insertion fix therefore addresses this failure, but it is not enough on its own. Both fixes together are confirmed under Failure 2.

**Failure 2: edits failed because file reads were cut off (context).** *Evidence:* `core.py` shows the model only the first 6,000 characters of each tool result. The After-Hours service has 14,000–23,000 characters. In AH-T11 run 3, the model received `[truncated: 15460 more characters]` and never saw the rest of the file. In the same run, six edits failed with "No change". They targeted `submit_request` code that an earlier edit had deleted. The cut-off reads hid that change. In the full baseline, 16 of 17 failures included an edit that failed, and 13 of 17 included a cut-off read. *Why this is a context problem:* the model could not see the code it was asked to edit. *Fix:* show it up to 30,000 characters with `--output-limit 30000`. *Rerun (5 December):* we ran both fixes together, `--insert-hint --output-limit 30000`, using the same model, tasks, and limits as the baseline.

| Task | Setup | Passed | Edits that failed to apply | Final file missing a starting function | Tokens per run |
| --- | --- | --- | --- | --- | --- |
| AH-T07 | Baseline | 2/5 | 13 of 36 (36%) | 1/5 | 88,212 |
| AH-T07 | **Both fixes** | **4/5** | **4 of 32 (12%)** | 1/5 | 89,502 |
| AH-T11 | Baseline | 0/5 | 19 of 45 (42%) | 5/5 | 158,105 |
| AH-T11 | **Both fixes** | 0/3 | **5 of 27 (19%)** | **1/3** | 213,359 |

**The fix is confirmed by rerunning the tasks.** On AH-T07, the pass rate doubled from 0.40 to 0.80, and failed edits fell by two-thirds without extra cost. On AH-T11, both targeted problems became much less common, but the task still failed. The remaining failures were a syntax error, a wrong data conversion, and one deleted function, and every run reached the 12-step limit. AH-T11 is the largest task, so it may need more steps or a stronger model. The context fix added 35% more tokens on AH-T11 because the model reads whole files. These samples are small, with 3–5 runs per setup. The improvement is clear, but its exact size is uncertain.

**Failure 3: wrong recurrence logic (model).** *Evidence:* in AH-T10 run 1, the spec says to "Keep recurrence separate from the single-day approval queue". The agent's code still listed recurring requests in that queue. Edits applied, and no function was deleted. The test failed because the pending list was not `[]`. All five baseline runs failed. In runs 2 and 4, other recurrence checks failed, and neither run deleted a function. *Why this is a model problem:* the prompt included the rule and the test, and the context showed the code. The model still did not apply the rule to every query. *Mitigation:* first, we tested whether a planning step that lists the rules the tests check would help. **It did not:** the planner setup also passed 0 of 2 AH-T10 runs (§4). Next, we ran AH-T10 three times with `gemini-3.5-flash`, a stronger model, using the same agent code as the baseline. It also passed 0 of 3, but it failed earlier for a different reason. In every run, it wrote its plan and code as text instead of calling `edit_file`. `core.py` treats a reply with no tool call as a claim of completion, so all three runs stopped without changing the file. The stronger model therefore did not test the recurrence rule. **We keep Failure 3 as a documented model limitation of Flash-Lite.** A stronger model would need prompt or tool changes before it could be compared.

**Inefficiency: the agent did not stop after its tests passed.** This did not cause failures. In 24 of 33 passing runs, the agent reran its passing tests until `core.py` stopped it as "stuck". This used extra model calls. *Fix:* tell the agent to stop once the tests pass, with `--stop-hint`. *Rerun (5 December):* on AH-T09, the agent still passed 3/3. Calls fell slightly from 9.8 to 9.0 per run, and tokens hardly changed (74,060 vs 73,178). Only 1 of 3 runs stopped on its own, compared with 0 of 5 in the baseline. The other two still reran their tests until they were stopped. This is a small, uncertain improvement.

## 4. Architecture comparison

We compared two setups using the same 10 tasks, model, and limits. The first is the **single agent**, our `core.py` loop. The second is **planner, then implementer**. It makes one planning call without tools, which returns at most eight steps. Those steps are added to the task, then the same `core.py` loop runs with the same 12-step limit.

Because of the quota, the planner ran 2 times on each of the 10 tasks. It is compared with the matching baseline runs, repeats 1 and 2, for the same tasks.

| Setup | Pass rate | Calls per run | Tokens per run | Seconds per run |
| --- | --- | --- | --- | --- |
| Single agent (baseline repeats 1–2) | 0.75 (15/20) | 10.1 | 97,320 | 55.7 |
| Planner, then implementer | 0.70 (14/20) | 11.0 | 105,955 | 83.7 |

The planner passed one fewer run, used 9% more tokens and one more call per run, and took longer. For each task, the two setups differed by at most one run. The planner did one run better on AH-T07, and one run worse on AH-T06 and AH-T08. Both setups passed 0/2 on AH-T10 and AH-T11. With two runs per task, the one-run difference in pass rate could easily be noise. The planner runs also happened while the laptop was low on memory, so their timings may be inflated.

**Decision: keep the single agent.** The planner did not improve the pass rate, cost more tokens and calls, and did not fix the tasks that always failed. Its main idea was to list the rules the tests check, but that did not stop the AH-T10 rule error. We would reconsider if a larger run showed the planner improving the pass rate by more than the gate's 0.10 noise limit.

## 5. Cost and AI use

All live runs used `gemini-3.1-flash-lite` on the free tier, with configured prices of $0. The cost limit therefore never stopped a run. We report tokens and calls as the measures of cost. A paid estimate would be the token counts multiplied by the provider's current prices.

| Task | D1 tokens (in + out), final logged run* | D2 baseline mean tokens per run (in + out) | D2 mean calls |
| --- | --- | --- | --- |
| AH-T04 | 28,669 + 1,674 | 115,573 + 3,321 | 10.4 |
| AH-T06 | 38,981 + 860 | 80,291 + 2,622 | 10.6 |
| AH-T07 | 52,120 + 1,658 | 85,808 + 2,404 | 11.0 |
| AH-T08 | 38,118 + 548 | 83,696 + 1,617 | 9.4 |
| AH-T09 | 100,690 + 3,245 | 72,369 + 1,692 | 9.8 |
| AH-T10 | 96,935 + 1,969 | 94,260 + 4,625 | 11.4 |

\*From [D1-Agent-Work-Log.md](../D1-Agent-Work-Log.md). Each D1 task was run once. The AH-T09 run reached the 12-step limit and was finished during review. The other runs listed here passed. The AH-T06 total excludes two earlier failed attempts, which used 49,117 input and 8,130 output tokens.

The D1 and D2 tasks are not directly comparable. D1 started each task from code that had just been written and kept the earlier D1 tests, while D2 starts from frozen code with only the task's tests. D2 also puts the whole starting file and the acceptance tests in the prompt, uses the snippet-edit tool for every task, and checks completion against the task's own tests. Across the 50 baseline runs, the agent made 9.9 calls per run on average and used 4.61 million input and 144,000 output tokens. Failed runs used more tokens than passed runs (118,038 vs 83,136), because many failures reached the 12-step limit. Dividing all baseline tokens by the 33 passes gives **143,943 tokens for each passing run**. This counts the cost of failed attempts against the passes.

**What we changed because of the cost data:**

- **Daily request quota:** one baseline with error reruns used the free tier's 500 requests per project per day. After that, we ran batches in order of priority, reran only errors, reduced the planner comparison to 2 repeats, and limited the fix reruns to the affected tasks. The remaining fix reruns were completed on 5 December with the next day's quota.
- **Extra calls after passing:** 24 of 33 passing runs kept running passed tests until `core.py` stopped them as "stuck". `--stop-hint` tells the agent to stop once the tests pass.
- **Prompt caching:** when we tested support for an alternative model, we enabled prompt caching. Without it, a single run with that model would cost about $0.40, which is more than the $0.25 limit.
- **Planner cost:** the planner added about 9% more tokens per run without improving the pass rate, so we kept the single agent (§4).
- **Context fix trade-off:** whole-file reads made AH-T11 runs 35% more expensive (213,359 vs 158,105 tokens). AH-T07 cost about the same (89,502 vs 88,212) and passed twice as often. We would keep the fix and also limit how often the agent rereads the file.
- **Stop instruction:** `--stop-hint` saved less than one call per run on AH-T09, so it barely affects cost.

Most of the D2 code, harness, and documents were written with an AI coding assistant under human direction. These sessions are recorded in the work log, but the assistant does not report token usage. The assistant wrote the Visitor service and pages. They are not used as evidence that our own agent works (CR-22).

## 6. Release readiness and known issues

[RELEASE-NOTES.md](../../RELEASE-NOTES.md) gives the run instructions, changes, and known issues. A clean copy with `pytest` and `tzdata` installed in a new Windows environment passed all 175 checks. Every page heading now starts with its module name, either After-Hours Access or Visitor Requests. The main known issues are synthetic sign-in, open policies waiting for Facilities, and missing filters and duplicate checks.

## 7. Lessons

1. **Read the requirements PDF, not only the backlog.** D1 covered only room edits, but After-Hours §3 confirms that students can edit their requests.
2. **Make "done" depend on the task's own tests.** Plain `pytest` skipped our acceptance files, so `core.py` accepted "done" on AH-T06 even though the feature was missing.
3. **Restore instructions when changing a tool.** The D1 launcher explained how to add code with snippet edits. Without that instruction, 9 of 17 failures ended with a function from the starting code missing.
4. **Give the model enough context to edit.** The 6,000-character tool output limit hid most of the service file, so many snippets did not match.
5. **Run each task several times.** One run hides flaky tasks. Five of 10 tasks passed only some of their runs.
6. **Keep API errors separate from agent failures.** Retry only the errors, and keep every earlier attempt.
7. **Plan around quotas and freeze the agent code.** Each run used about 10 requests, so free-tier quotas limited the comparison and fix reruns. We ran the planner and 3-step batches from a copy of the baseline code with the same fingerprint, so their results could still be compared with the baseline.
8. **A planning step does not fix a model limitation.** The planner listed the rules, but the model still broke the same rule on AH-T10.
9. **Test each fix where it should help.** Both fixes doubled AH-T07's pass rate. On AH-T11, they reduced the targeted failures, but other errors still stopped the task from passing.
10. **A stronger model needs a compatible setup.** `gemini-3.5-flash` wrote code as text instead of calling the edit tool, so changing only the model did not test the idea.
