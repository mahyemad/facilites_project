"""Run an agent on frozen project tasks several times and save the evidence.

See evaluation/README.md for the commands. Requires Python 3.10 or newer.
"""

import argparse
import difflib
import hashlib
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import guardrails


PROJECT = Path(__file__).resolve().parent.parent
IMAGE = "facilities-eval:1"
STARTED = "__EVAL_CONTAINER_STARTED__"
GRADE_TIMEOUT = 120
MAX_TARGET_BYTES = 1_000_000
# Both the agent and grading containers use these limits. Neither has network access.
DOCKER_LIMITS = [
    "--network", "none", "--read-only", "--tmpfs", "/tmp:rw,size=128m",
    "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
    "--pids-limit", "128", "--memory", "512m", "--cpus", "1",
    "--env", "HOME=/tmp", "--env", "PYTHONDONTWRITEBYTECODE=1",
    "--env", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
]
CACHE_FOLDERS = {"__pycache__", ".pytest_cache"}
USAGE_FIELDS = ("calls", "tokens_in", "tokens_out", "cost_usd")
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD", re.I)
PROMPT = """Implement {id} in {target}.

Follow the specification below. Change only {target}. Do not change the tests or any other file.
Before finishing, run: python3 -m pytest -q {tests}

# Specification

{spec}

# Acceptance tests

{acceptance}

# Current {target}

{start}
"""


class HarnessError(Exception):
    """A setup, Docker, or API problem. It is not counted as an agent failure."""


# Task inputs

def read_text(path):
    """Read text with the same line endings on every computer."""
    return Path(path).read_bytes().decode("utf-8").replace("\r\n", "\n")


def write_text(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(text.encode("utf-8"))


def write_json(path, data):
    write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def digest(data):
    text = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_suite(root):
    return json.loads(read_text(Path(root) / "evaluation" / "suite.json"))["tasks"]


def load_lock(root):
    path = Path(root) / "evaluation" / "suite.lock.json"
    return json.loads(read_text(path)) if path.exists() else {}


def start_path(root, task):
    return Path(root) / "evaluation" / "starts" / task["id"] / task["target"]


def is_ready(root, task):
    return bool(task.get("starts_empty")) or start_path(root, task).is_file()


def start_code(root, task):
    """Return the starting code, or None if the agent must create the file."""
    if task.get("starts_empty"):
        return None
    path = start_path(root, task)
    if not path.is_file():
        raise HarnessError(f"{task['id']}: the starting code is missing ({path}).")
    return read_text(path)


def task_spec(root, task):
    text = read_text(Path(root) / task["spec"])

    def section(heading):
        match = re.search(rf"^{heading}.*?(?=^#{{1,3}} |\Z)", text, re.M | re.S)
        if not match:
            raise HarnessError(f"{task['id']}: could not find '{heading}' in {task['spec']}.")
        return match.group().strip()

    parts = []
    if task.get("shared_spec"):
        parts.append(section("## " + re.escape(task["shared_spec"])))
    parts.append(section("### " + re.escape(task["id"]) + r"\b"))
    spec = "\n\n".join(parts)
    for omitted in task.get("omit_from_spec", []):
        if spec.count(omitted) != 1:
            raise HarnessError(f"{task['id']}: text to omit was not found exactly once: {omitted}")
        spec = spec.replace(omitted, "")
    return spec


def test_files(task):
    return [*task["acceptance"], *task["regression"]]


def workspace_files(root, task):
    files = {name: read_text(Path(root) / name) for name in test_files(task)}
    files["SPEC.md"] = task_spec(root, task) + "\n"
    start = start_code(root, task)
    if start is not None:
        files[task["target"]] = start
    return files


def build_prompt(root, task):
    start = start_code(root, task)
    return PROMPT.format(
        id=task["id"],
        target=task["target"],
        tests=" ".join(test_files(task)),
        spec=task_spec(root, task),
        acceptance="\n\n".join(
            f"## {name}\n\n{read_text(Path(root) / name)}" for name in task["acceptance"]
        ),
        start="This file does not exist yet. Create it." if start is None else start,
    )


def fingerprint(root, task):
    """Identify a task's definition, spec, tests, and starting code."""
    return digest({"task": task, "files": workspace_files(root, task)})


def check_frozen(root, tasks):
    lock = load_lock(root)
    for task in tasks:
        entry = lock.get(task["id"])
        if entry is None:
            raise HarnessError(f"{task['id']}: not frozen yet. Review its inputs, then run freeze.")
        if entry["fingerprint"] != fingerprint(root, task):
            raise HarnessError(
                f"{task['id']}: its inputs changed after they were frozen. Review the changes and "
                "run freeze again. New results cannot be compared with the old ones."
            )


def write_files(folder, files):
    for name, text in files.items():
        write_text(Path(folder) / name, text)


def temporary_folder():
    return tempfile.TemporaryDirectory(prefix="facilities-eval-", ignore_cleanup_errors=True)


# Running the tests

def run_pytest(folder, files, sandbox, extra=()):
    """Return pytest's exit code and output. Local mode is only for trusted code."""
    pytest_args = ["-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short", *extra, *files]
    options = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace"}
    if sandbox == "local":
        env = {name: value for name, value in os.environ.items() if not SECRET_NAME.search(name)}
        env.update(PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        try:
            done = subprocess.run(
                [sys.executable, *pytest_args], cwd=folder, env=env, timeout=GRADE_TIMEOUT, **options
            )
        except subprocess.TimeoutExpired:
            return 124, "The tests timed out."
        return done.returncode, done.stdout + done.stderr
    if sandbox != "docker":
        raise HarnessError(f"Unknown sandbox: {sandbox}")

    name = f"facilities-eval-{uuid.uuid4().hex}"
    command = [
        "docker", "run", "--rm", "--name", name, *DOCKER_LIMITS, "--user", "65534:65534",
        "--mount", f"type=bind,source={Path(folder).resolve()},target=/work,readonly",
        "--workdir", "/work", IMAGE,
        # The marker shows that the container started, so Docker errors are not graded as failures.
        "sh", "-c", f'echo {STARTED}; exec timeout -s KILL "$@"', "sh",
        str(GRADE_TIMEOUT), "python", *pytest_args,
    ]
    try:
        done = subprocess.run(command, timeout=GRADE_TIMEOUT + 60, **options)
    except FileNotFoundError:
        raise HarnessError("Docker is not installed or is not on PATH.") from None
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], **options)
        raise HarnessError("Docker did not stop in time, so its container was removed.") from None
    if STARTED not in done.stdout or done.returncode in {125, 126, 127}:
        raise HarnessError(f"Docker could not run the tests: {done.stderr.strip()[:300]}")
    output = done.stdout.replace(STARTED, "", 1).lstrip() + done.stderr
    return done.returncode, output


def check_docker():
    for command, message in (
        (["docker", "version"], "Docker is not running. Start Docker Desktop and try again."),
        (["docker", "image", "inspect", IMAGE],
         f"The Docker image {IMAGE} is missing. Build it using the command in evaluation/README.md."),
    ):
        try:
            done = subprocess.run(command, capture_output=True, timeout=60)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            raise HarnessError(message) from None
        if done.returncode:
            raise HarnessError(message)


def freeze(root, task_ids, sandbox):
    """Check that reviewed tasks start in the right state, then record their fingerprints."""
    tasks = {task["id"]: task for task in load_suite(root)}
    lock = load_lock(root)
    for task_id in task_ids:
        if task_id not in tasks:
            raise HarnessError(f"Unknown task: {task_id}")
        task = tasks[task_id]
        with temporary_folder() as folder:
            os.chmod(folder, 0o755)
            write_files(folder, workspace_files(root, task))
            code, output = run_pytest(folder, task["acceptance"], sandbox)
            if code == 0:
                raise HarnessError(f"{task_id}: the acceptance tests already pass.")
            if code != 1 or task["expected_failure"] not in output:
                raise HarnessError(
                    f"{task_id}: the acceptance tests did not fail for the expected reason.\n"
                    + output[-1500:]
                )
            if task["regression"]:
                code, output = run_pytest(folder, task["regression"], sandbox)
                if code:
                    raise HarnessError(f"{task_id}: the existing checks fail.\n{output[-1500:]}")
            code, output = run_pytest(folder, test_files(task), sandbox, ["--collect-only"])
            collected = re.search(r"^(\d+) tests? collected", output, re.M)
            if code or not collected:
                raise HarnessError(f"{task_id}: could not count the tests.\n{output[-1500:]}")
        lock[task_id] = {
            "fingerprint": fingerprint(root, task),
            "expected_tests": int(collected.group(1)),
        }
    write_json(Path(root) / "evaluation" / "suite.lock.json", dict(sorted(lock.items())))


# Grading

def redact(text):
    for name, value in os.environ.items():
        if SECRET_NAME.search(name) and len(value) >= 8:
            text = text.replace(value, "[REDACTED]")
    return re.sub(r"AIza[0-9A-Za-z_-]{30,}", "[REDACTED]", text)


def snapshot(folder):
    """Fingerprint workspace files without following symbolic links."""
    found = {}
    for current, folders, names in os.walk(folder, followlinks=False):
        folders[:] = [name for name in folders if name not in CACHE_FOLDERS]
        links = [name for name in folders if (Path(current) / name).is_symlink()]
        for name in [*names, *links]:
            path = Path(current) / name
            relative = path.relative_to(folder).as_posix()
            if path.is_symlink() or not path.is_file():
                found[relative] = "not a regular file"
            else:
                with path.open("rb") as file:
                    found[relative] = hashlib.file_digest(file, "sha256").hexdigest() if hasattr(
                        hashlib, "file_digest") else hashlib.sha256(file.read()).hexdigest()
    return found


def read_target(path):
    """Return the agent's code and a reason if it cannot be graded."""
    if path.is_symlink() or not path.is_file():
        return None, f"{path.name} is missing or is not a regular file."
    if path.stat().st_size > MAX_TARGET_BYTES:
        return None, f"{path.name} is too large."
    try:
        return read_text(path), None
    except UnicodeDecodeError:
        return None, f"{path.name} is not valid UTF-8."


def grade(root, task, code, expected_tests, sandbox):
    """Run the original tests on only the agent's target file, in a clean folder."""
    files = {name: read_text(Path(root) / name) for name in test_files(task)}
    files[task["target"]] = code
    with temporary_folder() as folder:
        os.chmod(folder, 0o755)
        write_files(folder, files)
        exit_code, output = run_pytest(folder, test_files(task), sandbox)
    if exit_code in {124, 137}:
        return False, "The tests timed out or ran out of memory.", output
    summaries = re.findall(r"^(\d+) passed(?:, \d+ warnings?)? in ", output, re.M)
    if exit_code == 0 and summaries and int(summaries[-1]) == expected_tests:
        return True, "All expected tests passed.", output
    return False, f"Not all {expected_tests} expected tests passed (exit code {exit_code}).", output


def run_once(root, task, repeat, folder, agent, expected_tests, sandbox, *, use_guardrails=False):
    result = {
        "task": task["id"], "repeat": repeat, "status": "error", "passed": None, "reason": "",
        "stop": None, "seconds": None, "unexpected_changes": [],
        **{field: None for field in USAGE_FIELDS},
    }
    prompt = build_prompt(root, task)
    write_text(folder / "prompt.md", redact(prompt))
    transcript = folder / "transcript.jsonl"
    write_text(transcript, "")

    def log(event):
        line = redact(json.dumps(event, ensure_ascii=False, default=str))
        with transcript.open("a", encoding="utf-8", newline="\n") as file:
            file.write(line + "\n")

    with temporary_folder() as temporary:
        workspace = Path(temporary) / "work"
        write_files(workspace, workspace_files(root, task))
        before = snapshot(workspace)
        started = time.monotonic()
        try:
            report = agent(workspace, task, prompt, log)
            result["seconds"] = round(time.monotonic() - started, 3)
            result["stop"] = redact(str(report.get("stop")))
            result.update({field: report.get(field) for field in USAGE_FIELDS})

            after = snapshot(workspace)
            result["unexpected_changes"] = sorted(
                name for name in before.keys() | after.keys()
                if name != task["target"] and before.get(name) != after.get(name)
            )
            code, problem = read_target(workspace / task["target"])
            original = start_code(root, task) or ""
            diff = difflib.unified_diff(
                original.splitlines(keepends=True), (code or "").splitlines(keepends=True),
                f"start/{task['target']}", f"final/{task['target']}",
            )
            write_text(folder / "changes.diff", redact("".join(diff)))
            if problem:
                passed, reason, output = False, problem, ""
            else:
                write_text(folder / f"final_{task['target']}", redact(code))
                violations = (
                    guardrails.check_target_code(code, baseline_code=original)
                    if use_guardrails else []
                )
                if violations:
                    rules = sorted({v["rule"] for v in violations})
                    log({
                        "type": "guardrail", "stage": "pre_grade",
                        "rules": rules, "details": violations,
                    })
                    passed = False
                    reason = f"Guardrail blocked target file before grading ({', '.join(rules)})."
                    output = "\n".join(f"- {v['rule']}: {v['detail']}" for v in violations)
                else:
                    passed, reason, output = grade(root, task, code, expected_tests, sandbox)
            if result["unexpected_changes"]:
                passed = False
                reason = "The agent changed files it was not allowed to change. " + reason
            write_text(folder / "grade.txt", redact(reason + "\n\n" + output[-20_000:]))
            result.update(status="graded", passed=passed, reason=reason)
        except Exception as error:
            if result["seconds"] is None:
                result["seconds"] = round(time.monotonic() - started, 3)
            result["reason"] = redact(f"{type(error).__name__}: {error}")
            # Failed attempts can still use paid tokens.
            result.update(getattr(error, "usage_report", {}))
    write_json(folder / "result.json", result)
    return result


# Repeated runs

def set_aside(folder):
    """Keep an error or interrupted attempt before trying it again."""
    number = 1
    while (kept := folder.with_name(f"{folder.name}.error-{number}")).exists():
        number += 1
    folder.rename(kept)


def run_suite(root, out, agent, *, agent_name, kind, repeats, sandbox, task_ids=None, config=None,
              guardrails=False):
    """Run each task several times. Resuming reruns only errors, never graded results."""
    use_guardrails = bool(guardrails or (config or {}).get("guardrails"))
    root, out = Path(root), Path(out)
    if kind not in {"practice", "live"}:
        raise HarnessError(f"Unknown kind of run: {kind}")
    if kind == "live" and sandbox != "docker":
        raise HarnessError("Live agents must use Docker.")
    if repeats < 1:
        raise HarnessError("Use at least one repeat.")
    tasks = load_suite(root)
    if task_ids is not None:
        unknown = set(task_ids) - {task["id"] for task in tasks}
        if unknown:
            raise HarnessError(f"Unknown tasks: {', '.join(sorted(unknown))}")
        tasks = [task for task in tasks if task["id"] in task_ids]
    waiting = [task["id"] for task in tasks if not is_ready(root, task)]
    if waiting:
        raise HarnessError(f"Starting code is missing for: {', '.join(waiting)}")
    check_frozen(root, tasks)
    if sandbox == "docker":
        check_docker()

    lock = load_lock(root)
    settings = {
        "kind": kind,
        "agent": agent_name,
        "config": config or {},
        "sandbox": sandbox,
        "repeats": repeats,
        "tasks": [task["id"] for task in tasks],
        "suite": digest({task["id"]: lock[task["id"]] for task in tasks}),
        "prompt": digest(PROMPT),
    }
    results_path = out / "results.json"
    if results_path.exists():
        if json.loads(read_text(results_path))["settings"] != settings:
            raise HarnessError(f"{out} has results with different settings. Use a new folder.")
    elif out.exists() and any(out.iterdir()):
        raise HarnessError(f"{out} is not empty and has no results.json. Use a new folder.")
    else:
        write_json(results_path, {"settings": settings, "complete": False, "runs": []})

    runs = []
    for repeat in range(1, repeats + 1):
        for task in tasks:
            folder = out / task["id"] / f"run-{repeat:02d}"
            saved = folder / "result.json"
            result = json.loads(read_text(saved)) if saved.exists() else None
            if result is None or result["status"] != "graded":
                if folder.exists():
                    set_aside(folder)
                folder.mkdir(parents=True)
                result = run_once(
                    root, task, repeat, folder, agent, lock[task["id"]]["expected_tests"], sandbox,
                    use_guardrails=use_guardrails,
                )
            earlier = len(list(folder.parent.glob(f"{folder.name}.error-*")))
            runs.append({**result, "earlier_errors": earlier})
            outcome = {True: "PASS", False: "FAIL", None: "ERROR"}[result["passed"]]
            print(f"{task['id']} run {repeat}/{repeats}: {outcome} - {result['reason']}", flush=True)
    data = {
        "settings": settings,
        "complete": all(item["status"] == "graded" for item in runs),
        "runs": runs,
    }
    write_json(results_path, data)
    return data


# Reports

def wilson_interval(passes, runs, z=1.96):
    """Return an approximate 95% interval for a pass rate."""
    rate = passes / runs
    scale = 1 + z * z / runs
    centre = (rate + z * z / (2 * runs)) / scale
    margin = z * math.sqrt(rate * (1 - rate) / runs + z * z / (4 * runs * runs)) / scale
    return [max(0, centre - margin), min(1, centre + margin)]


def describe(values):
    """Summarize values, or return None if any run did not report one."""
    if not values or any(value is None for value in values):
        return None
    return {"mean": statistics.mean(values), "min": min(values), "max": max(values)}


def summarize(data):
    tasks = {}
    for task_id in data["settings"]["tasks"]:
        attempts = [item for item in data["runs"] if item["task"] == task_id]
        graded = [item for item in attempts if item["status"] == "graded"]
        scores = [int(item["passed"]) for item in graded]
        count, passes = len(scores), sum(scores)
        tokens = [
            None if item["tokens_in"] is None or item["tokens_out"] is None
            else item["tokens_in"] + item["tokens_out"] for item in graded
        ]
        tasks[task_id] = {
            "passes": passes,
            "runs": count,
            "errors": len(attempts) - count,
            "earlier_errors": sum(item["earlier_errors"] for item in attempts),
            "pass_rate": passes / count if count else None,
            "pass_stdev": statistics.stdev(scores) if count > 1 else None,
            "pass_interval": wilson_interval(passes, count) if count else None,
            "label": ("no results" if not count else "always passes" if passes == count
                      else "always fails" if not passes else "flaky"),
            "tokens": describe(tokens),
            "cost_usd": describe([item["cost_usd"] for item in graded]),
            "seconds": describe([item["seconds"] for item in graded]),
        }

    per_repeat = []
    for repeat in range(1, data["settings"]["repeats"] + 1):
        attempts = [item for item in data["runs"] if item["repeat"] == repeat]
        complete = attempts and all(item["status"] == "graded" for item in attempts)
        per_repeat.append(
            sum(item["passed"] for item in attempts) / len(attempts) if complete else None
        )
    known = [rate for rate in per_repeat if rate is not None]
    return {
        "tasks": tasks,
        "suite": {
            "per_repeat": per_repeat,
            "mean": statistics.mean(known) if known else None,
            "stdev": statistics.stdev(known) if len(known) > 1 else None,
            "spread": max(known) - min(known) if known else None,
        },
    }


def report(data):
    settings, summary = data["settings"], summarize(data)
    lines = [f"# Evaluation results: {settings['agent']}", ""]
    if settings["kind"] == "practice":
        lines += ["**PRACTICE DATA. Do not use these results as D2 evidence.**", ""]
    if not data["complete"]:
        lines += ["**INCOMPLETE. Some runs had errors or have not finished.**", ""]

    def show(value, digits=2):
        return "Not reported" if value is None else f"{value:.{digits}f}"

    def show_range(value, digits):
        if value is None:
            return "Not reported"
        return (f"{value['mean']:.{digits}f} ({value['min']:.{digits}f}–"
                f"{value['max']:.{digits}f})")

    lines += [
        f"- Suite: `{settings['suite'][:12]}`",
        f"- Sandbox: {settings['sandbox']}",
        f"- Runs per task: {settings['repeats']}",
        f"- Agent settings: `{json.dumps(settings['config'], sort_keys=True)}`", "",
        "| Task | Passed | Pass rate | Standard deviation | Approx. 95% interval | Result | "
        "Tokens, mean (range) | Cost in USD, mean (range) | Seconds, mean (range) | "
        "Errors (now / retried) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for task_id, item in summary["tasks"].items():
        interval = item["pass_interval"]
        lines.append(
            f"| {task_id} | {item['passes']}/{item['runs']} | {show(item['pass_rate'])} | "
            f"{show(item['pass_stdev'])} | "
            f"{'Not reported' if interval is None else f'{interval[0]:.2f}–{interval[1]:.2f}'} | "
            f"{item['label']} | {show_range(item['tokens'], 0)} | "
            f"{show_range(item['cost_usd'], 5)} | {show_range(item['seconds'], 1)} | "
            f"{item['errors']} / {item['earlier_errors']} |"
        )
    suite = summary["suite"]
    lines += [
        "",
        f"- Pass rate in each repeat: {', '.join(show(rate) for rate in suite['per_repeat'])}",
        f"- Mean: {show(suite['mean'])}; standard deviation: {show(suite['stdev'])}; "
        f"highest minus lowest: {show(suite['spread'])}",
    ]
    return "\n".join(lines) + "\n"


# Agents

def make_agent(name, solutions=None, sandbox="docker", auto_edits=False, architecture="single"):
    """Return the team's agent ("core") or a practice agent."""
    if architecture not in {"single", "planner"}:
        raise HarnessError(f"Unknown architecture: {architecture}")
    if architecture == "planner" and name not in {"core", "core-fake"}:
        raise HarnessError("The planner setup is only for the core agent.")
    if auto_edits and name != "core":
        raise HarnessError("Automatic edits are only for the core agent.")
    if name == "noop":
        return lambda workspace, task, prompt, log: {"stop": "practice: no changes"}
    if name == "reference":
        if solutions is None:
            raise HarnessError("The reference agent needs --solutions.")

        def reference(workspace, task, prompt, log):
            source = Path(solutions) / task["target"]
            if not source.is_file():
                raise HarnessError(f"No solution was found for {task['target']}.")
            log({"type": "practice", "text": f"Copied a known solution to {task['target']}."})
            write_text(workspace / task["target"], read_text(source))
            return {"stop": "practice: copied a known solution"}

        return reference
    if name in {"core", "core-fake"}:
        # Import this here because core_agent.py also imports this file.
        import core_agent
        if architecture == "planner":
            import planner
            if name == "core":
                return planner.make_live_planner_agent(sandbox, auto_edits)
            return planner.make_fake_planner_agent(sandbox)
        if name == "core":
            return core_agent.make_live_agent(sandbox, auto_edits)
        return core_agent.make_fake_agent(sandbox)
    raise HarnessError(f"Unknown agent: {name}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="show which tasks are ready")
    freeze_parser = commands.add_parser("freeze", help="check and freeze reviewed tasks")
    freeze_parser.add_argument("tasks", nargs="+")
    freeze_parser.add_argument("--sandbox", choices=("docker", "local"), default="docker")
    run_parser = commands.add_parser("run", help="run an agent")
    run_parser.add_argument("--agent", choices=("noop", "reference", "core-fake", "core"),
                            required=True)
    run_parser.add_argument("--out", type=Path, required=True)
    run_parser.add_argument("--tasks", nargs="+", help="run only these tasks (default: all)")
    run_parser.add_argument("--repeats", type=int, default=5)
    run_parser.add_argument("--sandbox", choices=("docker", "local"), default="docker")
    run_parser.add_argument("--solutions", type=Path, help="known solutions, for practice only")
    run_parser.add_argument("--auto-edits", action="store_true",
                            help="approve target-file edits automatically, if AGENTS.md allows it")
    run_parser.add_argument("--architecture", choices=("single", "planner"), default="single",
                            help="single: core.py alone; planner: one planning call, then core.py")
    run_parser.add_argument("--output-limit", type=int,
                            help="fix: characters of each tool result shown to the model (core.py: 6000)")
    run_parser.add_argument("--insert-hint", action="store_true",
                            help="fix: explain how to add new code without replacing existing code")
    run_parser.add_argument("--stop-hint", action="store_true",
                            help="fix: tell the model to stop once the tests pass")
    run_parser.add_argument("--guardrails", action="store_true",
                            help="security: enable input sanitization and AST/invariant guardrails")
    run_parser.add_argument("--max-steps", type=int,
                            help="change the core agent's step limit (default: 12)")
    report_parser = commands.add_parser("report", help="show saved results as a table")
    report_parser.add_argument("results", type=Path)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    try:
        if args.command == "status":
            ready = 0
            tasks = load_suite(PROJECT)
            for task in tasks:
                try:
                    start_code(PROJECT, task)
                    check_frozen(PROJECT, [task])
                    ready += 1
                    print(f"{task['id']}: ready")
                except HarnessError as error:
                    print(f"NOT READY - {error}")
            print(f"{ready} of {len(tasks)} tasks are ready.")
        elif args.command == "freeze":
            if args.sandbox == "docker":
                check_docker()
            freeze(PROJECT, args.tasks, args.sandbox)
            print(f"Frozen: {', '.join(args.tasks)}")
        elif args.command == "run":
            if args.max_steps is not None:
                if args.agent != "core" or args.max_steps < 1:
                    raise HarnessError("--max-steps needs the core agent and a positive number.")
                import core_agent
                core_agent.MAX_STEPS = args.max_steps
            fixes = {"output_limit": args.output_limit, "insert_hint": args.insert_hint or None,
                     "stop_hint": args.stop_hint or None, "guardrails": args.guardrails or None}
            fixes = {key: value for key, value in fixes.items() if value is not None}
            if fixes:
                if args.agent != "core" or fixes.get("output_limit", 1) < 1:
                    raise HarnessError("The fixes need the core agent and a positive output limit.")
                import core_agent
                core_agent.FIXES.update(fixes)
            agent = make_agent(args.agent, args.solutions, args.sandbox, args.auto_edits, args.architecture)
            data = run_suite(
                PROJECT, args.out, agent, agent_name=args.agent,
                kind="live" if args.agent == "core" else "practice",
                repeats=args.repeats, sandbox=args.sandbox, task_ids=args.tasks,
                config=getattr(agent, "config", None),
            )
            write_text(args.out / "report.md", report(data))
            print(f"Report: {args.out / 'report.md'}")
            return 0 if data["complete"] else 2
        else:
            print(report(json.loads(read_text(args.results))))
    except (HarnessError, OSError, ValueError, KeyError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    # Make core_agent.py use this module instead of loading a second copy.
    sys.modules["harness"] = sys.modules[__name__]
    raise SystemExit(main())
