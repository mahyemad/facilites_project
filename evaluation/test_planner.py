"""Checks for the planner setup. They use fake models and make no API calls."""

import json
from types import SimpleNamespace as NS

import pytest

import core_agent
import harness
import planner
from test_core_agent import ADD, SETTINGS, say, use
from test_harness import project  # noqa: F401 (project is a fixture)


def model_with_plan(*replies, plan="1. Add add(a, b) to calc.py."):
    requests = []

    def model(system, messages, tools):
        requests.append({"system": system, "messages": messages, "tools": tools})
        if not tools:
            return NS(content=[say(plan)], usage=NS(input_tokens=40, output_tokens=8))
        step = sum(1 for r in requests if r["tools"])
        reply = replies[min(step, len(replies)) - 1]
        if isinstance(reply, Exception):
            raise reply
        return NS(content=list(reply), usage=NS(input_tokens=100, output_tokens=10))

    model.requests = requests
    return model


def run_planner(root, out, model):
    agent = planner.make_planner_agent(model, SETTINGS, "local", lambda *args: True)
    data = harness.run_suite(root, out, agent, agent_name="planner-fake", kind="practice",
                             repeats=1, sandbox="local")
    events = [json.loads(line) for line in
              (out / "T-1/run-01/transcript.jsonl").read_text(encoding="utf-8").splitlines()]
    return data["runs"][0], events


def test_plan_is_added_to_the_task_and_usage_is_combined(project, tmp_path):
    model = model_with_plan(
        [use("edit_file", 1, old="    return 1\n", new="    return 1\n" + ADD)],
        [use("run_tests", 2)], [say("Done.")],
    )
    result, events = run_planner(project, tmp_path / "out", model)
    assert result["passed"] is True, result["reason"]
    first, second = model.requests[:2]
    assert first["tools"] == [] and first["system"] == planner.PLAN_SYSTEM
    assert "Write add(a, b)." in first["messages"][0]["content"]
    task_text = second["messages"][0]["content"]
    assert "# Plan from the planner" in task_text and "1. Add add(a, b) to calc.py." in task_text
    assert (result["calls"], result["tokens_in"], result["tokens_out"]) == (4, 340, 38)
    assert result["cost_usd"] == pytest.approx((340 * 1 + 38 * 2) / 1e6)
    assert [e["type"] for e in events[:2]] == ["plan_request", "plan"]


def test_invalid_plan_is_graded_without_running_the_loop(project, tmp_path):
    def model(system, messages, tools):
        raise core_agent.InvalidModelOutput("cut off", NS(input_tokens=30, output_tokens=2000))

    result, _ = run_planner(project, tmp_path / "out", model)
    assert (result["status"], result["passed"]) == ("graded", False)
    assert result["stop"].startswith("invalid planner response")
    assert (result["calls"], result["tokens_out"]) == (1, 2000)


def test_api_error_keeps_planner_and_loop_usage(project, tmp_path):
    model = model_with_plan([use("list_files", 1)], harness.HarnessError("API unavailable"))
    result, _ = run_planner(project, tmp_path / "out", model)
    assert (result["status"], result["passed"]) == ("error", None)
    assert (result["calls"], result["tokens_in"]) == (2, 140)


def test_planner_records_its_setup(monkeypatch):
    for name, value in {"GEMINI_API_KEY": "synthetic-secret-value", "AGENT_MODEL": "synthetic-model",
                        "PRICE_IN": "0", "PRICE_OUT": "0"}.items():
        monkeypatch.setenv(name, value)
    config = harness.make_agent("core", architecture="planner").config
    single = harness.make_agent("core").config
    assert config["architecture"] == "planner, then implementer"
    assert "architecture" not in single
    for key in ("model", "max_steps", "max_cost", "price_in", "agent_files"):
        assert config[key] == single[key]
    with pytest.raises(harness.HarnessError, match="planner"):
        harness.make_agent("noop", architecture="planner")
