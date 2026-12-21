"""Claude PreToolUse and Codex PostToolUse filters for Bash. Requires only the standard library."""
import heapq
import io
import json
import os
import re
import shlex
import shutil
import sys
from pathlib import Path

DEFAULT_LINES = 60
DIAGNOSTIC = re.compile(
    rb"\b(?:fail(?:ed|ure|ures)?|errors?|fatal|panic(?:ked)?|traceback|\w+Error|ERR!)\b"
    rb"|^\s*(?:E\s+|_{2,} .* _{2,}|-->|npm ERR!|[xX] )|\xe2\x9c\x95", re.I
)
SUMMARY = re.compile(rb"\b(?:\d+ (?:passed|failed|skipped|errors?)|test suites:|tests:|test result:|finished )", re.I)
ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]")


# Match whole command words, never a substring of an argument or shell script.
def build_profile(args):
    exe = os.path.basename(args[0])
    sub = args[1] if len(args) > 1 else None
    if exe in {"dart", "flutter"} and sub == "test":
        return "dart"
    if exe in {"gradle", "gradlew"} and sub in {"test", "build", "assembleDebug"}:
        return "gradle"
    if exe == "go" and sub in {"test", "build"}:
        return "go"
    if exe in {"npm", "yarn", "pnpm"} and (sub == "test" or args[1:3] == ["run", "test"]):
        return "js"
    if exe == "npx":
        exe, sub = sub, args[2] if len(args) > 2 else None
    if exe in {"jest", "vitest"}:
        return "js"
    if exe == "expo" and sub in {"export", "doctor"}:
        return "expo"
    return None


# Classify summaries and diagnostics before dropping progress. Several tools
# print failures with the same prefix as a progress update.
RESULT = re.compile(
    r"\b(?:BUILD (?:SUCCESSFUL|FAILED)|All tests passed|Some tests failed|\d+ tests? completed|"
    r"checks? (?:passed|failed)|Export complete|No issues detected|\d+ (?:failed|passed|skipped|errors?))\b"
    r"|^(?:Test Suites|Tests|Snapshots)\s*:|\bExported:|^Test Files\s|^Ran all test suites",
    re.I,
)
FAILURE = re.compile(
    r"\b(?:fail(?:ed|ure|ures)?|errors?|fatal|exception|\w+(?:Error|Exception))\b"
    r"|\[E\]|^(?:[×✗✕✖●]|e: |panic:|Caused by:|Expected:|Actual:|Received:|npm ERR!)", re.I
)
LOCATION = re.compile(r"\.\w+[:(]\d+|\.\w+\s+\d+:\d+|\bline \d+\b", re.I)
DEPENDENCY = re.compile(
    r"node_modules/|package:(?:flutter(?:_test)?|test_api|test_core)/|(?:^|[ (])dart:|/go/src/runtime/|/pkg/mod/"
    r"|\bat (?:org\.(?:junit|gradle)|java\.|jdk\.|sun\.|node:)"
)
NOISE = {
    "dart": re.compile(r"^(?:\d+:\d+(?::\d+)?\s+[+~]|Resolving dependencies|Got dependencies|Building |Loading )"),
    "gradle": re.compile(r"^(?:> (?:Task|Configure)|Starting a Gradle|Gradle Daemon|\d+ actionable tasks|"
                         r"Welcome to Gradle|Here are the highlights|<[-=]+>)|\sSKIPPED$"),
    "js": re.compile(r"^(?:RUN\s|RUNS\s|> |Time:|Start at |Duration\s|yarn run |\$ |Done in )"),
    "go": re.compile(r"^(?:go: (?:downloading|extracting|finding)|=== (?:RUN|PAUSE|CONT)|--- SKIP:|\?\s)"),
}
PASSED = re.compile(r"^(?:[✓✔√]|PASS\s|--- PASS:)|\sPASSED$")
PROGRESS = re.compile(r"^(?:[.]{3,}|Download(?:ing|ed)?\b|Installing\b|\[?\d+%|[⠁-⣿])|[▓░█]{2,}", re.I)


def ranked_lines(stream, profile):
    """Rank retained lines once. Keep raw bytes for ordinary shell output."""
    last_ok = None
    for raw in stream:
        clean = ANSI.sub(b"", raw)
        if not profile:
            yield (2 if SUMMARY.search(clean) else int(bool(DIAGNOSTIC.search(clean)))), raw
            continue
        # Compact reporters overwrite progress with carriage returns.
        for text in clean.decode("utf-8", "replace").split("\r"):
            line = text.strip()
            if not line:
                continue
            if profile == "go" and (line == "PASS" or line.startswith(("ok ", "ok\t"))):
                last_ok = line
                continue
            if RESULT.search(line):
                priority = 3
            elif PASSED.search(line):
                continue
            elif FAILURE.search(line):
                priority = 3
            elif PROGRESS.search(line) or DEPENDENCY.search(line.replace("\\", "/")):
                continue
            elif LOCATION.search(line):
                priority = 2
            elif profile == "expo" or NOISE[profile].search(line):
                continue
            else:
                priority = 0
            last_ok = None
            yield priority, (text.rstrip() + "\n").encode()
    if last_ok:
        yield 1, (last_ok + "\n").encode()


def select_lines(stream, limit, profile=None):
    """Keep the final line, summaries and failures, then recent context, in source order."""
    # Hold the newest line aside so that even a plain exit summary always survives.
    kept = []
    last = None
    for count, (priority, line) in enumerate(ranked_lines(stream, profile), 1):
        if last is not None:
            heapq.heappush(kept, last)
            if len(kept) >= limit:
                heapq.heappop(kept)
        last = priority, count, line
    if last is None:
        return
    if count > limit:
        heapq.heappop(kept)  # reserve a line for the omission count
        yield f"[truncated {count - len(kept) - 1} lines]\n".encode()
    for _, _, line in sorted(kept, key=lambda row: row[1]):
        yield line
    yield last[2]


def command_profile(command):
    # Reject shell control syntax, substitutions, comments, redirects and escapes.
    # Never reconstruct the command from parsed arguments.
    if not command or re.search(r"[\r\n;&|<>$`\\#()\x00]", command):
        return None
    try:
        args = shlex.split(command)
    except ValueError:
        return None
    if not args or any(
        arg.startswith(("--full", "--verbose", "--no-trunc", "--tb=long", "--capture=no", "--watch"))
        or re.fullmatch(r"-[a-zA-Z]*v[a-zA-Z]*", arg)
        or arg in {"--raw", "--patch", "--show-capture=all", "-s", "-z", "--zero", "--pdb"}
        or arg in {"-print0", "-printf", "-exec", "-execdir", "-delete"}
        for arg in args[1:]
    ):
        return None
    exe = os.path.basename(args[0])
    if (
        exe in {"pytest", "find"}
        or (re.fullmatch(r"python(?:3(?:\.\d+)?)?", exe) is not None and args[1:3] == ["-m", "pytest"])
        or (exe == "cargo" and args[1:2] == ["build"])
        or (exe == "git" and args[1:2] == ["log"])
        or (exe == "ls" and any(a == "--recursive" or re.fullmatch("-[a-zA-Z]*R[a-zA-Z]*", a) for a in args[1:]))
    ):
        return "generic"
    return build_profile(args)


# Recognize only one optional cd and one terminal line-count tail. Unsupported
# shell syntax in the remainder must still pass command_profile's rejection rules.
CD = re.compile(r"""cd[ \t]+(?:--[ \t]+)?(?P<path>[\w./+-]+|'[\w ./+-]+'|"[\w ./+-]+")[ \t]*&&[ \t]*""")
TAIL = re.compile(r"(?:[ \t]+2>&1[ \t]*)?\|[ \t]*tail(?:[ \t]+(?:-(?:n[ \t]*)?)?([1-9][0-9]{0,8}))?$")
SAFE_PYTEST = re.compile(
    r"(?:python3? +-m +)?pytest(?: +(?:-q{1,2}|-x|--disable-warnings|--tb=(?:short|line|no)|tests/?))*"
)


def parse_command(command):
    if not isinstance(command, str) or '\n' in command or '\r' in command:
        return None
    command = command.strip(" \t")
    prefix = CD.match(command)
    if prefix:
        command = command[prefix.end():]
    tail = TAIL.search(command)
    count = None
    if tail:
        count = int(tail[1] or 10)
        if count < 3:
            return None  # no room for a marker, a diagnostic and the last line
        command = command[:tail.start()].rstrip(" \t")
    profile = command_profile(command)
    if not profile:
        return None
    # Bare numeric tails are accepted for new runners only. Do not broaden
    # trusted pytest recognition or reinterpret numeric listing operands.
    if profile == "generic" and tail and tail[1] and "-" not in tail[0]:
        return None
    return prefix, command, count, profile


def noisy(command):
    return parse_command(command) is not None


def trusted_directory(event, prefix, command):
    """Opt in to approving plain pytest in one explicitly trusted project."""
    root = os.getenv("TOKEN_DIET_TRUSTED_ROOT")
    cwd = event.get("cwd")
    if not root or not os.path.isabs(root) or not isinstance(cwd, str) or not os.path.isabs(cwd):
        return None
    if not SAFE_PYTEST.fullmatch(command) or event["tool_input"].get("dangerouslyDisableSandbox"):
        return None
    if event.get("permission_mode") in {"plan", "dontAsk"}:
        return None
    try:
        root = Path(root).resolve(strict=True)
        start = Path(cwd).resolve(strict=True)
        if root.parent == root or not start.is_relative_to(root):
            return None
        target = start
        if prefix:
            path = shlex.split(prefix["path"])[0]
            if path.startswith("-") or ".." in Path(path).parts:
                return None
            target = (start / path).resolve(strict=True)
        if target.is_dir() and target.is_relative_to(root) and (target / "tests").resolve().is_relative_to(root):
            return target
    except (OSError, RuntimeError):
        return None
    return None


def parse_event(event, name):
    if os.getenv("TOKEN_DIET_RAW") == "1" or not isinstance(event, dict):
        return None
    if event.get("hook_event_name") != name or event.get("tool_name") != "Bash":
        return None
    params = event.get("tool_input")
    if not isinstance(params, dict):
        return None
    command = params.get("command")
    description = params.get("description")
    if isinstance(description, str) and re.search(
        r"\b(full|complete|unfiltered|untruncated|raw) (?:test |command )?(?:output|logs?|traceback)\b"
        r"|\b(?:all lines|without truncation|tam çıktı|tüm çıktı)", description, re.I
    ):
        return None
    return parse_command(command)


def pre_tool_use(event, client):
    # A stale Codex PreToolUse registration must be inert, even in a trusted root.
    if client != "claude":
        return {}
    parsed = parse_event(event, "PreToolUse")
    if not parsed:
        return {}
    params = event["tool_input"]
    prefix, command, count, profile = parsed
    approved = trusted_directory(event, prefix, command) if profile == "generic" else None
    cd = prefix[0] if prefix else ""
    if prefix and approved:
        # Do not let CDPATH redirect an approved command outside the trusted root.
        cd = f"cd -- {shlex.quote(str(approved))} && "
    runner = shlex.join([sys.executable, "-I", str(Path(__file__).resolve()), "--filter"])
    if profile != "generic":
        runner += f" {profile}"
    if count is not None:
        runner += f" {count}"
    wrapped = f"{cd}set -o pipefail && {command} 2>&1 | {runner}"
    output = {"hookEventName": "PreToolUse", "updatedInput": {**params, "command": wrapped}}
    if approved:
        output["permissionDecision"] = "allow"
    return {"hookSpecificOutput": output}


def line_limit():
    try:
        return max(3, int(os.getenv("TOKEN_DIET_LINES", DEFAULT_LINES)))
    except ValueError:
        return DEFAULT_LINES


def codex_listing(command):
    # parse_command already restricts ls to recursive listings and rejects shell operators.
    args = shlex.split(command)
    if args[0] == "find":
        predicates = {"-name", "-iname", "-path", "-type", "-maxdepth", "-mindepth", "-not", "-print", "-prune"}
        return all(not arg.startswith("-") or arg in predicates for arg in args[1:])
    if args[:2] == ["git", "log"]:
        return all(not arg.startswith("--out") for arg in args[2:])
    return args[0] == "ls"


def post_tool_use(event):
    """Return model-visible feedback only after Codex has run a listing."""
    parsed = parse_event(event, "PostToolUse")
    if not parsed or not codex_listing(parsed[1]):
        return {}
    response = event.get("tool_response")
    text = response.get("output") if isinstance(response, dict) else response
    if not isinstance(text, str):
        return {}
    source = text.encode("utf-8", "surrogatepass")
    limit = line_limit()
    if source.count(b"\n") + int(not source.endswith(b"\n")) <= limit:
        return {}
    filtered = b"".join(select_lines(io.BytesIO(source), limit)).decode("utf-8", "surrogatepass")
    if isinstance(response, dict):
        filtered = json.dumps({**response, "output": filtered}, ensure_ascii=False)
    # PostToolUse replaces the visible result without issuing a permission decision.
    return {"continue": False, "stopReason": filtered}


if __name__ == "__main__":
    if sys.argv[1:2] == ["--filter"]:
        if os.getenv("TOKEN_DIET_RAW") == "1":
            shutil.copyfileobj(sys.stdin.buffer, sys.stdout.buffer)
            sys.exit(0)
        limit = line_limit()
        args = sys.argv[2:]
        profile = args.pop(0) if args and args[0] in {*NOISE, "expo"} else None
        if args:
            limit = min(limit, max(3, int(args[0])))
        sys.stdout.buffer.writelines(select_lines(sys.stdin.buffer, limit, profile))
    elif sys.argv[1:] in (["claude"], ["codex"]):
        try:
            event = json.load(sys.stdin.buffer)
        except ValueError:
            event = None
        result = post_tool_use(event) if sys.argv[1] == "codex" else pre_tool_use(event, "claude")
        print(json.dumps(result))
