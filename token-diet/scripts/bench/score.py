#!/usr/bin/env python3
"""Score benchmark runs.

Usage: python score.py [--chat-task listtuple|gitmerge|redux] RUN_DIR [RUN_DIR ...]

A RUN_DIR holds answer.md (the agent's user-facing reply). A code run also holds
the agent's copy of a project: tradebot/ (bug fixing), stats/ (debug) or
report.py (refactor). Chat runs are scored on the keywords of --chat-task.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# (marker file or folder inside a run dir, hidden tests for that project)
PROJECTS = [
    ("tradebot", os.path.join(HERE, "hidden_test.py")),
    ("stats", os.path.join(HERE, "extra", "debug_hidden.py")),
    ("report.py", os.path.join(HERE, "extra", "refactor_hidden.py")),
]
KEYWORDS = {
    "listtuple": [
        r"mutable|de[ğg]i[şs]tirilebilir",
        r"immutable|de[ğg]i[şs]tirilemez",
        r"hash|s[öo]zl[üu]k|dict|w[öo]rterbuch|schl[üu]ssel",
        r"bellek|memory|h[ıi]z|performans|speicher|schnell|performance",
        r"None",
        r"=\s*\[\]",
    ],
    "gitmerge": [
        r"ge[çc]mi[şs]|history|verlauf",
        r"do[ğg]rusal|linear",
        r"merge commit",
        r"[çc]ak[ıi][şs]ma|conflict|konflikt",
        r"payla[şs][ıi]l|public|shared|ortak|geteilt",
        r"force",
    ],
    "redux": [
        r"boilerplate|kal[ıi]p",
        r"bundle|boyut|hafif|k[üu][çc][üu]k|small|klein",
        r"devtools|debug",
        r"middleware|saga|thunk",
        r"zustand",
        r"[öo][ğg]renme|basit|kolay|simple|einfach",
    ],
}

try:
    import tiktoken

    _enc = tiktoken.get_encoding("o200k_base")
    count = lambda s: len(_enc.encode(s))  # noqa: E731
    UNIT = "answer_tokens"
except Exception:  # tiktoken missing or encoding unavailable
    count = lambda s: len(s.split())  # noqa: E731
    UNIT = "answer_words"


def pytest_summary(target, cwd):
    """Run pytest on `target` inside `cwd` and return its last summary line."""
    # -o addopts= ignores any pytest config's addopts (e.g. an extra -q that hides the summary).
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-o", "addopts=", "-p", "no:cacheprovider", target],
        cwd=cwd, capture_output=True, text=True,
    )
    lines = (r.stdout + r.stderr).strip().splitlines()
    summary = [ln for ln in lines if re.search(r"\b\d+ (passed|failed|error)", ln)]
    if summary:
        return summary[-1].strip("= ")
    return lines[-1] if lines else f"no output (exit {r.returncode})"


def score(run_dir, chat_task="listtuple"):
    answer = os.path.join(run_dir, "answer.md")
    text = ""
    if os.path.isfile(answer):
        with open(answer, encoding="utf-8") as f:
            text = f.read()
    row = [os.path.basename(os.path.normpath(run_dir)), f"{UNIT}={count(text)}"]
    for marker, hidden in PROJECTS:
        if os.path.exists(os.path.join(run_dir, marker)):
            row.append("visible=" + pytest_summary("tests", run_dir))
            row.append("hidden=" + pytest_summary(hidden, run_dir))
            if marker == "report.py":
                with open(os.path.join(run_dir, marker), encoding="utf-8") as f:
                    row.append(f"code_lines={sum(1 for ln in f if ln.strip())}")
            return " | ".join(row)
    kws = KEYWORDS[chat_task]
    hits = sum(bool(re.search(k, text, re.I)) for k in kws)
    row.append(f"keywords={hits}/{len(kws)}")
    return " | ".join(row)


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    chat_task = "listtuple"
    if argv[:1] == ["--chat-task"]:
        if len(argv) < 2 or argv[1] not in KEYWORDS:
            print(f"error: --chat-task must be one of {', '.join(KEYWORDS)}")
            return 2
        chat_task, argv = argv[1], argv[2:]
    if not argv:
        print(__doc__.strip())
        return 2
    for d in argv:
        if not os.path.isdir(d):
            print(f"{d} | error: not a directory")
            continue
        print(score(d, chat_task))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
