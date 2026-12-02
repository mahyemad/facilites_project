"""Summarize what happened in saved runs, to help diagnose failures.

    py evaluation/analyze.py evaluation/results/baseline [--failed-only]
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path


def summarize_run(folder):
    result = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    tools, no_change, truncated_reads, edits = Counter(), 0, 0, 0
    last_tests, invalid = "", None
    for line in (folder / "transcript.jsonl").read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event["type"] == "tool":
            tools[event["name"]] += 1
            output = event.get("output") or ""
            if event["name"] in {"edit_file", "write_file"}:
                edits += 1
                no_change += output.startswith("No change")
            if event["name"] == "read_file" and len(output) > 6000:
                # core.py shows the model only the first 6,000 characters of a tool result.
                truncated_reads += 1
            if event["name"] == "run_tests":
                last_tests = output
        elif event["type"] == "invalid_response":
            invalid = event["reason"]
    summary = re.findall(r"^(?:FAILED|ERROR) [^\n]+|^E +[^\n]+|\d+ (?:passed|failed|errors?)[^\n]*", last_tests, re.M)
    return {
        "run": f"{result['task']} run {result['repeat']}",
        "passed": result["passed"],
        "status": result["status"],
        "stop": result["stop"],
        "calls": result["calls"],
        "tools": dict(tools),
        "edits": edits,
        "edits_not_applied": no_change,
        "truncated_reads": truncated_reads,
        "invalid_response": invalid,
        "last_test_lines": summary[:4],
        "reason": result["reason"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results", type=Path)
    parser.add_argument("--failed-only", action="store_true")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    patterns = Counter()
    for folder in sorted(args.results.glob("*/run-[0-9][0-9]")):
        if not (folder / "result.json").exists():
            continue
        item = summarize_run(folder)
        if args.failed_only and item["passed"] is not False:
            continue
        patterns["edits not applied"] += item["edits_not_applied"] > 0
        patterns["file read cut off"] += item["truncated_reads"] > 0
        patterns["invalid model response"] += item["invalid_response"] is not None
        patterns[f"stop: {item['stop']}"] += 1
        print(json.dumps(item, ensure_ascii=False))
    print("\nRuns with each pattern:", dict(patterns))


if __name__ == "__main__":
    main()
