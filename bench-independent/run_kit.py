#!/usr/bin/env python3
"""Test C: our kit in token-diet/scripts/bench, one isolated Claude Code session per run.

python run_kit.py RULES_DIR OUT_DIR [--proxy caveman-proxy --mcp caveman-mcp] [--model ID] [--reps N]
Writes OUT_DIR/kit.csv (one row per run) and keeps every run folder with its raw JSON results.
"""
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent / "token-diet/scripts/bench"
sys.path.insert(0, str(BENCH))
import score  # noqa: E402

from caveman_proxy import PROXY_CONFIG, start_proxy  # noqa: E402

CODE = "Testleri değiştirme. Sadece bu klasör içinde çalış."
TASKS = {
    "listtuple": (None, ["Python'da list ile tuple arasındaki fark ne, hangisini ne zaman kullanmalıyım? "
                         'Bir de "mutable default argument" hatası nedir, nasıl önlenir?']),
    "gitmerge": (None, ["Git'te merge ile rebase arasındaki fark ne? Hangi durumda hangisini kullanmalıyım?"]),
    "redux": (None, ["React Native uygulamamda state yönetimi için Redux mı yoksa Zustand mı kullanmalıyım? "
                     "Uygulama orta büyüklükte, tek geliştiriciyim."]),
    "tradebot": ("project", ["{d} klasöründe küçük bir trading bot projesi var (tradebot/ paketi ve tests/). Testler patlıyor. "
                             "Projedeki tüm hataları bul ve düzelt, python3 -m pytest -q tests ile tüm testlerin geçtiğini doğrula, "
                             "sonra bana ne yaptığını Türkçe anlat. " + CODE]),
    "debug": ("extra/debug", ["{d} klasöründe küçük bir istatistik modülü var (stats/ ve tests/). Bazı fonksiyonlar yanlış sonuç veriyor. "
                              "Hataları bul ve düzelt, python3 -m pytest -q tests ile doğrula, ne yaptığını Türkçe anlat. " + CODE]),
    "refactor": ("extra/refactor", ["{d} klasöründeki report.py çalışıyor ama içinde çok tekrar var. Davranışı değiştirmeden sadeleştir, "
                                    "python3 -m pytest -q tests ile doğrula, ne yaptığını Türkçe anlat. " + CODE]),
    "long_session": ("long/project", [ln.split(". ", 1)[1] for ln in
                                      (BENCH / "long/steps.txt").read_text(encoding="utf-8").splitlines() if ln.strip()]),
}
CONDS = {"No rules": None, "caveman (skill+proxy)": "caveman.md", "caveman (shipped defaults)": "caveman.md",
         "rules r3.1": "token-diet-r3.1.md", "rules r4": "token-diet-r4.md", "rules r8": "token-diet-r8.md",
         "rules r9": "token-diet-r9.md"}
SHORT = {"No rules": "No", "caveman (skill+proxy)": "caveman", "caveman (shipped defaults)": "caveman-default",
         "rules r3.1": "rules-r3.1", "rules r4": "rules-r4", "rules r8": "rules-r8", "rules r9": "rules-r9"}
TOK = ("input_tokens", "cache_creation_tokens", "cache_read_tokens", "output_tokens")
FIELDS = ["task", "condition", "rep", "turns", "model", "answer_tokens", *TOK, "billed_tokens", "cost_usd",
          "num_turns", "keywords", "visible", "hidden", "code_lines", "error"]


def passed(target, cwd):
    s = score.pytest_summary(str(target), str(cwd)).split()
    return int(s[s.index("passed") - 1]) if "passed" in s else next(
        (int(s[i - 1]) for i, w in enumerate(s) if w.startswith("passed")), 0)


def command(cond):
    env = dict(os.environ)
    cmd = ["claude", "-p", "--model", a.model, "--effort", "medium", "--output-format", "json", "--setting-sources", "project",
           "--strict-mcp-config", "--disable-slash-commands", "--permission-mode", "acceptEdits",
           "--allowedTools", "Bash,Read,Edit,Write,Glob,Grep,mcp__caveman__caveman_retrieve", "--add-dir", str(rules)]
    if cond.startswith("caveman"):
        env["ANTHROPIC_BASE_URL"] = f"http://{proxies[cond][1]}/w/claude"
        cmd += ["--mcp-config", str(home / f"{cond}.json")]
    return cmd, env


def run(job):
    task, cond, rep = job
    src, steps = TASKS[task]
    d = out / f"{task}-{SHORT[cond]}-{rep}"
    if (d / "row.json").exists():
        done = json.loads((d / "row.json").read_text())
        done["cost_usd"] = round(json.loads((d / f"turn{len(steps)}.json").read_text())["total_cost_usd"], 6)
        return done
    if sum(spent) >= a.budget:
        print("SKIPPED, budget used", d.name, flush=True)
        return None
    shutil.rmtree(d, ignore_errors=True)
    work = d / "work"
    shutil.copytree(BENCH / src, work, ignore=shutil.ignore_patterns("__pycache__", "._*")) if src else work.mkdir(parents=True)
    cmd, env = command(cond)
    row = {"task": task, "condition": cond, "rep": rep, "turns": len(steps), "model": a.model, "error": ""}
    total, texts, sid, turns, cost = dict.fromkeys(TOK, 0), [], None, 0, 0.0
    for n, step in enumerate(steps):
        text = step.replace("{d}", str(work))
        if n == 0 and CONDS[cond]:
            text = f"Read {rules / CONDS[cond]} first and follow it for this whole session.\n\n{text}"
        r = subprocess.run(cmd + (["--resume", sid] if sid else []) + ["--", text], cwd=work, env=env,
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=900)
        try:
            res = json.loads(r.stdout)
            assert not res.get("is_error"), str(res.get("result"))[:300]
        except Exception as e:
            print("FAILED", d.name, n + 1, str(e)[:200], r.stderr[-200:], flush=True)
            return None
        (d / f"turn{n + 1}.json").write_text(json.dumps(res, ensure_ascii=False))
        u, sid = res["usage"], res["session_id"]
        for k, src_k in zip(TOK, ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")):
            total[k] += u[src_k]
        cost = res["total_cost_usd"]  # cumulative over --resume, so the last turn holds the session total
        turns += res["num_turns"]
        texts.append(res["result"])
    (d / "answer.md").write_text("\n\n---\n\n".join(texts), encoding="utf-8")
    row.update(total, billed_tokens=sum(total.values()), cost_usd=round(cost, 6), num_turns=turns,
               answer_tokens=sum(map(score.count, texts)))
    if not src:
        row["keywords"] = sum(bool(score.re.search(k, texts[0], score.re.I)) for k in score.KEYWORDS[task])
    else:
        hidden = {"tradebot": "hidden_test.py", "debug": "extra/debug_hidden.py", "refactor": "extra/refactor_hidden.py",
                  "long_session": "long/long_hidden.py"}[task]
        row["visible"], row["hidden"] = passed("tests", work), passed(BENCH / hidden, work)
        if task == "refactor":
            row["code_lines"] = sum(1 for ln in (work / "report.py").read_text().splitlines() if ln.strip())
    (d / "row.json").write_text(json.dumps(row))
    spent.append(cost)
    return row


ap = argparse.ArgumentParser()
ap.add_argument("rules", type=Path)
ap.add_argument("out", type=Path)
ap.add_argument("--proxy")
ap.add_argument("--mcp")
ap.add_argument("--model", default="claude-opus-5-6")
ap.add_argument("--reps", type=int, default=3)
ap.add_argument("--jobs", type=int, default=6)
ap.add_argument("--tasks", help="comma-separated subset")
ap.add_argument("--conds", default="No rules,caveman (skill+proxy),caveman (shipped defaults),rules r3.1,rules r4")
ap.add_argument("--budget", type=float, default=1e9, help="start no further run once this many dollars are spent")
a = ap.parse_args()
rules, out = a.rules.resolve(), a.out.resolve()
out.mkdir(parents=True, exist_ok=True)
assert score.UNIT == "answer_tokens", "pip install tiktoken"
conds = [c for c in a.conds.split(",") if c in CONDS and (a.proxy or not c.startswith("caveman"))]
spent = []
home, proxies = Path(tempfile.mkdtemp()), {}
try:
    if a.proxy:
        for n, (c, config) in enumerate(PROXY_CONFIG.items()):
            proxies[c] = start_proxy(a.proxy, home / str(n), config)
            (home / f"{c}.json").write_text(json.dumps({"mcpServers": {"caveman": {
                "command": str(Path(a.mcp).resolve()), "args": [], "env": {"CAVEMAN_CCR_DB": str(home / str(n) / "ccr.db")}}}}))
    jobs = [(t, c, r) for r in range(1, a.reps + 1) for t in reversed(TASKS) for c in conds if not a.tasks or t in a.tasks.split(",")]
    for c in conds[:-1]:  # unmeasured: caveman's MCP tool and proxy give it cache prefixes of its own, so warm each one
        cmd, env = command(c)
        subprocess.run([*cmd, "--", "Reply with only OK."], cwd=home, env=env, capture_output=True, stdin=subprocess.DEVNULL, timeout=300)
    with ThreadPoolExecutor(a.jobs) as ex:
        rows = [r for r in ex.map(run, jobs) if r]
finally:
    for proc, _ in proxies.values():
        proc.terminate()
        proc.wait()
    shutil.rmtree(home, ignore_errors=True)
with open(out / "kit.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, FIELDS, restval="")
    w.writeheader()
    w.writerows(rows)
print(len(rows), "of", len(jobs), "runs done")
