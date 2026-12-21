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


# Each sample contains passing or progress output, a failure, a project
# location and a summary. Reuse the same diagnostics across launcher aliases.
SAMPLES = {
    "dart": """Resolving dependencies...
Downloading packages...
00:00 +0: loading test/cart_test.dart
00:01 +1: adds an item\r00:02 +2: removes an item
00:03 +2 -1: totals include tax [E]
  Expected: <120>
    Actual: <100>
  #0      Cart.total (package:shop/cart.dart:42:9)
  #1      main.<anonymous closure> (test/cart_test.dart:16:7)
  #2      testWidgets (package:flutter_test/src/widget_tester.dart:190:15)
00:04 +2 -1: Some tests failed.
""",
    "gradle": """Downloading https://services.gradle.org/distributions/gradle-bin.zip
.............10%.............20%.............30%
Starting a Gradle Daemon
> Task :app:preBuild UP-TO-DATE
> Task :app:testDebugUnitTest
CartTest > emptyCart PASSED
CartTest > totalsIncludeTax FAILED
    java.lang.AssertionError: expected:<120> but was:<100>
        at shop.CartTest.totalsIncludeTax(CartTest.java:42)
        at org.junit.runners.ParentRunner.run(ParentRunner.java:413)
3 tests completed, 1 failed
> Task :app:testDebugUnitTest FAILED
FAILURE: Build failed with an exception.
BUILD FAILED in 7s
19 actionable tasks: 3 executed, 16 up-to-date
""",
    "android": """Downloading https://services.gradle.org/distributions/gradle-bin.zip
> Task :app:preBuild UP-TO-DATE
> Task :app:mergeDebugResources
> Task :app:compileDebugKotlin FAILED
e: file:///work/shop/app/src/main/kotlin/Cart.kt:42:9 Unresolved reference: TaxRate
FAILURE: Build failed with an exception.
* What went wrong:
Execution failed for task ':app:compileDebugKotlin'.
BUILD FAILED in 8s
""",
    "jest": """> shop@1.0.0 test
> jest
PASS src/login.test.ts
  ✓ shows the subtotal (2 ms)
\x1b[31mFAIL\x1b[0m src/cart.test.ts
  ● Cart › totals include tax
    expect(received).toBe(expected)
    Expected: 120
    Received: 100
      at total (src/cart.ts:42:9)
      at Object.<anonymous> (src/cart.test.ts:13:7)
      at runTest (node_modules/jest-runner/build/index.js:88:3)
Test Suites: 1 failed, 1 passed, 2 total
Tests:       1 failed, 8 passed, 9 total
Time:        1.44 s
Ran all test suites.
""",
    "vitest": """ RUN  v3.2.0 /work/shop
 ✓ src/login.test.ts (8 tests) 22ms
 ❯ src/cart.test.ts (2 tests | 1 failed) 9ms
   ✓ Cart > shows the subtotal 1ms
   × Cart > totals include tax 8ms
 FAIL  src/cart.test.ts > Cart > totals include tax
AssertionError: expected 100 to be 120
 ❯ total src/cart.ts:42:9
 ❯ node_modules/@vitest/runner/dist/index.js:34:8
 Test Files  1 failed | 1 passed (2)
      Tests  1 failed | 9 passed (10)
   Start at  13:04:01
   Duration  1.24s
""",
    "go-test": """go: downloading example.org/store v1.2.0
?       shop/cmd   [no test files]
ok      shop/auth  (cached)
=== RUN   TestEmpty
--- PASS: TestEmpty (0.00s)
=== RUN   TestTotal
--- FAIL: TestTotal (0.00s)
    cart_test.go:42: got 100, want 120
panic: invalid tax
shop/cart.Total()
    /work/shop/cart.go:18 +0x2c
    /usr/local/go/src/runtime/panic.go:785 +0x132
FAIL    shop/cart   0.012s
FAIL
""",
    "go-build": """go: downloading example.org/store v1.2.0
go: extracting example.org/store v1.2.0
# shop/cart
cart/cart.go:42:16: undefined: TaxRate
cart/cart.go:57:2: too many errors
""",
    "expo-export": """Starting Metro Bundler
Android node_modules/expo-router/entry.js ▓▓▓▓░░░░ 48.8% (432/885)
iOS Bundled 1456ms node_modules/expo-router/entry.js (885 modules)
› Assets (45):
assets/logo.png (120 kB)
Android Bundling failed 314ms node_modules/expo-router/entry.js (889 modules)
Error: Unable to resolve module ./tax from /work/shop/src/cart.ts:42:9
    at resolve (src/cart.ts:42:9)
    at transform (node_modules/metro/src/index.js:85:8)
Export failed
""",
    "expo-doctor": """Running 17 checks on your project...
✔ Check package.json for common issues
✔ Check dependencies for packages that should not be installed directly
✖ Check Expo config for common issues
Error: Invalid icon path in app.config.ts:42:9
    at configure (app.config.ts:42:9)
    at check (node_modules/expo-doctor/build/index.js:31:9)
16/17 checks passed. 1 check failed.
1 check failed, indicating possible issues with the project.
""",
}
# Expected failure, project location, summary, and an example of noise.
SIGNALS = {
    "dart": ("tax [E]", "shop/cart.dart:42:9", "Some tests failed.", "adds an item"),
    "gradle": ("totalsIncludeTax FAILED", "CartTest.java:42", "BUILD FAILED in 7s", "emptyCart PASSED"),
    "android": ("Unresolved reference", "Cart.kt:42:9", "BUILD FAILED in 8s", "mergeDebugResources"),
    "jest": ("FAIL src/cart.test.ts", "src/cart.ts:42:9", "8 passed, 9 total", "PASS src/login"),
    "vitest": ("AssertionError", "src/cart.ts:42:9", "9 passed (10)", "shows the subtotal"),
    "go-test": ("--- FAIL: TestTotal", "cart.go:18", "FAIL    shop/cart", "TestEmpty"),
    "go-build": ("undefined: TaxRate", "cart.go:42:16", "too many errors", "go: extracting"),
    "expo-export": ("Unable to resolve", "at resolve (src/cart.ts:42:9)", "Export failed", "assets/logo.png"),
    "expo-doctor": ("Invalid icon", "at configure (app.config.ts:42:9)", "indicating possible issues", "✔ Check"),
}
# Noise followed by the sole useful line in a successful run. A successful
# Go build can legitimately be silent once downloads have been dropped.
SUCCESS = {
    "dart": ("00:01 +1: cart is empty\r00:02 +2: cart has items", "00:02 +2: All tests passed!"),
    "gradle": ("> Task :app:compileJava UP-TO-DATE\nCartTest > emptyCart PASSED", "BUILD SUCCESSFUL in 4s"),
    "android": ("> Task :app:assembleDebug", "BUILD SUCCESSFUL in 6s"),
    "jest": ("PASS src/cart.test.ts\n  ✓ adds items (4 ms)", "Tests: 9 passed, 9 total"),
    "vitest": (" ✓ src/cart.test.ts (9 tests) 18ms", "Tests  9 passed (9)"),
    "go-test": ("--- PASS: TestCart (0.00s)\nok\tshop/auth (cached)", "ok\tshop/cart 0.010s"),
    "go-build": ("go: downloading example.org/store v1.2.0", ""),
    "expo-export": ("Starting Metro Bundler\n› Assets (12):\nassets/cart.png", "Exported: dist"),
    "expo-doctor": ("✔ Check package.json for common issues", "17/17 checks passed. No issues detected!"),
}
COMMANDS = {
    "flutter test": "dart", "dart test": "dart",
    **{f"{exe} {task}": "gradle" for exe in ("./gradlew", "gradle") for task in ("test", "build")},
    "./gradlew assembleDebug": "android", "gradle assembleDebug": "android",
    **{cmd: "jest" for cmd in ("jest", "npx jest", "npm test", "yarn test", "pnpm test")},
    "vitest": "vitest", "npx vitest run": "vitest",
    "go test ./...": "go-test", "go build": "go-build",
    "npx expo export": "expo-export", "expo doctor": "expo-doctor", "npx expo doctor": "expo-doctor",
}


@pytest.mark.parametrize("command", COMMANDS)
def test_build_rewrite_scope(command, tmp_path, monkeypatch):
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    monkeypatch.setenv("TOKEN_DIET_TRUSTED_ROOT", str(tmp_path))
    request = dict(event(command), cwd=str(tmp_path))
    output = pre_tool_use(request, "claude")["hookSpecificOutput"]
    assert "permissionDecision" not in output
    assert f"set -o pipefail && {command} 2>&1 | " in output["updatedInput"]["command"]
    assert pre_tool_use(request, "codex") == {}
    assert post_tool_use(completed(command, "a\n" * 200)) == {}
    for tail in ("tail 10", "tail -10", "tail -n 10"):
        combined = dict(event(f"cd project && {command} | {tail}"), cwd=str(tmp_path))
        changed = pre_tool_use(combined, "claude")["hookSpecificOutput"]
        assert "permissionDecision" not in changed
        assert changed["updatedInput"]["command"].endswith(" 10")
    for suffix in ("; id", " || id", " && id", " `id`", " $(id)", " > out", " 2>> log", " <<EOF\nx\nEOF", " | tee log"):
        assert pre_tool_use(event(command + suffix), "claude") == {}
    assert pre_tool_use(event("TOKEN_DIET_RAW=1 " + command), "claude") == {}
    monkeypatch.setenv("TOKEN_DIET_RAW", "1")
    assert pre_tool_use(request, "claude") == {}


@pytest.mark.parametrize("shell", ["bash", "zsh"])
@pytest.mark.parametrize("command, sample", COMMANDS.items())
def test_build_pipeline(shell, command, sample, tmp_path, monkeypatch):
    if os.name == "nt" or not shutil.which(shell):
        pytest.skip("requires POSIX shell")
    monkeypatch.delenv("TOKEN_DIET_RAW", raising=False)
    monkeypatch.setenv("TOKEN_DIET_LINES", "60")
    folder = tmp_path / "project"
    folder.mkdir()
    monkeypatch.setenv("PATH", str(folder) + os.pathsep + os.environ["PATH"])
    exe = folder / command.split()[0]
    exe.write_text('#!/bin/sh\ncat >&2\nexit "$STATUS"\n')
    exe.chmod(0o755)
    request = event(f"cd project && {command} 2>&1 | tail -n 20")
    wrapped = pre_tool_use(request, "claude")["hookSpecificOutput"]["updatedInput"]["command"]

    def run(status, data):
        proc = subprocess.run([shell, "-c", wrapped], cwd=tmp_path, env=dict(os.environ, STATUS=str(status)),
                              input=data, capture_output=True, text=True)
        assert proc.returncode == status, proc.stderr
        return proc.stdout

    progress, final = SUCCESS[sample]
    assert run(0, progress + "\n" + final + "\n").strip() == final
    filtered = run(17, SAMPLES[sample])
    failure, frame, summary, noise = SIGNALS[sample]
    for expected in (failure, frame, summary):
        assert expected in filtered
    for dropped in (noise, "(node_modules/", "❯ node_modules/", "flutter_test/", "org.junit.", "go/src/runtime/",
                    "Downloading", "go: downloading", "UP-TO-DATE", "▓▓", ".............", "\x1b"):
        assert dropped not in filtered


@pytest.mark.parametrize("profile", ["dart", "gradle", "go", "js", "expo"])
def test_build_diagnostics_survive_tight_cap(profile):
    data = b"error: bad value\n  at src/cart.ts:42:9\n" + b"context\n" * 100 + b"1 failed\n"
    result = b"".join(select_lines(io.BytesIO(data), 4, profile))
    assert result.endswith(b"error: bad value\n  at src/cart.ts:42:9\n1 failed\n")
    assert b"context" not in result


@pytest.mark.parametrize("command", [
    "flutter run", "dart format .", "gradle clean", "gradle testClasses", "go run ./...", "go get",
    "npx something jest", "expo start", "npm install", "yarn build", "pnpm dev", "jest --watch", "pytest | tail 12",
])
def test_runner_match_is_narrow(command):
    assert not noisy(command)
