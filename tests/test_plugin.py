import csv
import json
import os
import re
import subprocess
import sys

import make_examples
import make_subagent_hook
import pytest
from conftest import ROOT

HOOK = os.path.join(ROOT, "token-diet", "hooks", "read_hook.py")
with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as f:
    PLUGINS = {p["name"]: p for p in json.load(f)["plugins"]}


def run(event, tmp_path, *args):
    env = dict(os.environ, TOKEN_DIET_STATS=str(tmp_path / "stats.csv"), TMPDIR=str(tmp_path), TEMP=str(tmp_path))
    return subprocess.run([sys.executable, "-I", HOOK, *args], input=json.dumps(event), text=True, encoding="utf-8",
                          capture_output=True, env=env, check=True).stdout


def test_plugin_paths_exist():
    text = json.dumps(PLUGINS)
    paths = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+\.\w+)", text) + [
        f"{p}/SKILL.md" for plugin in PLUGINS.values() for p in plugin["skills"]]
    assert len(paths) >= 6 and all(os.path.exists(os.path.join(ROOT, p)) for p in paths)


@pytest.mark.skipif(os.name == "nt", reason="the command needs a POSIX shell")
def test_rules_are_on_from_the_start_of_a_session():
    command = PLUGINS["token-diet"]["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    out = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=True,
                         env=dict(os.environ, CLAUDE_PLUGIN_ROOT=ROOT)).stdout
    with open(os.path.join(ROOT, "token-diet", "SKILL.md"), encoding="utf-8") as f:
        rules = f.read().split("---\n", 2)[2]
    assert out.endswith(rules) and "description:" not in out


def test_subagents_get_the_same_rules():
    command = PLUGINS["token-diet"]["hooks"]["SubagentStart"][0]["hooks"][0]["command"]
    path = re.search(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", command)[1]
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        text = f.read()
    assert text == make_subagent_hook.output(), "run python scripts/make_subagent_hook.py"
    result = json.loads(text)["hookSpecificOutput"]
    with open(os.path.join(ROOT, "token-diet", "SKILL.md"), encoding="utf-8") as f:
        rules = f.read().split("---\n", 2)[2].lstrip()
    assert result["hookEventName"] == "SubagentStart" and result["additionalContext"].endswith(rules)
    assert len(result["additionalContext"]) < 10_000  # Claude Code moves longer hook output to a file


def test_subagent_claim_matches_the_runs():
    with open(os.path.join(ROOT, "results", "opus56-subagents.csv"), encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["round"] == "2"]
    cost = {arm: sum(float(r["cost_usd"]) for r in rows if r["arm"] == arm) for arm in ("published", "hook")}
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        assert f"a Sonnet subagent cost {1 - cost['hook'] / cost['published']:.0%} less" in f.read()
    hidden = {"tradebot": "7", "debug": "5", "refactor": "5"}
    assert len(rows) == 36 and all(r["hidden"] == hidden[r["task"]] for r in rows)


def test_filter_plugin_counts_net_savings(tmp_path):
    log = tmp_path / "app.log"
    rows = [f"10:00:{i % 60:02d} INFO job {i} done" for i in range(900)]
    log.write_text("\n".join([*rows, "10:20:00 ERROR payment refused"]))
    base = {"session_id": "s", "tool_name": "Read"}
    run({"hook_event_name": "UserPromptSubmit", "session_id": "s", "prompt": "Why was the payment refused?"}, tmp_path)

    def read(content, **params):
        file = {"filePath": str(log), "content": content, "numLines": 1, "startLine": 1, "totalLines": 901}
        event = {**base, "hook_event_name": "PostToolUse", "tool_input": {"file_path": str(log), **params}}
        return json.loads(run({**event, "tool_response": {"type": "text", "file": file}}, tmp_path))
    text = log.read_text()
    short = read(text)["hookSpecificOutput"]["updatedToolOutput"]["file"]["content"]
    assert "payment refused" in short
    assert read(text[:400], offset=5, limit=10) == {}
    rows = [ln.split(",")[1:] for ln in (tmp_path / "stats.csv").read_text().splitlines()]
    assert rows == [[str(len(text) - len(short)), "0"], ["0", "400"]]
    out = run({}, tmp_path, "stats")
    assert f"{(len(text) - len(short) - 400) // 4:,}" in out and "app.log" not in (tmp_path / "stats.csv").read_text()


def test_hook_survives_bad_input_and_reports_an_empty_log(tmp_path):
    assert run([], tmp_path) == "{}\n"
    assert "nothing shortened yet" in run({}, tmp_path, "stats")


def test_examples_page_is_current():
    with open(os.path.join(ROOT, "docs", "EXAMPLES.md"), encoding="utf-8") as f:
        assert f.read() == make_examples.page()
