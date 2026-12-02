"""Compare new evaluation results with a baseline.

Exit codes: 0 = pass, 1 = the pass rate dropped too far, 2 = the results cannot be compared.
"""

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path


DEFAULT_MAX_DROP = "0.10"
DEFAULT_MAX_TASK_DROP = "0.40"


def threshold(value):
    number = Fraction(str(value))
    if not 0 <= number <= 1:
        raise ValueError("Thresholds must be between 0 and 1.")
    return number


def pass_rates(data, name):
    """Check that every expected run was graded, then return each task's exact pass rate."""
    settings = data["settings"]
    tasks, repeats = settings["tasks"], settings["repeats"]
    if not tasks or len(set(tasks)) != len(tasks) or type(repeats) is not int or repeats < 1:
        raise ValueError(f"{name}: the task list or number of repeats is invalid.")
    expected = {(task, repeat) for task in tasks for repeat in range(1, repeats + 1)}
    found = [(run["task"], run["repeat"]) for run in data["runs"]]
    if len(found) != len(expected) or set(found) != expected:
        raise ValueError(f"{name}: some runs are missing, repeated, or unexpected.")
    if any(run["status"] != "graded" or type(run["passed"]) is not bool for run in data["runs"]):
        raise ValueError(f"{name}: some runs had errors. Run the harness again to retry them.")
    return {
        task: Fraction(sum(run["passed"] for run in data["runs"] if run["task"] == task), repeats)
        for task in tasks
    }


def compare(baseline, candidate, max_drop=DEFAULT_MAX_DROP, max_task_drop=DEFAULT_MAX_TASK_DROP):
    """Return the gate's exit code and messages."""
    try:
        suite_limit, task_limit = threshold(max_drop), threshold(max_task_drop)
        before, after = pass_rates(baseline, "Baseline"), pass_rates(candidate, "Candidate")
        for field in ("suite", "kind", "repeats"):
            if baseline["settings"][field] != candidate["settings"][field]:
                raise ValueError(f"The results have different values for '{field}'.")
        if before.keys() != after.keys():
            raise ValueError("The results cover different tasks.")
    except (ValueError, KeyError, TypeError, AttributeError, ZeroDivisionError) as error:
        return 2, [f"CANNOT COMPARE: {error}"]

    messages = []
    if baseline["settings"]["kind"] == "practice":
        messages.append("PRACTICE DATA. This is not D2 evidence.")
    elif len(before) < 10 or baseline["settings"]["repeats"] < 5:
        messages.append("WARNING: D2 needs at least 10 tasks with 5 runs each.")

    old_mean = sum(before.values()) / len(before)
    new_mean = sum(after.values()) / len(after)
    messages.append(
        f"Overall pass rate: {float(old_mean):.2f} -> {float(new_mean):.2f} "
        f"(largest allowed drop: {float(suite_limit):.2f})"
    )
    failed = old_mean - new_mean > suite_limit
    if failed:
        messages.append("The overall pass rate dropped too far.")
    for task, old in before.items():
        if old - after[task] > task_limit:
            failed = True
            messages.append(
                f"{task} dropped too far: {float(old):.2f} -> {float(after[task]):.2f} "
                f"(largest allowed drop: {float(task_limit):.2f})"
            )
    messages.append("FAIL" if failed else "PASS")
    return int(failed), messages


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("baseline", type=Path, help="the baseline results.json")
    parser.add_argument("candidate", type=Path, help="the new results.json")
    parser.add_argument("--max-drop", default=DEFAULT_MAX_DROP,
                        help="largest allowed drop in the overall pass rate (default: %(default)s)")
    parser.add_argument("--max-task-drop", default=DEFAULT_MAX_TASK_DROP,
                        help="largest allowed drop for any one task (default: %(default)s)")
    args = parser.parse_args(argv)
    try:
        baseline, candidate = (
            json.loads(path.read_text(encoding="utf-8")) for path in (args.baseline, args.candidate)
        )
    except (OSError, ValueError) as error:
        print(f"CANNOT COMPARE: {error}")
        return 2
    code, messages = compare(baseline, candidate, args.max_drop, args.max_task_drop)
    print("\n".join(messages))
    return code


if __name__ == "__main__":
    sys.exit(main())
