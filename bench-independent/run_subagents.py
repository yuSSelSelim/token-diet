#!/usr/bin/env python3
"""Eighth round: one coding task per run, done by a Sonnet subagent, with and without the SubagentStart hook.

python run_subagents.py OUT_DIR [REPS] [ARM,ARM] [FOLDER]. FOLDER replaces our tasks by one of its own: task/, prompt.txt
and hidden.py, a unittest file that takes the work folder as its argument. Finished runs are kept. Needs pytest; runs on the logged-in subscription.
"""
import csv
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "token-diet/scripts/bench"
sys.path[:0] = [str(BENCH), str(ROOT / "scripts")]
import make_subagent_hook  # noqa: E402
import score  # noqa: E402

BATCH = ("- Every step sends the whole conversation again. Put independent reads into one command, make all edits you "
         "already know in one step, and run the tests in the same command as the last edit.\n")
TASKS = {
    "tradebot": ("project", "hidden_test.py", "This folder holds a small trading bot (package tradebot/ and tests/). Tests fail. "
                 "Find and fix every bug in the project."),
    "debug": ("extra/debug", "extra/debug_hidden.py", "This folder holds a small statistics module (stats/ and tests/). "
              "Some functions return wrong results. Find and fix the bugs."),
    "refactor": ("extra/refactor", "extra/refactor_hidden.py", "report.py in this folder works but repeats itself a lot. "
                 "Simplify it without changing its behavior."),
}
if sys.argv[4:]:
    OWN = Path(sys.argv[4]).resolve()
    TASKS = {OWN.name: (OWN / "task", OWN / "hidden.py", (OWN / "prompt.txt").read_text(encoding="utf-8"))}
ARMS = (sys.argv[3:4] or ["published,hook,hook+batch"])[0].split(",")
SUB = "claude-sonnet-5-6"
out = Path(sys.argv[1]).resolve()
reps = int((sys.argv[2:3] or [3])[0])
env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC_"))}


def settings(arm):
    if arm == "published":
        return "{}"
    data = json.loads(make_subagent_hook.output())
    if arm == "hook+batch":
        data["hookSpecificOutput"]["additionalContext"] += BATCH
    path = out / f"{arm}.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return json.dumps({"hooks": {"SubagentStart": [{"hooks": [{"type": "command", "command": f"cat '{path}'"}]}]}})


def passed(target, cwd):
    words = score.pytest_summary(str(target), str(cwd)).replace(",", "").split()
    return int(words[words.index("passed") - 1]) if "passed" in words else 0


def hidden_passed(hidden, work):
    if not sys.argv[4:]:
        return passed(BENCH / hidden, work)
    text = subprocess.run([sys.executable, str(hidden), str(work)], capture_output=True, text=True).stderr
    total = int((re.search(r"Ran (\d+) test", text) or [0, 0])[1])
    return total - sum(int(n) for n in re.findall(r"(?:failures|errors)=(\d+)", text))


def run(job):
    task, arm, rep = job
    src, hidden, text = TASKS[task]
    folder = out / f"{task}-{arm}-{rep}"
    if (folder / "row.json").exists():
        return json.loads((folder / "row.json").read_text())
    shutil.rmtree(folder, ignore_errors=True)
    work = folder / "work"
    shutil.copytree(BENCH / src, work, ignore=shutil.ignore_patterns("__pycache__", "._*"))
    check = "" if sys.argv[4:] else "Check with python3 -m pytest -q tests. Don't change the tests. "
    brief = f"{text} {check}Work only in {work}. Report what you changed."
    ask = (f"Call the Agent tool once with subagent_type general-purpose, model sonnet and exactly this prompt:\n\n{brief}\n\n"
           "Do nothing else. When it has finished, reply with only: done")
    r = subprocess.run(["claude", "-p", "--model", "claude-haiku-5-5", "--setting-sources", "project", "--strict-mcp-config",
                        "--disable-slash-commands", "--permission-mode", "acceptEdits", "--settings", settings_of[arm],
                        "--allowedTools", "Agent,Bash,Read,Edit,Write,Glob,Grep", "--output-format", "stream-json", "--verbose",
                        "--max-budget-usd", "1", "--", ask],
                       cwd=work, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=600)
    (folder / "stream.jsonl").write_text(r.stdout, encoding="utf-8")
    events = [json.loads(line) for line in r.stdout.splitlines() if line.startswith("{")]
    result = [e for e in events if e.get("type") == "result"]
    if not result or SUB not in result[-1].get("modelUsage", {}):
        print("FAILED", folder.name, list((result or [{}])[-1].get("modelUsage", {})), r.stderr[-200:], flush=True)
        return None
    use = result[-1]["modelUsage"][SUB]
    log = [p for p in Path.home().glob(f".claude/projects/*/{result[-1]['session_id']}/subagents/*.jsonl")]
    rows = [json.loads(line) for p in log for line in p.read_text(encoding="utf-8").splitlines()]
    steps = {m["message"]["id"] for m in rows if m.get("type") == "assistant" and m["message"].get("usage")}
    seen = any("token-diet is on for this subagent" in json.dumps(m) for m in rows)
    row = {"task": task, "arm": arm, "rep": rep, "agents": len(log), "requests": len(steps), "rules_seen": int(seen),
           "output_tokens": use["outputTokens"], "cache_read_tokens": use["cacheReadInputTokens"],
           "cache_creation_tokens": use["cacheCreationInputTokens"], "cost_usd": round(use["costUSD"], 6),
           "visible": passed("tests", work), "hidden": hidden_passed(hidden, work)}
    (folder / "row.json").write_text(json.dumps(row))
    return row


out.mkdir(parents=True, exist_ok=True)
settings_of = {a: settings(a) for a in ARMS}
jobs = [(t, a, r) for r in range(1, reps + 1) for t in TASKS for a in ARMS]
with ThreadPoolExecutor(9) as ex:
    rows = [r for r in ex.map(run, jobs) if r]
with open(out / "subagents.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
print(len(rows), "of", len(jobs), "runs")
