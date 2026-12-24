"""Write docs/EXAMPLES.md from results/plugin-trial.jsonl: both answers to every request, unedited."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load():
    return [json.loads(line) for line in (ROOT / "results/plugin-trial.jsonl").read_text(encoding="utf-8").splitlines()]


def totals(rows):
    """Change from plain Claude Code to token-diet in %, over all requests."""
    def total(part, key):
        return sum(len(r[key]) if key == "answer" else r[key] for r in part)
    return {k: round(100 * (total(rows[1::2], k) / total(rows[::2], k) - 1))
            for k in ("answer", "output_tokens", "seconds", "cost_usd")}


def page():
    rows = load()
    t = totals(rows)
    out = [f"""# 8 everyday requests, both answers

Claude Code with Claude Opus 5.6, first without and then with the plugins installed
the way you would install them. Nothing edited, nothing left out. Together: answers {-t['answer']}% shorter, {-t['output_tokens']}% fewer output tokens, \
{-t['seconds']}% less time, {-t['cost_usd']}% lower cost.
One run each is a demonstration, not a measurement; those are in [BENCHMARKS.md](BENCHMARKS.md).
We ran the token-diet side twice: after the first run we changed the sentence about language, and these are the answers of the second. We checked the
code of the bug fix and the refactoring with hidden tests: both versions pass. The read filter had nothing to do: Claude searched the
log and the JSON file with `grep` and Python instead of reading them.
"""]
    for a, b in zip(rows[::2], rows[1::2]):
        out.append(f"## {a['prompt']}\n")
        for r in (b, a):
            quote = "\n".join(("> " + line).rstrip() for line in r["answer"].splitlines())
            name = "With token-diet" if r is b else "Claude Code alone"
            body = f"{quote}\n"
            head = f"**{name}** ({len(r['answer']):,} characters, {r['seconds']:.0f} s, ${r['cost_usd']:.3f})"
            out.append(f"{head}\n\n{body}" if r is b else
                       f"<details>\n<summary>{head.replace('**', '')}</summary>\n\n{body}\n</details>\n")
    return "\n".join(out)


if __name__ == "__main__":
    (ROOT / "docs/EXAMPLES.md").write_text(page(), encoding="utf-8")
