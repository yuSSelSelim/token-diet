#!/usr/bin/env python3
"""Turn raw run folders into results/opus56-*.csv: python collect.py CAVEMAN_CHECKOUT OUT_DIR"""
import csv
import json
import re
import sys
from pathlib import Path

cave, out = Path(sys.argv[1]), Path(sys.argv[2])
results = Path(__file__).resolve().parent.parent / "results"
sys.path.insert(0, str(cave / "evals"))
from score_fidelity import check  # noqa: E402

cases = json.loads((cave / "evals/prompts/fidelity.json").read_text(encoding="utf-8"))["cases"]


def write(name, rows):
    with open(results / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(name, len(rows))


rows, texts = [], []
for p in sorted((out / "a").glob("*-*.json")):
    d = json.loads(p.read_text(encoding="utf-8"))
    fails = check(d["text"], cases[d["prompt"]]["checks"]) if d["set"] == "fidelity" else []
    rows.append({"set": d["set"], "prompt": d["prompt"], "rep": d["rep"], "arm": d["arm"],
                 "output_tokens": d["usage"]["output_tokens"],
                 "passed": "" if d["set"] == "length" else int(not fails), "failed_checks": " ; ".join(fails)})
    texts.append({k: d[k] for k in ("set", "prompt", "rep", "arm", "text")})
write("opus56-evals.csv", rows)
(results / "opus56-evals-answers.jsonl").write_text(
    "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in texts), encoding="utf-8")

V1 = "token-diet r3.1 + read filter v1"
names = {"direct": "none", "caveman": "caveman proxy", "caveman_full": "caveman full",
         "token_diet": "token-diet r3.1", "token_diet_next": "token-diet r4", "token_diet_read": V1}
rows = []
for p in [p for run in ("b", "b-read", "b-read2") for p in sorted((out / run).glob("s*/claude-latest.json"))]:
    for r in json.loads(p.read_text(encoding="utf-8"))["results"]:
        rows.append({"task": r["task_id"], "category": r["category"], "arm": V1.replace("v1", "v2") if p.parts[-3] == "b-read2" else names[r["arm"]],
                     "passed": int(bool(r.get("passed"))),
                     **{k: r.get(k, 0) for k in ("provider_input_tokens", "provider_cache_write_tokens", "provider_cache_read_tokens",
                                                 "provider_output_tokens", "recovery_calls", "cost_usd")},
                     "failure": re.sub(r"\s+", " ", r.get("failure_reason") or "")[:300]})
write("opus56-trim2.csv", rows)
rows = [r for mode in ("read", "free") for r in csv.DictReader((out / f"d/{mode}.csv").read_text(encoding="utf-8").splitlines())]
write("opus56-fresh.csv", rows)
rows = [r for mode in ("read", "free") for r in csv.DictReader((out / f"e/{mode}.csv").read_text(encoding="utf-8").splitlines())]
write("opus56-fresh-v3.csv", rows)
(results / "opus56-kit.csv").write_bytes((out / "c/kit.csv").read_bytes().replace(b"\r\n", b"\n"))
