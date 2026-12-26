import csv
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

import pytest
from conftest import ROOT

sys.path.insert(0, os.path.join(ROOT, "token-diet", "hooks"))
import keep_warm  # noqa: E402

START = 1_800_000_000
HOOK = [sys.executable, "-I", keep_warm.__file__]


def answer(name, at, tokens=200_000, cache="ephemeral_1h_input_tokens", **extra):
    usage = {"input_tokens": 0, "cache_read_input_tokens": tokens, "cache_creation_input_tokens": 0,
             "cache_creation": {cache: 10} if cache else {}}
    stamp = datetime.fromtimestamp(at, timezone.utc).isoformat().replace("+00:00", "Z")
    message = {"id": name, "model": "m", "usage": usage}
    return json.dumps({"type": "assistant", "timestamp": stamp, "message": message, **extra}) + "\n"


class Clock:
    """Time passes only in sleep(). `events` maps a second to something that happens then."""

    def __init__(self, events=()):
        self.now, self.events = START, dict(events)

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        for at in [t for t in self.events if START + t <= self.now]:
            self.events.pop(at)()


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setattr(keep_warm, "HOME", tmp_path / "state")
    log = tmp_path / "s.jsonl"
    log.write_text(answer("a", START))
    return {"session_id": "s", "transcript_path": str(log), "hook_event_name": "Stop"}, log


def wait(event, clock=None):
    clock = clock or Clock()
    return keep_warm.wait(event, clock.time, clock.sleep), clock.now - START


def test_wakes_before_the_hour_is_over(session):
    woke, after = wait(session[0])
    assert woke and 52 * 60 <= after < 53 * 60


def test_stops_after_the_limit_and_counts_again_after_a_user_turn(session):
    event, log = session
    for n in range(4):
        log.write_text(answer(f"a{n}", START))
        assert wait(event)[0]
    assert not wait(event)[0]
    assert wait(event)[0]  # the previous Stop was not followed by a wake, so this one belongs to the user


def test_new_answer_cancels(session):
    event, log = session

    def more():
        with open(log, "a") as f:
            f.write(answer("b", START + 600))
    assert wait(event, Clock({600: more}))[0] is False


def test_other_lines_and_subagents_do_not_cancel(session):
    event, log = session

    def noise():
        with open(log, "a") as f:
            f.write('{"type":"system"}\n' + answer("sub", START + 600, isSidechain=True))
    assert wait(event, Clock({600: noise}))[0]


@pytest.mark.parametrize("kind", ["SessionEnd", "PreCompact"])
def test_clear_compaction_and_exit_cancel(session, kind):
    event = session[0]
    woke, after = wait(event, Clock({600: lambda: keep_warm.state_file(event).unlink()}))
    assert not woke and after < 700
    keep_warm.state_file(event).write_text("{}")
    env = dict(os.environ, KEEP_WARM_DIR=str(keep_warm.HOME))
    subprocess.run(HOOK, input=json.dumps({**event, "hook_event_name": kind}), text=True, env=env, check=True)
    assert not keep_warm.state_file(event).exists()


def test_too_late_after_the_computer_slept(session):
    clock = Clock()

    def nap(seconds):
        clock.now += 3 * 3600 if clock.now > START + 600 else seconds
    assert keep_warm.wait(session[0], clock.time, nap) is False


@pytest.mark.parametrize("line", [
    answer("a", START, tokens=50_000),
    answer("a", START, cache="ephemeral_5m_input_tokens"),
    answer("a", START, cache=None),
    "",
])
def test_small_sessions_and_the_short_cache_are_left_alone(session, line):
    session[1].write_text(line)
    woke, after = wait(session[0])
    assert not woke and after < 10


def test_cache_type_comes_from_an_earlier_answer_when_the_last_wrote_nothing(session):
    session[1].write_text(answer("a", START - 60) + answer("b", START, cache=None))
    assert wait(session[0])[0]


def test_process_exits_with_the_code_that_wakes_claude(session, tmp_path):
    event, log = session
    log.write_text(answer("a", datetime.now().timestamp()))
    env = dict(os.environ, KEEP_WARM_DIR=str(tmp_path / "x"), KEEP_WARM_AFTER="1", CLAUDE_CODE_ENTRYPOINT="cli")
    run = subprocess.run(HOOK, input=json.dumps(event), text=True, capture_output=True, env=env)
    assert run.returncode == 2 and "not a message from the user" in run.stderr
    bad = subprocess.run(HOOK, input="[]", text=True, capture_output=True, env=env)
    assert (bad.returncode, bad.stdout, bad.stderr) == (0, "", "")


@pytest.mark.parametrize("entry", ["sdk-cli", "claude-vscode", ""])
def test_scripts_never_wait(session, tmp_path, entry):
    env = dict(os.environ, KEEP_WARM_DIR=str(tmp_path / "x"), CLAUDE_CODE_ENTRYPOINT=entry)
    run = subprocess.run(HOOK, input=json.dumps(session[0]), text=True, capture_output=True, env=env, timeout=10)
    assert run.returncode == 0 and not (tmp_path / "x").exists()


def test_break_claim_matches_the_run():
    with open(os.path.join(ROOT, "results", "keep-warm-break.csv"), encoding="utf-8") as f:
        runs = list(csv.DictReader(f))
    rows = [r for r in runs if r["round"] == "8"]
    back = [r for r in runs if r["arm"] == "keep-warm" and r["event"] != "refresh"]
    assert len(back) == 4 and all(int(r["cache_creation_tokens"]) < 100 for r in back)
    price = {"cache_read_tokens": .1, "cache_creation_tokens": 2, "input_tokens": 1, "output_tokens": 5}  # Haiku 5.5
    cost = {"keep-warm": 0, "none": 0}
    for r in rows:
        cost[r["arm"]] += sum(int(r[k]) * p for k, p in price.items())
    for name in ("README.md", "docs/HOOKS.md"):
        with open(os.path.join(ROOT, name), encoding="utf-8") as f:
            assert f"cost {1 - cost['keep-warm'] / cost['none']:.0%} less" in f.read()
