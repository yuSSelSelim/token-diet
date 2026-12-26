import json
import os
import shlex
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT, SKILL

pytestmark = pytest.mark.skipif(os.name == "nt", reason="install.sh requires a POSIX shell")


def install(home, *options, check=True):
    env = dict(os.environ, HOME=str(home))
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "TOKEN_DIET_RAW"):
        env.pop(name, None)
    return subprocess.run(["sh", str(Path(ROOT) / "install.sh"), *options], cwd=home,
                          capture_output=True, text=True, check=check, env=env)


def test_install_and_repeat(tmp_path):
    home = tmp_path / "agent's home"
    codex = home / ".codex"
    codex.mkdir(parents=True)
    claude = home / ".claude"
    claude.mkdir()
    existing = {"matcher": "Read", "hooks": [{"type": "command", "command": "old-hook"}]}
    config = {"hooks": {"PreToolUse": [existing]}}
    (claude / "settings.json").write_text(json.dumps({**config, "language": "Turkish"}))
    (codex / "hooks.json").write_text(json.dumps(config))
    (codex / "AGENTS.md").write_bytes(b"original\r\n")
    install(home, "all", "--hooks")
    assert install(home, "all", "--hooks").stdout == ""
    skill = Path(SKILL, "SKILL.md").read_bytes()
    assert (claude / "skills/token-diet/SKILL.md").read_bytes() == skill
    assert (claude / "skills/token-diet/scripts/count_tokens.py").exists()
    assert (codex / "AGENTS.md").read_bytes().startswith(b"original\r\n")
    for path in [codex / "AGENTS.md", home / ".gemini/GEMINI.md", home / ".cursor/rules/token-diet.mdc"]:
        assert path.read_bytes().count(skill.split(b"---", 2)[2].strip()) == 1
    for client, path in [("claude", claude / "settings.json"), ("codex", codex / "hooks.json")]:
        data = json.loads(path.read_bytes())
        if client == "claude":
            assert data["language"] == "Turkish"
            old, new = data["hooks"]["PreToolUse"]
            assert old == existing
        else:
            assert data["hooks"]["PreToolUse"] == [existing]
            new, = data["hooks"]["PostToolUse"]
        assert new["matcher"] == "Bash"
        command = shlex.split(new["hooks"][0]["command"])
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git log"}}
        env = dict(os.environ, TOKEN_DIET_RAW="0", TOKEN_DIET_LINES="3")
        result = subprocess.run(command, input=json.dumps(event), text=True, capture_output=True, env=env, check=True)
        if client == "codex":
            assert json.loads(result.stdout) == {}
            event.update(hook_event_name="PostToolUse", tool_response="a\nb\nc\nd")
            result = subprocess.run(
                command, input=json.dumps(event), text=True, capture_output=True, env=env, check=True
            )
            assert json.loads(result.stdout) == {"continue": False, "stopReason": "[truncated 2 lines]\nc\nd"}
            continue
        output = json.loads(result.stdout)["hookSpecificOutput"]
        assert "permissionDecision" not in output
        assert str(path.parent / "token-diet/tool_output.py") in shlex.split(output["updatedInput"]["command"])


def test_selective_install_without_hooks(tmp_path):
    install(tmp_path, "codex")
    assert (tmp_path / ".codex/AGENTS.md").exists()
    assert not (tmp_path / ".codex/hooks.json").exists()
    assert not (tmp_path / ".claude").exists()


def test_damaged_configuration_is_preserved(tmp_path):
    path = tmp_path / ".codex/hooks.json"
    path.parent.mkdir()
    path.write_text("{bad json")
    assert install(tmp_path, "codex", "--hooks", check=False).returncode != 0
    assert path.read_text() == "{bad json"


def test_codex_upgrade_migrates_only_managed_hook(tmp_path):
    install(tmp_path, "codex", "--hooks")
    path = tmp_path / ".codex/hooks.json"
    managed, = json.loads(path.read_bytes())["hooks"]["PostToolUse"]
    other = {"matcher": "Bash", "hooks": [{"type": "command", "command": "other-hook"}]}
    config = {"hooks": {"PreToolUse": [other, managed], "PostToolUse": [other]}}
    path.write_text(json.dumps(config))
    install(tmp_path, "codex", "--hooks")
    assert json.loads(path.read_bytes())["hooks"] == {"PreToolUse": [other], "PostToolUse": [other, managed]}
    assert install(tmp_path, "codex", "--hooks").stdout == ""


def test_reading_hook_is_opt_in_and_keeps_other_hooks(tmp_path):
    claude = tmp_path / ".claude"
    claude.mkdir()
    old = {"matcher": "Read", "hooks": [{"type": "command", "command": "old-hook"}]}
    (claude / "settings.json").write_text(json.dumps({"hooks": {"PostToolUse": [old]}}))
    install(tmp_path, "claude", "--hooks")
    assert "read_filter" not in (claude / "settings.json").read_text()
    install(tmp_path, "claude", "--hooks", "--read-filter")
    assert install(tmp_path, "claude", "--hooks", "--read-filter").stdout == ""
    hooks = json.loads((claude / "settings.json").read_text())["hooks"]
    assert hooks["PostToolUse"][0] == old and hooks["PostToolUse"][1]["matcher"] == "Read|Bash"
    assert [e["matcher"] for e in hooks["PreToolUse"]] == ["Bash", "Write|Read"] and len(hooks["UserPromptSubmit"]) == 1
    command = shlex.split(hooks["UserPromptSubmit"][0]["hooks"][0]["command"])
    env = dict(os.environ, TMPDIR=str(tmp_path))
    event = json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "s", "prompt": "find it"})
    assert subprocess.run(command, input=event, text=True, capture_output=True, env=env, check=True).stdout == "{}\n"
    assert install(tmp_path, "gemini", "--read-filter", check=False).returncode == 2


def test_keep_warm_is_opt_in_and_wakes_from_the_background(tmp_path):
    install(tmp_path, "claude", "--keep-warm")
    assert install(tmp_path, "claude", "--keep-warm").stdout == ""
    hooks = json.loads((tmp_path / ".claude" / "settings.json").read_text())["hooks"]
    assert set(hooks) == {"Stop", "PreCompact", "SessionEnd"}
    stop = hooks["Stop"][0]["hooks"][0]
    assert stop["asyncRewake"] and stop["timeout"] == 3600 and Path(shlex.split(stop["command"])[-1]).exists()
    assert install(tmp_path, "gemini", "--keep-warm", check=False).returncode == 2


def test_fresh_start_is_opt_in_and_runs_where_it_is_installed(tmp_path):
    install(tmp_path, "claude", "--fresh-start")
    assert install(tmp_path, "claude", "--fresh-start").stdout == ""
    hooks = json.loads((tmp_path / ".claude" / "settings.json").read_text())["hooks"]
    assert set(hooks) == {"UserPromptSubmit", "SessionStart"} and hooks["SessionStart"][0]["matcher"] == "clear"
    command = shlex.split(hooks["UserPromptSubmit"][0]["hooks"][0]["command"])
    done = subprocess.run(command, input="{}", text=True, capture_output=True, check=True)
    assert (done.stdout, done.stderr) == ("", "")  # finds keep_warm.py next to it
    assert install(tmp_path, "gemini", "--fresh-start", check=False).returncode == 2
