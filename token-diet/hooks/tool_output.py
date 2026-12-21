"""Claude PreToolUse and Codex PostToolUse filters for Bash. Requires only the standard library."""
import heapq
import io
import json
import os
import re
import shlex
import sys
from pathlib import Path

DEFAULT_LINES = 60
DIAGNOSTIC = re.compile(
    rb"\b(?:fail(?:ed|ure|ures)?|errors?|fatal|panic(?:ked)?|traceback|\w+Error|ERR!)\b"
    rb"|^\s*(?:E\s+|_{2,} .* _{2,}|-->|npm ERR!|[xX] )|\xe2\x9c\x95", re.I
)
SUMMARY = re.compile(rb"\b(?:\d+ (?:passed|failed|skipped|errors?)|test suites:|tests:|test result:|finished )", re.I)
ANSI = re.compile(rb"\x1b\[[0-9;]*m")


def select_lines(stream, limit):
    """Keep the final line, summaries and failures, then recent context, in source order."""
    # Hold the newest line aside so that even a plain exit summary always survives.
    kept = []
    last = None
    count = 0
    for count, line in enumerate(stream, 1):
        if last is not None:
            clean = ANSI.sub(b"", last)
            priority = 2 if SUMMARY.search(clean) else int(bool(DIAGNOSTIC.search(clean)))
            heapq.heappush(kept, (priority, count - 1, last))
            if len(kept) >= limit:
                heapq.heappop(kept)
        last = line
    if last is None:
        return
    if count > limit:
        heapq.heappop(kept)  # reserve a line for the omission count
        yield f"[truncated {count - len(kept) - 1} lines]\n".encode()
    for _, _, line in sorted(kept, key=lambda row: row[1]):
        yield line
    yield last


def simple_command(command):
    # Reject shell control syntax, substitutions, comments, redirects and escapes.
    # Never reconstruct the command from parsed arguments.
    if not command or re.search(r"[\r\n;&|<>$`\\#()\x00]", command):
        return False
    try:
        args = shlex.split(command)
    except ValueError:
        return False
    if not args or any(
        arg.startswith(("--full", "--verbose", "--no-trunc", "--tb=long", "--capture=no", "--watch"))
        or re.fullmatch(r"-[a-zA-Z]*v[a-zA-Z]*", arg)
        or arg in {"--raw", "--patch", "--show-capture=all", "-s", "-z", "--zero", "--pdb"}
        or arg in {"-print0", "-printf", "-exec", "-execdir", "-delete"}
        for arg in args[1:]
    ):
        return False
    exe = os.path.basename(args[0])
    return (
        exe in {"pytest", "find"}
        or (re.fullmatch(r"python(?:3(?:\.\d+)?)?", exe) is not None and args[1:3] == ["-m", "pytest"])
        or (exe == "npm" and (args[1:2] == ["test"] or args[1:3] == ["run", "test"]))
        or (exe == "cargo" and args[1:2] == ["build"])
        or (exe == "git" and args[1:2] == ["log"])
        or (exe == "ls" and any(a == "--recursive" or re.fullmatch("-[a-zA-Z]*R[a-zA-Z]*", a) for a in args[1:]))
    )


# Recognize only one optional cd and one terminal line-count tail. Unsupported
# shell syntax in the remainder must still pass simple_command's rejection rules.
CD = re.compile(r"""cd[ \t]+(?:--[ \t]+)?(?P<path>[\w./+-]+|'[\w ./+-]+'|"[\w ./+-]+")[ \t]*&&[ \t]*""")
TAIL = re.compile(r"(?:[ \t]+2>&1[ \t]*)?\|[ \t]*tail(?:[ \t]+-(?:n[ \t]*)?([1-9][0-9]{0,8}))?$")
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
    if not simple_command(command):
        return None
    return prefix, command, count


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
    prefix, command, count = parsed
    approved = trusted_directory(event, prefix, command)
    cd = prefix[0] if prefix else ""
    if prefix and approved:
        # Do not let CDPATH redirect an approved command outside the trusted root.
        cd = f"cd -- {shlex.quote(str(approved))} && "
    runner = shlex.join([sys.executable, "-I", str(Path(__file__).resolve()), "--filter"])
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
        limit = line_limit()
        if len(sys.argv) == 3:
            limit = min(limit, max(3, int(sys.argv[2])))
        sys.stdout.buffer.writelines(select_lines(sys.stdin.buffer, limit))
    elif sys.argv[1:] in (["claude"], ["codex"]):
        try:
            event = json.load(sys.stdin.buffer)
        except ValueError:
            event = None
        result = post_tool_use(event) if sys.argv[1] == "codex" else pre_tool_use(event, "claude")
        print(json.dumps(result))
