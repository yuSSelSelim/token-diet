import csv
import os
import re
import zipfile

import build_skill
import make_tables
import report as opus56
from conftest import ROOT


def readme():
    """The README and the pages its details moved to."""
    text = []
    for name in ("README.md", "docs/BENCHMARKS.md", "docs/HOOKS.md"):
        with open(os.path.join(ROOT, name), encoding="utf-8") as f:
            text.append(f.read())
    return "\n".join(text)


def test_readme_tables_match_csv():
    text = readme()
    for name, table in make_tables.tables().items():
        assert table in text, f"README {name} table is out of date: run scripts/make_tables.py"


def test_csv_is_complete():
    data = make_tables.load()
    assert len(data) == 40
    for lang, conds in make_tables.CONDS.items():
        for m, t in make_tables.scenarios(lang):
            for c in conds:
                r = data[(lang, m, c, t)]
                assert int(r["toplam_token"]) > 0 and int(r["cevap_token"]) > 0 and int(r["arac_cagrisi"]) > 0


def test_readme_claims_match_csv():
    s = make_tables.stats()
    text = readme()
    assert f"Answers {s['cut_min']}–{s['cut_max']}% shorter than no rules" in text
    assert f"in {s['chisle_wins']} of {s['chisle_n']} scenarios, {s['chisle_avg']}% shorter on average" in text
    assert f"{s['final_full_quality']}/{s['final_runs']} token-diet runs at full quality" in text
    assert s["final_full_quality"] == s["final_runs"]
    data = make_tables.load()
    assert all(r["kalite"] == "8/8 + 7/7" for k, r in data.items() if k[3] == "Kod")
    assert "every code run passed 8/8 visible + 7/7 hidden" in text
    assert f"{len(data)} runs, one fresh agent per run" in text


def test_readme_noise_example_matches_csv():
    data = make_tables.load()
    a = data[("tr", "Sonnet", "v5.1", "Sohbet")]["cevap_token"]
    b = data[("tr", "Sonnet", "token-diet", "Sohbet")]["cevap_token"]
    assert f"Sonnet chat: {a} with v5.1, {b} with token-diet" in readme()


def test_german_totals_claim():
    data = make_tables.load()
    for t in make_tables.TASK:
        base = int(data[("de", "Sonnet", "Kuralsız", t)]["toplam_token"])
        diet = int(data[("de", "Sonnet", "token-diet", t)]["toplam_token"])
        assert abs(diet / base - 1) <= 0.002
    assert "within 0.2%" in readme()


def test_relative_links_exist():
    for page in ("README.md", "docs/BENCHMARKS.md", "docs/HOOKS.md", "docs/EXAMPLES.md"):
        with open(os.path.join(ROOT, page), encoding="utf-8") as f:
            links = re.findall(r"\]\((?!https?:|#)([^)#\s]+)(?:#[^)]*)?\)", f.read())
        for link in links:
            if not link.startswith("../../"):  # GitHub pages such as releases and issues
                assert os.path.exists(os.path.join(ROOT, os.path.dirname(page), link)), (page, link)


def test_build_produces_valid_skill_zip(tmp_path):
    out = build_skill.build(str(tmp_path))
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        assert z.testzip() is None
    assert "token-diet/SKILL.md" in names
    assert "token-diet/hooks/tool_output.py" in names
    assert "token-diet/scripts/count_tokens.py" in names
    assert not any("__pycache__" in n or n.endswith(".pyc") for n in names)
    assert all(n.startswith("token-diet/") for n in names)


def test_license_and_notices_present():
    for f in ("LICENSE", "THIRD_PARTY_NOTICES.md", "CHANGELOG.md"):
        assert os.path.isfile(os.path.join(ROOT, f)), f


def test_readme_rule_size_claim_is_current():
    import pytest
    tiktoken = pytest.importorskip("tiktoken")
    with open(os.path.join(ROOT, "token-diet", "SKILL.md"), encoding="utf-8") as f:
        body = re.sub(r"^---.*?---\s*", "", f.read(), flags=re.S)
    n = len(tiktoken.get_encoding("o200k_base").encode(body))
    m = re.search(r"The core rule file is ~(\d+) tokens", readme())
    assert m and abs(int(m.group(1)) - n) <= 15, f"README says ~{m and m.group(1)}, actual {n}"


def _shipped_rules():
    with open(os.path.join(ROOT, "token-diet", "SKILL.md"), encoding="utf-8") as f:
        body = re.sub(r"^---.*?---\s*", "", f.read(), flags=re.S)
    with open(os.path.join(ROOT, "token-diet", "references", "more.md"), encoding="utf-8") as f:
        return body + "\n<!-- references/more.md -->\n" + f.read()


# r9 is r3.1 with one sentence changed. Nothing else may differ from the benchmarked text.
R9 = ("briefly, in natural sentences and the everyday words its speakers use; "
      "keep English only for code, names and terms with no common word there.")
R31 = "briefly; technical terms stay English."


def test_shipped_rules_are_the_benchmarked_rules_but_for_one_sentence():
    rules = _shipped_rules()
    assert rules.count(R9) == 1
    with open(os.path.join(ROOT, "results", "rules-r3.1-as-benchmarked.md"), encoding="utf-8") as f:
        assert rules.replace(R9, R31) == f.read(), "SKILL.md or references changed since the r3.1 benchmark"


def test_repeats_table_and_claims_match_csv():
    text = readme()
    assert make_tables.repeats_table() in text, "run scripts/make_tables.py and update README"
    s = make_tables.repeats_stats()
    assert s["runs"] == 54 and f"{s['runs']} runs in total" in text
    assert s["wins"] == s["tasks"] == 5
    assert f"shorter than Chisle on {s['wins']} of {s['tasks']} tasks" in text
    assert f"{s['kw_new']}/54 chat concepts vs {s['kw_chisle']}/54 (rules r1: {s['kw_old']}/54)" in text
    assert s["kw_new"] > s["kw_chisle"] and s["kw_new"] >= s["kw_old"]
    assert f"dropped content ({s['kw_exp']}/54)" in text
    assert f"{s['lines_exp']} → {s['lines_new']} non-blank lines (Chisle {s['lines_chisle']})" in text


def test_repeats_quality_is_perfect_for_shipped_code_runs():
    rows = make_tables.load_repeats()
    for task, visible in make_tables.VISIBLE.items():
        g = [r for r in rows if r["task"] == task and r["condition"] == make_tables.SHIPPED]
        assert len(g) == 3 and all(int(r["visible"]) == visible and int(r["hidden"]) == 5 for r in g)


def test_repeats_totals_claim():
    rows = make_tables.load_repeats()
    totals = [int(r["total_tokens"]) for r in rows if r["total_tokens"]]
    assert 74000 <= min(totals) and max(totals) <= 76999
    for task, _ in make_tables.R_TASKS:
        a = [int(r["total_tokens"]) for r in rows if r["task"] == task and r["condition"] == make_tables.SHIPPED]
        b = [int(r["total_tokens"]) for r in rows
             if r["task"] == task and r["condition"] == "Chisle" and r["total_tokens"]]
        if a and b:
            assert abs((sum(a) / len(a)) / (sum(b) / len(b)) - 1) < 0.02
    assert "sat at 74–76k for every condition" in readme() and "no total-token claim is made" in readme()


def test_experiment_differs_from_r1_only_in_concept_line():
    def lines(path):
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return f.read().splitlines()
    old = lines("results/rules-token-diet-r1.md")
    exp = lines("results/rules-token-diet-r1-experiment.md")
    diff = [(a, b) for a, b in zip(old, exp) if a != b]
    assert len(old) == len(exp) and len(diff) == 1
    assert diff[0][0].startswith("- Concept questions:")


def test_long_session_claims_match_csv():
    s = make_tables.long_stats()
    b, d = s["No rules"], s[make_tables.SHIPPED]
    cut = round((1 - d["answers"] / b["answers"]) * 100)
    growth = round((d["growth"] / b["growth"] - 1) * 100)
    text = readme()
    assert f"| {b['answers']:,} | **{d['answers']:,}** (−{cut}%) |" in text
    assert f"| {b['growth']:,} | {d['growth']:,} ({growth:+d}%) |" in text
    assert f"| Tool calls | {b['calls']} | {d['calls']} |" in text
    assert f"Replies stay {cut}% shorter" in text
    assert abs(growth) <= 5, "README says context grew about the same"


def test_hook_session_claims_match_usage_csv():
    with open(os.path.join(ROOT, "results", "long-session-hooks.csv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    fields = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
    table = []
    for condition in ("base", "diet"):
        for run in ("pilot", "rerun"):
            data = [r for r in rows if r["run"] == run and r["condition"] == condition]
            assert [int(r["turn"]) for r in data] == list(range(1, 11))
            assert data[-1]["hidden_passed"] == "8"
            if run == "pilot":
                assert any(int(r["permission_denials"]) for r in data)
                continue
            assert bool(sum(int(r["hook_calls"]) for r in data)) == (condition == "diet")
            assert all(int(r["rewrites"]) == 0 for r in data)
            growth = int(data[-1]["context_tokens"]) - int(data[0]["context_tokens"])
            billed = sum(int(r[field]) for r in data for field in fields)
            cost = sum(float(r["list_cost_usd"]) for r in data)
            table.append([f"{growth:,}", f"{billed:,}", f"{cost:.4f}", data[-1]["hidden_passed"]])
    text = readme()
    labels = ("Context growth", "Billed tokens including cache reads and writes",
              "Estimated list cost (USD)", "Hidden checks passed")
    for i, label in enumerate(labels):
        assert f"| {label} | {table[0][i]} | {table[1][i]} |" in text
    assert "The hook made no rewrites in the rerun" in text


def test_vs_caveman_csv_is_complete():
    rows = make_tables.load_vs_caveman()
    assert len(rows) == 57
    for task, _, expected_n in make_tables.VC_TASKS:
        for cond in make_tables.VC_CONDS:
            g = [r for r in rows if r["task"] == task and r["condition"] == cond]
            assert len(g) == expected_n, (task, cond, len(g))
            for r in g:
                parts = (
                    int(r["input_tokens"])
                    + int(r["cache_creation_tokens"])
                    + int(r["cache_read_tokens"])
                    + int(r["output_tokens"])
                )
                assert int(r["billed_tokens"]) == parts
                assert int(r["answer_tokens"]) > 0 and float(r["cost_usd"]) > 0
                assert int(r["api_calls"]) >= 1
                if task in make_tables.VC_CODE_TESTS:
                    vis, hid = make_tables.VC_CODE_TESTS[task]
                    assert int(r["visible"]) == vis and int(r["hidden"]) == hid
                elif task == "long_session":
                    assert int(r["turns"]) == 10 and int(r["hidden"]) == 8
                else:
                    assert 0 <= int(r["keywords"]) <= 6


def test_vs_caveman_tables_and_claims_match_csv():
    text = readme()
    tbls = make_tables.vs_caveman_tables()
    assert tbls["reply"] in text, "README vs-caveman reply table is out of date"
    assert tbls["cost"] in text, "README vs-caveman cost table is out of date"
    s = make_tables.vs_caveman_stats()
    assert s["runs"] == 57 and f"{s['runs']} runs in total" in text
    assert s["reply_wins_cv"] == s["tasks"] == 7
    assert s["cost_wins_cv"] == s["tasks"] == 7
    assert (
        f"shorter replies (−{s['reply_cut_cv_min']}–{s['reply_cut_cv_max']}%) "
        f"and lower billed cost (−{s['cost_cut_cv_min']}–{s['cost_cut_cv_max']}%) "
        f"on {s['reply_wins_cv']} of {s['tasks']} tasks"
    ) in text
    assert f"{s['reply_cut_nr_min']}–{s['reply_cut_nr_max']}% shorter than no rules" in text
    assert (
        f"cut real billed cost by {s['long_cost_cut_nr']}% vs no rules "
        f"(${s['long_cost_td']:.4f} vs ${s['long_cost_nr']:.4f}) "
        f"and {s['long_cost_cut_cv']}% vs caveman (${s['long_cost_cv']:.4f})"
    ) in text
    assert (
        f"cutting billed output tokens by {s['long_out_cut_nr']}% vs no rules "
        f"and {s['long_out_cut_cv']}% vs caveman"
    ) in text
    assert (
        f"({s['ref_lines_td']} non-blank lines vs {s['ref_lines_cv']} for caveman "
        f"and {s['ref_lines_nr']} for no rules)"
    ) in text
    assert (
        f"{s['redux_kw_td']}/18 concepts vs {s['redux_kw_cv']}/18 for caveman "
        f"(total chat coverage: {s['kw_td']}/54 vs {s['kw_cv']}/54 for caveman "
        f"and {s['kw_nr']}/54 for no rules)"
    ) in text


def test_repeated_hook_usage_and_readme():
    with open(make_tables.HOOK_RUNS, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 60
    assert {r["model"] for r in rows} == {"claude-sonnet-5-5"}
    fields = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
    for row in rows:
        parts = [int(row[k]) for k in fields]
        assert min(parts) >= 0 and sum(parts) == int(row["billed_tokens"])
        assert float(row["list_cost_usd"]) > 0
        assert int(row["rewrite_denials"]) <= min(int(row["rewrites"]), int(row["permission_denials"]))
        assert 0 <= int(row["hook_approvals"]) <= int(row["rewrites"]) <= int(row["hook_calls"])
        if row["condition"] == "base":
            assert int(row["hook_calls"]) == 0
        if row["turn"] == "10":
            assert int(row["visible_passed"]) >= 2
            assert int(row["hidden_passed"]) == 8
    sessions = make_tables.hook_sessions()
    assert all(run["rewrites"] > 0 and run["blocked"] == 0 for run in sessions["diet"])
    assert make_tables.hook_table() in readme()


def test_release_uses_development_rule_labels():
    text = readme()
    assert "Release v1.1.0 ships rules r3.1" in text
    assert "Release v1.2.0 ships rules r9" in text
    assert "| | No rules | rules r2 |" in text
    assert {row["condition"] for row in make_tables.load_repeats()} == {
        "rules r1", "rules r1 (experiment)", "rules r2", "Chisle",
    }
    with open(make_tables.LONG, encoding="utf-8", newline="") as f:
        assert {row["condition"] for row in csv.DictReader(f)} == {"No rules", "rules r2"}
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        changelog = f.read()
    heads = [h for h in re.findall(r"^## (.+)$", changelog, re.M) if not h.startswith("Unreleased")]
    assert heads == ["1.4.0", "1.3.0", "1.2.0", "1.1.0", "1.0.0 — ilk yayın"]
    assert "### Geliştirme sırasında" in changelog


def test_r3_table_and_headline_match_csv():
    rows = make_tables.load_r3()
    assert len(rows) == 84
    assert {r["billing"] for r in rows} == {"api", "subscription"}
    api = {(r["task"], r["condition"]) for r in rows if r["billing"] == "api"}
    assert api == {(t, "rules r3.1") for t in ("tradebot", "debug", "long_session")}
    text = readme()
    assert make_tables.r3_table() in text
    s = make_tables.r3_stats()
    head = (f"10-turn coding session −{s['long_vs_none']}% cost vs no rules (−{s['long_vs_r2']}% vs 1.0.0); "
            f"replies {s['reply_min']}–{s['reply_max']}% shorter; {s['short_cheaper']} of {s['short_total']} "
            f"one-shot tasks cost no more than no rules (worst +{s['short_worst']}%); "
            f"chat coverage {s['kw']['rules r3.1']}/54 (no rules {s['kw']['No rules']}/54)")
    assert head in text, head
    for r in rows:  # normalized cost equals the recorded bill for every subscription run
        if r["billing"] == "subscription":
            assert abs(make_tables.r3_cost(r) - float(r["cost_usd"])) < 1e-4


def test_i18n_table_and_claims_match_csv():
    rows = make_tables.load_i18n()
    assert len(rows) == 60 and {r["billing"] for r in rows} == {"api"}
    text = readme()
    assert make_tables.i18n_table() in text
    s = make_tables.i18n_stats()
    line = (f"In Arabic, Russian, Chinese, Spanish and Hindi: chat replies {s['chat_min']}–{s['chat_max']}% shorter, "
            f"code replies {s['code_min']}–{s['code_max']}% shorter, {s['concepts']}/90 chat concepts, "
            f"every code run passed, {s['lang_ok']}/{s['runs']} replies in the user's language")
    assert line in text
    assert all(int(r["visible"]) == 8 and int(r["hidden"]) == 7 for r in rows if r["task"] == "tradebot")
    assert sum(1 for r in rows if r["task"] == "tradebot" and r["condition"] == "rules r3.1") == 15


def test_models_table_and_claims_match_csv():
    rows = make_tables.load_models()
    assert len(rows) == 126 and {r["billing"] for r in rows} == {"api"}
    for r in rows:  # API runs are billed at the 5-minute cache tier: 1.25x input for cache writes
        base = make_tables.MODEL_PRICE[r["model"]]
        price = dict(base, cache_creation_tokens=base["input_tokens"] * 1.25)
        assert abs(sum(int(r[k]) * v for k, v in price.items()) / 1e6 - float(r["cost_usd"])) < 1e-5
    text = readme()
    assert make_tables.models_table() in text
    assert make_tables.models_line() in text
    assert all(int(r["hidden"]) == {"tradebot": 7, "debug": 5, "refactor": 5, "long_session": 8}[r["task"]]
               for r in rows if r["task"] in ("tradebot", "debug", "refactor", "long_session"))


def test_proxy_table_and_claims_match_csv():
    rows = make_tables.load_proxy()
    assert len(rows) == 36 and {r["billing"] for r in rows} == {"api"}
    assert {r["caveman_commit"] for r in rows if r["condition"].startswith("caveman")} == {
        "c5fea1e0b4f1a619f1c92f0ca5faa78d746bff97"}
    text = readme()
    assert make_tables.proxy_table() in text
    s = make_tables.proxy_stats()
    assert (f"cheaper on {s['wins']} of 4 coding tasks; 10-turn session −{s['diet_vs_cav']}% cost vs caveman "
            f"(token-diet −{s['diet_vs_none']}%, caveman −{s['cav_vs_none']}% vs no rules)") in text


def test_hero_table_is_current():
    assert make_tables.hero_table() in readme()


def test_opus56_tables_and_claims_match_csv():
    ev, tr, kit, judge, fresh, v3 = map(opus56.load, ("evals", "trim2", "kit", "judge", "fresh", "fresh-v3"))
    assert (len(ev), len(tr), len(kit), len(judge), len(fresh), len(v3)) == (300, 224, 105, 150, 108, 200)
    more = sum(len(opus56.load(name)) for name in ("fresh-v4", "trim2-v4", "kit-r8", "kit-r9"))
    assert f"{len(ev) + len(tr) + len(kit) + len(fresh) + len(v3) + more} measured runs" in readme()
    r8 = opus56.load("kit-r8")
    m = opus56.means(r8, "task", "condition", "cost_usd")
    assert f"cost {opus56.pct(m, 'rules r8', 'rules r3.1')}% more than r3.1 on our 4 coding tasks" in readme()
    assert all(opus56.kit_ok(r) for r in r8)
    r9 = opus56.load("kit-r9")
    m = opus56.means(r9, "task", "condition", "cost_usd")
    assert len(r9) == 12 and all(opus56.kit_ok(r) for r in r9)
    with open(os.path.join(ROOT, "bench-independent", "PROTOCOL.md"), encoding="utf-8") as f:
        protocol = f.read()
    assert all(t in protocol for t in (opus56.fresh_table(), *opus56.v3_tables(), opus56.v4_table()))
    assert f"cost {opus56.fmt(opus56.change(m, 'rules r9', 'rules r3.1'))}" in protocol
    price = {"input_tokens": 4.0, "cache_creation_tokens": 8.0, "cache_read_tokens": 0.20, "output_tokens": 20.0}
    for r in kit:  # recorded bill equals list price, so no turn is counted twice
        assert abs(sum(int(r[k]) * v for k, v in price.items()) / 1e6 - float(r["cost_usd"])) < 2e-3
    assert all(opus56.kit_ok(r) for r in kit if r["task"] in opus56.FULL)
    for part in (opus56.evals_table(), opus56.trim2_table(), opus56.v4_table(), opus56.v4_big_table(),
                 opus56.kit_table(),
                 *opus56.claims()):
        assert part in readme(), part


def test_opus56_benchmarked_the_released_rules():
    texts = []
    for path in ("token-diet/SKILL.md", "bench-independent/rules/token-diet-r9.md",
                 "bench-independent/rules/token-diet-r3.1.md"):
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            texts.append(f.read())
    assert texts[0] == texts[1] and texts[1].replace(R9, R31) == texts[2]


def test_1_3_0_claims_match_the_results():
    def rows(name):
        with open(os.path.join(ROOT, "results", name), encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    text = readme()
    kit = rows("opus56-kit-r9-vs-caveman.csv")
    full = {"tradebot": 7, "debug": 5, "refactor": 5, "long_session": 8}
    assert len(kit) == 24 and all(int(r["hidden"]) == full[r["task"]] for r in kit)  # 3 runs per task and side
    cost = {c: sum(float(r["cost_usd"]) for r in kit if r["condition"] == c)
            for c in ("rules r9", "caveman (shipped defaults)")}
    saved = 1 - cost["rules r9"] / cost["caveman (shipped defaults)"]
    assert f"{saved:.0%} less than the current [caveman]" in text
    words = {c: sum(float(r["answer_tokens"]) for r in kit if r["condition"] == c) for c in cost}
    shorter = 1 - words["rules r9"] / words["caveman (shipped defaults)"]
    assert f"{saved:.0%} less on 4 coding tasks" in text and f"{shorter:.0%} shorter on those tasks" in text
    large = rows("opus56-fresh-start-large.csv")
    back = {a: sum(float(r["cost_usd"]) for r in large if r["arm"] == a) for a in ("resumed", "fresh")}
    assert f"coming back cost {1 - back['fresh'] / back['resumed']:.0%} less" in text
    pairs = rows("opus56-fresh-start.csv")
    assert [sum(int(r["hidden"]) for r in pairs if r["arm"] == a) for a in ("resumed", "fresh")] == [32, 32]
    followed = {a: sum(int(r["test_names"]) + int(r["readme_line"]) for r in pairs if r["arm"] == a)
                for a in ("resumed", "fresh", "cleared")}
    assert followed == {"resumed": 8, "fresh": 8, "cleared": 0} and "| Plain `/clear` | no | **0 of 8** |" in text
