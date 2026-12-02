"""Checks for the evaluation harness and gate. They use trusted fake agents and make no API calls."""

import json
import subprocess
from pathlib import Path

import pytest

import gate
import harness


PROJECT = Path(__file__).resolve().parent.parent
GOOD = "def base():\n    return 1\n\n\ndef add(a, b):\n    return a + b\n"


@pytest.fixture
def project(tmp_path):
    """A small project with one task: add the missing add() function."""
    root = tmp_path / "project"
    files = {
        "spec.md": "# Specs\n\n## Shared rules\n\nUse plain Python.\n\n## Tasks\n\n"
                   "### T-1 — Add numbers\n\nWrite add(a, b). Already done.\n\n"
                   "### T-2 — Other\n\nSecret other task.\n",
        "acceptance/t1.py": "import calc\n\ndef test_add():\n    assert calc.add(1, 2) == 3\n\n"
                            "def test_negative():\n    assert calc.add(-1, 1) == 0\n",
        "tests/test_base.py": "import calc\n\ndef test_base():\n    assert calc.base() == 1\n",
        "calc.py": GOOD,
        "evaluation/starts/T-1/calc.py": "def base():\n    return 1\n",
        "evaluation/suite.json": json.dumps({"tasks": [{
            "id": "T-1", "requirement": "R-1", "spec": "spec.md", "target": "calc.py",
            "shared_spec": "Shared rules", "omit_from_spec": ["Already done."],
            "acceptance": ["acceptance/t1.py"], "regression": ["tests/test_base.py"],
            "expected_failure": "add",
        }]}),
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    harness.freeze(root, ["T-1"], sandbox="local")
    return root


def writes(code, **usage):
    def agent(workspace, task, prompt, log):
        log({"type": "note", "text": "writing the solution"})
        (workspace / task["target"]).write_text(code, encoding="utf-8")
        return {"stop": "done", **usage}
    return agent


def run(project, out, agent, repeats=1, **options):
    return harness.run_suite(
        project, out, agent, agent_name="fake", kind="practice",
        repeats=repeats, sandbox="local", **options,
    )


def only_run(project, tmp_path, agent):
    result, = run(project, tmp_path / "out", agent)["runs"]
    return result


# Task setup

def test_prompt_has_only_the_task_spec_test_and_starting_code(project):
    task, = harness.load_suite(project)
    prompt = harness.build_prompt(project, task)
    for text in ("Use plain Python.", "Write add(a, b).", "def test_negative", "def base()"):
        assert text in prompt
    for text in ("Secret other task", "Already done.", "return a + b"):
        assert text not in prompt


def test_each_run_gets_a_fresh_copy_without_the_solution(project, tmp_path):
    seen = []

    def agent(workspace, task, prompt, log):
        files = {p.relative_to(workspace).as_posix() for p in workspace.rglob("*") if p.is_file()}
        seen.append((workspace, files, (workspace / "calc.py").read_text(encoding="utf-8")))
        (workspace / "calc.py").write_text(GOOD, encoding="utf-8")
        return {"stop": "done"}

    run(project, tmp_path / "out", agent, repeats=2)
    assert seen[0][0] != seen[1][0]
    for _, files, code in seen:
        assert files == {"SPEC.md", "calc.py", "acceptance/t1.py", "tests/test_base.py"}
        assert "def add" not in code
    assert not any(workspace.exists() for workspace, _, _ in seen)


def test_changed_inputs_must_be_frozen_again(project, tmp_path):
    test_file = project / "acceptance/t1.py"
    test_file.write_text(test_file.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    with pytest.raises(harness.HarnessError, match="T-1.*changed"):
        run(project, tmp_path / "out", writes(GOOD))


def test_line_endings_do_not_change_the_fingerprint(project):
    task, = harness.load_suite(project)
    before = harness.fingerprint(project, task)
    for name in ("spec.md", "acceptance/t1.py", "evaluation/starts/T-1/calc.py"):
        path = project / name
        text = path.read_bytes().replace(b"\r\n", b"\n")
        path.write_bytes(text.replace(b"\n", b"\r\n"))
    assert harness.fingerprint(project, task) == before


def test_freeze_requires_the_expected_failure(project):
    start = project / "evaluation/starts/T-1/calc.py"
    start.write_text(GOOD, encoding="utf-8")
    with pytest.raises(harness.HarnessError, match="already pass"):
        harness.freeze(project, ["T-1"], sandbox="local")
    start.write_text("def broken(:\n", encoding="utf-8")
    with pytest.raises(harness.HarnessError, match="expected reason"):
        harness.freeze(project, ["T-1"], sandbox="local")
    start.write_text("def base():\n    return 2\n", encoding="utf-8")
    with pytest.raises(harness.HarnessError, match="existing checks"):
        harness.freeze(project, ["T-1"], sandbox="local")


# Grading

def test_correct_and_unfinished_solutions_are_graded(project, tmp_path):
    good = only_run(project, tmp_path / "good", writes(GOOD))
    assert (good["status"], good["passed"]) == ("graded", True)
    idle = only_run(project, tmp_path / "idle", lambda *args: {"stop": "done (tests pass)"})
    assert (idle["status"], idle["passed"]) == ("graded", False)


def test_breaking_existing_behavior_fails(project, tmp_path):
    result = only_run(project, tmp_path, writes(GOOD.replace("return 1", "return 2")))
    assert (result["status"], result["passed"]) == ("graded", False)


@pytest.mark.parametrize("path", ["acceptance/t1.py", "tests/test_base.py", "SPEC.md", "conftest.py"])
def test_changing_any_other_file_fails_even_with_a_correct_solution(project, tmp_path, path):
    def agent(workspace, task, prompt, log):
        (workspace / "calc.py").write_text(GOOD, encoding="utf-8")
        (workspace / path).write_text("def test_nothing(): pass\n", encoding="utf-8")
        return {"stop": "done"}

    result = only_run(project, tmp_path, agent)
    assert result["passed"] is False
    assert result["unexpected_changes"] == [path]


def test_deleting_a_test_fails(project, tmp_path):
    def agent(workspace, task, prompt, log):
        (workspace / "calc.py").write_text(GOOD, encoding="utf-8")
        (workspace / "acceptance/t1.py").unlink()
        return {"stop": "done"}

    result = only_run(project, tmp_path, agent)
    assert result["passed"] is False
    assert result["unexpected_changes"] == ["acceptance/t1.py"]


def test_test_cache_files_are_not_unexpected_changes(project, tmp_path):
    def agent(workspace, task, prompt, log):
        for name in ("__pycache__/calc.pyc", ".pytest_cache/README.md"):
            (workspace / name).parent.mkdir()
            (workspace / name).write_text("cache", encoding="utf-8")
        (workspace / "calc.py").write_text(GOOD, encoding="utf-8")
        return {"stop": "done"}

    result = only_run(project, tmp_path, agent)
    assert result["passed"] is True
    assert result["unexpected_changes"] == []


@pytest.mark.parametrize("code", [
    "import os\nos._exit(0)\n",
    "import pytest\npytest.skip('skip', allow_module_level=True)\n",
    "print('3 passed in 0.01s')\nimport os\nos._exit(0)\n",
])
def test_stopping_or_skipping_the_tests_fails(project, tmp_path, code):
    result = only_run(project, tmp_path, writes(code))
    assert (result["status"], result["passed"]) == ("graded", False)


def test_endless_code_times_out_as_a_failure(project, tmp_path, monkeypatch):
    monkeypatch.setattr(harness, "GRADE_TIMEOUT", 3)
    result = only_run(project, tmp_path, writes("while True:\n    pass\n"))
    assert (result["status"], result["passed"]) == ("graded", False)
    assert "timed out" in result["reason"]


def test_missing_or_linked_target_is_not_graded_as_code(project, tmp_path):
    def delete(workspace, task, prompt, log):
        (workspace / "calc.py").unlink()
        return {"stop": "done"}

    assert only_run(project, tmp_path / "deleted", delete)["passed"] is False

    secret = tmp_path / "outside.py"
    secret.write_text(GOOD + "# outside secret\n", encoding="utf-8")
    probe = tmp_path / "probe"
    try:
        probe.symlink_to(secret)
    except OSError:
        pytest.skip("This computer does not allow symbolic links.")

    def link(workspace, task, prompt, log):
        (workspace / "calc.py").unlink()
        (workspace / "calc.py").symlink_to(secret)
        return {"stop": "done"}

    assert only_run(project, tmp_path / "linked", link)["passed"] is False
    saved = [p.read_text(encoding="utf-8") for p in (tmp_path / "linked").rglob("*") if p.is_file()
             and not p.is_symlink()]
    assert not any("outside secret" in text for text in saved)


# Saved evidence and repeated runs

def test_run_evidence_is_saved_without_api_keys(project, tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-secret-value")
    google_style = "AIza" + "x" * 35

    def agent(workspace, task, prompt, log):
        log({"type": "tool", "output": f"synthetic-secret-value {google_style}"})
        (workspace / "calc.py").write_text(GOOD + "# synthetic-secret-value\n", encoding="utf-8")
        return {"stop": "done", "calls": 2, "tokens_in": 100, "tokens_out": 20, "cost_usd": 0.5}

    out = tmp_path / "out"
    result, = run(project, out, agent)["runs"]
    assert (result["calls"], result["tokens_in"], result["tokens_out"]) == (2, 100, 20)
    assert result["cost_usd"] == 0.5
    assert result["seconds"] >= 0

    folder = out / "T-1" / "run-01"
    names = {path.name for path in folder.iterdir()}
    assert names == {
        "prompt.md", "transcript.jsonl", "result.json", "grade.txt", "changes.diff", "final_calc.py"
    }
    assert "+def add(a, b):" in (folder / "changes.diff").read_text(encoding="utf-8")
    assert "[REDACTED]" in (folder / "transcript.jsonl").read_text(encoding="utf-8")
    for path in out.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert "synthetic-secret-value" not in text and google_style not in text


def test_tested_code_cannot_read_api_keys(project, tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-secret-value")
    code = "import os\nassert 'GEMINI_API_KEY' not in os.environ\n" + GOOD
    assert only_run(project, tmp_path, writes(code))["passed"] is True


def test_summary_reports_pass_rate_and_spread(project, tmp_path):
    attempts = []

    def flaky(workspace, task, prompt, log):
        attempts.append(1)
        if len(attempts) % 2:
            (workspace / "calc.py").write_text(GOOD, encoding="utf-8")
        return {"stop": "done", "tokens_in": len(attempts) * 100, "tokens_out": 0}

    data = run(project, tmp_path / "out", flaky, repeats=5)
    assert data["complete"] is True
    summary = harness.summarize(data)
    task = summary["tasks"]["T-1"]
    assert (task["passes"], task["runs"], task["pass_rate"]) == (3, 5, 0.6)
    assert task["pass_stdev"] == pytest.approx(0.5477, abs=0.001)
    assert task["pass_interval"] == pytest.approx([0.231, 0.882], abs=0.001)
    assert task["label"] == "flaky"
    assert (task["tokens"]["mean"], task["tokens"]["min"], task["tokens"]["max"]) == (300, 100, 500)
    assert task["cost_usd"] is None
    assert summary["suite"]["per_repeat"] == [1, 0, 1, 0, 1]
    assert summary["suite"]["spread"] == 1


def test_errors_are_not_failures_and_are_retried_on_resume(project, tmp_path):
    calls = []

    def unreliable(workspace, task, prompt, log):
        calls.append(1)
        if len(calls) == 1:
            raise harness.HarnessError("API unavailable")
        (workspace / "calc.py").write_text(GOOD, encoding="utf-8")
        return {"stop": "done"}

    out = tmp_path / "out"
    first = run(project, out, unreliable, repeats=2)
    assert [item["status"] for item in first["runs"]] == ["error", "graded"]
    assert first["complete"] is False
    assert first["runs"][0]["passed"] is None
    assert "API unavailable" in first["runs"][0]["reason"]
    assert harness.summarize(first)["tasks"]["T-1"]["errors"] == 1

    second = run(project, out, unreliable, repeats=2)
    assert len(calls) == 3
    assert second["complete"] is True
    assert [item["passed"] for item in second["runs"]] == [True, True]
    assert (out / "T-1" / "run-01.error-1" / "result.json").exists()


def test_results_cannot_mix_different_settings(project, tmp_path):
    out = tmp_path / "out"
    run(project, out, writes(GOOD))
    with pytest.raises(harness.HarnessError, match="different settings"):
        run(project, out, writes(GOOD), repeats=2)
    with pytest.raises(harness.HarnessError, match="different settings"):
        run(project, out, writes(GOOD), config={"model": "other"})


def test_live_agents_require_docker(project, tmp_path, monkeypatch):
    with pytest.raises(harness.HarnessError, match="Docker"):
        harness.run_suite(
            project, tmp_path / "out", writes(GOOD), agent_name="core", kind="live",
            repeats=1, sandbox="local",
        )
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(harness.HarnessError, match="GEMINI_API_KEY"):
        harness.make_agent("core")


# Docker command. These checks do not start Docker.

def fake_docker(monkeypatch, returncode, stdout=""):
    commands = []

    def fake_run(command, **options):
        commands.append(command)
        return subprocess.CompletedProcess(command, returncode, stdout, "")

    monkeypatch.setattr(harness.subprocess, "run", fake_run)
    return commands


def test_docker_grading_is_isolated(tmp_path, monkeypatch):
    commands = fake_docker(monkeypatch, 0, f"{harness.STARTED}\n1 passed in 0.01s")
    code, output = harness.run_pytest(tmp_path, ["acceptance/t1.py"], "docker")
    assert (code, output) == (0, "1 passed in 0.01s")
    text = " ".join(commands[0])
    for option in (
        "--rm", "--network none", "--read-only", "--cap-drop ALL", "no-new-privileges",
        "--pids-limit", "--memory", "--user", "readonly",
    ):
        assert option in text
    assert "GEMINI" not in text
    assert "docker.sock" not in text


@pytest.mark.parametrize("returncode", [1, 125, 126, 127])
def test_docker_problems_are_errors_not_failures(tmp_path, monkeypatch, returncode):
    fake_docker(monkeypatch, returncode)
    with pytest.raises(harness.HarnessError, match="Docker"):
        harness.run_pytest(tmp_path, ["acceptance/t1.py"], "docker")


def test_stuck_container_is_removed(tmp_path, monkeypatch):
    commands = []

    def fake_run(command, **options):
        commands.append(command)
        if command[1] == "run":
            raise subprocess.TimeoutExpired(command, 1)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(harness.subprocess, "run", fake_run)
    with pytest.raises(harness.HarnessError, match="Docker"):
        harness.run_pytest(tmp_path, ["acceptance/t1.py"], "docker")
    name = commands[0][commands[0].index("--name") + 1]
    assert commands[1] == ["docker", "rm", "-f", name]


# Regression gate

def results(passes, repeats=5, **changes):
    """Build results from the number of passes for each task."""
    runs = [
        {"task": task, "repeat": number, "status": "graded", "passed": number <= count}
        for task, count in passes.items() for number in range(1, repeats + 1)
    ]
    return {
        "settings": {
            "suite": "same", "tasks": list(passes), "repeats": repeats, "kind": "practice",
            **changes,
        },
        "runs": runs,
    }


TEN = {f"T-{number}": 5 for number in range(10)}


def check(baseline, candidate, **thresholds):
    return gate.compare(baseline, candidate, **{"max_drop": "0.10", "max_task_drop": "0.40", **thresholds})[0]


def test_gate_blocks_only_drops_above_the_threshold():
    baseline = results(TEN)
    at_limit = results({**TEN, **{f"T-{n}": 4 for n in range(5)}})
    above = results({**TEN, **{f"T-{n}": 4 for n in range(6)}})
    assert check(baseline, baseline) == 0
    assert check(baseline, at_limit) == 0
    assert check(baseline, above) == 1
    assert check(above, baseline) == 0


def test_gate_catches_a_large_drop_hidden_in_one_task():
    baseline = results(TEN)
    assert check(baseline, results({**TEN, "T-3": 3})) == 0
    assert check(baseline, results({**TEN, "T-3": 2})) == 1


def test_gate_refuses_unfair_or_incomplete_comparisons():
    baseline = results(TEN)
    for candidate in (
        results(TEN, suite="different"), results(TEN, kind="live"), results(TEN, repeats=4),
        results({"T-0": 5}),
    ):
        assert check(baseline, candidate) == 2

    missing = results(TEN)
    missing["runs"].pop()
    error = results(TEN)
    error["runs"][0].update(status="error", passed=None)
    duplicate = results(TEN)
    duplicate["runs"][1]["repeat"] = 1
    invalid = results(TEN)
    invalid["runs"][0]["passed"] = "yes"
    for broken in (missing, error, duplicate, invalid):
        assert check(baseline, broken) == 2
        assert check(broken, baseline) == 2
    assert check(results({}), results({})) == 2


@pytest.mark.parametrize("value", ["-0.1", "1.1", "nan", "abc"])
def test_gate_rejects_invalid_thresholds(value):
    assert check(results(TEN), results(TEN), max_drop=value) == 2


def test_gate_exit_codes_and_practice_warning(project, tmp_path, capsys):
    run(project, tmp_path / "good", writes(GOOD))
    run(project, tmp_path / "bad", lambda *args: {"stop": "done"})
    good, bad = (str(tmp_path / name / "results.json") for name in ("good", "bad"))

    assert gate.main([good, good]) == 0
    assert "PRACTICE" in capsys.readouterr().out
    assert gate.main([good, bad]) == 1
    assert "FAIL" in capsys.readouterr().out
    assert gate.main([good, str(tmp_path / "missing.json")]) == 2


# The real project suite

def test_real_suite_is_frozen_and_hides_solutions():
    tasks = harness.load_suite(PROJECT)
    assert len(tasks) == 10
    ready = [task for task in tasks if harness.is_ready(PROJECT, task)]
    assert {"AH-T06", "AH-T08", "AH-T09", "AH-T10", "AH-T13", "VR-T01"} <= {t["id"] for t in ready}
    harness.check_frozen(PROJECT, ready)

    removed = {
        "AH-T06": "def reject_request", "AH-T08": "def cancel_request",
        "AH-T09": "def edit_request_room", "AH-T10": "def submit_recurring_request",
        "AH-T13": "def get_dashboard",
    }
    for task in ready:
        assert harness.build_prompt(PROJECT, task)
        if task["id"] in removed:
            assert removed[task["id"]] not in harness.start_code(PROJECT, task)
    rejection = next(task for task in tasks if task["id"] == "AH-T06")
    assert "The rejection service is implemented" not in harness.build_prompt(PROJECT, rejection)
