#!/usr/bin/env python3
"""Seventh round, stage 1: a new rule vs r9 on new Turkish questions, judged blind by Gemini (agy CLI).

python run_concepts.py OUT_DIR NEW_RULE [EARLIER_OUT_DIR], e.g. out/r11 r11 out/r10. The questions of an earlier run are not reused.

Finished calls are kept, so a stopped run resumes. Claude runs on the logged-in subscription.
"""
import csv
import json
import os
import random
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEW = sys.argv[2]
ARMS = ("r9", NEW)
MARKS = ("correct", "complete", "readable")
out = Path(sys.argv[1]).resolve()
cwd = out / "empty"
cwd.mkdir(parents=True, exist_ok=True)
env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC_"))}
ASK = re.search(r'ASK = """(.*?)"""', (HERE / "judge.py").read_text(encoding="utf-8"), re.S)[1]
WRITE = """Write 10 questions in natural Turkish that a working developer might ask an assistant in chat: a mix of "explain X",
"why does X happen", "difference between X and Y" and "when should I use X". One short sentence each, on varied topics
(languages, databases, networking, operating systems, security, testing, cloud, mobile, frontend, version control).
Do not run commands or open files. Reply with ONLY a JSON array of 10 strings."""


def gemini(name, prompt):
    dst = out / f"{name}.txt"
    if not dst.exists():
        r = subprocess.run(["agy", "-p", prompt, "--model", "gemini-4-neon-high", "--mode", "plan", "--output-format", "json"],
                           cwd=cwd, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
        res = json.loads(r.stdout) if r.stdout.startswith("{") else {}
        if res.get("status") != "SUCCESS":
            raise RuntimeError(f"{name}: {(r.stdout + r.stderr)[-300:]}")
        dst.write_text(res["response"], encoding="utf-8")
    return dst.read_text(encoding="utf-8")


def answer(job):
    i, arm = job
    dst = out / f"a-{arm}-{i}.json"
    if not dst.exists():
        rules = (HERE / f"rules/token-diet-{arm}.md").read_text(encoding="utf-8").split("---\n", 2)[-1]
        r = subprocess.run(["claude", "-p", "--model", "claude-opus-5-6", "--effort", "medium", "--setting-sources", "project",
                            "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence", "--tools", "",
                            "--output-format", "json", "--append-system-prompt", rules, "--", questions[i]],
                           cwd=cwd, env=env, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
        res = json.loads(r.stdout)
        assert not res.get("is_error"), str(res.get("result"))[:300]
        dst.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return json.loads(dst.read_text(encoding="utf-8"))


def vote(job):
    i, n = job
    arms = list(ARMS)
    random.Random(f"{i}-{NEW}").shuffle(arms)
    if n == 2:
        arms.reverse()  # each arm is read first once
    body = "\n\n".join(f"=== Answer {chr(65 + k)} ===\n{answers[i, a]['result']}" for k, a in enumerate(arms))
    got = json.loads(re.search(r"\{.*\}", gemini(f"j-{i}-{n}", ASK.format(q=questions[i], body=body)), re.S)[0])
    return [{"round": NEW, "prompt": i, "vote": n, "arm": a, **{m: got[chr(65 + k)][m] for m in MARKS}} for k, a in enumerate(arms)]


if sys.argv[3:]:
    WRITE += "\nDo not reuse the topics of these:\n" + (Path(sys.argv[3]) / "questions.txt").read_text(encoding="utf-8")
questions = json.loads(re.search(r"\[.*\]", gemini("questions", WRITE), re.S)[0])
assert len(questions) == 10
print(*questions, sep="\n", flush=True)
jobs = [(i, a) for i in range(10) for a in ARMS]
with ThreadPoolExecutor(2) as ex:  # the first call of each arm writes its cache
    list(ex.map(answer, jobs[:2]))
with ThreadPoolExecutor(6) as ex:
    answers = dict(zip(jobs, ex.map(answer, jobs)))
    rows = [r for g in ex.map(vote, [(i, n) for i in range(10) for n in (1, 2)]) for r in g]
with open(out / "concepts.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
for a in ARMS:
    mine = [r for r in rows if r["arm"] == a]
    print(a, "output tokens", sum(answers[i, a]["usage"]["output_tokens"] for i in range(10)) / 10,
          {m: sum(r[m] for r in mine) / len(mine) for m in MARKS})
for m in MARKS:
    diff = [sum(r[m] * (1 if r["arm"] == NEW else -1) for r in rows if r["prompt"] == i) / 2 for i in range(10)]
    rng = random.Random(5)
    boot = sorted(sum(rng.choices(diff, k=10)) / 10 for _ in range(10000))
    print(f"{NEW} - r9 {m}: {sum(diff) / 10:+.2f} ({boot[250]:+.2f} to {boot[9750]:+.2f})")
print(f"Claude list price ${sum(a['total_cost_usd'] for a in answers.values()):.2f}")
