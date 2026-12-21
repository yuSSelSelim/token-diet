#!/usr/bin/env python3
"""Render README benchmark tables from the CSV files in results/."""
import csv
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(ROOT, "results", "benchmark.csv")
HEAD = {"Kuralsız": "No rules", "Chisle": "Chisle", "v5.1": "v5.1", "token-diet": "**token-diet**"}
CONDS = {"tr": ["Kuralsız", "Chisle", "v5.1", "token-diet"], "de": ["Kuralsız", "token-diet"]}
MODELS = {"tr": ("Haiku", "Sonnet", "Opus"), "de": ("Sonnet",)}
TASK = {"Sohbet": "chat", "Kod": "code"}
FINAL = "token-diet"


def load(path=CSV):
    with open(path, encoding="utf-8", newline="") as f:
        return {(r["dil"], r["model"], r["kosul"], r["gorev"]): r for r in csv.DictReader(f)}


def scenarios(lang):
    return [(m, t) for m in MODELS[lang] for t in TASK]


def table(field, lang, data=None, fmt=lambda v: f"{int(v):,}"):
    data = data or load()
    conds = CONDS[lang]
    out = ["| Model | Task | " + " | ".join(HEAD[c] for c in conds) + " |",
           "|---|---|" + "---:|" * len(conds)]
    for m, t in scenarios(lang):
        cells = [fmt(data[(lang, m, c, t)][field]) for c in conds]
        cells[-1] = f"**{cells[-1]}**"
        out.append(f"| {m} | {TASK[t]} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def tables():
    return {
        "tr-answer": table("cevap_token", "tr"),
        "tr-total": table("toplam_token", "tr"),
        "tr-calls": table("arac_cagrisi", "tr", fmt=str),
        "tr-quality": table("kalite", "tr", fmt=str),
        "de-answer": table("cevap_token", "de"),
        "de-total": table("toplam_token", "de"),
        "de-quality": table("kalite", "de", fmt=str),
    }


def stats(data=None):
    """Headline numbers quoted in the README."""
    data = data or load()
    ans = lambda lang, m, c, t: int(data[(lang, m, c, t)]["cevap_token"])  # noqa: E731
    cuts = [1 - ans(lang, m, FINAL, t) / ans(lang, m, "Kuralsız", t)
            for lang in CONDS for m, t in scenarios(lang)]
    vs_chisle = [1 - ans("tr", m, FINAL, t) / ans("tr", m, "Chisle", t) for m, t in scenarios("tr")]
    finals = [r for k, r in data.items() if k[2] == FINAL]
    return {
        "cut_min": round(min(cuts) * 100),
        "cut_max": round(max(cuts) * 100),
        "chisle_wins": sum(v > 0 for v in vs_chisle),
        "chisle_n": len(vs_chisle),
        "chisle_avg": round(sum(vs_chisle) / len(vs_chisle) * 100),
        "final_runs": len(finals),
        "final_full_quality": sum(r["kalite"] in ("6/6", "8/8 + 7/7") for r in finals),
    }


REPEATS = os.path.join(ROOT, "results", "repeats.csv")
R_TASKS = [("listtuple", "chat: list vs tuple"), ("gitmerge", "chat: git merge vs rebase"),
           ("redux", "chat: Redux vs Zustand"), ("debug", "code: debug (3 bugs)"),
           ("refactor", "code: refactor, keep behavior")]
FIRST = "rules r1"
SHIPPED = "rules r2"
EXP = "rules r1 (experiment)"
PREV = {"listtuple": FIRST, "gitmerge": FIRST, "redux": FIRST, "debug": EXP, "refactor": EXP}
VISIBLE = {"debug": 6, "refactor": 4}


def load_repeats(path=REPEATS):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _group(rows, task, cond):
    g = [r for r in rows if r["task"] == task and r["condition"] == cond]
    assert len(g) == 3, (task, cond, len(g))
    return g


def _mean(g, field):
    return sum(int(r[field]) for r in g) / len(g)


def _quality(g, task):
    if task in VISIBLE:
        ok = sum(int(r["visible"]) == VISIBLE[task] and int(r["hidden"]) == 5 for r in g)
        return f"{ok}/3 pass all tests"
    return f"{sum(int(r['keywords']) for r in g)}/18 concepts"


def repeats_table(rows=None):
    rows = rows or load_repeats()
    out = [f"| Task | **{SHIPPED}** | {FIRST} | Chisle | {SHIPPED} vs Chisle | {SHIPPED} quality | Chisle quality |",
           "|---|---:|---:|---:|---:|---|---|"]
    for task, label in R_TASKS:
        n, p, c = (_group(rows, task, k) for k in (SHIPPED, PREV[task], "Chisle"))
        mn, mp, mc = (_mean(g, "answer_tokens") for g in (n, p, c))
        star = "*" if PREV[task] == EXP else ""
        out.append(f"| {label} | **{mn:.0f}** | {mp:.0f}{star} | {mc:.0f} | {(mn / mc - 1) * 100:+.0f}% | "
                   f"{_quality(n, task)} | {_quality(c, task)} |")
    return "\n".join(out)


def repeats_stats(rows=None):
    rows = rows or load_repeats()
    chat = [t for t, _ in R_TASKS[:3]]

    def kw(cond):
        return sum(int(r["keywords"]) for r in rows if r["task"] in chat and r["condition"] == cond)

    def lines(cond):
        return round(_mean(_group(rows, "refactor", cond), "code_lines"), 1)

    wins = sum(_mean(_group(rows, t, SHIPPED), "answer_tokens") < _mean(_group(rows, t, "Chisle"), "answer_tokens")
               for t, _ in R_TASKS)
    return {
        "kw_new": kw(SHIPPED), "kw_old": kw(FIRST), "kw_chisle": kw("Chisle"), "kw_exp": kw(EXP),
        "lines_new": lines(SHIPPED), "lines_exp": lines(EXP), "lines_chisle": lines("Chisle"),
        "wins": wins, "tasks": len(R_TASKS), "runs": len(rows),
    }


LONG = os.path.join(ROOT, "results", "long-session.csv")


def long_stats(path=LONG):
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    out = {}
    for cond in ("No rules", SHIPPED):
        g = sorted((r for r in rows if r["condition"] == cond), key=lambda r: int(r["turn"]))
        assert [int(r["turn"]) for r in g] == list(range(1, 11)), cond
        out[cond] = {
            "answers": sum(int(r["answer_tokens"]) for r in g),
            "growth": int(g[-1]["context_tokens"]) - int(g[0]["context_tokens"]),
            "calls": sum(int(r["tool_calls"]) for r in g),
        }
    return out


VS_CAVEMAN = os.path.join(ROOT, "results", "vs-caveman.csv")
VC_CONDS = ("No rules", "caveman", "token-diet")
VC_TASKS = [
    ("listtuple", "chat: list vs tuple (×3)", 3),
    ("gitmerge", "chat: git merge vs rebase (×3)", 3),
    ("redux", "chat: Redux vs Zustand (×3)", 3),
    ("tradebot", "code: tradebot (7 bugs, ×3)", 3),
    ("debug", "code: debug (3 bugs, ×3)", 3),
    ("refactor", "code: refactor (×3)", 3),
    ("long_session", "long session (10 turns, ×1)", 1),
]
VC_CODE_TESTS = {"tradebot": (8, 7), "debug": (6, 5), "refactor": (4, 5)}


def load_vs_caveman(path=VS_CAVEMAN):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _vc_group(rows, task, cond, expected_n):
    g = [r for r in rows if r["task"] == task and r["condition"] == cond]
    assert len(g) == expected_n, (task, cond, len(g), expected_n)
    return g


def _vc_mean(g, field, cast=int):
    return sum(cast(r[field]) for r in g) / len(g)


def _vc_quality_cell(groups, task):
    if task in ("listtuple", "gitmerge", "redux"):
        parts = [f"{sum(int(r['keywords']) for r in groups[c])}/18" for c in VC_CONDS]
        return " · ".join(parts) + " concepts"
    if task == "refactor":
        parts = []
        for c in VC_CONDS:
            g = groups[c]
            ok = sum(int(r["visible"]) == 4 and int(r["hidden"]) == 5 for r in g)
            lines = _vc_mean(g, "code_lines")
            parts.append(f"{ok}/3 ({lines:.1f}L)")
        return " · ".join(parts)
    if task in VC_CODE_TESTS:
        vis, hid = VC_CODE_TESTS[task]
        parts = [
            f"{sum(int(r['visible']) == vis and int(r['hidden']) == hid for r in groups[c])}/3"
            for c in VC_CONDS
        ]
        return " · ".join(parts) + f" pass ({vis}+{hid} tests)"
    parts = [f"{groups[c][0]['hidden']}/8" for c in VC_CONDS]
    return " · ".join(parts) + " hidden checks"


def vs_caveman_tables(rows=None):
    rows = rows or load_vs_caveman()
    reply_lines = [
        "| Task | No rules | caveman (skill) | **token-diet** | vs caveman | "
        "Quality (No rules · caveman · token-diet) |",
        "|---|---:|---:|---:|---:|---|",
    ]
    cost_lines = [
        "| Task | No rules out | caveman out | **token-diet out** | No rules cost | "
        "caveman cost | **token-diet cost** | vs caveman | vs No rules |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for task, label, n in VC_TASKS:
        groups = {c: _vc_group(rows, task, c, n) for c in VC_CONDS}
        ans = {c: _vc_mean(groups[c], "answer_tokens") for c in VC_CONDS}
        out = {c: _vc_mean(groups[c], "output_tokens") for c in VC_CONDS}
        cost = {c: _vc_mean(groups[c], "cost_usd", float) for c in VC_CONDS}

        reply_vs_cv = round((ans["token-diet"] / ans["caveman"] - 1) * 100)
        cost_vs_cv = round((cost["token-diet"] / cost["caveman"] - 1) * 100)
        cost_vs_nr = round((cost["token-diet"] / cost["No rules"] - 1) * 100)

        reply_lines.append(
            f"| {label} | {ans['No rules']:,.0f} | {ans['caveman']:,.0f} | **{ans['token-diet']:,.0f}** | "
            f"{reply_vs_cv:+d}% | {_vc_quality_cell(groups, task)} |"
        )
        cost_lines.append(
            f"| {label} | {out['No rules']:,.0f} | {out['caveman']:,.0f} | **{out['token-diet']:,.0f}** | "
            f"${cost['No rules']:.4f} | ${cost['caveman']:.4f} | **${cost['token-diet']:.4f}** | "
            f"{cost_vs_cv:+d}% | {cost_vs_nr:+d}% |"
        )
    return {"reply": "\n".join(reply_lines), "cost": "\n".join(cost_lines)}


def vs_caveman_stats(rows=None):
    rows = rows or load_vs_caveman()
    reply_cuts_cv, reply_cuts_nr, cost_cuts_cv = [], [], []
    reply_wins_cv = 0
    cost_wins_cv = 0
    for task, _, n in VC_TASKS:
        g = {c: _vc_group(rows, task, c, n) for c in VC_CONDS}
        a_nr = _vc_mean(g["No rules"], "answer_tokens")
        a_cv = _vc_mean(g["caveman"], "answer_tokens")
        a_td = _vc_mean(g["token-diet"], "answer_tokens")
        c_cv = _vc_mean(g["caveman"], "cost_usd", float)
        c_td = _vc_mean(g["token-diet"], "cost_usd", float)
        reply_cuts_cv.append(round((1 - a_td / a_cv) * 100))
        reply_cuts_nr.append(round((1 - a_td / a_nr) * 100))
        cost_cuts_cv.append(round((1 - c_td / c_cv) * 100))
        if a_td < a_cv:
            reply_wins_cv += 1
        if c_td < c_cv:
            cost_wins_cv += 1

    chat_tasks = {"listtuple", "gitmerge", "redux"}
    kw = {
        c: sum(int(r["keywords"]) for r in rows if r["task"] in chat_tasks and r["condition"] == c)
        for c in VC_CONDS
    }
    redux_kw = {
        c: sum(int(r["keywords"]) for r in rows if r["task"] == "redux" and r["condition"] == c)
        for c in VC_CONDS
    }
    ref_lines = {
        c: round(_vc_mean(_vc_group(rows, "refactor", c, 3), "code_lines"), 1)
        for c in VC_CONDS
    }
    lg = {c: _vc_group(rows, "long_session", c, 1)[0] for c in VC_CONDS}
    lg_ans = {c: int(lg[c]["answer_tokens"]) for c in VC_CONDS}
    lg_out = {c: int(lg[c]["output_tokens"]) for c in VC_CONDS}
    lg_cost = {c: float(lg[c]["cost_usd"]) for c in VC_CONDS}
    return {
        "runs": len(rows),
        "tasks": len(VC_TASKS),
        "reply_wins_cv": reply_wins_cv,
        "cost_wins_cv": cost_wins_cv,
        "reply_cut_cv_min": min(reply_cuts_cv),
        "reply_cut_cv_max": max(reply_cuts_cv),
        "reply_cut_nr_min": min(reply_cuts_nr),
        "reply_cut_nr_max": max(reply_cuts_nr),
        "cost_cut_cv_min": min(cost_cuts_cv),
        "cost_cut_cv_max": max(cost_cuts_cv),
        "kw_nr": kw["No rules"],
        "kw_cv": kw["caveman"],
        "kw_td": kw["token-diet"],
        "redux_kw_td": redux_kw["token-diet"],
        "redux_kw_cv": redux_kw["caveman"],
        "ref_lines_nr": ref_lines["No rules"],
        "ref_lines_cv": ref_lines["caveman"],
        "ref_lines_td": ref_lines["token-diet"],
        "long_reply_cut_nr": round((1 - lg_ans["token-diet"] / lg_ans["No rules"]) * 100),
        "long_reply_cut_cv": round((1 - lg_ans["token-diet"] / lg_ans["caveman"]) * 100),
        "long_out_cut_nr": round((1 - lg_out["token-diet"] / lg_out["No rules"]) * 100),
        "long_out_cut_cv": round((1 - lg_out["token-diet"] / lg_out["caveman"]) * 100),
        "long_cost_nr": lg_cost["No rules"],
        "long_cost_cv": lg_cost["caveman"],
        "long_cost_td": lg_cost["token-diet"],
        "long_cost_cut_nr": round((1 - lg_cost["token-diet"] / lg_cost["No rules"]) * 100),
        "long_cost_cut_cv": round((1 - lg_cost["token-diet"] / lg_cost["caveman"]) * 100),
    }


HOOK_RUNS = os.path.join(ROOT, "results", "long-session-hooks-repeats.csv")


def hook_sessions(path=HOOK_RUNS):
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    sessions = {}
    for condition in ("base", "diet"):
        sessions[condition] = []
        for run in ("1", "2", "3"):
            turns = [r for r in rows if r["condition"] == condition and r["run"] == run]
            assert [int(r["turn"]) for r in turns] == list(range(1, 11))
            sessions[condition].append({
                "billed": sum(int(r["billed_tokens"]) for r in turns),
                "cost": sum(float(r["list_cost_usd"]) for r in turns),
                "growth": int(turns[-1]["context_tokens"]) - int(turns[0]["context_tokens"]),
                "hidden": int(turns[-1]["hidden_passed"]),
                "rewrites": sum(int(r["rewrites"]) for r in turns),
                "blocked": sum(int(r["rewrite_denials"]) for r in turns),
                "truncated": sum(int(r["truncated_results"]) for r in turns),
            })
    return sessions


def hook_table():
    sessions = hook_sessions()
    out = ["| Three runs per condition | No rules | token-diet + hook | Change |", "|---|---:|---:|---:|"]
    for label, field, fmt in [
        ("Mean billed tokens", "billed", ",.0f"),
        ("Mean estimated list cost (USD)", "cost", ".4f"),
        ("Mean context growth", "growth", ",.0f"),
    ]:
        base, diet = (sum(s[field] for s in runs) / len(runs) for runs in sessions.values())
        out.append(f"| {label} | {base:{fmt}} | {diet:{fmt}} | {(diet / base - 1):+.1%} |")
    for label, field in [
        ("Hidden checks passed", "hidden"),
        ("Hook rewrites", "rewrites"),
        ("Rewrites denied", "blocked"),
        ("Outputs truncated by the hook", "truncated"),
    ]:
        base, diet = (sum(s[field] for s in runs) for runs in sessions.values())
        out.append(f"| {label} | {base} | {diet} | — |")
    return "\n".join(out)


R3 = os.path.join(ROOT, "results", "r3.csv")
R3_CONDS = ("No rules", "rules r2", "rules r3.1")
R3_RAW = {"No rules": "No rules", "rules r2": "r2", "rules r3.1": "rules r3.1"}
R3_TASKS = [("listtuple", "chat: list vs tuple"), ("gitmerge", "chat: git merge vs rebase"),
            ("redux", "chat: Redux vs Context"), ("tradebot", "code: fix 7 bugs"),
            ("debug", "code: debug"), ("refactor", "code: refactor"),
            ("long_session", "10-turn coding session")]
R3_TESTS = {"tradebot": (8, 7), "debug": (6, 5), "refactor": (4, 5), "long_session": (0, 8)}
# One price set for every row ($ per million tokens, Claude Code 1-hour cache tier), so runs billed
# through the API (5-minute cache tier, marked billing=api) compare fairly with subscription runs.
R3_PRICE = {"input_tokens": 2.0, "cache_creation_tokens": 4.0, "cache_read_tokens": 0.10, "output_tokens": 10.0}


def load_r3(path=R3):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def r3_cost(row):
    return sum(int(row[k]) * v for k, v in R3_PRICE.items()) / 1e6


def _r3(rows, task, cond):
    g = [r for r in rows if r["task"] == task and r["condition"] == R3_RAW[cond]]
    assert len(g) == 3, f"{task}/{cond}: expected 3 runs, got {len(g)}"
    return g


def _r3_score(g, task):
    if task in R3_TESTS:
        vis, hid = R3_TESTS[task]
        ok = sum((not vis or int(r["visible"]) == vis) and int(r["hidden"]) == hid for r in g)
        cell = f"{ok}/3 pass"
        if task == "refactor":
            cell += f", {sum(int(r['code_lines']) for r in g) / 3:.1f} lines"
        return cell
    return f"{sum(int(r['keywords']) for r in g)}/18"


def r3_table(rows=None):
    rows = rows or load_r3()
    out = ["| Task | Condition | Billed tokens | Cost | Reply tokens | Score |", "|---|---|---:|---:|---:|---|"]
    for task, label in R3_TASKS:
        for cond in R3_CONDS:
            g = _r3(rows, task, cond)
            name = f"**{cond}**" if cond == "rules r3.1" else cond
            out.append(f"| {label} | {name} | {sum(int(r['billed_tokens']) for r in g) / 3:,.0f} | "
                       f"${sum(map(r3_cost, g)) / 3:.4f} | {sum(int(r['answer_tokens']) for r in g) / 3:,.0f} | "
                       f"{_r3_score(g, task)} |")
    return "\n".join(out)


def r3_stats(rows=None):
    rows = rows or load_r3()
    cost = {(t, c): sum(map(r3_cost, _r3(rows, t, c))) / 3 for t, _ in R3_TASKS for c in R3_CONDS}
    reply = {(t, c): sum(int(r["answer_tokens"]) for r in _r3(rows, t, c)) / 3 for t, _ in R3_TASKS for c in R3_CONDS}
    short = [t for t, _ in R3_TASKS if t != "long_session"]
    chat = ("listtuple", "gitmerge", "redux")
    kw = {c: sum(int(r["keywords"]) for t in chat for r in _r3(rows, t, c)) for c in R3_CONDS}
    return {
        "long_vs_none": round(100 * (1 - cost["long_session", "rules r3.1"] / cost["long_session", "No rules"])),
        "long_vs_r2": round(100 * (1 - cost["long_session", "rules r3.1"] / cost["long_session", "rules r2"])),
        "short_cheaper": sum(cost[t, "rules r3.1"] <= cost[t, "No rules"] for t in short),
        "short_total": len(short),
        "short_worst": round(100 * max(cost[t, "rules r3.1"] / cost[t, "No rules"] - 1 for t in short)),
        "reply_min": round(100 * min(1 - reply[t, "rules r3.1"] / reply[t, "No rules"] for t, _ in R3_TASKS)),
        "reply_max": round(100 * max(1 - reply[t, "rules r3.1"] / reply[t, "No rules"] for t, _ in R3_TASKS)),
        "kw": kw,
        "runs": len(rows),
    }


I18N = os.path.join(ROOT, "results", "i18n.csv")
I18N_LANGS = [("ar", "Arabic"), ("ru", "Russian"), ("zh", "Chinese"), ("es", "Spanish"), ("hi", "Hindi")]


def load_i18n(path=I18N):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _i18n(rows, lang, task, cond):
    g = [r for r in rows if r["lang"] == lang and r["task"] == task and r["condition"] == cond]
    assert len(g) == 3, f"{lang}/{task}/{cond}: expected 3 runs, got {len(g)}"
    return g


def _i18n_cell(rows, lang, task):
    a, b = (_i18n(rows, lang, task, c) for c in ("No rules", "rules r3.1"))
    ra, rb = (sum(int(r["answer_tokens"]) for r in g) / 3 for g in (a, b))
    ca, cb = (sum(map(r3_cost, g)) / 3 for g in (a, b))
    if task == "listtuple":
        q = f"{sum(int(r['judge_concepts']) for r in a)}/18 · {sum(int(r['judge_concepts']) for r in b)}/18"
    else:
        q = " · ".join(f"{sum(int(r['visible']) == 8 and int(r['hidden']) == 7 for r in g)}/3" for g in (a, b))
    return f"{ra:,.0f} → **{rb:,.0f}** ({rb / ra - 1:+.0%}) | {cb / ca - 1:+.0%} | {q}"


def i18n_table(rows=None):
    rows = rows or load_i18n()
    out = ["| Language | Chat reply tokens | Chat cost | Chat concepts | Code reply tokens | Code cost | Code tests |",
           "|---|---:|---:|---|---:|---:|---|"]
    for lang, name in I18N_LANGS:
        out.append(f"| {name} | {_i18n_cell(rows, lang, 'listtuple')} | {_i18n_cell(rows, lang, 'tradebot')} |")
    return "\n".join(out)


def i18n_stats(rows=None):
    rows = rows or load_i18n()
    def cut(task):
        return [1 - sum(int(r["answer_tokens"]) for r in _i18n(rows, lang, task, "rules r3.1"))
                / sum(int(r["answer_tokens"]) for r in _i18n(rows, lang, task, "No rules")) for lang, _ in I18N_LANGS]
    chat, code = cut("listtuple"), cut("tradebot")
    return {"chat_min": round(100 * min(chat)), "chat_max": round(100 * max(chat)),
            "code_min": round(100 * min(code)), "code_max": round(100 * max(code)),
            "lang_ok": sum(int(r["lang_ok"]) for r in rows), "runs": len(rows),
            "concepts": sum(int(r["judge_concepts"]) for r in rows
                            if r["task"] == "listtuple" and r["condition"] == "rules r3.1")}


MODELS_CSV = os.path.join(ROOT, "results", "models.csv")
# 1-hour cache tier, $ per million tokens; checked against the recorded bill in tests (5-minute tier rows).
MODEL_PRICE = {
    "claude-haiku-5-5": {"input_tokens": 0.10, "cache_creation_tokens": 0.20,
                         "cache_read_tokens": 0.01, "output_tokens": 0.50},
    "claude-opus-5-5": {"input_tokens": 4.0, "cache_creation_tokens": 8.0,
                        "cache_read_tokens": 0.20, "output_tokens": 20.0},
    "claude-fable-5-2": {"input_tokens": 8.0, "cache_creation_tokens": 16.0,
                         "cache_read_tokens": 0.20, "output_tokens": 40.0},
}
MODEL_NAMES = [("claude-haiku-5-5", "Haiku 5.5"), ("claude-opus-5-5", "Opus 5.5"), ("claude-fable-5-2", "Fable 5.2")]


def load_models(path=MODELS_CSV):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def model_cost(row):
    return sum(int(row[k]) * v for k, v in MODEL_PRICE[row["model"]].items()) / 1e6


def _mg(rows, model, task, cond):
    g = [r for r in rows if r["model"] == model and r["task"] == task and r["condition"] == cond]
    assert len(g) == 3, f"{model}/{task}/{cond}: expected 3 runs, got {len(g)}"
    return g


def models_table(rows=None):
    rows = rows or load_models()
    out = ["| Model | Task | Reply tokens | Cost | Score (no rules · rules r3.1) |", "|---|---|---:|---:|---|"]
    for model, name in MODEL_NAMES:
        for task, label in R3_TASKS:
            a, b = (_mg(rows, model, task, c) for c in ("No rules", "rules r3.1"))
            ra, rb = (sum(int(r["answer_tokens"]) for r in g) / 3 for g in (a, b))
            ca, cb = (sum(map(model_cost, g)) / 3 for g in (a, b))
            out.append(f"| {name} | {label} | {ra:,.0f} → **{rb:,.0f}** ({rb / ra - 1:+.0%}) | "
                       f"${ca:.4f} → **${cb:.4f}** ({cb / ca - 1:+.0%}) | "
                       f"{_r3_score(a, task)} · {_r3_score(b, task)} |")
    return "\n".join(out)


def models_stats(rows=None):
    rows = rows or load_models()
    out = {}
    for model, _ in MODEL_NAMES:
        cost = {(t, c): sum(map(model_cost, _mg(rows, model, t, c))) / 3
                for t, _ in R3_TASKS for c in ("No rules", "rules r3.1")}
        short = [t for t, _ in R3_TASKS if t != "long_session"]
        out[model] = {"long": round(100 * (1 - cost["long_session", "rules r3.1"] / cost["long_session", "No rules"])),
                      "cheaper": sum(cost[t, "rules r3.1"] <= cost[t, "No rules"] for t, _ in R3_TASKS),
                      "short_cheaper": sum(cost[t, "rules r3.1"] <= cost[t, "No rules"] for t in short)}
    return out


PROXY = os.path.join(ROOT, "results", "vs-caveman-proxy.csv")
PROXY_CONDS = ("No rules", "caveman (skill+proxy)", "token-diet (skill+hooks)")
PROXY_TASKS = [t for t in R3_TASKS if t[0] in ("tradebot", "debug", "refactor", "long_session")]


def load_proxy(path=PROXY):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _pg(rows, task, cond):
    g = [r for r in rows if r["task"] == task and r["condition"] == cond]
    assert len(g) == 3, f"{task}/{cond}: expected 3 runs, got {len(g)}"
    return g


def proxy_table(rows=None):
    rows = rows or load_proxy()
    out = ["| Task | Condition | Billed tokens | Cost | Reply tokens | Score |", "|---|---|---:|---:|---:|---|"]
    for task, label in PROXY_TASKS:
        for cond in PROXY_CONDS:
            g = _pg(rows, task, cond)
            name = f"**{cond}**" if cond.startswith("token-diet") else cond
            out.append(f"| {label} | {name} | {sum(int(r['billed_tokens']) for r in g) / 3:,.0f} | "
                       f"${sum(map(r3_cost, g)) / 3:.4f} | {sum(int(r['answer_tokens']) for r in g) / 3:,.0f} | "
                       f"{_r3_score(g, task)} |")
    return "\n".join(out)


def proxy_stats(rows=None):
    rows = rows or load_proxy()
    cost = {(t, c): sum(map(r3_cost, _pg(rows, t, c))) / 3 for t, _ in PROXY_TASKS for c in PROXY_CONDS}
    cav, diet, none = PROXY_CONDS[1], PROXY_CONDS[2], PROXY_CONDS[0]
    return {"diet_vs_none": round(100 * (1 - cost["long_session", diet] / cost["long_session", none])),
            "cav_vs_none": round(100 * (1 - cost["long_session", cav] / cost["long_session", none])),
            "diet_vs_cav": round(100 * (1 - cost["long_session", diet] / cost["long_session", cav])),
            "wins": sum(cost[t, diet] < cost[t, cav] for t, _ in PROXY_TASKS)}


def hero_table(rows=None):
    rows = rows or load_proxy()
    g = {c: _pg(rows, "long_session", c) for c in PROXY_CONDS}
    cost = {c: sum(map(r3_cost, v)) / 3 for c, v in g.items()}
    base = cost["No rules"]

    def cells(fn):
        a, b, c = (fn(c) for c in PROXY_CONDS)
        return f"| {a} | {b} | **{c}** |"
    return "\n".join([
        "| 10-turn coding session, Sonnet 5.5, 3 runs each | No rules | caveman (skill+proxy) | **token-diet** |",
        "|---|---:|---:|---:|",
        "| Cost per session " + cells(lambda c: f"${cost[c]:.4f}"),
        "| vs no rules " + cells(lambda c: "—" if c == "No rules" else f"−{round(100 * (1 - cost[c] / base))}%"),
        "| Reply tokens " + cells(lambda c: f"{sum(int(r['answer_tokens']) for r in g[c]) / 3:,.0f}"),
        "| Hidden checks passed " + cells(lambda c: f"{sum(int(r['hidden']) for r in g[c])}/24"),
    ])


if __name__ == "__main__":
    for name, t in tables().items():
        print(f"<!-- {name} -->\n{t}\n")
    print(stats())
    print(repeats_table())
    print(hook_table())
    print(r3_table())
    print(r3_stats())
    print(i18n_table())
    print(i18n_stats())
    print(models_table())
    print(models_stats())
    print(proxy_table())
    print(proxy_stats())
    for t in vs_caveman_tables().values():
        print(t)


def models_line(s=None):
    s = s or models_stats()
    o, f, h = s["claude-opus-5-5"], s["claude-fable-5-2"], s["claude-haiku-5-5"]
    return (f"Opus 5.5: cheaper on {o['cheaper']} of 7 tasks, 10-turn session −{o['long']}% cost. "
            f"Fable 5.2: cheaper on {f['cheaper']} of 7, session −{f['long']}%. "
            f"Haiku 5.5: replies shorter on every task but cost about the same "
            f"(session −{h['long']}%, cheaper on {h['cheaper']} of 7)")
