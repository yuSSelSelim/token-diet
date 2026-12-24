#!/usr/bin/env python3
"""Test D: large-file tasks written by another model after the read filter was frozen.

python run_fresh.py TASKS_DIR OUT_DIR --proxy caveman-proxy --mcp caveman-mcp [--mode read|free] [--reps N]
"read" offers only the Read tool, like caveman's trim2-bench; "free" also allows Bash, Grep and Glob.
Writes OUT_DIR/MODE.csv, one row per run. Finished runs are kept, so a stopped run can be continued.
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from caveman_proxy import PROXY_CONFIG, start_proxy

ROOT = Path(__file__).resolve().parent.parent
CAVEMAN_RULES = ROOT / "bench-independent/rules/caveman.md"
ARMS = {"No rules": "none", "caveman proxy": "caveman", "caveman full": "caveman-full", "read filter": "filter",
        "token-diet r3.1 + read filter": "token-diet"}
TOOLS = {"read": "Read", "free": "Read,Grep,Glob,Bash"}


def same(got, want):
    return re.sub(r"\s+", " ", str(got)).strip().lower() == str(want).strip().lower()


def answer(text, expect):
    found = re.search(r"\{.*\}", text, re.S)
    try:
        got = json.loads(found.group()) if found else {}
    except ValueError:
        got = {}
    return [k for k, v in expect.items() if not same(got.get(k), v)]


def run(job):
    task, arm, rep = job
    d = out / a.mode / f"{task}-{ARMS[arm]}-{rep}"
    if (d / "row.json").exists():
        return json.loads((d / "row.json").read_text())
    shutil.rmtree(d, ignore_errors=True)
    spec = json.loads((a.tasks / task / "task.json").read_text(encoding="utf-8"))
    shutil.copytree(a.tasks / task / "files", d / ("work/files" if "files/" in spec["prompt"] else "work"))
    prompt = ("Use the Read tool on the files. " if a.mode == "read" else "") + spec["prompt"]
    try:
        r = subprocess.run([*command(arm), "--", prompt], cwd=d / "work", env=env(arm), capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=900)
        res = json.loads(r.stdout)
        assert not res.get("is_error"), str(res.get("result"))[:300]
    except Exception as e:
        print("FAILED", d.name, repr(e)[:300], flush=True)
        return None
    (d / "result.json").write_text(json.dumps(res, ensure_ascii=False))
    wrong, u = answer(res["result"], spec["expect"]), res["usage"]
    row = {"mode": a.mode, "task": task, "arm": arm, "rep": rep, "passed": int(not wrong), "wrong_fields": " ".join(wrong),
           "input_tokens": u["input_tokens"], "cache_write_tokens": u["cache_creation_input_tokens"],
           "cache_read_tokens": u["cache_read_input_tokens"], "output_tokens": u["output_tokens"],
           "num_turns": res["num_turns"], "cost_usd": round(res["total_cost_usd"], 6)}
    (d / "row.json").write_text(json.dumps(row))
    return row


def command(arm):
    tools = TOOLS[a.mode]
    cmd = ["claude", "-p", "--model", a.model, "--output-format", "json", "--setting-sources", "project", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence", "--tools", tools]
    if arm == "caveman full":
        cmd += ["--append-system-prompt-file", str(CAVEMAN_RULES)]
    if arm.startswith("caveman"):
        return [*cmd, "--mcp-config", str(home / "mcp.json"), "--allowedTools", tools + ",mcp__caveman__caveman_retrieve"]
    if arm.startswith("token-diet"):
        cmd += ["--append-system-prompt-file", str(a.rules.resolve())]
    if arm.endswith("read filter"):
        cmd += ["--settings", str(home / "settings.json")]
    return [*cmd, "--allowedTools", tools]


def env(arm):
    return {**os.environ, "ANTHROPIC_BASE_URL": f"http://{addr}/w/claude"} if arm.startswith("caveman") else dict(os.environ)


ap = argparse.ArgumentParser()
ap.add_argument("tasks", type=Path)
ap.add_argument("out", type=Path)
ap.add_argument("--proxy", required=True)
ap.add_argument("--mcp", required=True)
ap.add_argument("--mode", choices=TOOLS, default="read")
ap.add_argument("--model", default="claude-opus-5-6")
ap.add_argument("--reps", type=int, default=2)
ap.add_argument("--jobs", type=int, default=9)
ap.add_argument("--hook", type=Path, default=ROOT / "bench-independent/read_filter_v3.py")
ap.add_argument("--rules", type=Path, default=ROOT / "bench-independent/rules/token-diet-r3.1.md")
ap.add_argument("--arms", help="comma-separated subset: none,caveman,caveman-full,filter,token-diet")
a = ap.parse_args()
arms = [k for k, v in ARMS.items() if not a.arms or v in a.arms.split(",")]
a.tasks, out, home = a.tasks.resolve(), a.out.resolve(), Path(tempfile.mkdtemp())
proxy, addr = start_proxy(str(Path(a.proxy).resolve()), home / "cave", PROXY_CONFIG["caveman (skill+proxy)"])
try:
    (home / "mcp.json").write_text(json.dumps({"mcpServers": {"caveman": {
        "command": str(Path(a.mcp).resolve()), "args": [], "env": {"CAVEMAN_CCR_DB": str(home / "cave/ccr.db")}}}}))
    handler = {"hooks": [{"type": "command", "command": f"'{sys.executable}' -I '{a.hook.resolve()}'"}]}
    (home / "settings.json").write_text(json.dumps({"hooks": {
        "UserPromptSubmit": [handler], "PreToolUse": [{"matcher": "Write|Read", **handler}], "PostToolUse": [{"matcher": "Read|Bash", **handler}]}}))
    names = sorted(p.parent.name for p in a.tasks.glob("*/task.json"))
    jobs = [(t, arm, r) for r in range(1, a.reps + 1) for t in names for arm in arms]
    with ThreadPoolExecutor(a.jobs) as ex:
        # unmeasured: every arm has a prompt prefix of its own, so put each one in the cache first
        list(ex.map(lambda arm: subprocess.run([*command(arm), "--", "Reply with only OK."], cwd=home, env=env(arm),
                                               capture_output=True, stdin=subprocess.DEVNULL, timeout=300), arms))
        rows = [r for r in ex.map(run, jobs) if r]
finally:
    proxy.terminate()
    proxy.wait()
    shutil.rmtree(home, ignore_errors=True)
with open(out / f"{a.mode}.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
print(len(rows), "of", len(jobs), "runs done")
