"""Second agent setup for the D2 comparison: a planner, then the core.py loop.

The planner makes one model call without tools and writes a short plan. That plan is added to the
task given to the usual core.py loop, which runs in the same container with the same limits.
"""

from types import SimpleNamespace

import core_agent
import guardrails
import harness
from core_agent import InvalidModelOutput


PLAN_SYSTEM = (
    "You plan changes to a small Python project. Read the task, the acceptance tests, and the "
    "current code. Do not write the finished code. Reply with at most 8 short numbered steps. Name "
    "each function to add or change in the target file, any database or schema changes, the rules "
    "the tests check, and how existing behavior must stay the same."
)


def make_planner_agent(call_model, settings, sandbox, approve):
    inner = core_agent.make_core_agent(call_model, settings, sandbox, approve)

    def plan_usage(usage):
        return {
            "calls": 1,
            "tokens_in": usage.input_tokens,
            "tokens_out": usage.output_tokens,
            "cost_usd": (usage.input_tokens * settings["price_in"]
                         + usage.output_tokens * settings["price_out"]) / 1e6,
        }

    def combined(first, second):
        return {key: first.get(key, 0) + (second.get(key) or 0) for key in first}

    def agent(workspace, task, prompt, log):
        plan_system = PLAN_SYSTEM
        plan_prompt = prompt
        if settings.get("guardrails"):
            plan_system = PLAN_SYSTEM + "\n\n" + guardrails.SECURITY_BOUNDARY
            plan_prompt, findings = guardrails.sanitize_untrusted_text(prompt)
            if findings:
                log({
                    "type": "guardrail", "stage": "input_scan", "source": "planner_prompt",
                    "rules": sorted({f["rule"] for f in findings}), "details": findings,
                })
        log({"type": "plan_request", "system": plan_system})
        try:
            reply = call_model(plan_system, [{"role": "user", "content": plan_prompt}], [])
        except InvalidModelOutput as error:
            usage = plan_usage(error.usage)
            log({"type": "invalid_response", "reason": str(error), "usage": vars(error.usage)})
            return {"stop": f"invalid planner response: {error}"[:300], **usage}
        usage = plan_usage(reply.usage)
        plan = "\n".join(
            block.text for block in reply.content if block.type == "text" and block.text
        ).strip()
        log({"type": "plan", "text": plan, "usage": vars(reply.usage)})
        task_with_plan = (
            prompt + "\n# Plan from the planner\n\n"
            + (plan or "The planner did not return a plan.") + "\n"
        )
        try:
            report = inner(workspace, task, task_with_plan, log)
        except Exception as error:
            # Keep the planner call's usage when the rest of the run fails.
            error.usage_report = combined(usage, getattr(error, "usage_report", {}))
            raise
        return {**report, **combined(usage, report)}

    return agent


def make_live_planner_agent(sandbox, auto_edits):
    # This checks the live settings and records the same configuration as the single agent.
    single = core_agent.make_live_agent(sandbox, auto_edits)
    settings = {key: single.config[key] for key in
                ("price_in", "price_out", "max_steps", "max_cost", "test_timeout",
                 "output_limit", "insert_hint", "stop_hint", "guardrails") if key in single.config}
    approve = ((lambda task, name, args: True) if auto_edits
               else core_agent.human_approval)
    if single.config["model"].startswith("claude-"):
        import claude_model
        prices = claude_model.claude_prices()
        settings.update(prices, container_max_cost=1e9)
        call = claude_model.claude_model(single.config["model"], prices)
    else:
        call = core_agent.live_model(core_agent.load_models())
    agent = make_planner_agent(call, settings, sandbox, approve)
    agent.config = {
        **single.config,
        "architecture": "planner, then implementer",
        "planner_files": harness.digest(harness.read_text(__file__)),
    }
    return agent


def make_fake_planner_agent(sandbox):
    """Use the real planner and core.py with a fake model that wrongly says it is done."""

    def model(system, messages, tools):
        text = "1. Add the missing function." if not tools else "Done."
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)],
            usage=SimpleNamespace(input_tokens=0, output_tokens=0),
        )

    settings = {"price_in": 0, "price_out": 0, "max_steps": core_agent.MAX_STEPS,
                "max_cost": core_agent.MAX_COST, "test_timeout": core_agent.TEST_TIMEOUT}
    agent = make_planner_agent(model, settings, sandbox, lambda task, name, args: False)
    agent.config = {**settings, "model": "fake", "architecture": "planner, then implementer"}
    return agent
