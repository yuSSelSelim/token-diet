import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SKILL

HOOK = Path(SKILL) / "hooks" / "tool_output.py"
sys.path.insert(0, str(HOOK.parent))
from tool_output import noisy, post_tool_use, pre_tool_use, select_lines  # noqa: E402


def event(command):
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command, "timeout": 10000},
    }


@pytest.mark.parametrize("command", [
    "pytest -q", "python3 -m pytest tests", ".venv/bin/python -m pytest",
    "npm test", "npm run test", "cargo build --release", "git log --oneline",
    "ls -laR", "ls --recursive src", "find . -name '*.py'",
])
def test_noisy(command):
    assert noisy(command)


@pytest.mark.parametrize("command", [
    "", "echo pytest", "pytestx", "git status", "npm test-this", "ls -al", "ls folderR",
    "pytest -vv", "npm test --verbose", "git log --full-history", "pytest --tb=long",
    "TOKEN_DIET_RAW=1 pytest", "find . -print0", "pytest | head", "ls -R > list",
    "find . && echo end", "pytest; exit 1", "pytest\npwd", "pytest $(pwd)", "pytest # note",
    "pytest 'unclosed", "pytest 2>&1", "pytest --pdb",
])
def test_passthrough(command):
    assert not noisy(command)


@pytest.mark.parametrize("payload", [None, [], {}, {"tool_input": {}}, event(None),
                                     dict(event("pytest"), tool_name="Read"),
                                     dict(event("pytest"), hook_event_name="PostToolUse")])
def test_other_events(payload):
    assert pre_tool_use(payload, "codex") == {}


def test_raw_environment(monkeypatch):
    monkeypatch.setenv("TOKEN_DIET_RAW", "1")
    assert pre_tool_use(event("pytest"), "claude") == {}


@pytest.mark.parametrize("data", [b"", b"ok", b"1\r\n\xff\n3", b"\n\n\n"])
def test_short_output_is_byte_exact(data):
    assert b"".join(select_lines(io.BytesIO(data), 3)) == data


@pytest.mark.parametrize("diagnostic, summary", [
    (b"FAILED tests/a.py::test_bug - AssertionError", b"=== 1 failed, 12 passed ==="),
    (b"\x1b[31mFAIL\x1b[0m src/main.test.js", b"Test Suites: 1 failed, 4 passed"),
    (b"error[E0425]: cannot find value", b"error: could not compile app"),
    (b"npm ERR! missing dep", b"Tests: 1 failed"),
])
def test_filter_prioritizes_diagnostics_and_final_summary(diagnostic, summary):
    data = [b"start", diagnostic] + [b"noise"] * 100 + [summary, b"done"]
    kept = list(select_lines((s + b"\n" for s in data), 4))
    assert kept == [b"[truncated 101 lines]\n", diagnostic + b"\n", summary + b"\n", b"done\n"]


@pytest.mark.parametrize("client", ["claude", "codex"])
def test_hook_json(client, monkeypatch):
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    data = event("pytest -q")
    result = subprocess.run([sys.executable, str(HOOK), client], input=json.dumps(data),
                            text=True, capture_output=True, check=True)
    if client == "codex":
        assert json.loads(result.stdout) == {}
        return
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert "permissionDecision" not in output
    params = output["updatedInput"]
    assert params["timeout"] == 10000
    assert "pytest -q" in params["command"]
    assert not noisy(params["command"])


@pytest.mark.parametrize("shell", ["bash", "zsh"])
def test_real_pipeline_preserves_status_and_captures_stderr(shell, tmp_path, monkeypatch):
    if os.name == "nt" or not shutil.which(shell):
        pytest.skip("requires POSIX shell")
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    monkeypatch.setenv("TOKEN_DIET_LINES", "3")
    exe = tmp_path / "pytest"
    exe.write_text("#!/bin/sh\necho 'FAILED test_a' >&2\nprintf 'a\\nb\\nc\\ndone\\n'\nexit 7\n")
    exe.chmod(0o755)
    output = pre_tool_use(event("./pytest"), "claude")["hookSpecificOutput"]
    proc = subprocess.run([shell, "-c", output["updatedInput"]["command"]], cwd=tmp_path, capture_output=True)
    assert proc.returncode == 7, proc.stderr
    assert proc.stdout == b"[truncated 3 lines]\nFAILED test_a\ndone\n"


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="requires Bash")
def test_failed_pytest_keeps_name_summary_and_exit_code(tmp_path, monkeypatch):
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    monkeypatch.setenv("TOKEN_DIET_LINES", "5")
    monkeypatch.setenv("PATH", str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
    (tmp_path / "test_example.py").write_text(
        "def test_failure():\n    print('log\\n' * 100)\n    assert False\n"
    )
    command = "python3 -m pytest -q --color=no"
    params = pre_tool_use(event(command), "claude")["hookSpecificOutput"]["updatedInput"]
    proc = subprocess.run(["bash", "-c", params["command"]], cwd=tmp_path, capture_output=True)
    assert proc.returncode == 1, proc.stderr
    assert len(proc.stdout.splitlines()) == 5
    assert proc.stdout.startswith(b"[truncated ")
    assert b"FAILED test_example.py::test_failure" in proc.stdout
    assert b"1 failed" in proc.stdout


@pytest.mark.parametrize("description", ["Show full output", "Get raw test logs", "Tam çıktı göster"])
def test_full_description_bypasses_filter(description):
    request = event("pytest")
    request["tool_input"]["description"] = description
    assert pre_tool_use(request, "claude") == {}


@pytest.mark.parametrize(("command", "limit"), [
    ("pytest | tail", 10),
    ("pytest|tail -20", 20),
    ("python3 -m pytest -q 2>&1 | tail -n 7", 7),
    ("cd x && pytest -q | tail -n12", 12),
    ("cd 'x y' && pytest 2>&1|tail -5", 5),
])
def test_tail_replaced_by_bounded_selector(command, limit, monkeypatch):
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    output = pre_tool_use(event(command), "claude")["hookSpecificOutput"]
    wrapped = output["updatedInput"]["command"]
    assert wrapped.endswith(f"--filter {limit}")
    assert wrapped.count("2>&1") == 1
    assert "tail " not in wrapped
    assert not noisy(wrapped)


@pytest.mark.parametrize("command", [
    "cd x && cd y && pytest", "cd x; pytest", "cd $(pwd) && pytest", "cd x || pytest",
    "cd x && TOKEN_DIET_RAW=1 pytest", "cd x && pytest -vv | tail", "pytest || tail",
    "pytest | tee x | tail", "pytest | tail -f", "pytest | tail -n +4", "pytest | tail -1",
    "pytest | tail file", "pytest | tail -5 && echo ok", "pytest | tail -3 > log",
    "pytest 'not | tail", "pytest 2>&1 | tail -20; id", "pytest && id | tail", "pytest | tail\npwd",
])
def test_reject_nonstandard_combinations(command):
    assert not noisy(command)


@pytest.mark.parametrize("command", [
    "pytest", "python -m pytest -q tests 2>&1 | tail -20", "cd x && pytest",
    "cd 'x y' && python3 -m pytest -q | tail",
])
def test_trusted_pytest(command, tmp_path, monkeypatch):
    for name in ("x", "x y"):
        (tmp_path / name).mkdir()
    monkeypatch.setenv("TOKEN_DIET_TRUSTED_ROOT", str(tmp_path))
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    request = dict(event(command), cwd=str(tmp_path), permission_mode="acceptEdits")
    output = pre_tool_use(request, "claude")["hookSpecificOutput"]
    assert output["permissionDecision"] == "allow"
    assert "updatedInput" in output


@pytest.mark.parametrize("command", [
    "cd .. && pytest", "cd missing && pytest", "./pytest", "python3 -m pytest -p evil", "pytest ../tests",
    "pytest --override-ini=x", "pytest --junitxml=log", "git log", "find .", "npm test", "cargo build",
])
def test_no_automatic_claude_approval_for_other_commands(command, tmp_path, monkeypatch):
    monkeypatch.setenv("TOKEN_DIET_TRUSTED_ROOT", str(tmp_path))
    request = dict(event(command), cwd=str(tmp_path))
    assert "permissionDecision" not in pre_tool_use(request, "claude").get("hookSpecificOutput", {})


def test_approval_scope(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    monkeypatch.setenv("TOKEN_DIET_TRUSTED_ROOT", str(root))
    for request in [
        event("pytest"), dict(event("pytest"), cwd=str(tmp_path)),
        dict(event("pytest"), cwd=str(root), permission_mode="plan"),
        dict(event("pytest"), cwd=str(root), tool_input={"command": "pytest", "dangerouslyDisableSandbox": True}),
    ]:
        assert "permissionDecision" not in pre_tool_use(request, "claude").get("hookSpecificOutput", {})


@pytest.mark.skipif(os.name == "nt", reason="requires POSIX symlinks and Bash")
def test_cd_tail_and_symlink_boundary(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    work = root / "dir"
    work.mkdir(parents=True)
    (root / "outside").symlink_to(tmp_path, target_is_directory=True)
    monkeypatch.setenv("TOKEN_DIET_TRUSTED_ROOT", str(root))
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    monkeypatch.setenv("TOKEN_DIET_LINES", "60")

    def rewrite(command):
        return pre_tool_use(dict(event(command), cwd=str(root)), "claude")["hookSpecificOutput"]

    assert "permissionDecision" not in rewrite("cd outside && pytest")
    exe = work / "pytest"
    exe.write_text("#!/bin/sh\necho 'FAILED test_a' >&2\nprintf 'a\\nb\\nc\\ndone\\n'\nexit 7\n")
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", str(work) + os.pathsep + os.environ["PATH"])
    for directory in ["dir", "missing"]:
        output = rewrite(f"cd {directory} && pytest 2>&1 | tail -3")
        proc = subprocess.run(["bash", "-c", output["updatedInput"]["command"]], cwd=root, capture_output=True)
        if directory == "dir":
            assert proc.returncode == 7
            assert proc.stdout == b"[truncated 3 lines]\nFAILED test_a\ndone\n"
        else:
            assert proc.returncode != 0 and not proc.stdout


def test_approval_is_opt_in_even_with_cwd(tmp_path, monkeypatch):
    monkeypatch.delenv("TOKEN_DIET_TRUSTED_ROOT", raising=False)
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    request = dict(event("pytest | tail"), cwd=str(tmp_path))
    assert "permissionDecision" not in pre_tool_use(request, "claude")["hookSpecificOutput"]


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="requires Bash")
def test_tail_cannot_raise_configured_limit(tmp_path, monkeypatch):
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    monkeypatch.setenv("TOKEN_DIET_LINES", "4")
    for i in range(10):
        (tmp_path / f"item-{i}").touch()
    request = event("find . -type f | tail")
    command = pre_tool_use(request, "claude")["hookSpecificOutput"]["updatedInput"]["command"]
    result = subprocess.run(["bash", "-c", command], cwd=tmp_path, capture_output=True, check=True)
    assert len(result.stdout.splitlines()) == 4
    assert result.stdout.startswith(b"[truncated 7 lines]")


def completed(command, response):
    return dict(event(command), hook_event_name="PostToolUse", tool_response=response)


@pytest.mark.parametrize("command", [
    "pytest", "pytest -q", "python3 -m pytest tests", "cd ../.. && pytest", "cd x && pytest | tail",
    "pytest -p plugin", "npm test", "npm run test", "cargo build", "cargo build --release",
    "git log", "find .", "ls -R",
])
def test_codex_never_approves_or_rewrites_input(command, tmp_path, monkeypatch):
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    root = tmp_path / "project"
    root.mkdir()
    (root / "x").mkdir()
    monkeypatch.delenv("TOKEN_DIET_TRUSTED_ROOT", raising=False)
    assert pre_tool_use(dict(event(command), cwd=str(root)), "codex") == {}
    monkeypatch.setenv("TOKEN_DIET_TRUSTED_ROOT", str(root))
    for cwd in (tmp_path, root):
        assert pre_tool_use(dict(event(command), cwd=str(cwd)), "codex") == {}


@pytest.mark.parametrize("command", [
    "pytest", "python -m pytest", "pytest -q tests | tail", "cd ../.. && pytest", "cd sub && npm test",
    "npm run test", "cargo build", "ls", "git status", "find . -delete", "find . -exec echo {} +",
    "find . -fprint output", "git log --output=log", "./find .", "./git log", "git log && pytest",
    "TOKEN_DIET_RAW=1 find .", "ls -R | head", "git log --verbose",
])
def test_codex_skips_other_results(command, monkeypatch):
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    assert post_tool_use(completed(command, "line\n" * 200)) == {}


@pytest.mark.parametrize("command", ["git log --oneline", "ls -laR", "cd sub && find . -name '*.py'"])
def test_codex_only_filters_completed_listings(command, monkeypatch):
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    monkeypatch.setenv("TOKEN_DIET_LINES", "3")
    request = completed(command, "a\nb\nc\nd\nlast")
    assert post_tool_use(request) == {"continue": False, "stopReason": "[truncated 3 lines]\nd\nlast"}
    assert post_tool_use(event(command)) == {}
    assert post_tool_use(completed(command, "a\nb\nc")) == {}
    assert post_tool_use(dict(request, tool_name="Read")) == {}
    monkeypatch.setenv("TOKEN_DIET_RAW", "1")
    assert post_tool_use(request) == {}


def test_codex_preserves_structured_result_metadata(monkeypatch):
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    monkeypatch.setenv("TOKEN_DIET_LINES", "3")
    response = {"output": "a\nb\nc\nd\nlast", "exit_code": 1, "stderr": "error"}
    output = post_tool_use(completed("find .", response))
    assert json.loads(output["stopReason"]) == {**response, "output": "[truncated 3 lines]\nd\nlast"}
    assert post_tool_use(completed("find .", {"output": ["unknown"]})) == {}
