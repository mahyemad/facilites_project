"""Run the team's core.py in the agent container.

The container has no network access or API key. Each model call and edit approval is sent as a
JSON line to core_agent.py, which runs on the host and sends back the answer.
"""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import core


EDIT_TOOL = {
    "name": "edit_file",
    "description": "Replace one exact snippet in the target file. Use a small snippet that occurs once.",
    "input_schema": {
        "type": "object",
        "properties": {"old": {"type": "string"}, "new": {"type": "string"}},
        "required": ["old", "new"],
    },
}


# Prompt fixes found in the D2 failure diagnosis. Each one is off unless a run turns it on.
HINTS = {
    "insert_hint": (
        "To add new code with edit_file, keep the old snippet in new and add your code after it: "
        "replace a unique nearby line with that same line plus the new code. Never replace an "
        "existing function unless you mean to change it."
    ),
    "stop_hint": (
        "When run_tests shows that all tests pass, stop: reply with a one-line summary and do not "
        "call another tool."
    ),
}


def open_connection():
    """Keep the host connection private so tested code cannot read or write to it."""
    incoming = os.fdopen(os.dup(0), "r", encoding="utf-8", newline="\n")
    outgoing = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    null = os.open(os.devnull, os.O_RDWR)
    os.dup2(null, 0)
    os.dup2(2, 1)
    os.close(null)
    if sys.platform == "linux":
        # Stop other processes run by the same user from opening this connection through /proc.
        import ctypes
        if ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0) != 0:
            raise OSError("could not protect the host connection")
    return incoming, outgoing


def run_tests(root, files, timeout):
    """Run the task's tests and return the output in the same format as core.py."""
    command = [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *files]
    process = subprocess.Popen(
        command, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        start_new_session=True,
    )
    try:
        output, _ = process.communicate(timeout=timeout)
        code = process.returncode
    except subprocess.TimeoutExpired:
        if hasattr(os, "killpg"):
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.communicate()
        output, code = f"The tests timed out after {timeout} seconds.", 124
    return output[-1500:] + f"\n[exit code {code}]"


def main(root):
    incoming, outgoing = open_connection()

    def send(message):
        outgoing.write(json.dumps(message) + "\n")
        outgoing.flush()

    def ask(message):
        send(message)
        line = incoming.readline()
        if not line:
            raise SystemExit("The host closed the connection.")
        return json.loads(line)

    start = ask({"type": "ready"})
    target = start["target"]
    target_path = Path(root) / target
    core.PRICE_IN, core.PRICE_OUT = start["price_in"], start["price_out"]
    # Context fix: show the model more of each tool result.
    core.OUTPUT_LIMIT = start.get("output_limit", core.OUTPUT_LIMIT)

    def edit_file(old, new):
        source = target_path.read_text(encoding="utf-8")
        if not old or source.count(old) != 1:
            return f"No change. Supply an exact snippet that occurs once in {target}."
        target_path.write_text(source.replace(old, new, 1), encoding="utf-8")
        return f"Updated {target}."

    # Existing files use small edits, as in D1. New files also need write_file.
    tools = [tool for tool in core.TOOLS if start["new_file"] or tool["name"] != "write_file"]
    tools.append(EDIT_TOOL)
    if not start["new_file"]:
        core.POLICY["write_file"] = "deny"
    core.POLICY["edit_file"] = "ask"
    core.HANDLERS["edit_file"] = edit_file
    # core.py uses this for both the run_tests tool and its final "done" check.
    core.HANDLERS["run_tests"] = lambda: run_tests(root, start["tests"], start["test_timeout"])

    original_run_tool = core.run_tool

    def run_tool(name, args, tool_root):
        try:
            output = original_run_tool(name, args, tool_root)
        except Exception as error:
            send({"type": "tool", "name": name, "args": args, "output": f"ERROR: {error}"})
            raise
        send({"type": "tool", "name": name, "args": args, "output": output})
        return output

    core.run_tool = run_tool

    def call_model(system, messages):
        plain = [
            {**message, "content": [
                vars(block) if isinstance(block, SimpleNamespace) else block
                for block in message["content"]
            ]} if isinstance(message["content"], list) else message
            for message in messages
        ]
        reply = ask({"type": "model", "system": system, "messages": plain, "tools": tools})
        return SimpleNamespace(
            content=[SimpleNamespace(**block) for block in reply["content"]],
            usage=SimpleNamespace(**reply["usage"]),
        )

    def approve(name, args):
        if name == "write_file" and args.get("path") != target:
            return False
        return ask({"type": "approve", "name": name, "args": args})["approved"] is True

    tool_note = "Use edit_file for small changes to " + target + "."
    if start["new_file"]:
        tool_note = f"Use write_file to create {target}. " + tool_note
    result = core.react(
        root,
        start["prompt"] + f"\n# Tools\n\n{tool_note}\n"
        "Use run_tests to run the task's tests before you say you are done.\n"
        + "".join(text + "\n" for key, text in HINTS.items() if start.get(key)),
        model=call_model,
        approve=approve,
        max_steps=start["max_steps"],
        max_cost=start["max_cost"],
        quiet=True,
    )
    send({"type": "result", "stop": result["stop"]})


if __name__ == "__main__":
    main(sys.argv[1])
