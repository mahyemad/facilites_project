"""Checks for the Claude connection. A fake client is used, so no API calls are made."""

import json
from types import SimpleNamespace as NS

import anthropic
import pytest

import claude_model
import core_agent
import harness
from test_core_agent import SETTINGS, ADD
from test_harness import project  # noqa: F401 (project is a fixture)


PRICES = {"price_in": 4.0, "price_out": 20.0, "price_cache_write": 5.0, "price_cache_read": 0.2}


class Block:
    def __init__(self, **fields):
        self.fields = fields

    def model_dump(self, exclude_none=True):
        return {k: v for k, v in self.fields.items() if v is not None}


class Usage:
    def __init__(self, inp=100, out=10, written=1000, read=5000):
        self.input_tokens, self.output_tokens = inp, out
        self.cache_creation_input_tokens, self.cache_read_input_tokens = written, read

    def model_dump(self, exclude_none=True):
        return {"input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "cache_creation_input_tokens": self.cache_creation_input_tokens,
                "cache_read_input_tokens": self.cache_read_input_tokens}


class FakeClient:
    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []
        self.messages = self

    def create(self, **request):
        self.requests.append(json.loads(json.dumps(request, default=str)))
        reply = self.replies[min(len(self.requests), len(self.replies)) - 1]
        if isinstance(reply, Exception):
            raise reply
        return reply


def reply(*blocks, stop="tool_use", usage=None):
    return NS(content=list(blocks), usage=usage or Usage(), stop_reason=stop)


def test_cost_counts_cached_tokens_and_requests_use_caching():
    client = FakeClient(reply(Block(type="text", text="hi", citations=None), stop="end_turn"))
    call = claude_model.claude_model("claude-opus-5-5", PRICES, client)
    result = call("system", [{"role": "user", "content": "task"}], [{"name": "t"}])
    assert result.content[0].text == "hi" and not hasattr(result.content[0], "citations")
    assert result.usage.input_tokens == 100 + 1000 + 5000
    assert result.usage.cost_usd == pytest.approx((100 * 4 + 1000 * 5 + 5000 * 0.2 + 10 * 20) / 1e6)
    request = client.requests[0]
    assert request["cache_control"] == {"type": "ephemeral"}
    assert request["model"] == "claude-opus-5-5" and request["max_tokens"] == claude_model.MAX_TOKENS
    no_tools = FakeClient(reply(Block(type="text", text="plan"), stop="end_turn"))
    claude_model.claude_model("claude-opus-5-5", PRICES, no_tools)("s", [{"role": "user", "content": "x"}], [])
    assert "tools" not in no_tools.requests[0]


def test_messages_are_cleaned_and_thinking_is_sent_back_unchanged():
    history = [
        {"role": "user", "content": "task"},
        {"role": "assistant", "content": [
            {"type": "thinking", "thinking": "", "signature": "sig-1"},
            {"type": "tool_use", "id": "c1", "name": "read_file", "input": {"path": "a"},
             "extra_content": None, "caller": {"type": "direct"}},
        ]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1", "content": "x"}]},
    ]
    cleaned = claude_model.clean_messages(history)
    assert cleaned[1]["content"] == [
        {"type": "thinking", "thinking": "", "signature": "sig-1"},
        {"type": "tool_use", "id": "c1", "name": "read_file", "input": {"path": "a"}},
    ]
    assert cleaned[2] == history[2]


@pytest.mark.parametrize("stop", ["max_tokens", "refusal"])
def test_cut_off_or_refused_replies_are_agent_results(stop):
    client = FakeClient(reply(Block(type="text", text="..."), stop=stop))
    with pytest.raises(core_agent.InvalidModelOutput, match=stop) as error:
        claude_model.claude_model("claude-opus-5-5", PRICES, client)("s", [], [])
    assert error.value.usage.cost_usd > 0


def test_api_problems_are_harness_errors():
    request = NS(method="POST", url="https://example.invalid")
    response = NS(status_code=429, headers={}, request=request)
    for error in (anthropic.APIConnectionError(request=request),
                  anthropic.RateLimitError("slow down", response=response, body=None)):
        with pytest.raises(harness.HarnessError, match="Model API problem"):
            claude_model.claude_model("claude-opus-5-5", PRICES, FakeClient(error))("s", [], [])


def test_core_agent_runs_with_claude_and_host_enforces_the_cost_limit(project, tmp_path):
    edit = Block(type="tool_use", id="c1", name="edit_file",
                 input={"old": "    return 1\n", "new": "    return 1\n" + ADD})
    client = FakeClient(
        reply(Block(type="thinking", thinking="", signature="s1"), edit),
        reply(Block(type="tool_use", id="c2", name="run_tests", input={})),
        reply(Block(type="text", text="Done."), stop="end_turn"),
    )
    call = claude_model.claude_model("claude-opus-5-5", PRICES, client)
    settings = {**SETTINGS, **PRICES, "container_max_cost": 1e9}
    agent = core_agent.make_core_agent(call, settings, "local", lambda *a: True)
    data = harness.run_suite(project, tmp_path / "out", agent, agent_name="claude-fake",
                             kind="practice", repeats=1, sandbox="local")
    result, = data["runs"]
    assert result["passed"] is True, result["reason"]
    assert result["cost_usd"] == pytest.approx(3 * (100 * 4 + 1000 * 5 + 5000 * 0.2 + 10 * 20) / 1e6)
    sent_back = client.requests[1]["messages"][1]["content"]
    assert sent_back[0] == {"type": "thinking", "thinking": "", "signature": "s1"}

    expensive = core_agent.Usage({**settings, "max_cost": 0.01})
    expensive.add(NS(input_tokens=1, output_tokens=1, cost_usd=0.02))
    with pytest.raises(core_agent.StopRun, match="cost cap"):
        expensive.check_limits()


def test_live_claude_settings(monkeypatch, tmp_path):
    for name, value in {"ANTHROPIC_API_KEY": "synthetic-secret-value", "AGENT_MODEL": "claude-opus-5-5",
                        "PRICE_IN": "4", "PRICE_OUT": "20", "PRICE_CACHE_WRITE": "5",
                        "PRICE_CACHE_READ": "0.2"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    config = harness.make_agent("core").config
    assert config["model"] == "claude-opus-5-5" and config["price_cache_read"] == 0.2
    assert config["cost_limit_enforced_by"] == "host"
    assert "synthetic-secret-value" not in json.dumps(config)
    planner = harness.make_agent("core", architecture="planner").config
    assert planner["model"] == "claude-opus-5-5"
    monkeypatch.delenv("PRICE_CACHE_READ")
    with pytest.raises(harness.HarnessError, match="PRICE_CACHE_READ"):
        harness.make_agent("core")
