#!/usr/bin/env python3
"""Render the Opus 5.6 tables from results/opus56-*.csv (stdlib only, deterministic)."""
import csv
import random
from pathlib import Path

RESULTS = Path(__file__).resolve().parent.parent / "results"


def load(name):
    with open(RESULTS / f"opus56-{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def means(rows, unit, arm, value):
    """{arm: {unit: mean value}}, keeping only units every arm has."""
    acc = {}
    for r in rows:
        acc.setdefault(r[arm], {}).setdefault(r[unit], []).append(float(r[value]))
    common = set.intersection(*(set(v) for v in acc.values()))
    return {a: {u: sum(v[u]) / len(v[u]) for u in sorted(common)} for a, v in acc.items()}


def change(m, a, b, n=10000):
    """Total of a vs total of b in %, with a paired bootstrap 95% interval over units."""
    units = sorted(m[a])
    rng = random.Random(56)

    def pct(us):
        return 100 * (sum(m[a][u] for u in us) / sum(m[b][u] for u in us) - 1)
    boot = sorted(pct(rng.choices(units, k=len(units))) for _ in range(n))
    return pct(units), boot[int(0.025 * n)], boot[int(0.975 * n)]


def fmt(c):
    p, lo, hi = (f"{x:+.0f}%".replace("-", "−").replace("+0%", "0%").replace("−0%", "0%") for x in c)
    return f"{p} ({lo} to {hi})"


def evals_table():
    rows, judge = load("evals"), load("judge")
    m = means([r for r in rows if r["set"] == "length"], "prompt", "arm", "output_tokens")
    out = ["| caveman's `evals/`, Opus 5.6 | Output tokens per answer | vs `Answer concisely.` (95% CI) | vs caveman (95% CI) "
           "| Fidelity checks passed | Blind judge: correct · complete · readable |", "|---|---:|---:|---:|---:|---:|"]
    for a, label in (("none", "No rules"), ("terse", "`Answer concisely.`"), ("caveman", "caveman skill"),
                     ("token-diet-r3.1", "token-diet r3.1"), ("token-diet-r4", "token-diet r4")):
        f = [int(r["passed"]) for r in rows if r["set"] == "fidelity" and r["arm"] == a]
        j = [r for r in judge if r["arm"] == a]
        s = " · ".join(f"{sum(int(r[k]) for r in j) / len(j):.1f}" for k in ("correct", "complete", "readable"))
        out.append(f"| {label} | {sum(m[a].values()) / len(m[a]):,.0f} | {'—' if a == 'terse' else fmt(change(m, a, 'terse'))} | "
                   f"{'—' if a == 'caveman' else fmt(change(m, a, 'caveman'))} | {sum(f)}/{len(f)} | {s} |")
    return "\n".join(out)


def trim2_table():
    rows = load("trim2")
    m = means(rows, "task", "arm", "cost_usd")
    out = ["| caveman's `trim2-bench`, 32 tasks, Opus 5.6 | Total cost | vs no rules (95% CI) | vs caveman proxy (95% CI) | Passed |",
           "|---|---:|---:|---:|---:|"]
    for a in ("none", "caveman proxy", "caveman full", "token-diet r3.1", "token-diet r4"):
        ok = [int(r["passed"]) for r in rows if r["arm"] == a]
        out.append(f"| {'No rules' if a == 'none' else a} | ${sum(m[a].values()):.2f} | "
                   f"{'—' if a == 'none' else fmt(change(m, a, 'none'))} | "
                   f"{'—' if a == 'caveman proxy' else fmt(change(m, a, 'caveman proxy'))} | {sum(ok)}/{len(ok)} |")
    return "\n".join(out)


def fresh_table():
    out = ["| 12 blind tasks, Opus 5.6 | Total cost | vs no rules (95% CI) | vs caveman proxy (95% CI) | Passed |", "|---|---:|---:|---:|---:|"]
    for mode, label in (("read", "Read tool only"), ("free", "all reading tools")):
        rows = [r for r in load("fresh") if r["mode"] == mode]
        m = means(rows, "task", "arm", "cost_usd")
        for a in ("No rules", "caveman proxy", "token-diet r3.1 + read filter"):
            ok = [int(r["passed"]) for r in rows if r["arm"] == a]
            out.append(f"| {label}: {a} | ${sum(m[a].values()):.2f} | {'—' if a == 'No rules' else fmt(change(m, a, 'No rules'))} | "
                       f"{'—' if a == 'caveman proxy' else fmt(change(m, a, 'caveman proxy'))} | {sum(ok)}/{len(ok)} |")
    return "\n".join(out)


FIVE = ("No rules", "caveman proxy", "read filter", "caveman full", "token-diet r3.1 + read filter")


def five_table(rows, title):
    """All arms ran side by side; like is compared with like: filter with proxy, product with product."""
    m = means(rows, "task", "arm", "cost_usd")
    out = [f"| {title} | Total cost | vs no rules (95% CI) | vs its caveman counterpart (95% CI) | Passed |", "|---|---:|---:|---:|---:|"]
    rival = {"read filter": "caveman proxy", "token-diet r3.1 + read filter": "caveman full"}
    for a in FIVE:
        ok = [int(r["passed"]) for r in rows if r["arm"] == a]
        out.append(f"| {a} | ${sum(m[a].values()):.2f} | {'—' if a == 'No rules' else fmt(change(m, a, 'No rules'))} | "
                   f"{fmt(change(m, a, rival[a])) if a in rival else '—'} | {sum(ok)}/{len(ok)} |")
    return "\n".join(out)


def v3_tables():
    blind = load("fresh-v3")
    return [five_table([r for r in blind if r["mode"] == "read"], "20 blind tasks, Read tool only"),
            five_table([r for r in blind if r["mode"] == "free"], "20 blind tasks, all reading tools")]


def v4_table():
    rows = load("fresh-v4")
    m = means(rows, "task", "arm", "cost_usd")
    out = ["| 12 blind tasks, Read tool only, API prices | Total cost | vs no rules (95% CI) | vs caveman full (95% CI) | Passed |",
           "|---|---:|---:|---:|---:|"]
    for a in ("No rules", "caveman full", "token-diet r8 + read filter v4"):
        ok = [int(r["passed"]) for r in rows if r["arm"] == a]
        out.append(f"| {a} | ${sum(m[a].values()):.2f} | {'—' if a == 'No rules' else fmt(change(m, a, 'No rules'))} | "
                   f"{'—' if a == 'caveman full' else fmt(change(m, a, 'caveman full'))} | {sum(ok)}/{len(ok)} |")
    return "\n".join(out)


def v4_big():
    """Test B with r8 + filter v4, cache writes priced like the recorded arms (1-hour cache, $8 per million tokens)."""
    price = {"provider_input_tokens": 4, "provider_cache_write_tokens": 8, "provider_cache_read_tokens": 0.2, "provider_output_tokens": 20}
    ours = [{**r, "cost_usd": sum(float(r[k]) * v for k, v in price.items()) / 1e6} for r in load("trim2-v4")]
    return means(load("trim2") + ours, "task", "arm", "cost_usd"), sum(int(r["passed"]) for r in ours)


def v4_big_table():
    m, passed = v4_big()
    a = "token-diet r8 + read filter v4"
    return "\n".join((
        "| caveman's 32 tasks, which we tuned the filter on | Total cost | vs no rules (95% CI) | vs caveman full (95% CI) "
        "| vs caveman proxy (95% CI) | Passed |", "|---|---:|---:|---:|---:|---:|",
        f"| {a} | ${sum(m[a].values()):.2f} | {fmt(change(m, a, 'none'))} | {fmt(change(m, a, 'caveman full'))} | "
        f"{fmt(change(m, a, 'caveman proxy'))} | {passed}/{len(m[a])} |"))


KIT = [("listtuple", "chat: list vs tuple"), ("gitmerge", "chat: git merge vs rebase"), ("redux", "chat: Redux vs Zustand"),
       ("tradebot", "code: fix 7 bugs"), ("debug", "code: debug"), ("refactor", "code: refactor"),
       ("long_session", "10-turn coding session")]
CONDS = ("No rules", "caveman (skill+proxy)", "caveman (shipped defaults)", "rules r3.1", "rules r4")
FULL = {"tradebot": (8, 7), "debug": (6, 5), "refactor": (4, 5), "long_session": (1, 8)}


def kit_ok(r):
    vis, hid = FULL[r["task"]]
    return int(r["visible"]) >= vis and int(r["hidden"]) == hid


def kit_table():
    rows = load("kit")
    head = " | ".join(c.replace("rules", "token-diet") if c.startswith("rules") else c for c in CONDS)
    out = [f"| Our kit, Opus 5.6: cost · reply tokens · score | {head} |", "|---|" + "---:|" * len(CONDS)]
    for task, label in KIT:
        cells = []
        for c in CONDS:
            g = [r for r in rows if r["task"] == task and r["condition"] == c]
            score = (f"{sum(map(kit_ok, g))}/{len(g)}" if task in FULL else f"{sum(int(r['keywords']) for r in g)}/{6 * len(g)}")
            cells.append(f"${sum(float(r['cost_usd']) for r in g) / len(g):.3f} · "
                         f"{sum(int(r['answer_tokens']) for r in g) / len(g):,.0f} · {score}")
        out.append(f"| {label} | " + " | ".join(cells) + " |")
    m = means(rows, "task", "condition", "cost_usd")
    out.append("| **All 7 tasks, cost vs no rules (95% CI)** | — | "
               + " | ".join(fmt(change(m, c, "No rules")) for c in CONDS[1:]) + " |")
    return "\n".join(out)


def pct(m, a, b, units=None):
    units = units or m[a]
    return round(100 * (sum(m[a][u] for u in units) / sum(m[b][u] for u in units) - 1))


def claims():
    """The README sentences that state these results, in README order."""
    ev, tr, kit = load("evals"), load("trim2"), load("kit")
    out = means([r for r in ev if r["set"] == "length"], "prompt", "arm", "output_tokens")
    full = means(load("judge"), "prompt", "arm", "complete")
    big = means(tr, "task", "arm", "cost_usd")
    cost = means(kit, "task", "condition", "cost_usd")
    blind = means(load("fresh-v4"), "task", "arm", "cost_usd")
    v4, tuned = "token-diet r8 + read filter v4", v4_big()[0]
    r3, none, cav = "rules r3.1", "No rules", "caveman (shipped defaults)"
    cheaper = sum(cost[r3][t] < cost[none][t] for t in cost[r3])
    return [
        f"On our 7 tasks token-diet cost {-pct(cost, r3, none)}% less than no rules and {-pct(cost, r3, cav)}% less than caveman",
        f"10-turn coding session −{-pct(cost, r3, none, ['long_session'])}% vs no rules, "
        f"−{-pct(cost, r3, cav, ['long_session'])}% vs caveman",
        f"cheaper than no rules on {cheaper} of 7 tasks",
        f"its proxy cut cost by {-pct(big, 'caveman proxy', 'none')}%, while token-diet cost "
        f"{pct(big, 'token-diet r3.1', 'none')}% more than no rules",
        f"cost {-pct(blind, v4, 'caveman full')}% less than full caveman",
        f"the {-pct(blind, v4, none)}% difference to no rules is within the noise",
        f"cost {-pct(tuned, v4, 'none')}% less than no rules, level with full caveman and "
        f"{pct(tuned, v4, 'caveman proxy')}% more than caveman's proxy alone",
        f"answers were {-pct(out, 'token-diet-r3.1', 'caveman')}% shorter than caveman's and "
        f"{-pct(out, 'token-diet-r3.1', 'none')}% shorter than no rules",
        "completeness " + ", ".join(f"{sum(full[a].values()) / len(full[a]):.1f} {n}" for a, n in (
            ("none", "with no rules"), ("caveman", "caveman"), ("token-diet-r3.1", "token-diet"))),
    ]


if __name__ == "__main__":
    print("\n\n".join((evals_table(), trim2_table(), fresh_table(), *v3_tables(), v4_table(), v4_big_table(), kit_table(), "\n".join(claims()))))
