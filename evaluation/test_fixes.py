"""Checks for the fixes from the D2 failure diagnosis. They use fake models and make no API calls."""

import json

import pytest

import core_agent
import harness
from test_core_agent import SETTINGS, run_core, say, scripted, tool_results, use
from test_harness import project  # noqa: F401 (project is a fixture)


def make_big_start(project):
    """Make the starting file longer than core.py's 6,000-character limit."""
    start = project / "evaluation/starts/T-1/calc.py"
    start.write_text("def base():\n    return 1\n" + "# filler line for a long file\n" * 400
                     + "MARKER_AT_THE_END = True\n", encoding="utf-8")
    harness.freeze(project, ["T-1"], sandbox="local")


def test_without_the_fix_long_reads_are_cut_off(project, tmp_path):
    make_big_start(project)
    model = scripted([use("read_file", 1, path="calc.py")], [say("Done.")])
    run_core(project, tmp_path / "out", model)
    seen = tool_results(model)[0]
    assert "MARKER_AT_THE_END" not in seen and "[truncated:" in seen


def test_output_limit_fix_shows_the_whole_file(project, tmp_path):
    make_big_start(project)
    model = scripted([use("read_file", 1, path="calc.py")], [say("Done.")])
    run_core(project, tmp_path / "out", model, output_limit=30000)
    seen = tool_results(model)[0]
    assert "MARKER_AT_THE_END" in seen and "[truncated:" not in seen


@pytest.mark.parametrize(("option", "text"), [
    ("insert_hint", "keep the old snippet in new"),
    ("stop_hint", "When run_tests shows that all tests pass, stop"),
])
def test_prompt_fixes_are_added_only_when_turned_on(project, tmp_path, option, text):
    plain = scripted([say("Done.")])
    run_core(project, tmp_path / "plain", plain)
    assert text not in json.dumps(plain.requests[0]["messages"])
    fixed = scripted([say("Done.")])
    run_core(project, tmp_path / "fixed", fixed, **{option: True})
    assert text in json.dumps(fixed.requests[0]["messages"])


def test_fixes_are_recorded_in_the_run_settings(monkeypatch):
    for name, value in {"GEMINI_API_KEY": "synthetic-secret-value", "AGENT_MODEL": "synthetic-model",
                        "PRICE_IN": "0", "PRICE_OUT": "0"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(core_agent, "FIXES", {"output_limit": 30000, "insert_hint": True})
    config = harness.make_agent("core").config
    assert (config["output_limit"], config["insert_hint"]) == (30000, True)
    assert "stop_hint" not in config
    planner_config = harness.make_agent("core", architecture="planner").config
    assert planner_config["output_limit"] == 30000


def test_fix_options_need_the_core_agent(tmp_path):
    assert harness.main(["run", "--agent", "noop", "--insert-hint", "--tasks", "AH-T04",
                         "--repeats", "1", "--out", str(tmp_path / "x")]) == 2
