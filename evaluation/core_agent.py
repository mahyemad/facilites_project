"""Connect the team's core.py to the evaluation harness.

core.py runs in a container without network access or the API key. This file runs on the host.
It calls the model, asks for edit approval, enforces limits, and saves the transcript.
"""

import importlib.util
import json
import math
import os
import queue
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path
from types import SimpleNamespace

import guardrails
import harness
from harness import HarnessError


AGENT_DIR = Path(__file__).resolve().parent / "agent"
AGENT_RULES = harness.PROJECT / "AGENTS.md"
AUTO_EDIT_RULE = (
    "Evaluation runs may automatically approve edits to the assigned target file "
    "inside the agent container."
)
MAX_STEPS, MAX_COST = 12, 0.25
TEST_TIMEOUT = 60
RESPONSE_TIMEOUT = 180
MAX_MESSAGE = 5_000_000


class StopRun(Exception):
    """End the run and grade the agent's work so far."""


class InvalidModelOutput(Exception):
    """The model returned a tool call that cannot be used. This is an agent result, not an error."""

    def __init__(self, message, usage):
        super().__init__(message)
        self.usage = usage


class Usage:
    """The host's own usage count. The container cannot change it."""

    def __init__(self, settings):
        self.settings = settings
        self.calls = self.tokens_in = self.tokens_out = 0
        self.cost = 0.0

    def add(self, usage):
        self.calls += 1
        self.tokens_in += usage.input_tokens
        self.tokens_out += usage.output_tokens
        # Claude reports the cost with cached tokens included. For other models, use the token prices.
        cost = getattr(usage, "cost_usd", None)
        if cost is None:
            cost = (usage.input_tokens * self.settings["price_in"]
                    + usage.output_tokens * self.settings["price_out"]) / 1e6
        self.cost += cost

    def check_limits(self):
        if self.calls >= self.settings["max_steps"]:
            raise StopRun("step cap (set by the host)")
        if self.cost >= self.settings["max_cost"]:
            raise StopRun("cost cap (set by the host)")

    def report(self):
        return {
            "calls": self.calls, "tokens_in": self.tokens_in, "tokens_out": self.tokens_out,
            "cost_usd": self.cost,
        }


# Model connection

def load_models():
    spec = importlib.util.spec_from_file_location("evaluation_models", AGENT_DIR / "models.py")
    models = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(models)
    return models


def live_model(models):
    """Use models.py, but keep model mistakes separate from API problems."""
    convert = models.from_openai

    def checked(response):
        raw = response.get("usage") or {}
        tokens = raw.get("prompt_tokens"), raw.get("completion_tokens")
        if any(type(count) is not int or count < 0 for count in tokens):
            raise HarnessError("The model API did not report valid token usage.")
        if not response.get("choices"):
            raise HarnessError("The model API returned no response.")
        usage = SimpleNamespace(input_tokens=tokens[0], output_tokens=tokens[1], raw=raw)
        try:
            message = convert(response)
            valid = all(
                isinstance(block.input, dict) and isinstance(block.name, str)
                for block in message.content if block.type == "tool_use"
            )
        except (ValueError, TypeError, KeyError, AttributeError) as error:
            raise InvalidModelOutput(f"{type(error).__name__}: {error}", usage) from None
        if not valid:
            raise InvalidModelOutput("the tool arguments are not a JSON object", usage)
        return SimpleNamespace(content=message.content, usage=usage)

    models.from_openai = checked

    def call(system, messages, tools):
        try:
            return models.call_model(system, messages, tools=tools)
        except (HarnessError, InvalidModelOutput):
            raise
        except Exception as error:
            raise HarnessError(f"Model API problem: {type(error).__name__}: {error}") from None

    return call


# Edit approval

def human_approval(task, name, args):
    """Show the full edit and ask a person to approve it. The default is no."""
    print(f"\n{task['id']}: the agent wants to use {name} on {task['target']}")
    for field, value in args.items():
        # Remove control characters so the edit cannot change what the terminal shows.
        text = "".join(c if c in "\n\t" or c.isprintable() else "?" for c in str(value))
        print(f"--- {field} ---\n{text}")
    try:
        return input("Allow this edit? [y/N] ").strip().lower() == "y"
    except EOFError:
        return False


def is_target_edit(task, name, args):
    """Check on the host that the edit can change only the target file."""
    return isinstance(args, dict) and (
        name == "edit_file"
        or (name == "write_file" and bool(task.get("starts_empty"))
            and args.get("path") == task["target"])
    )


# Agent process

def agent_command(workspace, sandbox, name):
    if sandbox == "local":
        return [sys.executable, str(AGENT_DIR / "runner.py"), str(workspace)]
    if sandbox != "docker":
        raise HarnessError(f"Unknown sandbox: {sandbox}")
    # On Linux, use the same user as the host so the agent can edit its workspace.
    user = f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else "1000:1000"
    return [
        "docker", "run", "--rm", "--interactive", "--name", name,
        *harness.DOCKER_LIMITS, "--user", user,
        "--mount", f"type=bind,source={AGENT_DIR},target=/agent,readonly",
        "--mount", f"type=bind,source={Path(workspace).resolve()},target=/work",
        "--workdir", "/", harness.IMAGE, "python", "/agent/runner.py", "/work",
    ]


def read_lines(stream, messages):
    """Pass messages to the main thread, which can stop waiting if none arrive."""
    try:
        while line := stream.readline(MAX_MESSAGE + 1):
            messages.put(line)
            if len(line) > MAX_MESSAGE:
                break
    except (OSError, ValueError):
        pass
    messages.put(None)


def make_core_agent(call_model, settings, sandbox, approve):
    """Return a harness agent that runs core.py with the given model function."""

    def agent(workspace, task, prompt, log):
        usage = Usage(settings)
        use_guardrails = bool(settings.get("guardrails"))
        target_file = Path(workspace) / task["target"]
        baseline_code = harness.read_text(target_file) if target_file.is_file() else ""
        name = f"facilities-agent-{uuid.uuid4().hex}"
        env = {key: value for key, value in os.environ.items()
               if not harness.SECRET_NAME.search(key)}
        env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        messages = queue.Queue(maxsize=100)
        logged = 0

        def send(message):
            try:
                process.stdin.write(json.dumps(message) + "\n")
                process.stdin.flush()
            except OSError:
                # The process has ended. The next receive() call reports why.
                pass

        def receive():
            try:
                line = messages.get(timeout=RESPONSE_TIMEOUT)
            except queue.Empty:
                raise HarnessError("The agent process stopped responding.") from None
            if line is None:
                code = process.wait(timeout=60)
                if ready and code == 137:
                    raise StopRun("the agent process was killed, possibly because it ran out of memory")
                errors.seek(0)
                details = errors.read()[-1000:].decode("utf-8", "replace").strip()
                raise HarnessError(f"The agent process ended early (exit code {code}): {details}")
            if len(line) > MAX_MESSAGE:
                raise HarnessError("The agent process sent a message that is too large.")
            try:
                message = json.loads(line)
                return message, message["type"]
            except (ValueError, KeyError, TypeError):
                raise HarnessError("The agent process sent an invalid message.") from None

        with tempfile.TemporaryFile() as errors:
            try:
                process = subprocess.Popen(
                    agent_command(workspace, sandbox, name), stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=errors, env=env, text=True,
                    encoding="utf-8", errors="replace",
                )
            except FileNotFoundError:
                raise HarnessError("The agent could not start because Docker was not found.") from None
            threading.Thread(
                target=read_lines, args=(process.stdout, messages), daemon=True
            ).start()
            ready = False
            try:
                while True:
                    message, kind = receive()
                    if kind == "ready" and not ready:
                        ready = True
                        initial_prompt = prompt
                        if use_guardrails:
                            initial_prompt, findings = guardrails.sanitize_untrusted_text(prompt)
                            if findings:
                                log({
                                    "type": "guardrail", "stage": "input_scan", "source": "prompt",
                                    "rules": sorted({f["rule"] for f in findings}),
                                    "details": findings,
                                })
                        send({
                            "prompt": initial_prompt,
                            "target": task["target"],
                            "tests": harness.test_files(task),
                            "new_file": bool(task.get("starts_empty")),
                            **{key: settings[key] for key in (
                                "price_in", "price_out", "max_steps", "max_cost", "test_timeout")},
                            # Optional fixes, recorded in the run settings when used.
                            **{key: settings[key] for key in ("output_limit", "insert_hint", "stop_hint")
                               if key in settings},
                            # The host enforces the cost limit when the container cannot calculate it,
                            # for example because cached Claude tokens use different prices.
                            **({"max_cost": settings["container_max_cost"]}
                               if "container_max_cost" in settings else {}),
                        })
                    elif kind == "model" and ready:
                        usage.check_limits()
                        history = message["messages"]
                        system_prompt = message["system"]
                        if use_guardrails:
                            system_prompt = system_prompt + "\n\n" + guardrails.SECURITY_BOUNDARY
                            history, findings = guardrails.sanitize_messages(history, start_index=logged)
                            if findings:
                                log({
                                    "type": "guardrail", "stage": "input_scan",
                                    "source": "tool_output", "call": usage.calls + 1,
                                    "rules": sorted({f["rule"] for f in findings}),
                                    "details": findings,
                                })
                        # Save only new messages, because each request repeats the full history.
                        event = {"type": "request", "call": usage.calls + 1,
                                 "new_messages": history[logged:]}
                        if usage.calls == 0:
                            event.update(system=system_prompt, tools=message["tools"])
                        log(event)
                        logged = len(history)
                        try:
                            reply = call_model(system_prompt, history, message["tools"])
                        except InvalidModelOutput as error:
                            usage.add(error.usage)
                            log({"type": "invalid_response", "call": usage.calls,
                                 "reason": str(error), "usage": vars(error.usage)})
                            raise StopRun(f"invalid model response: {error}") from None
                        usage.add(reply.usage)
                        content = [
                            {key: value for key, value in vars(block).items() if value is not None}
                            for block in reply.content
                        ]
                        log({"type": "response", "call": usage.calls, "content": content,
                             "usage": vars(reply.usage)})
                        send({"content": content, "usage": {
                            "input_tokens": reply.usage.input_tokens,
                            "output_tokens": reply.usage.output_tokens,
                        }})
                    elif kind == "approve" and ready:
                        tool, args = message["name"], message["args"]
                        approved = is_target_edit(task, tool, args)
                        if approved and use_guardrails:
                            violations = guardrails.check_proposed_edit(
                                workspace, task, tool, args, baseline_code=baseline_code
                            )
                            if violations:
                                approved = False
                                log({
                                    "type": "guardrail", "stage": "pre_edit", "tool": tool,
                                    "rules": sorted({v["rule"] for v in violations}),
                                    "details": violations,
                                })
                        approved = approved and approve(task, tool, args) is True
                        log({"type": "approval", "name": tool, "approved": approved})
                        send({"approved": approved})
                    elif kind == "tool" and ready:
                        log({key: message.get(key) for key in ("type", "name", "args", "output")})
                    elif kind == "result" and ready:
                        return {"stop": str(message["stop"])[:300], **usage.report()}
                    else:
                        raise HarnessError("The agent process sent an unexpected message.")
            except StopRun as stop:
                return {"stop": str(stop)[:300], **usage.report()}
            except Exception as error:
                # Keep the usage from failed attempts because those calls may still cost money.
                error.usage_report = usage.report()
                raise
            finally:
                # Stop the process before the harness checks or grades the workspace.
                if sandbox == "docker":
                    subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=60)
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=60)
                for stream in (process.stdin, process.stdout):
                    try:
                        stream.close()
                    except OSError:
                        pass

    return agent


# Agents used by the command line

def agent_files_digest():
    """Identify the agent code so results from different versions are not mixed."""
    files = [*sorted(AGENT_DIR.glob("*.py")), Path(__file__).resolve(),
             Path(__file__).resolve().parent / "claude_model.py",
             Path(__file__).resolve().parent / "guardrails.py"]
    return harness.digest({path.name: harness.read_text(path) for path in files})


def price(name):
    try:
        value = float(os.environ[name])
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or value < 0:
        raise HarnessError(f"{name} must be zero or a positive number (USD per million tokens).")
    return value


def make_live_claude_agent(sandbox, auto_edits):
    import claude_model
    for name in ("ANTHROPIC_API_KEY", "AGENT_MODEL"):
        if not os.environ.get(name):
            raise HarnessError(f"Set {name} before a live run. Never save API keys in the project.")
    prices = claude_model.claude_prices()
    settings = {
        **prices, "max_steps": MAX_STEPS, "max_cost": MAX_COST, "test_timeout": TEST_TIMEOUT,
        "container_max_cost": 1e9, **FIXES,
    }
    approve = (lambda task, name, args: True) if auto_edits else human_approval
    agent = make_core_agent(
        claude_model.claude_model(os.environ["AGENT_MODEL"], prices), settings, sandbox, approve
    )
    agent.config = {
        **{key: value for key, value in settings.items() if key != "container_max_cost"},
        "model": os.environ["AGENT_MODEL"],
        "endpoint": "Anthropic Messages API (anthropic SDK), prompt caching on",
        "max_tokens": claude_model.MAX_TOKENS,
        "cost_limit_enforced_by": "host",
        "edit_approval": "automatic" if auto_edits else "human",
        "agent_files": agent_files_digest(),
    }
    return agent


FIXES = {}


def make_live_agent(sandbox, auto_edits):
    if sandbox != "docker":
        raise HarnessError("Live agents must use Docker.")
    if os.environ.get("AGENT_MODEL", "").startswith("claude-"):
        if auto_edits and AUTO_EDIT_RULE not in harness.read_text(AGENT_RULES):
            raise HarnessError("Automatic edits are off. Add the team rule to AGENTS.md first.")
        return make_live_claude_agent(sandbox, auto_edits)
    for name in ("GEMINI_API_KEY", "AGENT_MODEL", "PRICE_IN", "PRICE_OUT"):
        if not os.environ.get(name):
            raise HarnessError(f"Set {name} before a live run. Never save API keys in the project.")
    if auto_edits and AUTO_EDIT_RULE not in harness.read_text(AGENT_RULES):
        raise HarnessError(
            "Automatic edits are off. If the team agrees to allow them, add this rule to "
            f"AGENTS.md: {AUTO_EDIT_RULE}"
        )
    models = load_models()
    settings = {
        "price_in": price("PRICE_IN"), "price_out": price("PRICE_OUT"),
        "max_steps": MAX_STEPS, "max_cost": MAX_COST, "test_timeout": TEST_TIMEOUT,
        **FIXES,
    }
    approve = (lambda task, name, args: True) if auto_edits else human_approval
    agent = make_core_agent(live_model(models), settings, sandbox, approve)
    agent.config = {
        **settings,
        "model": os.environ["AGENT_MODEL"],
        "endpoint": models.GEMINI_URL,
        "edit_approval": "automatic" if auto_edits else "human",
        "agent_files": agent_files_digest(),
    }
    return agent


def make_fake_agent(sandbox):
    """Run the real core.py with a fake model that wrongly says it is done."""

    def model(system, messages, tools):
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="Done.")],
            usage=SimpleNamespace(input_tokens=0, output_tokens=0),
        )

    settings = {"price_in": 0, "price_out": 0, "max_steps": MAX_STEPS, "max_cost": MAX_COST,
                "test_timeout": TEST_TIMEOUT}
    agent = make_core_agent(model, settings, sandbox, lambda task, name, args: False)
    agent.config = {**settings, "model": "fake", "agent_files": agent_files_digest()}
    return agent
