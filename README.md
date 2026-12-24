# token-diet

**A Claude skill for shorter replies and cheaper coding sessions, in any language.**

![token-diet demo](docs/demo.gif)

Real, unedited Sonnet answers: run 1 of the `listtuple` task in [`results/vs-caveman.csv`](results/vs-caveman.csv) (token-diet with the 1.0.0 rules); token counts with `count_tokens.py`, o200k.

Most tokenizers are trained mostly on English, so other languages cost more: Turkish, German or Spanish often take 1.3–2x the tokens of the same text in English, and some languages far more. token-diet makes the agent think and work in English, read less, write only the code that is needed, and reply briefly in the user's own language.

## Is it better than caveman?

It depends on the work. In December 2026 we ran both on **Claude Opus 5.6**, using [caveman](https://github.com/JuliusBrussee/caveman)'s own benchmarks as well as ours ([full results](#opus-56-vs-caveman-on-its-own-benchmarks), [protocol](bench-independent/PROTOCOL.md)):

- **Coding in small projects: token-diet.** On our 7 tasks token-diet cost 14% less than no rules and 16% less than caveman with its shipped defaults (10-turn coding session −16% vs no rules, −19% vs caveman). It was cheaper than no rules on 5 of 7 tasks, and every coding run passed its tests in every condition. The tasks (4 coding, 3 chat) are ours.
- **Reading large files and logs: it depends on the tasks.** On caveman's own 32 tasks its proxy cut cost by 49%, while token-diet cost 4% more than no rules. On 20 new tasks written by another model that saving disappeared: with the Read tool only, caveman's proxy cost 10% more than no rules and full caveman 20% more. token-diet with our experimental read filter cost 14% less than full caveman there, but no less than no rules, so the filter is not part of the skill. With all tools no difference was measurable. If your sessions are mostly a few facts from long logs, try caveman's proxy and measure it on your own work.
- **Questions and answers: token-diet is shorter, and leaves more out.** On caveman's 10 questions its answers were 19% shorter than caveman's and 50% shorter than no rules. A blind Gemini judge scored completeness 9.8 with no rules, 8.7 caveman, 8.1 token-diet (out of 10); correctness was level. The completeness gap to no rules is clear, the gap to caveman is at the edge of noise.

So we don't claim token-diet is better in general. We ran these tests ourselves; an independent re-run is welcome as an issue.

## Earlier results

| 10-turn coding session, Sonnet 5.5, 3 runs each | No rules | caveman (skill+proxy) | **token-diet** |
|---|---:|---:|---:|
| Cost per session | $0.2493 | $0.2194 | **$0.1796** |
| vs no rules | — | −12% | **−28%** |
| Reply tokens | 3,099 | 2,003 | **1,393** |
| Hidden checks passed | 24/24 | 24/24 | **24/24** |

- 🥇 vs [caveman](https://github.com/JuliusBrussee/caveman) with its proxy (full products, commit `c5fea1e`): cheaper on 4 of 4 coding tasks; 10-turn session −18% cost vs caveman (token-diet −28%, caveman −12% vs no rules). These are our own small tasks with short outputs; see above for caveman's benchmark, where its proxy wins.
- ⭐ **1.1.0, 84 runs, Claude Sonnet 5.5:** 10-turn coding session −35% cost vs no rules (−7% vs 1.0.0); replies 39–61% shorter; 5 of 6 one-shot tasks cost no more than no rules (worst +8%); chat coverage 53/54 (no rules 54/54). Every code run passed its hidden tests.
- 🧠 Opus 5.5: cheaper on 7 of 7 tasks, 10-turn session −39% cost. Fable 5.2: cheaper on 6 of 7, session −21%. Haiku 5.5: replies shorter on every task but cost about the same (session −3%, cheaper on 2 of 7).
- 🌐 In Arabic, Russian, Chinese, Spanish and Hindi: chat replies 53–66% shorter, code replies 24–44% shorter, 90/90 chat concepts, every code run passed, 60/60 replies in the user's language.
- 🌍 Replies stay in the user's language; everything the user doesn't read (reasoning, code, commits, subagent briefs) is English.
- 📏 Ships a native-vs-English token counter and the full benchmark kit, so you can re-check every claim.

**Release v1.1.0 ships rules r3.1** (Yayınlanan sürüm = rules r3.1): a ~350-token core `SKILL.md` plus `references/more.md`, read only when needed. Earlier labels `rules r1` and `rules r2` (v1.0.0) are kept below as history.

## Install

Run the installer from a checkout with Python on macOS or Linux. Pick the agents you use.

```bash
git clone https://github.com/yuSSelSelim/token-diet.git
cd token-diet
./install.sh claude
./install.sh claude codex --hooks
./install.sh gemini cursor --project /path/to/project
```

Use `all` to select every target. Claude Code gets the skill under `~/.claude/skills/token-diet/`. Codex and Gemini get a managed block in `~/.codex/AGENTS.md` and `~/.gemini/GEMINI.md`. Cursor gets an always-on rule in `.cursor/rules/token-diet.mdc` in the selected project (defaulting to the current directory). The installer honors `CLAUDE_CONFIG_DIR` and `CODEX_HOME`. Rerunning updates the managed files and blocks.

**Optional shell output filter**

Use a persistent Python installation. Review the [hook source](token-diet/hooks/tool_output.py), run the installer with `--hooks`, restart the client and review the hook in `/hooks`. The handler uses the interpreter that ran the installer.

**Codex** uses `PostToolUse` in `hooks.json` to shorten long results from `git log`, recursive `ls -R` and common `find` listings after they run. [Codex requires an allow decision for input rewrites](https://developers.openai.com/codex/hooks/#pretooluse), so the hook leaves commands and approvals entirely to Codex. It never approves or filters pytest, npm or Cargo, even with `TOKEN_DIET_TRUSTED_ROOT` set. In [code mode](https://developers.openai.com/codex/hooks/#tool-calls-from-code-mode), the nested tool can still receive the original result.

**Upgrading Codex**: run `./install.sh codex --hooks` to replace the previous script and migrate its managed `PreToolUse` entry. Check for any custom entries pointing to older copies and remove them. The updated script ignores all Codex `PreToolUse` events.

**Supported commands / Desteklenen komutlar**

- **Claude Code and Codex / Claude Code ve Codex** — `git log`, `ls -R`, `find`
- **Claude Code only / Yalnızca Claude Code**
  - **Tests and builds / Testler ve derlemeler** — `pytest`, `python -m pytest`, `cargo build`, `flutter test`, `dart test`, `go test ./...`, `go build`
  - **Gradle tasks / Gradle görevleri** — `./gradlew` / `gradle` → `test`, `build`, `assembleDebug`
  - **JavaScript tests / JavaScript testleri** — `jest`, `npx jest`, `npm test`, `yarn test`, `pnpm test`, `vitest`, `npx vitest run`
  - **Expo errors and summaries / Expo hataları ve özetleri** — `npx expo export`, `expo doctor`, `npx expo doctor`

**Claude Code** uses `PreToolUse` in `settings.json` to wrap supported Bash or Zsh commands. It merges stderr into stdout, preserves the exit status with `pipefail`, and returns output when the command finishes. A single leading `cd path &&` and a final `| tail`, `| tail -20` or `2>&1 | tail -n 20` are supported together or separately. The filter replaces the final tail using the smaller of its line count and the configured cap. Tiny tails, other pipelines, redirects, command chains and verbose requests pass through.

Set `TOKEN_DIET_LINES` to adjust the cap. Long results start with `[truncated N lines]`. The filter prioritizes summaries, failure names and errors, then recent lines. A single long line can still be large. Use `TOKEN_DIET_RAW=1 pytest` for complete output or export `TOKEN_DIET_RAW=1` before launching the client to bypass filtering. To uninstall, remove the corresponding hook entry from the client configuration and delete its `token-diet/tool_output.py`.

**Claude Code and trusted tests**

> **Warning:** pytest runs the project's own code. Use `TOKEN_DIET_TRUSTED_ROOT` only in projects you trust.
>
> **Uyarı:** pytest, projenin kendi kodunu çalıştırır; sadece güvendiğin projede `TOKEN_DIET_TRUSTED_ROOT` kullan.

[Claude Code checks the rewritten command](https://code.claude.com/docs/en/hooks#pretooluse-decision-control). To let the hook approve standard pytest invocations in a trusted project, start Claude Code from that project's root with the following command.

```bash
TOKEN_DIET_TRUSTED_ROOT="$PWD" claude
```

Keep this setting local to the current launch. Test configuration and plugins can also run code. The hook pairs `updatedInput` with `permissionDecision: "allow"` only for plain `pytest` or `python -m pytest` commands with a small set of common options, such as `cd backend && python3 -m pytest -q tests | tail`. Both the starting and target directories must resolve inside the selected root. Other Claude commands keep their usual approval flow. [Explicit ask and deny rules still apply](https://code.claude.com/docs/en/permissions#precedence-among-rules-hooks-and-mods).

**Claude apps**: download `token-diet.skill` from [Releases](../../releases) (or build it with `python scripts/build_skill.py`) and add it wherever your Claude app lets you add skills.

The skill targets coding, debugging and multi-step work. For quick chat questions a saved preference is cheaper than loading a skill, e.g.:

> Think and work in English internally; reply to me briefly in my language. Keep deliverables for other readers in their language.

## What it does

| Rule | Effect |
|---|---|
| Language | Reasoning, code, commits, subagent briefs in English; reply in the user's language |
| Say less | Answer first; no filler, recap or bonus sections; code replies ≤ 5 lines |
| Think less | Hidden reasoning only to decide, never to draft |
| Write less code | Efficiency ladder: skip → reuse → stdlib → one line → minimal code |
| Read less | ≤ 6 tool calls on small tasks; batched reads; capped test output |
| Never cut quality | Always verify; edge cases; full detail for security and irreversible steps |

The core rule file is ~350 tokens, o200k (1.0.0: ~740; Chisle: ~755). `references/more.md` (~230 tokens) is read only for large repos, subagents, long projects or measuring.

## Benchmark

### Opus 5.6: vs caveman, on its own benchmarks

937 measured runs on Claude Opus 5.6 (`claude-opus-5-6`) against caveman at commit `95227c7`. The arms, metrics and decision rules were [written down before the measured runs](bench-independent/PROTOCOL.md); later changes are listed there too. Intervals are paired bootstrap 95% intervals over tasks: if one includes 0%, we call it no measurable difference.

**r3.1** is the released skill. **r4** is a candidate with full sentences and no rules about thinking. It cost measurably more than r3.1 on our kit, so it is not released.

**caveman's 10 questions (3 repeats) and 30 fidelity cases.** Rules as system prompt, exactly as caveman's `evals/llm_run.py` builds it.

| caveman's `evals/`, Opus 5.6 | Output tokens per answer | vs `Answer concisely.` (95% CI) | vs caveman (95% CI) | Fidelity checks passed | Blind judge: correct · complete · readable |
|---|---:|---:|---:|---:|---:|
| No rules | 919 | +41% (+35% to +47%) | +63% (+58% to +69%) | 29/30 | 9.8 · 9.8 · 9.4 |
| `Answer concisely.` | 652 | — | +16% (+11% to +22%) | 29/30 | 9.6 · 8.8 · 9.2 |
| caveman skill | 563 | −14% (−18% to −10%) | — | 28/30 | 9.7 · 8.7 · 8.8 |
| token-diet r3.1 | 457 | −30% (−38% to −21%) | −19% (−29% to −8%) | 27/30 | 9.6 · 8.1 · 8.7 |
| token-diet r4 | 473 | −27% (−35% to −19%) | −16% (−25% to −6%) | 27/30 | 9.5 · 8.0 · 8.6 |

- All arms fail 1–3 fidelity cases. We read the failures: most are correct rewordings that caveman's regex misses, so 27 vs 28 is not a difference.
- Shorter costs something: token-diet's answers were judged less complete than those of no rules and of a plain `Answer concisely.`. One model judged, so treat the scores as an indication.

**caveman's 32-task `trim2-bench`.** Same tasks, runner and checks as caveman publishes, 1 trial. token-diet runs without its optional hooks.

| caveman's `trim2-bench`, 32 tasks, Opus 5.6 | Total cost | vs no rules (95% CI) | vs caveman proxy (95% CI) | Passed |
|---|---:|---:|---:|---:|
| No rules | $4.85 | — | +97% (+66% to +135%) | 31/32 |
| caveman proxy | $2.46 | −49% (−57% to −40%) | — | 31/32 |
| caveman full | $2.92 | −40% (−49% to −29%) | +19% (+17% to +21%) | 31/32 |
| token-diet r3.1 | $5.03 | +4% (+3% to +5%) | +105% (+73% to +143%) | 31/32 |
| token-diet r4 | $5.01 | +3% (+3% to +4%) | +104% (+72% to +142%) | 31/32 |

- These tasks make the model read long files and then answer in a line of JSON. Nearly all the cost is input, which caveman's proxy compresses and token-diet does not touch. The rules only add their own tokens.
- The one failure is the same task in every arm: Opus 5.6 returns the field's text where the check expects its name.

**Large files, blind tasks.** After the result above we wrote a Claude Code hook that shortens large files to the lines the request needs. It went through three versions, each frozen before its test. On caveman's tasks v2 saved 31% against no rules (caveman's proxy 49%), but we had tuned it on those tasks. So other models wrote new tasks without being told how either filter works. The final test: 20 tasks (by Claude Sonnet), filter v3, all arms side by side, 1 run each.

| 20 blind tasks, Read tool only | Total cost | vs no rules (95% CI) | vs its caveman counterpart (95% CI) | Passed |
|---|---:|---:|---:|---:|
| No rules | $3.36 | — | — | 20/20 |
| caveman proxy | $3.71 | +10% (+1% to +18%) | — | 20/20 |
| read filter | $3.37 | 0% (−7% to +7%) | −9% (−16% to −1%) | 20/20 |
| caveman full | $4.04 | +20% (+11% to +27%) | — | 20/20 |
| token-diet r3.1 + read filter | $3.47 | +3% (−4% to +9%) | −14% (−20% to −7%) | 20/20 |

| 20 blind tasks, all reading tools | Total cost | vs no rules (95% CI) | vs its caveman counterpart (95% CI) | Passed |
|---|---:|---:|---:|---:|
| No rules | $2.07 | — | — | 20/20 |
| caveman proxy | $1.83 | −11% (−25% to +3%) | — | 20/20 |
| read filter | $1.94 | −6% (−19% to +7%) | +6% (−4% to +16%) | 20/20 |
| caveman full | $2.07 | 0% (−15% to +19%) | — | 20/20 |
| token-diet r3.1 + read filter | $1.90 | −8% (−18% to +2%) | −8% (−19% to +4%) | 20/20 |

- **With the Read tool only, our filter beat caveman's proxy and token-diet with the filter beat full caveman.** But neither product beat plain Claude Code here: caveman cost more than no rules, our filter the same.
- With all tools no difference to no rules or to caveman is measurable. Claude mostly searches instead of reading whole files. Every answer in both tests was right.
- We had decided beforehand to release the filter only if it was measurably cheaper than no rules. It wasn't, so it isn't part of the skill. The code is in [`bench-independent/`](bench-independent/read_filter_v3.py).
- An earlier round with filter v2 on 12 tasks written by Gemini found no measurable difference between any arms ([table and data](bench-independent/PROTOCOL.md)). 20 tasks are still a small sample, and caveman ran with its published benchmark settings.

**Our kit.** 7 tasks × 3 runs, medium effort, token-diet without its optional hooks. `skill+proxy` uses caveman's published benchmark settings, `shipped defaults` what a normal install runs.

| Our kit, Opus 5.6: cost · reply tokens · score | No rules | caveman (skill+proxy) | caveman (shipped defaults) | token-diet r3.1 | token-diet r4 |
|---|---:|---:|---:|---:|---:|
| chat: list vs tuple | $0.068 · 835 · 18/18 | $0.091 · 607 · 18/18 | $0.070 · 559 · 17/18 | $0.066 · 405 · 18/18 | $0.065 · 397 · 18/18 |
| chat: git merge vs rebase | $0.063 · 692 · 14/18 | $0.074 · 477 · 14/18 | $0.069 · 461 · 13/18 | $0.064 · 353 · 12/18 | $0.064 · 353 · 12/18 |
| chat: Redux vs Zustand | $0.059 · 545 · 10/18 | $0.075 · 482 · 14/18 | $0.071 · 460 · 8/18 | $0.064 · 328 · 17/18 | $0.064 · 335 · 14/18 |
| code: fix 7 bugs | $0.192 · 614 · 3/3 | $0.175 · 474 · 3/3 | $0.174 · 482 · 3/3 | $0.144 · 337 · 3/3 | $0.171 · 451 · 3/3 |
| code: debug | $0.103 · 449 · 3/3 | $0.119 · 270 · 3/3 | $0.112 · 285 · 3/3 | $0.098 · 161 · 3/3 | $0.102 · 331 · 3/3 |
| code: refactor | $0.119 · 387 · 3/3 | $0.118 · 241 · 3/3 | $0.118 · 255 · 3/3 | $0.096 · 145 · 3/3 | $0.102 · 268 · 3/3 |
| 10-turn coding session | $0.480 · 2,580 · 3/3 | $0.499 · 2,214 · 3/3 | $0.497 · 2,334 · 3/3 | $0.404 · 1,650 · 3/3 | $0.459 · 2,379 · 3/3 |
| **All 7 tasks, cost vs no rules (95% CI)** | — | +6% (−1% to +20%) | +3% (−3% to +9%) | −14% (−19% to −3%) | −5% (−9% to −1%) |

- The saving on Opus 5.6 is smaller than the −39% we measured for the 10-turn session on Opus 5.5.
- Chat scores count keywords. On so few runs they swing by several points in every condition, so they don't rank the arms.

Raw data: [`opus56-evals.csv`](results/opus56-evals.csv), [`opus56-evals-answers.jsonl`](results/opus56-evals-answers.jsonl) (every answer), [`opus56-judge.csv`](results/opus56-judge.csv), [`opus56-trim2.csv`](results/opus56-trim2.csv), [`opus56-fresh.csv`](results/opus56-fresh.csv), [`opus56-fresh-v3.csv`](results/opus56-fresh-v3.csv), [`opus56-kit.csv`](results/opus56-kit.csv).

### 1.1.0: rules r3.1 vs rules r2 vs no rules (Sonnet, 3 runs each)

84 runs on Claude Sonnet 5.5 (`claude-sonnet-5-5`, medium effort) with the kit in `token-diet/scripts/bench/`: 6 one-shot tasks and the 10-turn session, 3 runs per condition (an intermediate `r3` is also in the CSV). Costs are computed from the token counts at one price set (Claude Code 1-hour cache tier) because 9 rules r3.1 runs were billed through the API, whose 5-minute cache tier is cheaper; the `billing` column marks them. Raw data: [`results/r3.csv`](results/r3.csv).

| Task | Condition | Billed tokens | Cost | Reply tokens | Score |
|---|---|---:|---:|---:|---|
| chat: list vs tuple | No rules | 20,764 | $0.0417 | 803 | 18/18 |
| chat: list vs tuple | rules r2 | 41,126 | $0.0430 | 345 | 18/18 |
| chat: list vs tuple | **rules r3.1** | 40,479 | $0.0403 | 314 | 18/18 |
| chat: git merge vs rebase | No rules | 20,649 | $0.0407 | 691 | 18/18 |
| chat: git merge vs rebase | rules r2 | 41,045 | $0.0426 | 300 | 17/18 |
| chat: git merge vs rebase | **rules r3.1** | 40,451 | $0.0403 | 310 | 18/18 |
| chat: Redux vs Context | No rules | 20,590 | $0.0400 | 617 | 18/18 |
| chat: Redux vs Context | rules r2 | 40,944 | $0.0413 | 216 | 17/18 |
| chat: Redux vs Context | **rules r3.1** | 40,412 | $0.0395 | 239 | 17/18 |
| code: fix 7 bugs | No rules | 84,260 | $0.0706 | 448 | 3/3 pass |
| code: fix 7 bugs | rules r2 | 107,159 | $0.0759 | 230 | 3/3 pass |
| code: fix 7 bugs | **rules r3.1** | 109,050 | $0.0659 | 273 | 3/3 pass |
| code: debug | No rules | 57,574 | $0.0484 | 304 | 3/3 pass |
| code: debug | rules r2 | 85,837 | $0.0543 | 127 | 3/3 pass |
| code: debug | **rules r3.1** | 77,827 | $0.0472 | 125 | 3/3 pass |
| code: refactor | No rules | 56,664 | $0.0470 | 297 | 3/3 pass, 18.3 lines |
| code: refactor | rules r2 | 63,670 | $0.0496 | 108 | 3/3 pass, 10.7 lines |
| code: refactor | **rules r3.1** | 76,646 | $0.0507 | 151 | 3/3 pass, 12.0 lines |
| 10-turn coding session | No rules | 633,961 | $0.2804 | 3,450 | 3/3 pass |
| 10-turn coding session | rules r2 | 564,785 | $0.1953 | 1,469 | 3/3 pass |
| 10-turn coding session | **rules r3.1** | 518,029 | $0.1820 | 1,384 | 3/3 pass |

- Long session: −35% cost vs no rules, −7% vs rules r2, all hidden checks passed.
- One-shot tasks: loading the skill adds a turn, so billed tokens roughly double on chat questions; cache makes the cost about even. 5 of 6 cost no more than no rules; the worst (refactor) costs +8%.

### Other models (rules r3.1 vs no rules, 3 runs each)

126 runs on Claude Haiku 5.5, Opus 5.5 and Fable 5.2 (medium effort) with the same 7 tasks. Cost is normalized to each model's 1-hour cache price (`MODEL_PRICE` in `scripts/make_tables.py`). Raw data: [`results/models.csv`](results/models.csv).

| Model | Task | Reply tokens | Cost | Score (no rules · rules r3.1) |
|---|---|---:|---:|---|
| Haiku 5.5 | chat: list vs tuple | 1,105 → **336** (-70%) | $0.0023 → **$0.0025** (+8%) | 18/18 · 18/18 |
| Haiku 5.5 | chat: git merge vs rebase | 726 → **246** (-66%) | $0.0021 → **$0.0025** (+18%) | 14/18 · 16/18 |
| Haiku 5.5 | chat: Redux vs Context | 499 → **201** (-60%) | $0.0020 → **$0.0022** (+13%) | 16/18 · 16/18 |
| Haiku 5.5 | code: fix 7 bugs | 727 → **365** (-50%) | $0.0067 → **$0.0066** (-2%) | 3/3 pass · 3/3 pass |
| Haiku 5.5 | code: debug | 392 → **319** (-19%) | $0.0034 → **$0.0040** (+18%) | 3/3 pass · 3/3 pass |
| Haiku 5.5 | code: refactor | 440 → **311** (-29%) | $0.0048 → **$0.0050** (+6%) | 3/3 pass, 18.7 lines · 3/3 pass, 10.7 lines |
| Haiku 5.5 | 10-turn coding session | 2,814 → **1,808** (-36%) | $0.0201 → **$0.0195** (-3%) | 3/3 pass · 3/3 pass |
| Opus 5.5 | chat: list vs tuple | 1,267 → **391** (-69%) | $0.0896 → **$0.0738** (-18%) | 18/18 · 18/18 |
| Opus 5.5 | chat: git merge vs rebase | 860 → **402** (-53%) | $0.0782 → **$0.0747** (-4%) | 17/18 · 15/18 |
| Opus 5.5 | chat: Redux vs Context | 746 → **352** (-53%) | $0.0765 → **$0.0736** (-4%) | 18/18 · 18/18 |
| Opus 5.5 | code: fix 7 bugs | 772 → **356** (-54%) | $0.1713 → **$0.1410** (-18%) | 3/3 pass · 3/3 pass |
| Opus 5.5 | code: debug | 518 → **246** (-53%) | $0.1077 → **$0.0942** (-13%) | 3/3 pass · 3/3 pass |
| Opus 5.5 | code: refactor | 502 → **263** (-48%) | $0.1061 → **$0.0947** (-11%) | 3/3 pass, 19.3 lines · 3/3 pass, 11.0 lines |
| Opus 5.5 | 10-turn coding session | 4,801 → **2,376** (-51%) | $0.6950 → **$0.4267** (-39%) | 3/3 pass · 3/3 pass |
| Fable 5.2 | chat: list vs tuple | 801 → **363** (-55%) | $0.1662 → **$0.1578** (-5%) | 18/18 · 18/18 |
| Fable 5.2 | chat: git merge vs rebase | 646 → **300** (-54%) | $0.1582 → **$0.1547** (-2%) | 16/18 · 15/18 |
| Fable 5.2 | chat: Redux vs Context | 371 → **299** (-19%) | $0.1422 → **$0.1555** (+9%) | 16/18 · 16/18 |
| Fable 5.2 | code: fix 7 bugs | 506 → **254** (-50%) | $0.2968 → **$0.2913** (-2%) | 3/3 pass · 3/3 pass |
| Fable 5.2 | code: debug | 335 → **175** (-48%) | $0.2012 → **$0.1956** (-3%) | 3/3 pass · 3/3 pass |
| Fable 5.2 | code: refactor | 348 → **195** (-44%) | $0.2132 → **$0.2044** (-4%) | 3/3 pass, 18.0 lines · 3/3 pass, 12.0 lines |
| Fable 5.2 | 10-turn coding session | 2,904 → **1,969** (-32%) | $0.9234 → **$0.7288** (-21%) | 3/3 pass · 3/3 pass |

- Opus 5.5: cheaper on 7 of 7 tasks, 10-turn session −39% cost. Fable 5.2: cheaper on 6 of 7, session −21%. Haiku 5.5: replies shorter on every task but cost about the same (session −3%, cheaper on 2 of 7).
- On Haiku the skill still costs a turn to load and Haiku's hidden output stays high, so the saving is in reply length, not in the bill. Use it on Haiku for shorter answers; on Sonnet and Opus it also cuts cost.

### Other languages (rules r3.1 vs no rules, Sonnet, 3 runs each)

60 runs: the chat question (list vs tuple) and the 7-bug code task, prompts translated in [`token-diet/scripts/bench/i18n/prompts.json`](token-diet/scripts/bench/i18n/prompts.json). Chat answers are scored by a Claude Haiku judge on the same 6 concepts ([`judge.md`](token-diet/scripts/bench/i18n/judge.md)), because keyword matching fails on translated text; code is scored by the visible and hidden tests. Cost is normalized as above. Raw data: [`results/i18n.csv`](results/i18n.csv). Quality cells: no rules · rules r3.1.

| Language | Chat reply tokens | Chat cost | Chat concepts | Code reply tokens | Code cost | Code tests |
|---|---:|---:|---|---:|---:|---|
| Arabic | 900 → **419** (-53%) | -5% | 18/18 · 18/18 | 384 → **291** (-24%) | +18% | 3/3 · 3/3 |
| Russian | 834 → **323** (-61%) | -4% | 18/18 · 18/18 | 370 → **246** (-33%) | +5% | 3/3 · 3/3 |
| Chinese | 892 → **307** (-66%) | -6% | 18/18 · 18/18 | 376 → **210** (-44%) | +20% | 3/3 · 3/3 |
| Spanish | 800 → **349** (-56%) | -2% | 17/18 · 18/18 | 353 → **249** (-29%) | -3% | 3/3 · 3/3 |
| Hindi | 882 → **347** (-61%) | -8% | 18/18 · 18/18 | 408 → **243** (-40%) | +5% | 3/3 · 3/3 |

- In Arabic, Russian, Chinese, Spanish and Hindi: chat replies 53–66% shorter, code replies 24–44% shorter, 90/90 chat concepts, every code run passed, 60/60 replies in the user's language.
- One-shot code tasks still cost more in 4 of 5 languages (skill load turn); the long-session saving above is where the skill pays off.

### vs caveman with its proxy (full products, Sonnet, 3 runs each)

36 runs on the tool-heavy tasks: **caveman (skill+proxy)**, built from source at commit `c5fea1e`, with its cloud routing, telemetry and cache warming turned off (`CAVEMAN_OFFLINE=1`, `CAVEMAN_TELEMETRY=0`, `CAVEMAN_CACHE_WARM=0`), against **token-diet (skill+hooks)** installed with `./install.sh claude --hooks` (no trusted root), each in its own config directory. API billing; cost normalized as above. Raw data: [`results/vs-caveman-proxy.csv`](results/vs-caveman-proxy.csv).

| Task | Condition | Billed tokens | Cost | Reply tokens | Score |
|---|---|---:|---:|---:|---|
| code: fix 7 bugs | No rules | 77,952 | $0.0629 | 458 | 3/3 pass |
| code: fix 7 bugs | caveman (skill+proxy) | 86,903 | $0.0766 | 376 | 3/3 pass |
| code: fix 7 bugs | **token-diet (skill+hooks)** | 103,908 | $0.0679 | 247 | 3/3 pass |
| code: debug | No rules | 53,268 | $0.0423 | 310 | 3/3 pass |
| code: debug | caveman (skill+proxy) | 63,259 | $0.0568 | 239 | 3/3 pass |
| code: debug | **token-diet (skill+hooks)** | 79,382 | $0.0499 | 123 | 3/3 pass |
| code: refactor | No rules | 52,439 | $0.0410 | 294 | 3/3 pass, 16.7 lines |
| code: refactor | caveman (skill+proxy) | 45,899 | $0.0514 | 203 | 3/3 pass, 18.0 lines |
| code: refactor | **token-diet (skill+hooks)** | 58,411 | $0.0454 | 133 | 3/3 pass, 12.0 lines |
| 10-turn coding session | No rules | 554,077 | $0.2493 | 3,099 | 3/3 pass |
| 10-turn coding session | caveman (skill+proxy) | 469,605 | $0.2194 | 2,003 | 3/3 pass |
| 10-turn coding session | **token-diet (skill+hooks)** | 522,019 | $0.1796 | 1,393 | 3/3 pass |

- vs caveman with its proxy (full products, commit `c5fea1e`): cheaper on 4 of 4 coding tasks; 10-turn session −18% cost vs caveman (token-diet −28%, caveman −12% vs no rules).
- caveman's proxy sends fewer tokens on some tasks (it compresses tool schemas and results), but output tokens cost far more than cached input, and token-diet writes less output.
- These test outputs are short, so our hook rarely had to cut anything; projects with long logs and builds were not tested.
- One-shot coding tasks: both skills cost more than no rules here (skill load turn).

<details>
<summary><b>1.0.0 and earlier results</b> (Turkish/German cross-model runs, Chisle, caveman skill-only, hook pilots)</summary>


Earlier results (1.0.0, rules r1/r2):

- ✂️ Answers 42–79% shorter than no rules in Turkish and German.
- 🥊 Repeated runs (3 each): shorter than Chisle on all 5 tasks with more content covered. Single runs: shorter than [Chisle](https://github.com/JayPokale/Chisle) in 5 of 6 scenarios, 25% shorter on average.
- ⚡ Head-to-head vs [caveman](https://github.com/JuliusBrussee/caveman) (skill only, real billed usage): shorter replies (−21–61%) and lower billed cost (−4–17%) on 7 of 7 tasks; 10-turn coding session −27% cost vs no rules and −17% vs caveman.
- ✅ No quality loss in testing: 8/8 token-diet runs at full quality; every code run passed 8/8 visible + 7/7 hidden tests.

40 runs, one fresh agent per run, December 2026, models Claude Haiku, Sonnet and Opus. The Turkish and German tables below use `rules r1` for the token-diet condition.

- **chat**: a question about `list` vs `tuple` and mutable default arguments, scored on 6 key concepts.
- **code**: a small trading-bot project with 7 planted bugs, 8 visible tests and 7 hidden tests.
- Conditions: no rules, [Chisle](https://github.com/JayPokale/Chisle), v5.1 (the last Turkish-only version) and token-diet.

### Turkish

**Answer tokens** (user-facing reply, o200k):

| Model | Task | No rules | Chisle | v5.1 | **token-diet** |
|---|---|---:|---:|---:|---:|
| Haiku | chat | 1,016 | 305 | 203 | **214** |
| Haiku | code | 1,046 | 484 | 290 | **248** |
| Sonnet | chat | 663 | 324 | 297 | **352** |
| Sonnet | code | 324 | 255 | 169 | **189** |
| Opus | chat | 777 | 407 | 327 | **296** |
| Opus | code | 518 | 286 | 201 | **210** |

**Tool calls**:

| Model | Task | No rules | Chisle | v5.1 | **token-diet** |
|---|---|---:|---:|---:|---:|
| Haiku | chat | 1 | 2 | 2 | **2** |
| Haiku | code | 16 | 6 | 7 | **4** |
| Sonnet | chat | 1 | 2 | 2 | **2** |
| Sonnet | code | 4 | 6 | 4 | **4** |
| Opus | chat | 1 | 2 | 2 | **2** |
| Opus | code | 4 | 5 | 5 | **6** |

**Quality** (chat: concepts covered; code: visible + hidden tests):

| Model | Task | No rules | Chisle | v5.1 | **token-diet** |
|---|---|---:|---:|---:|---:|
| Haiku | chat | 5/6 | 5/6 | 6/6 | **6/6** |
| Haiku | code | 8/8 + 7/7 | 8/8 + 7/7 | 8/8 + 7/7 | **8/8 + 7/7** |
| Sonnet | chat | 6/6 | 6/6 | 6/6 | **6/6** |
| Sonnet | code | 8/8 + 7/7 | 8/8 + 7/7 | 8/8 + 7/7 | **8/8 + 7/7** |
| Opus | chat | 6/6 | 6/6 | 6/6 | **6/6** |
| Opus | code | 8/8 + 7/7 | 8/8 + 7/7 | 8/8 + 7/7 | **8/8 + 7/7** |

**Context tokens** at the end of each run, as reported by the agent tool (includes the agent's ~70k fixed overhead). This is the context size, not the sum billed across all tool calls:

| Model | Task | No rules | Chisle | v5.1 | **token-diet** |
|---|---|---:|---:|---:|---:|
| Haiku | chat | 73,810 | 75,031 | 74,371 | **75,982** |
| Haiku | code | 84,430 | 84,791 | 82,036 | **80,291** |
| Sonnet | chat | 69,653 | 73,151 | 72,806 | **74,332** |
| Sonnet | code | 75,442 | 77,212 | 75,375 | **77,241** |
| Opus | chat | 72,339 | 73,268 | 72,811 | **74,111** |
| Opus | code | 76,425 | 76,990 | 76,859 | **78,908** |

### German

**Answer tokens**:

| Model | Task | No rules | **token-diet** |
|---|---|---:|---:|
| Sonnet | chat | 937 | **294** |
| Sonnet | code | 404 | **156** |

**Quality**:

| Model | Task | No rules | **token-diet** |
|---|---|---:|---:|
| Sonnet | chat | 6/6 | **6/6** |
| Sonnet | code | 8/8 + 7/7 | **8/8 + 7/7** |

**Context tokens** at the end of each run:

| Model | Task | No rules | **token-diet** |
|---|---|---:|---:|
| Sonnet | chat | 74,194 | **74,326** |
| Sonnet | code | 77,271 | **77,357** |

### Repeated runs (Sonnet, 3 runs each)

Single runs are noisy, so token-diet and Chisle ran 3 times each on 5 tasks, including 3 new ones (debugging, refactoring, a "which library" question). 54 runs in total.

| Task | **rules r2** | rules r1 | Chisle | rules r2 vs Chisle | rules r2 quality | Chisle quality |
|---|---:|---:|---:|---:|---|---|
| chat: list vs tuple | **320** | 307 | 357 | -10% | 18/18 concepts | 18/18 concepts |
| chat: git merge vs rebase | **276** | 333 | 319 | -13% | 18/18 concepts | 15/18 concepts |
| chat: Redux vs Zustand | **234** | 226 | 243 | -4% | 17/18 concepts | 14/18 concepts |
| code: debug (3 bugs) | **105** | 103* | 169 | -38% | 3/3 pass all tests | 3/3 pass all tests |
| code: refactor, keep behavior | **90** | 92* | 134 | -33% | 3/3 pass all tests | 3/3 pass all tests |

\* The rules r1 column uses the [experimental variant](results/rules-token-diet-r1-experiment.md) for code tasks. Its only change concerns concept questions.

#### What changed in rules r2

- With rules r2, replies were shorter than Chisle on 5 of 5 tasks and covered 53/54 chat concepts vs 47/54 (rules r1: 52/54).
- With rules r1, Git answers often repeated their conclusions. The “each point once” rule reduced replies from 333 to 276 tokens with full coverage.
- The stricter rules r1 experiment banned bold labels and bullets. It made Git answers shorter but dropped content (49/54), so we left it out of the release.
- The refactor guidance in rules r2 shortened the code. The mean length fell across revisions, 14.7 → 12.0 non-blank lines (Chisle 11.7). All refactors preserved behavior.
- The single-run gap on list vs tuple reversed over 3 runs. Both rule sets produced shorter replies than Chisle.
- Context tokens at the end of each run sat at 74–76k for every condition; the differences (under 2%) are within the drift between batches, so no total-token claim is made.
- Raw data: [`results/repeats.csv`](results/repeats.csv).

### Long session (10 separate requests, Sonnet)

To see what happens over a real working session, one agent per condition got [10 requests](results/long-session-steps.txt) on a small todo app, **one message at a time** (it could not see the next request): explain the code, fix a bug, add a feature, add tests, a concept question, refactor, edge cases, a CLI command, unique ids, a Turkish README. Both ended with all 8 hidden checks passing.

| | No rules | rules r2 |
|---|---:|---:|
| Replies to the user, 10 turns | 1,577 | **1,013** (−36%) |
| Context growth over the session | 27,910 | 27,052 (-3%) |
| Tool calls | 12 | 23 |

What this means for real use:

- Replies stay 36% shorter turn after turn, with no quality loss.
- Context grew about the same: token-diet's shorter replies were offset by more, smaller tool calls (it used separate edit and write tools where the no-rules agent did everything in one shell command). Part of that gap comes from the benchmark itself, which asked both agents to save each reply to a file.
- So in coding sessions, expect savings mostly on output tokens, not a smaller context. Chat-heavy sessions, where replies are most of the context, gain the most.
- Raw data: [`results/long-session.csv`](results/long-session.csv). One run per condition.

### Long sessions after adding tail support

Claude Code ran the [todo requests](token-diet/scripts/bench/long/steps.txt) one at a time in fresh Sonnet sessions. Each session resumed between turns. The baseline had no extra rules. The other condition loaded the benchmarked rules into the system prompt and enabled the Bash hook with trust limited to its temporary project. Both conditions allowed ordinary pytest commands.

| Three runs per condition | No rules | token-diet + hook | Change |
|---|---:|---:|---:|
| Mean billed tokens | 605,074 | 480,231 | -20.6% |
| Mean estimated list cost (USD) | 0.3161 | 0.2099 | -33.6% |
| Mean context growth | 18,020 | 11,097 | -38.4% |
| Hidden checks passed | 24 | 24 | — |
| Hook rewrites | 0 | 21 | — |
| Rewrites denied | 0 | 0 | — |
| Outputs truncated by the hook | 0 | 0 | — |

**All rewritten commands ran.** None of their outputs exceeded the line cap. The sessions measured the combined effect of the rules and hook, so the differences above cannot be attributed to output truncation. The baseline sessions produced more tests. Both groups passed their visible tests and the same hidden checks. Other commands still encountered permission checks.

The [per-turn results](results/long-session-hooks-repeats.csv) include uncached input, cache writes, cache reads and output. Billed tokens sum those fields across requests. We verified totals against Claude Code's cumulative model usage. List costs account for cache pricing and do not represent a subscription invoice. Context growth compares the last model request of the first turn with that of the final turn, including their outputs. The last rows of the table are totals across sessions.

### Earlier hook pilot

We repeated the todo session in Claude Code with separate, resumed Sonnet sessions for each condition. The diet session loaded the benchmarked rules in the system prompt and enabled the Bash hook.

| Rerun | No rules | token-diet + hook |
|---|---:|---:|
| Context growth | 17,773 | 10,731 |
| Billed tokens including cache reads and writes | 552,737 | 477,379 |
| Estimated list cost (USD) | 0.3094 | 0.2000 |
| Hidden checks passed | 8 | 8 |

**The hook made no rewrites in the rerun.** The agent already piped pytest through `tail`. The sessions differed in generated tests, tool calls and cache reuse, so these results cannot establish savings from filtering. The [per-turn CSV](results/long-session-hooks.csv) includes the pilot where permission checks blocked pytest and the rerun with pytest allowed. We ran the visible and hidden checks separately after each session.

Token counts sum Claude Code's per-turn usage fields. Costs use the change in its cumulative list-price estimate, including cache pricing. Context growth compares the final model request of the first and last turns, including each request's output.

### vs caveman (skill only, real billed usage, Sonnet)

Head-to-head comparison of **No rules**, [caveman](https://github.com/JuliusBrussee/caveman) **skill only** (`skills/caveman/SKILL.md`, commit `c5fea1e`, ~1,086 tokens o200k; no proxy, no hooks) and **token-diet (rules r2)** (~738 tokens o200k) on Claude Sonnet 5.5 (`claude-sonnet-5-5`, medium effort). 57 runs in total: all 6 tasks in `token-diet/scripts/bench/` × 3 runs each + the 10-turn resumed long session (`results/long-session-steps.txt`) × 1 run per condition, run side by side in batches of 3 in isolated Claude Code sessions (`--setting-sources ""`, `--strict-mcp-config`).

Unlike the context-size table above, every token and USD figure here comes from real Anthropic API `usage` (`input_tokens`, `cache_creation_tokens`, `cache_read_tokens`, `output_tokens`, cross-checked against each session transcript) and Claude Code's list-price `cost_usd` with cache pricing.

**User-facing reply tokens (o200k) and quality** (mean of 3 runs; 10-turn sum for long session):

| Task | No rules | caveman (skill) | **token-diet** | vs caveman | Quality (No rules · caveman · token-diet) |
|---|---:|---:|---:|---:|---|
| chat: list vs tuple (×3) | 854 | 503 | **350** | -31% | 18/18 · 18/18 · 18/18 concepts |
| chat: git merge vs rebase (×3) | 700 | 364 | **275** | -24% | 18/18 · 16/18 · 18/18 concepts |
| chat: Redux vs Zustand (×3) | 548 | 314 | **177** | -44% | 18/18 · 18/18 · 15/18 concepts |
| code: tradebot (7 bugs, ×3) | 473 | 357 | **260** | -27% | 3/3 · 3/3 · 3/3 pass (8+7 tests) |
| code: debug (3 bugs, ×3) | 303 | 230 | **119** | -48% | 3/3 · 3/3 · 3/3 pass (6+5 tests) |
| code: refactor (×3) | 272 | 268 | **105** | -61% | 3/3 (15.7L) · 3/3 (17.3L) · 3/3 (11.0L) |
| long session (10 turns, ×1) | 3,093 | 1,780 | **1,398** | -21% | 8/8 · 8/8 · 8/8 hidden checks |

**Real billed output tokens and list cost (USD, cache pricing)**:

| Task | No rules out | caveman out | **token-diet out** | No rules cost | caveman cost | **token-diet cost** | vs caveman | vs No rules |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| chat: list vs tuple (×3) | 1,349 | 894 | **638** | $0.0426 | $0.0484 | **$0.0432** | -11% | +1% |
| chat: git merge vs rebase (×3) | 1,157 | 681 | **557** | $0.0406 | $0.0462 | **$0.0423** | -8% | +4% |
| chat: Redux vs Zustand (×3) | 987 | 624 | **403** | $0.0390 | $0.0457 | **$0.0408** | -11% | +5% |
| code: tradebot (7 bugs, ×3) | 2,129 | 1,680 | **1,689** | $0.0757 | $0.0782 | **$0.0739** | -6% | -2% |
| code: debug (3 bugs, ×3) | 964 | 918 | **763** | $0.0478 | $0.0566 | **$0.0544** | -4% | +14% |
| code: refactor (×3) | 943 | 1,249 | **908** | $0.0459 | $0.0612 | **$0.0557** | -9% | +21% |
| long session (10 turns, ×1) | 11,465 | 8,581 | **6,196** | $0.2508 | $0.2220 | **$0.1837** | -17% | -27% |

What this showed:

- **vs caveman (skill only):** `token-diet` produced shorter replies on 7 of 7 tasks (−21–61%) and lower real billed cost on 7 of 7 tasks (−4–17%). Replies were also 45–68% shorter than no rules across all 7 tasks.
- **10-turn coding session:** once the one-time skill read amortizes across turns, `token-diet` cut real billed cost by 27% vs no rules ($0.1837 vs $0.2508) and 17% vs caveman ($0.2220), cutting billed output tokens by 46% vs no rules and 28% vs caveman, with 8/8 hidden checks passing across all three conditions.
- **Code quality:** every code run passed all visible and hidden tests for all three conditions, and `token-diet` wrote the shortest refactors (11.0 non-blank lines vs 17.3 for caveman and 15.7 for no rules).
- **Where token-diet lost:**
  - On single-turn chat and tiny 2-call code tasks (`debug`, `refactor`), loading any `SKILL.md` costs one extra `Read` round-trip and cache write, so `No rules` was cheaper than both skills on 5 of 6 short tasks (`token-diet` beat `No rules` on `tradebot` and the 10-turn session). On `debug` and `refactor`, `token-diet` also took one extra API round-trip (4.0 vs 3.0 for no rules).
  - On `redux` chat, `token-diet` covered 15/18 concepts vs 18/18 for caveman (total chat coverage: 51/54 vs 52/54 for caveman and 54/54 for no rules).
- Raw data: [`results/vs-caveman.csv`](results/vs-caveman.csv).

</details>

### Honest notes

- Except in the Opus 5.6 tests that use caveman's benchmarks, the tasks, scorers and harness are ours, the tasks are small and most conditions ran 3 times. Treat the numbers as evidence, not proof: the kit is in `token-diet/scripts/bench/` so anyone can re-run it, and independent results are welcome as issues.
- Each condition in the original cross-model benchmark ran **once**. Answer-length gaps are large and consistent; a single run can swing a few dozen tokens (Sonnet chat: 297 with v5.1, 352 with token-diet, near-identical rules).
- **The context figure is dominated by the agent's fixed overhead (~70k)**, which drifted by ~1–2k between batches. Compare totals only within a batch: in the German batch, run side by side, token-diet and no rules are within 0.2%. The Turkish token-diet runs come from a later batch than the no-rules and Chisle runs.
- Loading the rules costs one tool call and ~350 tokens (one extra turn). That is why the skill targets coding and multi-step work; for chat, a preference does the job.
- The language rule is benchmarked in Turkish, German, Arabic, Russian, Chinese, Spanish and Hindi. Chat quality in the last five is judged by a model, not by keyword matching.
- Raw data: [`results/benchmark.csv`](results/benchmark.csv) (also v4 and v5). The shipped rules (rules r3.1) are byte-identical to the ones benchmarked in the 1.1.0 runs ([`results/rules-r3.1-as-benchmarked.md`](results/rules-r3.1-as-benchmarked.md), checked in CI); rules r2 as benchmarked: [`results/rules-token-diet-as-benchmarked.md`](results/rules-token-diet-as-benchmarked.md). The cross-model and German runs above used [rules r1](results/rules-token-diet-r1.md); v5.1 as run: [`results/rules-v5.1-as-benchmarked.md`](results/rules-v5.1-as-benchmarked.md). Re-run it: [`token-diet/scripts/bench/README.md`](token-diet/scripts/bench/README.md).

## Compress your CLAUDE.md

Preview the token counts and diff first. Use `--write` to save after review. The script backs up the original to `CLAUDE.md.orig` and refuses to overwrite an existing backup.

Önce token sayılarını ve değişiklikleri inceleyin. Kaydetmek için `--write` kullanın. Betik özgün dosyayı `CLAUDE.md.orig` olarak yedekler. Mevcut yedeğin üzerine yazmaz.

```bash
python token-diet/scripts/compress_md.py CLAUDE.md
python token-diet/scripts/compress_md.py CLAUDE.md --write
```

Other files / Diğer dosyalar — `AGENTS.md`, `GEMINI.md`, `.cursorrules`, `SPEC.md`.

## Token counter

```bash
pip install tiktoken anthropic
python token-diet/scripts/count_tokens.py --native "Merhaba dünya" --en "Hello world"
```

GPT tokenizers run offline; Claude counts need `ANTHROPIC_API_KEY`.

## Development

```bash
pip install -r requirements-dev.txt
pytest                         # every check CI runs, README claims included
python scripts/build_skill.py  # -> dist/token-diet.skill
```

## Credits

Built on ideas from [Chisle](https://github.com/JayPokale/Chisle) (efficiency ladder, "structure is tokens", billed thinking; MIT, see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)), [caveman](https://github.com/JuliusBrussee/caveman) (capped tool output), [cavekit](https://github.com/JuliusBrussee/cavekit) (durable `SPEC.md`), [claude-token-efficient](https://github.com/drona23/claude-token-efficient) (keep the rule file short) and [repomix](https://github.com/yamadashy/repomix).

## License

[MIT](LICENSE) © 2026 yuSSelSelim
