# Development handoff

Archived before the first release. Paths refer to the repository root. See the [README](../README.md) for current results.

For the next agent (Codex, Antigravity or Claude). Read this, `README.md` and `token-diet/SKILL.md` first. Work in English; report to the owner (Selim) briefly in Turkish.

## Goal

Make token-diet measurably better than [caveman](https://github.com/JuliusBrussee/caveman) (127k stars) on the things caveman does, and keep what caveman lacks (non-English focus, every README claim tested in CI).

## Ground rules

1. **No claim without data.** Every number in README must come from `results/*.csv` and be guarded by a test in `tests/test_repo.py` (see the existing tests for the pattern). CI must stay green.
2. **Clean-room.** caveman is Apache-2.0 + MIT with trademarks (see its `LICENSING.md`, `TRADEMARKS.md`). Read it for ideas, don't copy code or text. Credit ideas in README "Credits".
3. **Measure billed tokens, not context size.** The subagent "tokens" figure used so far is the context size at the end of a run, NOT the sum billed across calls. For new benchmarks use real usage: Anthropic API `usage` per request (input, cache_read, cache_creation, output), `npx ccusage` for Claude Code sessions, or Codex's own usage log. Report cost with cache pricing (cache read ≈ 0.1× input, output ≈ 5× input).
4. **Run small first.** Each agent run costs ~75k+ tokens. Batch ≤5 at a time. The owner's usage limit is tight.
5. **Ship only tested rules.** `tests/test_repo.py::test_shipped_rules_are_the_benchmarked_rules_but_for_one_sentence` pins `SKILL.md` to `results/rules-r3.1-as-benchmarked.md` (+ `references/more.md`), except for the one sentence r9 changed. Change rules → re-run the benchmark → update both.

## What we know (Dec 2026)

- rules r2 vs Chisle: replies 4–38% shorter on 5 tasks × 3 runs, more chat content covered (53/54 vs 47/54), same code quality. See README.
- Long session (10 separate requests): replies −36%, but **context growth was the same** (27.9k vs 27.1k). Shorter replies were offset by more tool calls. In coding sessions the context is dominated by **tool outputs**, not replies.
- caveman's own numbers back this: its 42.9% cost cut comes mostly from compressing **fresh tool outputs** (uncached, full price), while total input tokens fell only 16.3%.

## caveman feature map → our plan

| caveman | What it does | Our answer | Priority |
|---|---|---|---|
| `/caveman`, `/ultracave`, `/megacave` | Terse-speech levels | Add `level: lite/full/ultra` to SKILL.md; benchmark each | P2 |
| Proxy `engine/` (Go) with compressors | Rewrites tool outputs before the model sees them | **Hooks, not a proxy**: see P0 below | **P0** |
| `/caveman-compress` | Compresses memory files (CLAUDE.md etc.) | `scripts/compress_md.py`: lossless-ish rewrite of CLAUDE.md/AGENTS.md into terse English; measure tokens before/after | P1 |
| `/caveman-stats` | Shows savings | `scripts/stats.py` reading ccusage JSON (`npx ccusage --json`) | P1 |
| `/caveman-commit`, `/caveman-review` | Terse commit messages / reviews | Two small skills or SKILL.md sections | P3 |
| Plugins for Claude Code, Codex, Cursor, Gemini, Aider | Multi-agent install | `install.sh`: copies SKILL.md into each agent's config (`~/.claude/skills/`, Codex `AGENTS.md`, Cursor rules, `GEMINI.md`) | P1 |
| cavecrew sub-agents | Builder/investigator/reviewer with terse briefs | Only if benchmark shows gain | P3 |
| Benchmarks with bootstrap CI | 32 tasks, Sonnet | Extend our kit: ≥10 tasks, ≥3 runs, report mean ± CI | P0 |

## P0 tasks

### P0-a. Head-to-head benchmark: no rules vs caveman (skill only) vs token-diet

- Install caveman's skill only (its README: "Only want this rock? The skill alone, no proxy"). Don't install its proxy for this comparison.
- Tasks: everything in `token-diet/scripts/bench/` (tradebot, debug, refactor, 3 chat questions) + the 10-step long session in `results/long-session-steps.txt` (send each step as a separate message).
- Measure: reply tokens, billed tokens (rule 3), tool calls, hidden tests, chat concept coverage.
- Output: `results/vs-caveman.csv` + README section + tests. Publish even if caveman wins somewhere; then fix that weakness.

### P0-b. Tool-output diet via hooks

Goal: cut fresh tool-output tokens in coding sessions without a proxy.

- Check the current Claude Code hooks docs (https://docs.claude.com) for what `PreToolUse` and `PostToolUse` can change. If `PreToolUse` can rewrite Bash input, wrap noisy commands (`pytest`, `npm test`, `cargo build`, `git log`, `ls -R`, `find`) to keep failures + summary (e.g. `pytest -q 2>&1 | tail -30`), and cap any output at N lines with a "[truncated N lines]" marker.
- Same for Codex hooks (caveman ships `.codex/hooks.json`; read Codex docs, don't copy).
- Never filter output the agent explicitly asked for in full; add an escape (`TOKEN_DIET_RAW=1`).
- Ship as `token-diet/hooks/` + install instructions. Test hooks with unit tests (feed sample outputs, assert kept lines: errors, failing test names, final summary).
- Re-run the long session: success = context growth clearly below no-rules (target ≥25% less), hidden checks still 8/8.

### P0-c. Fewer tool round-trips

Long-session data: token-diet used 23 tool calls vs 12. Try a rule: "Combine an edit's verification in the same shell call (`... && python -m pytest -q | tail -20`); one Write per file". Benchmark it; ship only if billed tokens drop and quality holds.

## Where the data lives

- `results/benchmark.csv`: 40 cross-model runs (Haiku/Sonnet/Opus, Turkish + German), rules r1
- `results/repeats.csv`: 54 Sonnet runs, 3 per condition, 5 tasks, rules r1 / rules r1 (experiment) / rules r2 / Chisle
- `results/long-session.csv`: 10-turn session, no rules vs rules r2
- `scripts/make_tables.py`: renders README tables from the CSVs; `pytest` checks they match

## Suggested split

- **Codex**: P0-b (hooks + unit tests) and `install.sh` (P1). It's code-heavy.
- **Antigravity**: P0-a benchmark runs and `results/vs-caveman.csv`, then README/tests update.
- Whoever finishes first: P0-c, then P1 `compress_md.py` and `stats.py`.

Definition of done: `pytest` green, `ruff check .` clean, README numbers all tested, and `results/vs-caveman.csv` shows token-diet ahead on reply tokens AND billed tokens in coding sessions, with equal quality.
