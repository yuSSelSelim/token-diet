import importlib.util
import json
import os
import re
import subprocess
import sys

import pytest
from conftest import ROOT

import read_dev

HOOK = os.path.join(ROOT, "bench-independent", "read_filter_v4.py")
spec = importlib.util.spec_from_file_location("read_filter_under_test", HOOK)
rf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rf)
ROWS = [f"10:00:{i % 60:02d} INFO worker job={i} done" for i in range(600)]
LOG = "\n".join([*ROWS[:400], "10:07:00 ERROR payment gateway refused card", *ROWS[400:]])


@pytest.fixture(autouse=True)
def private_temp(tmp_path, monkeypatch):
    (tmp_path / "state").mkdir()
    monkeypatch.setattr(rf.tempfile, "gettempdir", lambda: str(tmp_path / "state"))
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)


def ask(prompt, session="s"):
    return rf.handle({"hook_event_name": "UserPromptSubmit", "session_id": session, "prompt": prompt})


def read(path="/x/app.log", text=LOG, session="s", **extra):
    params = {"file_path": path, **extra.pop("params", {})}
    out = rf.handle({"hook_event_name": "PostToolUse", "session_id": session, "tool_name": "Read",
                     "tool_input": params, **extra,
                     "tool_response": {"type": "text", "file": {"filePath": path, "content": text, "startLine": 1}}})
    return out["hookSpecificOutput"]["updatedToolOutput"]["file"]["content"] if out else None


def test_tuning_set_has_no_problems():
    assert read_dev.main() == 0


def test_gaps_plus_kept_lines_rebuild_the_file():
    short, lines, rebuilt = rf.shorten(LOG, "why was the payment refused?"), LOG.split("\n"), []
    for line in short.split("\n"):
        gap = re.fullmatch(r"\[token-diet: lines (\d+)-(\d+) omitted; (.*)\]", line)
        if gap:
            a, b = int(gap[1]), int(gap[2])
            same = {re.sub(r"\d+", "#", x) for x in short.split("\n")}
            if "only in its numbers" in gap[3]:
                assert all(re.sub(r"\d+", "#", x) in same for x in lines[a - 1:b])
            assert a == len(rebuilt) + 1
            rebuilt += lines[a - 1:b]
        else:
            rebuilt.append(line)
    assert rebuilt == lines


def test_shortens_once_then_shows_everything_until_the_next_request():
    ask("why was the payment refused?")
    assert "refused card" in read()
    assert read() is None
    ask("and what about job=77?")
    assert "job=77 " in read()


@pytest.mark.parametrize("change", [
    {"params": {"offset": 5}}, {"params": {"limit": 9}}, {"agent_id": "a1"},
    {"path": "/x/CLAUDE.md"}, {"path": "/x/SKILL.md"},
    {"text": "short\n" * 100}, {"text": "x" * 50000}, {"session": "no prompt seen"},
])
def test_left_alone(change):
    ask("why was the payment refused?")
    assert read(**change) is None


@pytest.mark.parametrize("prompt", [
    "", "How many jobs ran?", "Summarize the log", "Logu satır satır incele", "Review the entire file"])
def test_requests_for_everything_are_not_shortened(prompt):
    ask(prompt)
    assert read() is None


def test_very_long_file_is_filtered_past_the_page_limit(tmp_path):
    path = tmp_path / "big.log"
    path.write_text("\n".join([*ROWS * 5, "10:07:00 ERROR payment gateway refused card", *ROWS]))
    call = {"session_id": "s", "tool_name": "Read", "tool_input": {"file_path": str(path)}}
    ask("why was the payment refused?")
    pre = rf.handle({**call, "hook_event_name": "PreToolUse"})["hookSpecificOutput"]
    assert pre["updatedInput"] == {"file_path": str(path), "limit": 1} and "permissionDecision" not in pre
    total = len(ROWS) * 6 + 1
    page = {"type": "text", "file": {"filePath": str(path), "content": ROWS[0], "numLines": 1, "startLine": 1,
                                     "totalLines": total}}
    event = {**call, "hook_event_name": "PostToolUse", "tool_input": pre["updatedInput"], "tool_response": page}
    file = rf.handle(event)["hookSpecificOutput"]["updatedToolOutput"]["file"]
    assert "refused card" in file["content"] and file["numLines"] == total
    assert rf.handle(event) == {}  # Claude's own limit=1 is left alone
    assert rf.handle({**call, "hook_event_name": "PreToolUse"}) == {}  # second plain read: Claude Code's normal page


@pytest.mark.parametrize("prompt", ["Summarize it", "How many jobs ran?"])
def test_very_long_file_keeps_its_normal_page_when_all_of_it_is_needed(tmp_path, prompt):
    path = tmp_path / "big.log"
    path.write_text("\n".join(ROWS * 5))
    ask(prompt)
    assert rf.handle({"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Read",
                      "tool_input": {"file_path": str(path)}}) == {}


@pytest.mark.parametrize("command,filtered", [
    ("cat a.log", True), ("cat -n a.log; ls", True), ("cd x && cat a.log", True), ("cat a.log | head", False),
    ("cat *.log", False), ("cat a.log > b", False), ("grep x a.log", False), ("cat CLAUDE.md", False),
    ("cat a.log; make", False), ("cat 'a", False)])
def test_plain_cat_is_a_read(command, filtered):
    ask("why was the payment refused?")
    event = {"hook_event_name": "PostToolUse", "session_id": "s", "tool_name": "Bash",
             "tool_input": {"command": command},
             "tool_response": {"stdout": LOG, "stderr": "", "interrupted": False, "isImage": False}}
    try:
        out = rf.handle(event)
    except ValueError:
        out = {}
    assert bool(out) == filtered
    assert not filtered or "refused card" in out["hookSpecificOutput"]["updatedToolOutput"]["stdout"]


def test_small_text_the_request_touches_everywhere_is_shown_whole():
    doc = "\n".join(f"Rule {i}: the {w} deadline is {i} days and the {w} owner signs it."
                    for i, w in enumerate(["refund", "claim", "audit", "travel"] * 20))
    assert rf.shorten(doc, "Give the refund deadline, claim owner, audit rule and travel days") is None


RECORDS = [{"id": f"PA-{i}", "fee": i + 0.5, "paid": None if i % 3 else "5", "tags": ["a", "b"]} for i in range(60)]


def expand(value):
    if isinstance(value, dict) and list(value) == ["keys", "rows"]:
        return [dict(zip(value["keys"], map(expand, row))) for row in value["rows"]]
    if isinstance(value, dict):
        return {k: expand(v) for k, v in value.items()}
    return [expand(v) for v in value] if isinstance(value, list) else value


@pytest.mark.parametrize("data", [{"asof": "2026-11-30", "items": RECORDS}, RECORDS,
                                  {"levels": [{"id": i, "rooms": RECORDS[:5]} for i in range(5)]}])
def test_json_is_shown_complete(data):
    note, short = rf.shorten(json.dumps(data, indent=2), "How many fees are unpaid in total?").split("\n", 1)
    assert note.startswith("[token-diet: the complete data") and expand(json.loads(short)) == data


def test_json_lines_are_shown_complete():
    text = "\n".join(map(json.dumps, RECORDS))
    assert expand(json.loads(rf.shorten(text, "Sum the fees").split("\n", 1)[1])) == RECORDS


@pytest.mark.parametrize("text,query", [
    (json.dumps(RECORDS, indent=2), "Change the fee of PA-7 to 9, then sum the fees"),
    (json.dumps(RECORDS, indent=2).replace("7.5", "7.50"), "Sum the fees"),
    (json.dumps(RECORDS, indent=2).replace('"paid"', '"id"'), "Sum the fees"),
    (json.dumps(RECORDS, indent=2)[:-3], "Sum the fees")])
def test_json_that_must_stay_as_it_is(text, query):
    assert rf.shorten(text, query) is None


def test_gaps_name_the_lines_with_the_requested_identifiers():
    rows = [*ROWS, *["10:09:00 INFO user U-4711 opened a page"] * 40, *ROWS]
    short = rf.shorten("\n".join(rows), "Why was the login of U-4711 slow?")
    gaps = [ln for ln in short.split("\n") if ln.startswith("[token-diet:")]
    assert "every gap names its lines with U-4711" in gaps[0]
    for gap in gaps:
        a, b = map(int, re.search(r"lines (\d+)-(\d+)", gap).groups())
        assert (re.search(r"U-4711 at \d", gap) is not None) == any("U-4711" in x for x in rows[a - 1:b])


def test_the_installed_filter_is_the_measured_one():
    shipped = os.path.join(ROOT, "token-diet", "hooks", "read_filter.py")
    with open(HOOK, "rb") as a, open(shipped, "rb") as b:
        assert a.read() == b.read()


def test_raw_switch(monkeypatch):
    ask("why was the payment refused?")
    monkeypatch.setenv("TOKEN_DIET_RAW", "1")
    assert read() is None


def test_whole_file_write_needs_a_full_read(tmp_path):
    path = str(tmp_path / "app.log")
    with open(path, "w") as f:
        f.write(LOG)
    write = {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Write",
             "tool_input": {"file_path": path}}
    ask("why was the payment refused?")
    assert rf.handle(write) == {}
    assert read(path)
    assert rf.handle(write)["hookSpecificOutput"]["permissionDecision"] == "deny"
    ask("replace it")  # still guarded in the next request
    assert rf.handle(write)["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert read(path) is None  # as promised: every line
    assert rf.handle(write) == {}


def test_unsafe_state_folder_is_not_used(tmp_path):
    if not hasattr(os, "getuid"):
        pytest.skip("POSIX only")
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "state" / f"token-diet-{os.getuid()}").symlink_to(tmp_path / "elsewhere")
    with pytest.raises(OSError):
        ask("x")


READ = '{"hook_event_name":"PostToolUse","tool_name":"Read"'


@pytest.mark.parametrize("stdin", [
    "", "[]", "{}", READ + "}", READ + ',"tool_input":{"file_path":"a"},"tool_response":"error"}'])
def test_bad_input_never_blocks(stdin, tmp_path):
    env = dict(os.environ, TMPDIR=str(tmp_path), TEMP=str(tmp_path), TMP=str(tmp_path))
    r = subprocess.run([sys.executable, "-I", HOOK], input=stdin, text=True, capture_output=True, env=env, check=True)
    assert json.loads(r.stdout) == {} and not r.stderr


def test_protocol_pins_the_measured_filter():
    import hashlib
    with open(HOOK, "rb") as f:
        digest = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
    with open(os.path.join(ROOT, "bench-independent", "PROTOCOL.md"), encoding="utf-8") as f:
        assert digest in f.read()
