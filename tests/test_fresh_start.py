import json
import os
import subprocess
import sys

import pytest
from conftest import ROOT
from test_keep_warm import START, answer

sys.path.insert(0, os.path.join(ROOT, "token-diet", "hooks"))
import fresh_start  # noqa: E402

HOUR = 3600


def user(text, **extra):
    return json.dumps({"type": "user", "message": {"content": text}, **extra}) + "\n"


def reply(*blocks, **extra):
    return json.dumps({"type": "assistant", "message": {"content": list(blocks)}, **extra}) + "\n"


def said(text):
    return {"type": "text", "text": text}


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setattr(fresh_start, "HOME", tmp_path / "state")
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    log = tmp_path / "s.jsonl"
    log.write_text(user("Use port 8081.") + reply(said("Port 8081 is set.")) + answer("a", START))
    return {"session_id": "s", "transcript_path": str(log), "cwd": "/p", "prompt": "go on"}, log


def test_holds_the_message_back_once_and_hands_over_after_clear(session):
    event, log = session
    reason = fresh_start.on_prompt(event, START + 3 * HOUR)
    assert "3.0 h" in reason and "200,000 tokens" in reason and "/clear" in reason
    text = fresh_start.on_clear({**event, "session_id": "new"}, START + 3 * HOUR + 60)
    assert "Use port 8081." in text and "Port 8081 is set." in text and text.endswith("go on") and str(log) in text
    assert fresh_start.on_clear(event, START + 3 * HOUR + 61) is None  # used once
    assert not list(fresh_start.HOME.iterdir())


def test_sending_again_continues_and_drops_the_handoff(session):
    event, _ = session
    assert fresh_start.on_prompt(event, START + 2 * HOUR)
    assert fresh_start.on_prompt(event, START + 2 * HOUR + 5) is None
    assert fresh_start.on_clear(event, START + 2 * HOUR + 9) is None


@pytest.mark.parametrize("prompt", ["/compact", "<task-notification>done</task-notification>", "Stop hook feedback: x"])
def test_commands_and_notifications_pass(session, prompt):
    assert fresh_start.on_prompt({**session[0], "prompt": prompt}, START + 2 * HOUR) is None


@pytest.mark.parametrize("change", [{"prompt": "x" * 3001}, {"attachments": [{"type": "image"}]}])
def test_messages_a_handoff_cannot_carry_pass(session, change):
    assert fresh_start.on_prompt({**session[0], **change}, START + 2 * HOUR) is None


def test_pasted_text_is_a_user_message(session):
    assert fresh_start.on_prompt({**session[0], "prompt": '<pasted_content id="1">\nx'}, START + 2 * HOUR)


@pytest.mark.parametrize("change", [{"at": START + HOUR + 1}, {"tokens": 149_999},
                                    {"cache": "ephemeral_5m_input_tokens"}])
def test_warm_small_and_short_cache_sessions_pass(session, change):
    event, log = session
    log.write_text(user("hi") + answer("a", **{"at": START, **change}))
    assert fresh_start.on_prompt(event, START + 2 * HOUR) is None


def test_sessions_that_prompt_themselves_pass(session):
    event, log = session
    with open(log, "a") as f:
        f.write(reply({"type": "tool_use", "name": "CronCreate", "input": {}}))
    assert fresh_start.on_prompt(event, START + 2 * HOUR) is None


def test_an_old_handoff_is_not_used(session):
    event, _ = session
    assert fresh_start.on_prompt(event, START + 2 * HOUR)
    assert fresh_start.on_clear(event, START + 3 * HOUR) is None
    assert not list(fresh_start.HOME.glob("*handoff*"))


def test_handoff_fits_and_keeps_the_newest(tmp_path):
    log = tmp_path / "s.jsonl"
    log.write_text("not json\n[]\n" + "".join(
        user(f"question {n} " + "x" * 3000) + reply(said(f"answer {n} " + "y" * 9000)) for n in range(40))
        + user("secret tool output", isMeta=True) + user("subagent", isSidechain=True)
        + user([{"type": "tool_result", "content": "RESULT"}])
        + reply({"type": "tool_use", "name": "Edit", "input": {"file_path": "/p/a.py"}}))
    turns, files, scheduled = fresh_start.conversation(log)
    text = fresh_start.handoff(log, turns, files, "z" * 3000)
    assert len(text) <= fresh_start.LIMIT and len(turns) == 40 and files == ["/p/a.py"] and not scheduled
    assert "question 39" in text and "question 0 " not in text and "/p/a.py" in text and text.endswith("z" * 3000)
    assert not any(x in text for x in ("RESULT", "secret", "subagent"))


@pytest.mark.parametrize("entry, blocked", [("cli", True), ("sdk-cli", False)])
def test_script_answers_only_in_the_terminal(session, tmp_path, entry, blocked):
    event, _ = session
    env = {**os.environ, "CLAUDE_CODE_ENTRYPOINT": entry, "FRESH_START_DIR": str(tmp_path / "x"),
           "FRESH_START_AFTER": "-1e12"}
    r = subprocess.run([sys.executable, "-I", fresh_start.__file__], env=env, capture_output=True, text=True,
                       input=json.dumps({**event, "hook_event_name": "UserPromptSubmit"}))
    assert r.returncode == 0 and not r.stderr and bool(r.stdout) == blocked
    assert not blocked or json.loads(r.stdout)["decision"] == "block"


def test_broken_input_never_blocks():
    r = subprocess.run([sys.executable, "-I", fresh_start.__file__], input="{", capture_output=True, text=True,
                       env={**os.environ, "CLAUDE_CODE_ENTRYPOINT": "cli"})
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
