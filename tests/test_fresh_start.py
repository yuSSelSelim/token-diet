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


@pytest.mark.parametrize("change", [{"prompt": "x" * 3001}, {"prompt": "\U0001f600" * 1501},
                                    {"attachments": [{"type": "image"}]}])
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
    text = fresh_start.handoff(log, turns, files, "z" * 3000)[0]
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


def note(log, *rows, both=False):
    log.write_text("".join(rows), encoding="utf-8")
    turns, files, _ = fresh_start.conversation(log)
    parts = fresh_start.handoff(log, turns, files, "go on", fresh_start.rules(turns))
    assert len(parts) <= 2 and all(fresh_start.size(part) <= fresh_start.LIMIT for part in parts)
    return "\n".join(parts) if both else parts[0]


def long_talk(count=60):
    return "".join(user(f"Step {i}: " + "word " * 60) + reply(said("Done. " * 60)) for i in range(count))


def test_old_rules_stay_when_their_message_no_longer_fits(tmp_path):
    first = "Here is the receiver model. Don't touch this pivot, don't rescale the receivers. The barrel is 40 cm."
    text = note(tmp_path / "s", user(first), user("Kabzayı düzelt. Kodda değişiklik yapma"), long_talk(),
                user("From now on use metric units."))
    listed = text.split("Rules and failed attempts")[1].split("\n\n")[0]
    assert "\n- Don't touch this pivot, don't rescale the receivers." in listed and "- Kodda değişiklik yapma" in listed
    assert "older ones did not fit" not in text and "barrel" not in text
    assert text.count("metric units") == 1 and "metric" not in listed


def test_failed_attempts_stay(tmp_path):
    text = note(tmp_path / "s", user("Use sessions. We tried Redis for that and it broke prod."),
                user("Redis denedik ama canlıyı bozdu."), user("I tried the new menu, looks great."), long_talk())
    assert "- We tried Redis for that and it broke prod." in text and "- Redis denedik ama canlıyı bozdu." in text
    assert "looks great" not in text


def test_uncommitted_files_are_listed_whoever_changed_them(session, tmp_path, monkeypatch):
    event, log = session
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        subprocess.run(["git", "-c", "user.name=n", "-c", "user.email=n@n", "-C", str(repo), *args], check=True,
                       capture_output=True)

    for name in ("auth.py", "routes.py", "done.py"):
        (repo / name).write_text("1")
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "x")
    for name in ("auth.py", "routes.py", "neü.py"):
        (repo / name).write_text("2")
    (repo / "sub").mkdir()
    (repo / "sub" / "b.py").write_text("2")
    edits = [{"type": "tool_use", "name": "Edit", "input": {"file_path": str(repo / name)}}
             for name in ("auth.py", "done.py", os.path.join("sub", "b.py"))]
    log.write_text(user("Go.") + reply(*edits) + answer("a", START))
    fresh_start.on_prompt(event, START + 2 * HOUR)
    text = fresh_start.on_clear(event, START + 2 * HOUR + 5)
    listed = text.split("Not committed yet in")[1].split("\n\n")[0]
    assert " M auth.py" in listed and " M routes.py" in listed and "?? neü.py" in listed and "done.py" not in listed
    assert "../" not in listed and "?? sub/" in listed
    git("add", ".")
    git("commit", "-qm", "y")
    assert fresh_start.uncommitted([str(repo / "auth.py")], str(repo)) == ""
    for key, value in (("status.branch", "true"), ("color.status", "always"), ("status.showUntrackedFiles", "no")):
        git("config", key, value)
    monkeypatch.setenv("GIT_DIR", str(tmp_path))
    assert fresh_start.uncommitted([str(repo / "auth.py")], str(repo)) == ""
    (repo / "sub" / "b.py").unlink()
    (repo / "sub").rmdir()
    (repo / "new.py").write_text("x")
    text = fresh_start.uncommitted([str(repo / "sub" / "b.py")], str(tmp_path))
    assert "\n D sub/b.py\n?? new.py" in text
    for i in range(400):
        (repo / f"generated-file-number-{i}.txt").write_text("x")
    many = fresh_start.uncommitted([str(repo / "auth.py")], str(repo))
    assert len(many) <= fresh_start.CHANGES and "more" in many
    assert fresh_start.uncommitted([str(tmp_path / "gone" / "x.py")], str(tmp_path)) == ""


def test_slow_git_does_not_use_up_the_time_of_the_hook(tmp_path, monkeypatch):
    clock, waits = [0.0], []

    def slow(command, timeout, **_):
        waits.append(timeout)
        clock[0] += timeout
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(fresh_start.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(fresh_start.subprocess, "run", slow)
    folders = [tmp_path / str(i) for i in range(15)]
    for folder in folders:
        folder.mkdir()
    assert fresh_start.uncommitted([str(folder / "x.py") for folder in folders], str(tmp_path)) == ""
    assert sum(waits) < 3.5


@pytest.mark.parametrize("row", [
    None, 1, {"type": "user", "message": "x"}, {"type": "attachment", "attachment": "x"},
    {"type": "user", "message": {"content": [None, "x", {"type": "text"}, {"type": "text", "text": None}]}},
    {"type": "attachment", "attachment": {"type": "queued_command", "origin": "human", "prompt": "x"}},
    {"type": "attachment", "attachment": {"type": "queued_command", "origin": {"kind": "human"}, "prompt": 5}},
    {"type": "assistant", "message": {"content": [None, {"name": "Edit", "input": "x"}]}}])
def test_a_broken_row_does_not_cost_the_handoff(tmp_path, row):
    text = note(tmp_path / "s", json.dumps(row) + "\n", '{"type": "user", "mess\n', user("Never touch the pivot."),
                long_talk())
    assert "- Never touch the pivot." in text and "Step 59:" in text


def test_the_latest_exchange_stays_when_everything_else_is_long():
    standing = [f"Never change file number {i} in the project folder." for i in range(200)]
    files = [f"/very/long/{'x' * 400}/{i}.py" for i in range(15)]
    for letter in ("y", "\U0001f600"):  # an emoji counts twice
        prompt = letter * (fresh_start.MAX_PROMPT // fresh_start.size(letter))
        turns = [["old", "old"], ["LATEST " + letter * 5_000, letter * 9_000 + " ANSWER"]]
        text = fresh_start.handoff("/t", turns, files, prompt, standing, "c" * fresh_start.CHANGES)[0]
        assert fresh_start.size(text) <= fresh_start.LIMIT
        assert "LATEST" in text and "ANSWER" in text and "/14.py" in text and "number 199 " in text


def test_rules_quoted_anyway_do_not_push_out_older_ones(tmp_path):
    recent = "".join(user(f"Never use library number {i} for this, it is far too slow for us.") for i in range(40))
    text = note(tmp_path / "s", user("Never touch the pivot."), user("word " * 900), recent)
    assert "Never touch the pivot." in text


def test_text_without_a_rule_and_pasted_text_are_not_listed(tmp_path):
    rows = [user(x) for x in ("I don't know the time.", "Why does it never stop?", "Tamam ama devam et",
                              '<pasted_content id="1">\nNever run this.\n</pasted_content id="1">',
                              "```\nalways: true, never: no\n```")]
    rows.append(user([{"type": "tool_result", "content": "Never edit this file."}]))
    assert "Rules and failed attempts" not in note(tmp_path / "s", *rows, long_talk())


def test_many_rules_leave_room_for_the_latest_work(tmp_path):
    rules = [user(f"Never change file number {i} in the project folder.") for i in range(200)]
    text = note(tmp_path / "s", *rules, long_talk())
    assert "number 199 " in text and "number 0 " not in text and "older ones did not fit" in text
    assert "Step 59:" in text and "Step 55:" in text


def test_messages_sent_while_claude_works_count(tmp_path):
    def queued(text, kind):
        extra = {"type": "queued_command", "prompt": text, "origin": {"kind": kind}}
        return json.dumps({"type": "attachment", "attachment": extra}) + "\n"

    text = note(tmp_path / "s", user("Build it."), queued("Use blue.", "human"), queued("Task finished.", "task"),
                queued([{"type": "text", "text": "Never use red."}], "human"), reply(said("Blue it is.")))
    assert "User: Use blue." in text and "User: Never use red.\nClaude: Blue it is." in text and "Task fin" not in text


@pytest.mark.parametrize("text", [
    "You can't change the database schema.", "No new dependencies please.", "Use tabs, not spaces.",
    "The API must stay backwards compatible.", "Redis didn't work, go with Postgres.",
    "Upgrading to v5 broke the login.",
    "Renkleri değiştirme lütfen.", "Eski tasarım kalsın.", "Sadece bu fonksiyonu düzelt.", "Bu yöntem işe yaramadı."])
def test_ways_to_word_a_rule(tmp_path, text):
    assert f"- {text}" in note(tmp_path / "s", user(text), long_talk())


def test_what_is_not_a_rule_of_the_user(tmp_path):
    rows = [user("Never A at all, hidden.", isMeta=True), user("Never B at all, summary.", isCompactSummary=True),
            user("Never C at all, subagent.", isSidechain=True), user("Never D, will it?"), user("Never " + "e" * 300),
            user("Never F."), user("Add the login page."), user("Yeni bir güncelleme."), user("No problem, go on.")]
    log = tmp_path / "s"
    log.write_text("".join(rows), encoding="utf-8")
    assert fresh_start.rules(fresh_start.conversation(log)[0]) == ["Never F."]


def test_a_repeated_rule_counts_as_new_and_a_huge_transcript_is_cut_short(tmp_path, monkeypatch):
    log = tmp_path / "s"
    log.write_text(user("Never touch A.") + user("Never touch B.") + user("Never touch A."), encoding="utf-8")
    assert fresh_start.rules(fresh_start.conversation(log)[0]) == ["Never touch B.", "Never touch A."]
    monkeypatch.setattr(fresh_start, "SCAN", -1)
    assert fresh_start.typed(log) == []


def test_messages_from_before_the_end_that_is_read_count(tmp_path, monkeypatch):
    monkeypatch.setattr(fresh_start, "TAIL", 3_000)
    text = note(tmp_path / "s", user("The billing folder belongs to another team."), reply(said("z" * 9_000)),
                user("Go on.") + reply(said("Going.")))
    assert text.index("another team.") < text.index("User: Go on.\nClaude: Going.") and "did not fit" not in text


def test_all_messages_of_a_long_session_arrive_in_two_parts(session):
    event, log = session
    odd = "The billing folder belongs to another team."
    log.write_text(user(odd) + "".join(user(f"Step {i}: " + "word " * 25) + user("go on") + reply(said("Done. " * 90))
                                       for i in range(150)) + answer("a", START), encoding="utf-8")
    new = {**event, "session_id": "new"}
    fresh_start.on_prompt(event, START + 2 * HOUR)
    first = fresh_start.on_clear(new, START + 2 * HOUR + 1)
    assert odd not in first and "follow in a second part" in first and fresh_start.on_first_prompt(event) is None
    second = fresh_start.on_first_prompt(new)
    assert f"\n- {odd}\n" in second and "only in the transcript" not in second and second.count("go on") <= 1
    assert all(f"Step {i}:" in first + second for i in range(150))
    assert max(len(first), len(second)) <= fresh_start.LIMIT
    assert fresh_start.on_first_prompt(new) is None and not list(fresh_start.HOME.iterdir())


def test_second_part_shortens_before_it_leaves_out():
    for count in range(1, 131):
        text = fresh_start.second_part([[f"Step {i}: " + "word " * 90, ""] for i in range(count)])
        assert len(text) <= fresh_start.LIMIT and text.count("\n- Step") == count and "only in the" not in text


def test_says_how_many_messages_are_left_out(tmp_path):
    text = note(tmp_path / "s", *[user(f"Step {i}: " + "word " * 40) for i in range(400)], both=True)
    first, second = text.count("User: Step"), text.count("\n- Step")
    assert f"{400 - first} earlier messages of the user did not fit" in text and 60 < second < 400 - first
    assert f"{400 - first - second} still older ones are only in the transcript." in text and "- Step 0:" not in text


def test_git_runs_nothing_from_the_repository_and_lists_three_at_most(tmp_path):
    for i in range(5):
        subprocess.run(["git", "init", "-q", str(tmp_path / f"r{i}")], check=True)
        for n in range(30):
            (tmp_path / f"r{i}" / f"{n:02}").write_text("x")
    mark = tmp_path / "ran"
    watch = f"touch '{mark}'; false"
    subprocess.run(["git", "-C", str(tmp_path / "r4"), "config", "core.fsmonitor", watch], check=True)
    files = [str(tmp_path / f"r{i}" / "00") for i in (1, 2, 3, 4)]
    text = fresh_start.uncommitted(files[3:], str(tmp_path / "r0"))
    assert not mark.exists() and "... and 5 more" in text and f"{os.sep}r0 (git" in text
    assert text.index(f"{os.sep}r4 (git") < text.index(f"{os.sep}r0 (git")
    found = fresh_start.uncommitted(files, str(tmp_path / "r0"))
    assert f"{os.sep}r4 (git" in found and f"{os.sep}r1 (git" not in found


def test_each_session_gets_its_own_handoff(session, tmp_path, monkeypatch):
    event, log = session
    other = tmp_path / "other.jsonl"
    other.write_text(user("Work of the other session.") + answer("a", START))
    parent = os.getppid()
    now = START + 2 * HOUR
    fresh_start.on_prompt(event, now)
    monkeypatch.setattr(fresh_start.os, "getppid", lambda: os.getpid())  # another Claude Code that is running
    if os.name != "nt":
        assert fresh_start.on_clear(event, now + 1) is None  # it was not asked, so nothing is waiting for it
    fresh_start.on_prompt({**event, "session_id": "t", "transcript_path": str(other)}, now + 2)
    assert "Work of the other session." in fresh_start.on_clear(event, now + 3)
    monkeypatch.setattr(fresh_start.os, "getppid", lambda: parent)
    assert "Use port 8081." in fresh_start.on_clear(event, now + 4)


def test_the_own_handoff_wins_over_a_newer_one(session, monkeypatch):
    event, log = session
    ended = subprocess.Popen([sys.executable, "-c", ""])
    ended.wait()
    parent, now = os.getppid(), START + 2 * HOUR
    fresh_start.on_prompt(event, now)
    monkeypatch.setattr(fresh_start.os, "getppid", lambda: ended.pid)
    log.write_text(user("Newer, elsewhere.") + answer("a", START))
    fresh_start.on_prompt({**event, "session_id": "t"}, now)
    for path in fresh_start.HOME.glob(f"*-{ended.pid}.json"):
        os.utime(path, (2e9, 2e9))
    monkeypatch.setattr(fresh_start.os, "getppid", lambda: parent)
    assert "Use port 8081." in fresh_start.on_clear(event, now + 1)


def test_long_sessions_quote_more_of_the_user_than_of_claude(tmp_path):
    odd = "The billing folder belongs to another team."  # a limit that no wording gives away
    text = note(tmp_path / "s", user(odd), *[user(f"Step {i}: go.") + reply(said("Done. " * 90)) for i in range(40)])
    assert odd in text and 3 < text.count("\nClaude: ") < 40 and len(text) > fresh_start.LIMIT - 600


def test_a_handoff_of_a_process_that_ended_is_found(session, monkeypatch):
    event, _ = session
    ended = subprocess.Popen([sys.executable, "-c", ""])
    ended.wait()
    parent = os.getppid()
    monkeypatch.setattr(fresh_start.os, "getppid", lambda: ended.pid)  # a shell between Claude Code and the hook
    fresh_start.on_prompt(event, START + 2 * HOUR)
    monkeypatch.setattr(fresh_start.os, "getppid", lambda: parent)
    assert "Use port 8081." in fresh_start.on_clear(event, START + 2 * HOUR + 1)
    monkeypatch.setattr(fresh_start.os, "getppid", lambda: ended.pid)
    fresh_start.on_prompt(event, START + 2 * HOUR)
    monkeypatch.setattr(fresh_start.os, "getppid", lambda: parent)
    fresh_start.on_prompt(event, START + 2 * HOUR + 1)  # sent again: goes on, and the handoff is gone
    assert not list(fresh_start.HOME.iterdir())


def test_handoffs_are_private_and_old_ones_are_deleted(session):
    event, _ = session
    fresh_start.HOME.mkdir()
    old = fresh_start.HOME / "fresh-start-handoff-abc-1.json"
    old.write_text("{}")
    os.utime(old, (1, 1))
    fresh_start.on_prompt(event, START + 2 * HOUR)
    files = list(fresh_start.HOME.iterdir())
    assert not old.exists() and len(files) == 2
    assert os.name == "nt" or all(path.stat().st_mode & 0o077 == 0 for path in files)


def test_broken_input_never_blocks():
    r = subprocess.run([sys.executable, "-I", fresh_start.__file__], input="{", capture_output=True, text=True,
                       env={**os.environ, "CLAUDE_CODE_ENTRYPOINT": "cli"})
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
