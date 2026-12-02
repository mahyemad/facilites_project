"""Lab 6 agent core: a ReAct loop with caps, a permission policy and a cost log.
Run a task:    python3 core.py shop "Fix the failing test"
Check your work (no API key, no cost):    python3 check_core.py
Model and endpoint come from the environment (ANTHROPIC_API_KEY, ANTHROPIC_BASE_URL, AGENT_MODEL),
so the same file runs on any Anthropic-compatible provider (see the Low-Cost Setup Sheet)."""
import os, sys, json, subprocess, pathlib

# ---------- settings ----------
MODEL     = os.environ.get("AGENT_MODEL", "deepseek-flash")
PRICE_IN  = float(os.environ.get("PRICE_IN", 0.30))     # $ per million input tokens
PRICE_OUT = float(os.environ.get("PRICE_OUT", 1.20))    # $ per million output tokens
MAX_STEPS, MAX_COST = 12, 0.25
OUTPUT_LIMIT = 6000                                      # characters of one tool result the model sees (Step 5)
POLICY = {"list_files": "allow", "read_file": "allow", "run_tests": "allow", "write_file": "ask"}   # anything else: deny

SYSTEM = ("You fix bugs in a small Python repo using the tools. Make the smallest change that works, "
          "never edit test files, and run the tests to check before you say you are done.")

TOOLS = [
 {"name": "list_files", "description": "List the Python files in the repository.",
  "input_schema": {"type": "object", "properties": {}}},
 {"name": "read_file", "description": "Read one file, by relative path.",
  "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
 {"name": "write_file", "description": "Replace a file's full contents. Never edit test files.",
  "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
 {"name": "run_tests", "description": "Run pytest -q in the repository and return the output.",
  "input_schema": {"type": "object", "properties": {}}},
]
HANDLERS = {}        # extra tools added later (Step 4): name -> function(**args)

class Escalate(Exception):
    """Raised by a tool when only a person can fix the problem (bad key, no permission, spend limit). It ends the run."""

# ---------- the cost log (given) ----------
class Meter:
    """Counts model calls, tokens and dollars for one task."""
    def __init__(self): self.calls = self.tokens_in = self.tokens_out = 0; self.per_call = []
    def add(self, usage):
        self.calls += 1; self.tokens_in += usage.input_tokens; self.tokens_out += usage.output_tokens
        self.per_call.append(usage.input_tokens)
    @property
    def cost(self): return (self.tokens_in * PRICE_IN + self.tokens_out * PRICE_OUT) / 1e6

# ---------- tools (given) ----------
def safe_path(root, rel):
    """Resolve a path, refusing anything outside the repo."""
    p = (pathlib.Path(root) / rel).resolve()
    if not str(p).startswith(str(pathlib.Path(root).resolve())): raise ValueError("path escapes the repo")
    return p

def run_tool(name, args, root):
    """Execute one tool and return its output as text."""
    if name in HANDLERS: return str(HANDLERS[name](**args))
    if name == "list_files":
        return "\n".join(sorted(str(p.relative_to(root)) for p in pathlib.Path(root).rglob("*.py")))
    if name == "read_file":
        return safe_path(root, args["path"]).read_text()
    if name == "write_file":
        p = safe_path(root, args["path"])
        if p.name.startswith("test_"): return "DENIED: test files are read-only. Change the code, not the tests."
        p.write_text(args["content"]); return f"wrote {args['path']}"
    if name == "run_tests":
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"], cwd=root, capture_output=True, text=True, timeout=60)
        return (r.stdout + r.stderr)[-1500:] + f"\n[exit code {r.returncode}]"
    raise KeyError(name)

def tests_pass(root):
    """True if pytest passes: the check behind 'done'."""
    return run_tool("run_tests", {}, root).rstrip().endswith("[exit code 0]")

def ask_human(name, args):
    """Ask the person to approve a risky tool call."""
    return input(f"  allow {name} {json.dumps(args)[:80]}? [y/N] ").strip().lower() == "y"

def call_model(system, messages, tools=None):
    """One model call. Swap it for a fake in tests, or for another provider."""
    import anthropic
    kw = {"tools": TOOLS if tools is None else tools} if (tools is None or tools) else {}
    return anthropic.Anthropic().messages.create(model=MODEL, max_tokens=2000, system=system, messages=messages, **kw)

# ---------- the loop ----------
def react(root, task, model=call_model, approve=ask_human, system=SYSTEM, max_steps=MAX_STEPS,
          max_cost=MAX_COST, meter=None, verify_done=True, quiet=False):
    """ReAct: at every step the model sees everything so far and chooses the next action.
    Ends on: done (tests pass), step cap, cost cap, or stuck. Returns a dict that describes the run."""
    meter = meter or Meter()
    messages = [{"role": "user", "content": task}]
    recent, nudged, false_done, stop, step, last_text = [], False, 0, "step cap", 0, ""
    for step in range(1, max_steps + 1):                                   # the step cap
        resp = model(system, messages)
        meter.add(resp.usage)
        messages.append({"role": "assistant", "content": resp.content})
        calls = [b for b in resp.content if b.type == "tool_use"]
        for b in resp.content:
            if b.type == "text" and b.text.strip(): last_text = b.text.strip()
        if not calls:                                                      # the model says it is finished
            if not verify_done: stop = "done (step finished)"; break
            # ===== TODO 1: Verify "done": never trust the model's claim, run the tests =====
            # If tests_pass(root): stop = "done (tests pass)" and break.
            # Otherwise count false_done; at 2, stop = "gave up (said done twice, tests still fail)" and break;
            # else append a user message saying the tests still fail, and continue.
            if tests_pass(root): stop = "done (tests pass)"; break
            false_done += 1
            if false_done >= 2: stop = "gave up (said done twice, tests still fail)"; break
            messages.append({"role": "user", "content": "The tests still fail. Run the tests, fix the code, and only say you are done when they pass."})
            continue
            # ===== end TODO 1 =====
        results, escalated = [], None
        for b in calls:
            # ===== TODO 2: Policy: allow, ask or deny, decided here in code =====
            # decision = POLICY.get(b.name, "deny")   (unknown tools are denied)
            # If "ask", call approve(b.name, b.input); a "no" turns it into "deny".
            # If "deny": out = f"DENIED: {b.name} is not permitted." and do not run the tool.
            decision = POLICY.get(b.name, "deny")
            if decision == "ask": decision = "allow" if approve(b.name, b.input) else "deny"
            # ===== end TODO 2 =====
            if decision == "deny": out = f"DENIED: {b.name} is not permitted."
            else:
                try: out = run_tool(b.name, b.input, root)
                except Escalate as e: out = f"ESCALATED: {e}"; escalated = str(e)
                except Exception as e: out = f"ERROR: {e}"
            if len(out) > OUTPUT_LIMIT: out = out[:OUTPUT_LIMIT] + f"\n[truncated: {len(out) - OUTPUT_LIMIT} more characters]"
            if not quiet: print(f"[{step}] {b.name} {json.dumps(b.input)[:50]} -> {out[:60]!r}")
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
            recent = (recent + [(b.name, json.dumps(b.input, sort_keys=True))])[-3:]
        messages.append({"role": "user", "content": results})
        if escalated: stop = f"escalated: {escalated[:70]}"; break           # only a person can fix this
        # ===== TODO 3: Stuck: the same call three times in a row =====
        # `recent` holds the last three (name, args) pairs. If it has 3 entries and they are all equal:
        # the first time, append a user message that says "You repeated the same action 3 times. Try a different approach
        # or say you are blocked." and set nudged = True. The second time, stop = "stuck (repeated after a nudge)" and break.
        if len(recent) == 3 and len(set(recent)) == 1:
            if nudged: stop = "stuck (repeated after a nudge)"; break
            messages.append({"role": "user", "content": "You repeated the same action 3 times. Try a different approach or say you are blocked."})
            nudged = True
        # ===== end TODO 3 =====
        # ===== TODO 4: The cost cap =====
        # meter.cost is the dollars spent so far. If it has reached max_cost: stop = "cost cap" and break.
        if meter.cost >= max_cost: stop = "cost cap"; break
        # ===== end TODO 4 =====
    ok = tests_pass(root)
    out = {"stop": stop, "steps": step, "calls": meter.calls, "tokens_in": meter.tokens_in, "tokens_out": meter.tokens_out,
           "cost": round(meter.cost, 5), "tests_pass": ok, "summary": last_text[:300], "per_call": list(meter.per_call)}
    if not quiet:
        print(f"\nstopped: {stop} | steps {step} | calls {meter.calls} | tokens {meter.tokens_in}+{meter.tokens_out} | ${meter.cost:.4f} | tests {'PASS' if ok else 'FAIL'}")
    return out

if __name__ == "__main__":
    import shutil, tempfile
    work = pathlib.Path(tempfile.mkdtemp()) / pathlib.Path(sys.argv[1]).name       # always work on a copy
    shutil.copytree(sys.argv[1], work, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    print("working copy:", work); react(str(work), sys.argv[2])
