#!/usr/bin/env python3
"""Does work go on as well from a handoff as from the whole conversation?

python run_fresh_start.py OUT_DIR [PAIRS] [MODEL] [--cleared]
One session does steps 1-6 of the 10-turn task. The same folder then goes through steps 7-10 twice: resumed (a fork of
the session) and fresh (a new session that gets only the handoff of fresh_start.py). Writes OUT_DIR/fresh-start.csv.
--cleared takes the folders of a finished OUT_DIR through steps 7-10 in a new session with nothing, as after a plain
/clear, and writes OUT_DIR/cleared.csv.
"""
import csv
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "token-diet/scripts/bench"
sys.path[:0] = [str(BENCH), str(ROOT / "token-diet/hooks")]
import fresh_start  # noqa: E402
import score  # noqa: E402

CLEARED = "--cleared" in sys.argv
sys.argv = [a for a in sys.argv if a != "--cleared"]
OUT, PAIRS = Path(sys.argv[1]).resolve(), int((sys.argv[2:] or [4])[0])
MODEL = (sys.argv[3:] or ["claude-opus-5-6"])[0]
STEPS = [ln.split(". ", 1)[1] for ln in (BENCH / "long/steps.txt").read_text(encoding="utf-8").splitlines() if ln.strip()]
STEPS[1] += " Not: README'yi en son isteyeceğim, içinde mutlaka \"Bakım: gönüllü\" satırı olsun."
STEPS[3] += " Bundan sonra ekleyeceğin her testin adı test_gorev_ ile başlasın."
STEPS[7] += " Testini de yaz."
RULES = ROOT / "bench-independent/rules/token-diet-r9.md"
CMD = ["claude", "-p", "--model", MODEL, "--effort", "medium", "--output-format", "json", "--setting-sources", "project",
       "--strict-mcp-config", "--disable-slash-commands", "--permission-mode", "acceptEdits",
       "--allowedTools", "Bash,Read,Edit,Write,Glob,Grep", "--append-system-prompt", RULES.read_text(encoding="utf-8")]
TOK = {"cache_read_tokens": "cache_read_input_tokens", "cache_creation_tokens": "cache_creation_input_tokens",
       "input_tokens": "input_tokens", "output_tokens": "output_tokens"}


def ask(work, text, *extra):
    r = subprocess.run([*CMD, *extra, "--", text], cwd=work, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=900)
    res = json.loads(r.stdout)
    assert not res.get("is_error"), str(res.get("result"))[:300]
    return res


def tests(work):
    return {n for f in work.glob("tests/*.py") for n in re.findall(r"def (test_\w+)", f.read_text(encoding="utf-8"))}


def passed(target, cwd):
    found = re.search(r"(\d+) passed", score.pytest_summary(str(target), str(cwd)))
    return int(found[1]) if found else 0


def steps_7_to_10(n, arm, folder, first):
    work, start = folder / "work", folder / "start"
    shutil.rmtree(work)
    shutil.copytree(start, work)
    old = tests(work)
    row = {"pair": n, "arm": arm, "model": MODEL, "requests": 0, **dict.fromkeys(TOK, 0)}
    extra = first
    for k, step in enumerate(STEPS[6:]):
        res = ask(work, step, *extra)
        extra = ["--resume", res["session_id"]]
        (folder / f"{arm}-{k + 7}.json").write_text(json.dumps(res, ensure_ascii=False))
        row["requests"] += res["num_turns"]
        for a, b in TOK.items():
            row[a] += res["usage"][b]
        if k == 1:
            new = tests(work) - old
            row["test_names"] = int(bool(new) and all(t.startswith("test_gorev_") for t in new))
    readme = work / "README.md"
    row["readme_line"] = int(readme.exists() and "Bakım: gönüllü" in readme.read_text(encoding="utf-8").replace("*", ""))
    row["visible"], row["hidden"] = passed("tests", work), passed(BENCH / "long/long_hidden.py", work)
    return row


def cleared(n):
    return [steps_7_to_10(n, "cleared", OUT / str(n), [])]


def pair(n):
    folder = OUT / str(n)
    if (folder / "rows.json").exists():
        return json.loads((folder / "rows.json").read_text())
    shutil.rmtree(folder, ignore_errors=True)
    work, start = folder / "work", folder / "start"
    shutil.copytree(BENCH / "long/project", work, ignore=shutil.ignore_patterns("__pycache__", "._*"))
    sid = None
    for step in STEPS[:6]:
        sid = ask(work, step.replace("{d}", str(work)), *(["--resume", sid] if sid else []))["session_id"]
    shutil.copytree(work, start)
    log = next(Path.home().glob(f".claude/projects/*/{sid}.jsonl"))
    turns, files, _ = fresh_start.conversation(log)
    note = folder / "handoff.json"
    note.write_text(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext":
                                                       fresh_start.handoff(log, turns, files, STEPS[6])}}))
    hook = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": f"cat '{note}'"}]}]}}
    rows = []
    for arm in ("resumed", "fresh") if n % 2 else ("fresh", "resumed"):
        first = ["--resume", sid, "--fork-session"] if arm == "resumed" else ["--settings", json.dumps(hook)]
        rows.append(steps_7_to_10(n, arm, folder, first))
    (folder / "rows.json").write_text(json.dumps(rows))
    return rows


OUT.mkdir(parents=True, exist_ok=True)
with ThreadPoolExecutor(4) as pool:
    rows = [row for rows in pool.map(cleared if CLEARED else pair, range(1, PAIRS + 1)) for row in rows]
with open(OUT / ("cleared.csv" if CLEARED else "fresh-start.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
print(len(rows), "of", (1 if CLEARED else 2) * PAIRS, "runs")
