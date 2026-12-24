"""Run read_filter.py as a Claude Code hook and count what it kept out. `read_hook.py stats` prints the report.

The log holds only a date and two character counts per read: no file names, no content. Nothing leaves the computer.
"""
import importlib.util
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

PAGE = 80_000  # Claude Code would have stopped a longer file after about this many characters
LOG = Path(os.getenv("TOKEN_DIET_STATS") or Path.home() / ".token-diet" / "read-filter.csv")

spec = importlib.util.spec_from_file_location("read_filter", Path(__file__).with_name("read_filter.py"))
read_filter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(read_filter)


def measure(event, result):
    """(characters kept out, characters Claude fetched later from a shortened file) for one tool result."""
    if event.get("hook_event_name") != "PostToolUse":
        return 0, 0
    response, params = event["tool_response"], event["tool_input"]
    output = result.get("hookSpecificOutput", {}).get("updatedToolOutput")
    if event["tool_name"] == "Bash":
        return (len(response["stdout"]) - len(output["stdout"]) if output else 0), 0
    path, content = params["file_path"], response["file"]["content"]
    if output:
        if params.get("limit") == 1:  # we asked for one line and put the filtered file in its place
            content = Path(path).read_text(encoding="utf-8")
        return max(0, min(len(content), PAGE) - len(output["file"]["content"])), 0
    folder = read_filter.state(event)
    return 0, len(content) if read_filter.marker(folder, "partial", path).exists() or (
        read_filter.marker(folder, "shown", path).exists()) else 0


def log(saved, reopened):
    if saved or reopened:
        LOG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{date.today()},{saved},{reopened}\n")


def report(rows, today):
    """Characters are exact; tokens are characters / 4, a rough average."""
    if not rows:
        return "read-filter: nothing shortened yet. It works on files from about 2,500 characters."
    out = ["read-filter      reads shortened   kept out   opened again   net tokens (about)"]
    for label, days in (("today", 1), ("last 7 days", 7), ("last 30 days", 30), ("all", None)):
        part = [r for r in rows if days is None or r[0] > str(today - timedelta(days=days))]
        saved, again = sum(r[1] for r in part), sum(r[2] for r in part)
        reads = sum(r[1] > 0 for r in part)
        out.append(f"{label:16} {reads:15,} {saved // 4:10,} {again // 4:14,} {(saved - again) // 4:20,}")
    out.append("Tokens = characters / 4. These tokens would also have been re-read from the cache on every later turn.")
    return "\n".join(out)


def load():
    rows = []
    for line in LOG.read_text(encoding="utf-8").splitlines() if LOG.exists() else []:
        try:
            day, saved, again = line.split(",")
            rows.append((day, int(saved), int(again)))
        except ValueError:
            continue
    return rows


def main():
    if sys.argv[1:] == ["stats"]:
        print(report(load(), date.today()))
        return
    event, result = {}, {}
    try:
        event = json.load(sys.stdin.buffer)
        result = read_filter.handle(event)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass  # never get between Claude and the file
    print(json.dumps(result), flush=True)
    try:
        log(*measure(event, result))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass


if __name__ == "__main__":
    main()
