#!/usr/bin/env python3
"""What did coming back after a break cost you? Reads your own Claude Code transcripts and prints totals only.

python3 break_cost.py [--days N] [--skip TEXT]
Uses no tokens and no network, and changes nothing. Standard library only.
"""
import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path

HOUR = 3600
LARGE = 150_000  # tokens; from this size on fresh-start speaks up
READ, WRITE, INPUT, OUTPUT = 0.2e-6, 8e-6, 4e-6, 20e-6  # dollars per token, Claude Opus 5.6 list price
GROUPS = (("1 to 4 hours", 4), ("4 to 12 hours", 12), ("longer", float("inf")))


def answers(path):
    """[start, end, tokens read, written, new input, output] of every answer in the main conversation, in order."""
    found = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"usage"' not in line:
                continue
            try:
                row = json.loads(line)
                message = row["message"]
                usage = message["usage"]
                if row["type"] != "assistant" or row.get("isSidechain") or message.get("model") == "<synthetic>":
                    continue
                at = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00")).timestamp()
                tokens = [usage.get(k) or 0 for k in ("cache_read_input_tokens", "cache_creation_input_tokens",
                                                      "input_tokens", "output_tokens")]
                start = found.get(message["id"], [at])[0]
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            found[message["id"]] = [start, at, *tokens]
    return list(found.values())


def returns(rows):
    """(hours away, tokens written again) for every answer after a break that did not find the conversation cached."""
    for before, now in zip(rows, rows[1:]):
        away, size = now[0] - before[1], sum(now[2:5])
        if away >= HOUR and size and now[3] > size / 2:
            yield away / HOUR, now[3]


def report(sessions):
    back = [r for rows in sessions for r in returns(rows)]
    large = [r for r in back if r[1] >= LARGE]
    total = sum(r[2] * READ + r[3] * WRITE + r[4] * INPUT + r[5] * OUTPUT for rows in sessions for r in rows)
    lines = [f"Sessions read: {len(sessions)}"]
    if not large:
        return "\n".join([*lines, f"Returns to a large session after more than an hour: 0 (small ones: {len(back)})",
                          "Breaks cost you next to nothing. You don't need fresh-start."])
    cost = sum(tokens for _, tokens in large) * WRITE
    lines += [f"Returns to a large session after more than an hour: {len(large)}",
              f"Processed again: {sum(tokens for _, tokens in large):,} tokens, "
              f"${cost:.2f} at Opus 5.6 list price, {cost / total:.0%} of these sessions",
              "How long you were away:"]
    low = 0
    for name, high in GROUPS:
        lines.append(f"  {name:<14}{sum(low <= hours < high for hours, _ in large):>4}")
        low = high
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--days", type=float, help="only sessions used in the last N days")
    parser.add_argument("--skip", action="append", default=[], help="leave out project folders with this in the name")
    args = parser.parse_args()
    root = Path(os.getenv("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    since = time.time() - args.days * 86400 if args.days else 0
    files = [f for f in root.glob("*/*.jsonl") if f.stat().st_mtime >= since
             and not any(text in f.parent.name for text in args.skip)]
    print(report([rows for rows in map(answers, files) if rows]))


if __name__ == "__main__":
    main()
