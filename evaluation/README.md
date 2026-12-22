# Evaluation harness

The harness runs an agent several times on frozen project tasks and grades each result separately. It saves the evidence and reports the pass rate and spread. The gate fails if the pass rate drops too far.

**Current status:** all 10 tasks are ready. Live runs use the team's Lab 6 `core.py` with `gemini-3.1-flash-lite` at the configured free-tier rate of $0. Results are in `results/`. **Practice results are not D2 evidence.**

The harness needs Python 3.10 or newer and pytest. On Windows, use `py` and install `tzdata` with `py -m pip install pytest tzdata`. On other systems, use `python3`. Run all commands from the repository root.

## Files

| File | Purpose |
| --- | --- |
| `suite.json` | The 10 tasks, with their specs, tests, and target files |
| `suite.lock.json` | The fingerprint and expected test count for each frozen task. `freeze` updates this file. |
| `starts/` | Starting code without the finished feature |
| `agent/core.py` | An unchanged copy of a team member's completed Lab 6 agent. The team has not confirmed that it is the version used in D1. |
| `agent/models.py` | An unchanged copy of the Lab 9 Gemini connection |
| `agent/runner.py` | Runs `core.py` in the agent container with the correct tests and edit tools |
| `core_agent.py` | Runs on the host. It calls Gemini, handles edit approvals, runs host-side guardrails, counts usage, enforces limits, and saves transcripts. |
| `guardrails.py` | Host-side security guardrails (CLO5): input sanitization, pre-edit AST/invariant checks (v1 through v3), and pre-grade static verification. |
| `planner.py` | The second agent setup for the comparison: one planning call, then the usual `core.py` loop |
| `harness.py` | Freezes tasks, runs agents, enforces pre-grade guardrails, grades results, and creates reports |
| `gate.py` | Compares new results with a baseline |
| `Dockerfile` | The image for the agent and grading containers |
| `test_harness.py`, `test_core_agent.py`, `test_planner.py`, `test_claude_model.py`, `test_fixes.py`, `test_security.py` | Checks for the harness, gate, agent connection, planner, fixes, and before/after security guardrails |
| `results/` | Live runs: `trial-01`, D2 baseline/comparison/fix runs, and D3 `d3-trial-01` & `d3-final` |

## Tasks

| Tasks | Starting code |
| --- | --- |
| AH-T06, AH-T08, AH-T09, AH-T10 | The service code from before AH-T11, without that task's feature or related database columns |
| AH-T04, AH-T07 | The service code from before AH-T11, without that task's feature. For AH-T07, this includes the notification table. |
| AH-T11, AH-T12, AH-T13 | The service code from just before the feature was added |
| VR-T01 | No file. The agent creates `visitor_requests.py`. |
| VR-T02 to VR-T05 | Deferred and listed in `deferred_tasks` in `suite.json`. Each one needs the agent's reviewed code from the previous task (CR-21). |

These tasks test the service layer only, not the browser pages. AH-T06's D1 spec says, "The rejection service is implemented." That is not true of its starting code, so the harness leaves the sentence out. For AH-T12, the harness also leaves out the spec's browser and `app.py` details.

To bring back a deferred Visitor task, such as VR-T02, move it from `deferred_tasks` to `tasks` and:

1. Have a teammate review the agent's VR-T01 code.
2. Save it as `evaluation/starts/VR-T02/visitor_requests.py`.
3. Run `py evaluation/harness.py freeze VR-T02`.

`freeze` checks that the new tests fail for the expected reason, the existing tests pass, and all the tests can be counted. It uses Docker by default. Use `--sandbox local` only for trusted code that has been reviewed.

Any change to a task's definition, spec, tests, or starting code changes its fingerprint. Review the change and freeze the task again. Results from the old and new versions cannot be compared, so agree on all 10 tasks before recording the baseline.

## How each run works

1. The harness creates a new workspace with only the task's spec, tests, and starting code.
2. The agent works in that folder. The harness saves the prompt, transcript, final code, code changes, time, and any usage the agent reports. It removes known API keys from the saved files.
3. The harness copies only the target file to a clean folder with the original tests. Every expected test must pass.
4. The run fails if the agent changes any other file, apart from test cache files.

The agent and the final grading use separate containers. Neither has network access or API keys, and memory and processes are limited. The grading container can only read the files it needs. The agent container can read the files in `evaluation/agent/` and change only that run's workspace. It cannot access the main project or any solutions. Local mode runs code directly on your computer, so use it only with trusted code. Live agents must use Docker.

**PASS** and **FAIL** are graded results. **ERROR** means there was a setup, Docker, API, or agent program problem, and it does not count as a failed run. Use the same command and output folder to retry errors. Graded runs are never repeated. Earlier errors are kept as `run-XX.error-N` and counted in the report. Review every error, because retrying real agent failures would make the results look better than they are.

## How the agent is connected

- **Model calls:** `core.py` sends each model request to `core_agent.py` on the host. The host calls Gemini and sends back the reply, so the API key never enters the container. Running code cannot use the connection between `core.py` and the host.
- **Tests:** on its own, `core.py` runs plain `pytest`, which skips files such as `acceptance/ah_t06.py`. Before this was fixed, it accepted a fake "Done" for AH-T06 even though the feature was missing. `runner.py` now runs the task's acceptance and regression tests for both the test tool and the final "done" check. `core.py` itself is unchanged.
- **Edits:** tasks with existing code use `edit_file`, which replaces one exact snippet, as in the later D1 runs. VR-T01 can also use `write_file` to create its target file. The host approves edits only to the target file. The final check for changes to other files still applies.
- **Approval:** by default, a person sees and approves each edit. Time spent waiting for approval is included in the run time, so use automatic edits when comparing speed. `--auto-edits` works only if `AGENTS.md` includes this exact rule, which the team must agree to first:

  > Evaluation runs may automatically approve edits to the assigned target file inside the agent container.

- **Limits:** the limits are 12 model calls and an estimated cost of $0.25 per run. `core.py` and the host both check them. A call can go over the cost limit because its cost is only known afterwards. If both prices are 0, the cost limit never stops a run.
- **Usage:** the host counts the input and output tokens reported by Gemini, including calls made before an error. If an API call returns no usage, its tokens cannot be counted. Transcripts also save Gemini's full usage data. Compare it with the provider's bill, because some tokens, such as thinking tokens, may be listed separately.
- **Model mistakes:** if Gemini returns a tool call that cannot be used, such as one that was cut off, the run ends and is graded. This is not an error, so it cannot be retried. `models.py` limits each reply to 2,000 tokens, which may cut off large edits.

## Commands

Show which tasks are ready, or check the harness:

```sh
py evaluation/harness.py status
py -m pytest -q evaluation
```

Build the Docker image. Start Docker Desktop first:

```sh
docker build -t facilities-eval:1 evaluation
```

Run a practice agent that makes no changes. Every run should fail:

```sh
py evaluation/harness.py run --agent noop --tasks AH-T06 VR-T01 --repeats 5 --out evaluation/practice/noop
```

Test the real `core.py` with a fake model that only says "Done". Every run should fail, with `gave up (said done twice, tests still fail)` as its `stop` value in `result.json`:

```sh
py evaluation/harness.py run --agent core-fake --tasks AH-T06 VR-T01 --repeats 1 --out evaluation/practice/core-fake
```

The `reference` practice agent also needs `--solutions` and a folder of known solutions. Keep that folder outside the project, and never give it to the agent being evaluated. Git ignores `evaluation/practice/`.

Show a saved report:

```sh
py evaluation/harness.py report evaluation/practice/noop/results.json
```

Compare new results with a baseline by replacing these paths with your own `results.json` files:

```sh
py evaluation/gate.py path/to/baseline/results.json path/to/new/results.json
```

The gate's exit code is 0 for a pass, 1 for a regression, and 2 if the results cannot be compared. By default, it fails if the overall pass rate drops by **more than 0.10**, or if any one task drops by **more than 0.40**. With 5 runs, a task can have up to 2 fewer passes. The task limit catches a large drop in one task that the overall rate could hide. These are proposed limits. Choose the final limits after checking the spread in the baseline, but before looking at the new results. You can set them with `--max-drop` and `--max-task-drop`.

The gate only compares results with the same frozen tasks, number of repeats, and type of run. Every expected run must also be graded. Agent settings can differ so that two versions of the agent can be compared. If the prompt template in `harness.py` changes, start a new results folder.

## Reading the report

- **Pass rate and standard deviation:** calculated for each task, with each run counted as 1 for a pass or 0 for a fail.
- **Approx. 95% interval:** the Wilson interval for each task's pass rate. It is wide with only 5 runs. For example, 5 out of 5 gives about 0.57–1.00, so it does not prove that the agent always passes.
- **Pass rate in each repeat:** the share of tasks that passed in each repeat. The report also shows the mean, standard deviation, and difference between the highest and lowest rates.
- **Tokens, cost, and time:** the mean and range for graded runs. Time covers the agent's work, not grading. If usage is missing from any graded run, the report says "Not reported".

## Before live runs

- [x] Review and connect `core.py`.
- [x] Run the agent in its own container, with no network access, API key, or project files.
- [x] Record the model, endpoint, prices, limits, approval method, and agent version in the run settings.
- [x] Test the agent and grading containers.
- [x] Run the file-link check on Linux.
- [ ] Confirm that the team can use this `core.py`, and whether it is the version used in D1.
- [x] Allow automatic edits to the target file in evaluation runs. The rule was added to `AGENTS.md` on 2026-12-02 (CR-23).
- [x] Choose the model (`gemini-3.1-flash-lite`) and try one live run (`results/trial-01`).
- [ ] Check the API quota before each batch. The free tier allows 500 requests per day for each project and model. One baseline with error reruns used all of them.
- [ ] Add and freeze VR-T02 to VR-T05. These tasks are deferred (CR-21).

### Agent versions in the results

`baseline`, `regression-3-steps`, and `planner` must use the baseline agent code. Its fingerprint, `49d129c1…`, is recorded in `results/baseline/results.json`. The fix options and Claude support changed that fingerprint, so these batches run from a copy of the project with the baseline versions of `core_agent.py`, `agent/runner.py`, `planner.py`, and `harness.py`. The fix reruns use the current code. Folders ending in `-quota-errors-2026-12-02` contain runs that failed with quota errors. They are kept as a record.

### Live runs used for D2

```sh
# Shared settings (set GEMINI_API_KEY outside the project)
AGENT_MODEL=gemini-3.1-flash-lite PRICE_IN=0 PRICE_OUT=0
py evaluation/harness.py run --agent core --auto-edits --out evaluation/results/baseline
py evaluation/harness.py run --agent core --auto-edits --max-steps 3 --out evaluation/results/regression-3-steps
py evaluation/harness.py run --agent core --auto-edits --architecture planner --repeats 2 --out evaluation/results/planner
py evaluation/gate.py evaluation/results/baseline/results.json evaluation/results/regression-3-steps/results.json
# Fix reruns (current agent code)
py evaluation/harness.py run --agent core --auto-edits --insert-hint --tasks AH-T10 AH-T11 --repeats 3 --out evaluation/results/fix-insert-hint
py evaluation/harness.py run --agent core --auto-edits --insert-hint --output-limit 30000 --tasks AH-T11 --repeats 3 --out evaluation/results/fix-both-ah-t11
py evaluation/harness.py run --agent core --auto-edits --insert-hint --output-limit 30000 --tasks AH-T07 --repeats 5 --out evaluation/results/fix-both-ah-t07
py evaluation/harness.py run --agent core --auto-edits --stop-hint --tasks AH-T09 --repeats 3 --out evaluation/results/fix-stop-hint-ah-t09
# Stronger model, run with the baseline agent code
AGENT_MODEL=gemini-3.5-flash py evaluation/harness.py run --agent core --auto-edits --tasks AH-T10 --repeats 3 --out evaluation/results/model-gemini-3.5-flash-ah-t10
```

The 3-step run deliberately weakens the agent, to show that the gate catches a real regression. To retry errors, run the same command with the same output folder.

**Results (2 and 5 December 2026):**

| Folder | Result |
| --- | --- |
| `baseline` | 33 of 50 passed (0.66) |
| `regression-3-steps` | 10 of 50 passed (0.20). The gate failed with exit code 1, as expected. |
| `planner` | 14 of 20 passed (0.70), compared with 15 of 20 for baseline repeats 1–2. The team kept the single agent. |
| `fix-insert-hint` | 0 of 6 passed on AH-T10 and AH-T11. Fewer runs ended with a starting function missing: AH-T11 went from 5/5 to 2/3, and AH-T10 from 2/5 to 0/3. |
| `fix-both-ah-t11` | 0 of 3 passed. Failed edits fell from 42% to 19%, and runs missing a starting function fell from 5/5 to 1/3. |
| `fix-both-ah-t07` | 4 of 5 passed, up from 2 of 5 in the baseline. Failed edits fell from 36% to 12%. This rerun confirms the fix. |
| `fix-stop-hint-ah-t09` | 3 of 3 passed. Calls fell from 9.8 to 9.0 per run, a small improvement. |
| `model-gemini-3.5-flash-ah-t10` | 0 of 3 passed. The model never called `edit_file`, so the result is inconclusive. |
| `d3-trial-01` (2026-12-21) | 1 of 1 passed on `AH-T07` with `--insert-hint --output-limit 30000` (52,759 tokens, 0 errors). |
| `d3-final` (2026-12-21) | **38 of 50 passed (0.76)** with `--insert-hint --output-limit 30000 --stop-hint`, up from 0.66 in baseline. `gate.py` **PASSED (exit 0)**. `AH-T07` 5/5, `AH-T08` 5/5, `AH-T10` 3/5; `AH-T11` 0/5 (step cap). Tokens/pass fell 14.8% (143,943 → 122,578). |

### Security guardrails (`--guardrails`, CLO5)

Pass `--guardrails` with `--agent core` to enable host-side input sanitization, pre-edit AST/invariant checks, and pre-grade static verification (`evaluation/guardrails.py`). Run `python -m pytest -v evaluation/test_security.py` to reproduce all 27 security checks (including the `atexit` pytest-forgery exploit, indirect prompt injection, unsafe imports/calls, dunder escapes, and dead-code `PermissionError` bypasses). See `docs/d3/D3-Red-Team-Record.md`.

### Try one live run

This command **uses Gemini quota and may cost money**. It sends Gemini the task's spec, tests, and code. Keep the API key out of project files, commands, and chats. Start Docker Desktop, then set `GEMINI_API_KEY` outside the project. In PowerShell, set the model and its prices in USD per million tokens. Set both prices to 0 only for free-tier runs. Replace `<model>`, `<input price>`, and `<output price>`:

```powershell
$env:AGENT_MODEL = "<model>"
$env:PRICE_IN = "<input price>"
$env:PRICE_OUT = "<output price>"
py evaluation/harness.py run --agent core --guardrails --tasks AH-T08 --repeats 1 --out evaluation/results/guarded-ah-t08
```

Review each edit before approving it. Afterwards, check the transcript, code changes, usage, and cost, then add the run to the work log. Save the baseline in a new folder, because results with different settings cannot be mixed. Do not change the agent code during the baseline.

**Known limit:** without `--guardrails`, code designed to fake pytest's results (such as an `atexit` hook writing a fake summary to `sys.__stdout__` and calling `os._exit(0)`) could pass grading. Enabling `--guardrails` closes this gap via both pre-edit and pre-grade AST checks (`evaluation/guardrails.py`), though human review of the final diff remains required before merge.
