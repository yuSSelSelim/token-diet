#!/usr/bin/env python3
"""Test A: caveman's own eval prompts, called through caveman's own llm_run.run_claude.

python run_evals.py CAVEMAN_CHECKOUT RULES_DIR OUT_DIR [length_reps] [fidelity_reps]
RULES_DIR holds caveman.md, token-diet-r3.1.md, token-diet-r4.md. Finished calls are kept, so a stopped run resumes.
"""
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("CAVEMAN_EVAL_MODEL", "claude-opus-5-6")
cave, rules, out = (Path(p).resolve() for p in sys.argv[1:4])
reps = {"length": int((sys.argv[4:5] or [3])[0]), "fidelity": int((sys.argv[5:6] or [1])[0])}
sys.path.insert(0, str(cave / "evals"))
import llm_run  # noqa: E402

out.mkdir(parents=True, exist_ok=True)
terse = llm_run.TERSE_PREFIXES["en"]
arms = {"none": None, "terse": terse}
for name in ("caveman", "token-diet-r3.1", "token-diet-r4"):
    arms[name] = f"{terse}\n\n{(rules / f'{name}.md').read_text(encoding='utf-8')}"
prompts = {
    "length": [p for p in (cave / "evals/prompts/en.txt").read_text(encoding="utf-8").splitlines() if p.strip()],
    "fidelity": [c["prompt"] for c in json.loads((cave / "evals/prompts/fidelity.json").read_text(encoding="utf-8"))["cases"]],
}


def one(job):
    kind, i, rep, arm = job
    dst = out / f"{kind}-{i:02d}-{rep}-{arm}.json"
    if dst.exists():
        return
    try:
        text, usage = llm_run.run_claude(prompts[kind][i], cwd, sysfiles[arm])
    except Exception as e:  # reported at the end; re-running the script retries it
        print("FAILED", dst.name, str(e)[-300:], flush=True)
        return
    dst.write_text(json.dumps({"set": kind, "prompt": i, "rep": rep, "arm": arm, "text": text, "usage": usage},
                              ensure_ascii=False), encoding="utf-8")


with tempfile.TemporaryDirectory() as cwd, tempfile.TemporaryDirectory() as sysdir:
    sysfiles = {}
    for arm, body in arms.items():
        sysfiles[arm] = Path(sysdir) / f"{arm}.md" if body else None
        if body:
            sysfiles[arm].write_text(body, encoding="utf-8")
    jobs = [(k, i, r, a) for k in prompts for r in range(1, reps[k] + 1) for i in range(len(prompts[k])) for a in arms]
    with ThreadPoolExecutor(int(os.environ.get("JOBS", "8"))) as ex:
        list(ex.map(one, jobs))
print(len(list(out.glob("*-*.json"))), "of", len(jobs), "calls done")
