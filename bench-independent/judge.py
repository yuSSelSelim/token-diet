#!/usr/bin/env python3
"""Blind judge: Gemini (agy CLI) scores shuffled, unlabeled length answers. python judge.py CAVEMAN_CHECKOUT WORK_DIR"""
import csv
import json
import random
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

cave, work = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
results = Path(__file__).resolve().parent.parent / "results"
work.mkdir(parents=True, exist_ok=True)
questions = [q for q in (cave / "evals/prompts/en.txt").read_text(encoding="utf-8").splitlines() if q.strip()]
answers = {}
for line in (results / "opus56-evals-answers.jsonl").read_text(encoding="utf-8").splitlines():
    d = json.loads(line)
    if d["set"] == "length":
        answers.setdefault((d["prompt"], d["rep"]), {})[d["arm"]] = d["text"]
ASK = """You are grading answers to a developer's question. Do not run commands or open files.
Question: {q}

Score every answer from 1 to 10 on:
- correct: no false or misleading technical statement
- complete: covers what a working developer needs to act on or understand the answer
- readable: easy to follow on first read
Length by itself is neither good nor bad. Reply with ONLY a JSON object such as
{{"A": {{"correct": 9, "complete": 8, "readable": 9}}, ...}}

{body}"""


def one(key):
    i, rep = key
    arms = sorted(answers[key])
    random.Random(f"{i}-{rep}").shuffle(arms)
    dst = work / f"{i:02d}-{rep}.txt"
    if not dst.exists():
        body = "\n\n".join(f"=== Answer {chr(65 + n)} ===\n{answers[key][a]}" for n, a in enumerate(arms))
        r = subprocess.run(["agy", "-p", ASK.format(q=questions[i], body=body), "--model", "gemini-4-neon-high",
                            "--mode", "plan", "--output-format", "json"],
                           cwd=work, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
        res = json.loads(r.stdout) if r.stdout.startswith("{") else {}
        if res.get("status") != "SUCCESS":
            print("FAILED", key, (r.stdout + r.stderr)[-300:])
            return []
        dst.write_text(res["response"], encoding="utf-8")
    got = json.loads(re.search(r"\{.*\}", dst.read_text(encoding="utf-8"), re.S).group())
    return [{"prompt": i, "rep": rep, "arm": a, **{k: got[chr(65 + n)][k] for k in ("correct", "complete", "readable")}}
            for n, a in enumerate(arms)]


with ThreadPoolExecutor(6) as ex:
    rows = [r for g in ex.map(one, sorted(answers)) for r in g]
with open(results / "opus56-judge.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
print(len(rows), "scores")
