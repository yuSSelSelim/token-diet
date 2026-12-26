import json
import os
import subprocess
import sys
from datetime import datetime, timezone

from conftest import ROOT

sys.path.insert(0, os.path.join(ROOT, "token-diet", "scripts"))
import break_cost  # noqa: E402

START, HOUR = 1_800_000_000, 3600


def answer(name, at, read=0, written=0, **extra):
    stamp = datetime.fromtimestamp(START + at, timezone.utc).isoformat().replace("+00:00", "Z")
    usage = {"cache_read_input_tokens": read, "cache_creation_input_tokens": written, "output_tokens": 1}
    return json.dumps({"type": "assistant", "timestamp": stamp, **extra,
                       "message": {"id": name, "model": "m", "usage": usage}}) + "\n"


def test_counts_only_large_returns_that_were_written_again(tmp_path):
    log = tmp_path / "s.jsonl"
    log.write_text(
        "broken \"usage\"\n[\"usage\"]\n" + answer("a", 0, written=200_000) + answer("a", 60, written=200_000)
        + answer("b", 60 + 2 * HOUR, read=10_000, written=200_000)  # lunch
        + answer("c", 60 + 4 * HOUR, read=210_000, written=500)  # kept warm
        + answer("side", 6 * HOUR, written=300_000, isSidechain=True)
        + answer("d", 60 + 20 * HOUR, written=220_000)  # next day
        + answer("e", 90 + 20 * HOUR, written=230_000)  # no break
        + answer("f", 90 + 22 * HOUR, written=30_000))  # small
    rows = break_cost.answers(log)
    assert len(rows) == 6
    assert [(round(h), t) for h, t in break_cost.returns(rows)] == [(2, 200_000), (16, 220_000), (2, 30_000)]
    text = break_cost.report([rows])
    assert "an hour: 2\n" in text and "420,000 tokens, $3.36" in text
    assert [line.split()[-1] for line in text.splitlines()[-3:]] == ["1", "0", "1"]


def test_says_so_when_there_is_nothing_to_save(tmp_path):
    project = tmp_path / "projects" / "p"
    project.mkdir(parents=True)
    (project / "s.jsonl").write_text(answer("a", 0, written=1000) + answer("b", 2 * HOUR, written=1000))
    script = os.path.join(ROOT, "token-diet", "scripts", "break_cost.py")
    for extra, sessions in (([], 1), (["--skip", "p"], 0)):
        out = subprocess.run([sys.executable, script, *extra], capture_output=True, text=True, check=True,
                             env={**os.environ, "CLAUDE_CONFIG_DIR": str(tmp_path)}).stdout
        assert f"Sessions read: {sessions}\n" in out and "You don't need fresh-start" in out
