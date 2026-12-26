# Protocol: token-diet vs caveman on Claude Opus 5.6

Fixed on 2026-12-24, after a 4-task cost pilot of test B and before the measured runs. The pilot (discarded, not in the results) already showed caveman's proxy far cheaper on large file reads and token-diet no cheaper than no rules there.

Who runs it: the token-diet author, so this is not a third-party audit. What makes it more independent than our earlier benchmarks: in tests A and B the tasks, the runner and the pass/fail checks are caveman's own, at commit `95227c7`. Everything needed to re-run is in this folder.

## Arms

| Arm | What it is |
|---|---|
| no rules | plain Claude Code |
| caveman proxy | caveman's proxy + recovery MCP, `trim_level: smart_max` (its published benchmark setup) |
| caveman full | the same + `skills/caveman/SKILL.md` |
| token-diet r3.1 | `SKILL.md` as released in 1.1.0. Rules only, hooks off |
| token-diet r4 | candidate: full sentences, no rules about thinking, comments follow the repository's language |

## Tests

- **A. caveman's `evals/`**: 10 length prompts x 3 repeats and 30 fidelity cases x 1, arms as system prompts exactly as `llm_run.py` builds them (plus its `Answer concisely.` control). No proxy: single-turn questions give it nothing to compress. Metrics: Claude output tokens; fidelity pass rate from caveman's own regex checks.
- **B. caveman's `benchmarks/trim2-bench`**: all 32 tasks, 1 trial (what caveman publishes), rules appended to the system prompt. Metrics: total cost, pass rate.
- **C. our own kit** (`token-diet/scripts/bench/`): 7 tasks x 3 repeats, medium effort, skill loaded with a Read call. Metrics: cost, reply tokens, hidden tests. These tasks are ours, so C alone supports no claim against caveman beyond "on our tasks".
- **Blind judge** for A's length answers: a GPT model through Codex scores shuffled, unlabeled answers for correctness and completeness.

## Decisions made in advance

- Every arm, task and failed run is published. A run is repeated only if the CLI returned no result (rate limit, timeout), and the count is reported.
- "Cheaper" or "shorter" needs a paired bootstrap 95% interval over tasks that excludes zero. Otherwise: no measurable difference.
- A general claim "better than caveman" needs token-diet ahead on cost in both B and C with no lower pass rate. If not, the README says where each one wins.
- r4 replaces r3.1 only if its cost in C is not measurably higher and it passes no fewer checks in A, B and C.

## Changes after the runs started

- **Pilot of C.** One repeat of 2 tasks was run and discarded. It showed caveman paying for a cold cache prefix, so an unmeasured warm-up call per arm was added, which favors caveman.
- **Judge.** Planned as GPT through Codex; its usage limit was exhausted, so Gemini (`gemini-4-neon-high` through the agy CLI) judged instead. No GPT scores exist.
- **Extra caveman arm in C.** The planned arm copies caveman's published benchmark settings (`savings_profile: standard`). caveman ships with a stronger default (`max`), so `caveman (shipped defaults)` was added after the first two repeats of C had been seen, to avoid beating a restrained configuration. B keeps caveman's published settings.
- **Interrupted runs.** 25 of the 84 planned C runs hit the Claude usage limit and returned no result. They were run again from scratch on another account of the same owner. No other run was repeated.
- **Cost bug found and fixed.** Our runner first summed `total_cost_usd` over the turns of a resumed session, but that field is cumulative. Costs now use the last turn and match list price computed from the token counts.

## Second round: the read filter

Test B showed that token-diet does nothing for large files, so we wrote a Claude Code hook that filters Read results. Written down before its first run on test B:

- It was tuned only on our own cases in `read_dev.py` (offline). We had seen caveman's task names, categories and costs from round one, so the test is not fully blind, but the filter was not run on those tasks or adjusted to them.
- Frozen filter, SHA-256: `fa1f18f80336b73740c30af62a99315b235cad53bcda67b2af38caeba8527632`
- New arm in B: `token-diet r3.1 + read filter`, all 32 tasks, 1 trial, same caveman commit, model and settings. The other arms are not run again: their cost is almost all fixed input and barely moves between runs.
- It ships as an opt-in only if it is measurably cheaper than no rules and passes at least as many tasks (31 of 32).
- We call it level with caveman's proxy only if the interval against the proxy includes zero, and better only if it is entirely below zero.
- The first complete run is the published one. A later change to the filter needs a new arm and a new hash, with this one kept.

Result: 31/32 passed, 30% cheaper than no rules, 39% dearer than caveman's proxy. That code is kept as `read_filter_v1.py`.

## Third round: read filter v2 and fresh tasks

After that run we read caveman's task prompts and file sizes to see where v1 lost. From this we changed the filter: it covers every word of the request, follows rare values to their other lines, notices rare statuses and names in repetitive data, and its marker no longer invites a second full read. We added cases of our own with the same traits to `read_dev.py`. So **test B is no longer blind for v2** and cannot by itself support a claim about it.

Test D is the blind one. Its 12 tasks were written by another model (`gemini-4-neon-high`), which was told only what kind of tasks to make, not how either filter works. Written down before we saw the tasks and before any run of v2:

- Frozen filter v2, SHA-256: `ad71758e377a53c646365eb27664b5ac91251f5e7903e17527f7b7699afbe673`
- D, main result: only the Read tool, as in caveman's benchmark. No rules, caveman proxy (its benchmark settings, with its recovery tool), token-diet r3.1 + read filter; 2 runs per task and arm.
- D, second result: Read, Grep, Glob and Bash allowed and nothing said about how to read, 1 run per task and arm. This is closer to daily use, where Claude often doesn't read whole files anyway.
- Tasks are only repaired or dropped for a wrong or ambiguous expected answer, judged from the files and applied to every arm.
- v2 is also run once on test B.
- Rules for claims: as in the second round, applied to D. Fewer passes than no rules in D means we say that it costs quality.

v2 on test B: 31/32 passed, $3.32. That is 31% cheaper than no rules, 35% dearer than caveman's proxy and level with v1 (−3%, interval −12% to +5%).

- A first attempt stopped at the account's usage limit before any task reached the model ($0, no answers). It is not counted.
- Two of the eight shards failed to build (parallel builds shared a temp folder), so their 8 tasks were started afterwards. No task was run twice.
- Claude Code's own prompt prefix was about 9k tokens longer than in the earlier runs (another login). At the cache-read price this adds about $0.002 per request to v2 only. The table is not corrected for it.

Test D, before its first run: the tasks came from the prompt in `fresh/brief.txt`, sent without tool access. `fresh/make_tasks.py` is the reply with three stray brackets removed, the import order in its self-check corrected and its lower size limit eased from 15,000 to 14,000 characters (two tasks are just under). No task text, data or expected answer was changed, and the script confirms every expected answer from the files. An answer passes only if every field matches exactly.

Test D result: every arm passed every run (24/24 and 12/12) and no interval between two arms excludes zero. The filter is not measurably cheaper than no rules (−3%, −11% to +3%; with all tools +2%, −3% to +8%), so by the rule above **it does not ship**. It was taken out of the skill and its installer and stays here as `read_filter_v2.py`. By the same rule it is level with caveman's proxy on D, and behind it on B.

One caveman run (task 05, all tools) hung because the model started a `cat` that waited for input, and we stopped it. It still returned a right answer ($0.089). A repeat in the same folder read the first try's prompt cache ($0.041), so neither counts; the row in the table is a repeat in a new folder ($0.062). With either discarded value the comparison with no rules would be −4% or −9%, and no conclusion changes.

## Fourth round: read filter v3

v3 was developed on tests B and D, which are now both tuning sets. What we changed, from traces of what Claude did:

- Claude Code cuts very long files after one page and tells Claude to read on. The filter had shortened only that page and Claude then fetched the rest. v3 filters the whole file.
- A gap marker now says when every missing line differs from a shown line only in its numbers.
- Files from 2,500 characters are shortened (was 6,000). A small text that the request touches everywhere is left whole.
- Fewer near-identical neighbours in repetitive logs. A plain `cat FILE` through Bash is treated like Read.
- We did not touch requests that ask for a file "in full", although caveman saves on one such task (`codemode_oversized_log`).

Written down before we opened the tasks of test E and before any run of the frozen version on them:

- Frozen filter v3, SHA-256: `72000716428f54507206a7b72ae9fc6c2eb35d24074c3520bda58656f57405d6`
- **Test E**: 20 new tasks from the brief used for D with other subjects (`fresh/brief-a.txt`, `fresh/brief-b.txt`). Gemini's credits and Codex's quota were used up, so two isolated Claude Sonnet 5.6 sessions wrote them. They were told nothing about either filter. This is less independent than D.
- Arms, all run side by side: no rules, caveman proxy, caveman full (proxy and skill), read filter, token-diet r3.1 + read filter. We compare like with like: filter with proxy, full product with full product.
- Main result: Read tool only. Second result: Read, Grep, Glob and Bash. 1 run per task, arm and mode.
- Test B is run again with the same five arms side by side, as a tuning-set result.
- The filter ships as an opt-in only if, with the Read tool only, it is measurably cheaper than no rules (interval entirely below zero) and passes at least as many tasks.
- Level with caveman: the interval includes zero. Better: entirely below zero. Behind: entirely above.
- Tasks are repaired or dropped only for a wrong or ambiguous expected answer, judged from the files and applied to every arm. The first complete run is the published one.

Test E result (`results/opus56-fresh-v3.csv`): every arm answered 20/20 in both modes.

- Read tool only: the filter is **better than caveman's proxy**, and token-diet with the filter **better than caveman full**, by the rule above. Against no rules the filter is level, so **it does not ship**.
- All reading tools: no arm is measurably different from no rules, and ours are level with their caveman counterparts.
- The side-by-side repeat of test B was stopped after a few runs to spare the account's quota, so there is no published v3 result on B.

Test D table (filter v2, 12 tasks):

| 12 blind tasks, Opus 5.6 | Total cost | vs no rules (95% CI) | vs caveman proxy (95% CI) | Passed |
|---|---:|---:|---:|---:|
| Read tool only: No rules | $1.98 | — | −6% (−14% to +8%) | 24/24 |
| Read tool only: caveman proxy | $2.11 | +6% (−7% to +16%) | — | 24/24 |
| Read tool only: token-diet r3.1 + read filter | $1.92 | −3% (−11% to +3%) | −9% (−17% to +5%) | 24/24 |
| all reading tools: No rules | $1.03 | — | +7% (−1% to +17%) | 12/12 |
| all reading tools: caveman proxy | $0.96 | −7% (−15% to +1%) | — | 12/12 |
| all reading tools: token-diet r3.1 + read filter | $1.05 | +2% (−3% to +8%) | +9% (−1% to +21%) | 12/12 |

## Fifth round: more complete answers

token-diet's answers were judged less complete than caveman's in test A, so we tried three wordings of the `Concepts` rule. This is tuning, not a blind test: the same 10 questions, 1 answer per question, and two blind votes by Claude Sonnet 5.6 (Gemini was not available), so the scores can't be compared with test A. The vote for r7 stopped at our spending cap after 17 of 20 calls.

- r5: "Concepts: only what was asked, usually 150–250 words. Cut words, not points: keep how it works, typical numbers or defaults, the common pitfalls with their fix, and a minimal example when code is the fix."
- r6: "Concepts: only what was asked, ~180 words, one line per point. Cut words, not points: how it works, a typical number or default, the 2–4 pitfalls people really hit, each with its fix. Code only when it is the fix, a few lines."
- r7: "Concepts: only what was asked, ~170 words, in short plain sentences: no arrows, no stacked parentheses. Drop side points, not essentials: how it works, when it matters, and the 2–3 pitfalls people really hit, each with its fix. Code only when it is the fix, a few lines."

| Rule | Output tokens (r3.1: 483, caveman: 556) | Completeness vs r3.1 (95% CI) | Readability vs r3.1 (95% CI) |
|---|---:|---:|---:|
| r5 | 664 | +1.35 (+1.05 to +1.60) | −1.05 (−1.35 to −0.75) |
| r6 | 551 | +0.75 (+0.30 to +1.20) | −0.75 (−1.00 to −0.50) |
| r7 | 462 | −0.56 (−1.11 to +0.00) | +0.11 (−0.22 to +0.44) |

Set before r7 ran: release only if it is measurably more complete than r3.1, not measurably harder to read, and no longer than caveman. None passed, so r3.1 stays and we did not run the coding kit. Scores: `results/opus56-concepts.csv`.

## Sixth round: rules r8 and read filter v4

**r8** combines what r6 kept with how r7 wrote: "Concepts: only what was asked, ~200 words, in short plain sentences with one fact each: no arrows, no stacked parentheses. Cut words, not points: how it works, a typical number or default, and the pitfalls people really hit, each with its fix. Code only when it is the fix, a few lines." It was tested on 10 new questions written by Claude Sonnet 5.6, three arms side by side, two blind Sonnet votes per question:

| 10 new questions | Output tokens | Correct | Complete | Readable |
|---|---:|---:|---:|---:|
| caveman | 535 | 9.05 | 8.90 | 8.50 |
| token-diet r3.1 | 428 | 9.25 | 8.20 | 8.90 |
| token-diet r8 | 544 | 9.05 | 9.15 | 8.85 |

r8 is measurably more complete than r3.1 (+0.95, +0.60 to +1.35) and as readable, but 27% longer and slightly less correct (−0.20, −0.35 to −0.05). Against caveman no difference is measurable, and the length is the same.

**v4** was developed offline on the files of tests B, D and E. Changes over v3:

- JSON and JSON Lines are shown complete, with the keys of similar records written once. Not when the request is an edit, or when a number would be written differently.
- Gaps name the lines that contain the request's identifiers, so Claude needn't open a gap to rule it out.
- `total_...` and `..._count` in a request count as asking for the whole file.

Written down before any paid run of v4:

- Frozen filter v4, SHA-256: `7f58485c973160e5fbc57235187d3872549ae467f0d897e853912d82c20ed991`. Frozen rules: `rules/token-diet-r8.md`.
- **Test B, our arm only** (r8 + v4, 32 tasks, 1 run). It is compared with the recorded caveman full run ($2.92, 31/32) from an earlier hour, and B is a tuning set, so it is not proof. If our total is above $2.92 or fewer than 31 tasks pass, we stop here.
- **Test F**: new tasks written by an isolated Claude Sonnet 5.6 session that knows nothing about either filter, from the brief used for D and E with other subjects. Arms side by side: no rules, caveman full, r8 + v4. Read tool only, 1 run each. 12 tasks, or 10 if the budget requires it.
- The test F tasks were written after v4 and r8 were frozen (`fresh/brief-c.txt`, `fresh/make_tasks_c.py`, SHA-256 `57374dad5deb2a468d8bcebadbdd38044279e1e7b8dc6c71b0ecbe4529208daf`). We read them for ambiguity before the run and changed nothing. All 12 are used.
- **New release rule, looser than before.** v3 had to be measurably cheaper than no rules and wasn't. v4 ships as an opt-in if on test F it is measurably cheaper than caveman full, not measurably dearer than no rules, and passes at least as many tasks as both. We changed this after seeing v3's result, because an opt-in that costs nothing on mixed work and saves on logs is useful.
- The result of test F is published whatever it is.
- Test B result, before test F started: 31/32 passed (the task every arm fails), $1.96 billed, **$2.75 at the price of the recorded runs**. That is −43% (−53% to −31%) against no rules, −6% (−15% to +5%) against caveman full, +12% (+1% to +26%) against caveman's proxy alone (`results/opus56-trim2-v4.csv`). The stop condition is not met, so test F runs.
- Everything above was public before test F ran: commit `f21d4c0` on the branch `opus56-benchmark`.
- These runs are billed to an API key, where Claude Code uses the 5-minute cache ($5 per million written tokens). Earlier runs used the 1-hour cache ($8). For the comparison with the recorded caveman run on B we price our cache writes at $8 as well.

Test F result (`results/opus56-fresh-v4.csv`, first and only run):

| 12 blind tasks, Read tool only, API prices | Total cost | vs no rules (95% CI) | vs caveman full (95% CI) | Passed |
|---|---:|---:|---:|---:|
| No rules | $1.17 | — | −17% (−28% to +6%) | 12/12 |
| caveman full | $1.41 | +20% (−5% to +39%) | — | 12/12 |
| token-diet r8 + read filter v4 | $1.10 | −7% (−23% to +5%) | −22% (−29% to −14%) | 12/12 |

- All three release conditions hold, so **v4 ships as an opt-in**.
- It was cheaper than caveman full on 12 of 12 tasks. Against no rules it was cheaper on only 2 of 12: two large files (`media_transcode_trace`, `factory_quality_json`) gave the whole saving, the other tasks cost a little more. So expect a gain on long logs and JSON, not on every file.
- Limits: 12 tasks, 1 run each, tasks written by another Claude model, Read tool only, and we ran it ourselves.

**Coding check for r8**, written before it ran: r3.1 and r8 side by side on the 4 coding tasks of our kit (debug, refactor, tradebot, 10-turn session), 3 runs each, no hooks. r8 replaces r3.1 only if every hidden test passes, its total is at most 5% above r3.1, and the interval isn't entirely above zero. Otherwise r3.1 stays and the read filter ships with it.

Coding check result (`results/opus56-kit-r8.csv`, 24 runs): every hidden test passed, but r8 cost +6% (+3% to +19%) against r3.1. That breaks two of the three conditions, so **r3.1 stays**, and the filter ships with it. r3.1 and r8 differ only in the `Concepts` line. The combination r3.1 + v4 itself was not measured.

**r9** changes one sentence of r3.1: "technical terms stay English" became "in natural sentences and the everyday words its speakers use; keep English only for code, names and terms with no common word there". We changed it after reading Turkish answers full of English words. Rule set before the coding check ran: r9 ships if every hidden test passes and its total is at most 3% above r3.1.

Result (`results/opus56-kit-r9.csv`, debug, refactor and tradebot, 2 runs each, side by side with r3.1): every hidden test passed, cost +2% (−2% to +5%). So **r9 ships**. This is a smaller check than the one for r8. The 10-turn session was not run with r9, because our API credit ran out, and the wording was judged by reading 12 answers, not by blind judges.

Test E tables (filter v3, 20 tasks):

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

## Seventh round: rules r10

Written before any r10 answer existed. All Claude runs use the subscription, not an API key, so the round is small.

**r10** is r9 with one line changed, `Concepts`. It takes r8's wording, which was more complete but slightly less correct, and asks only for numbers Claude is sure of (`rules/token-diet-r10.md`).

- **Stage 1**: 10 new questions in Turkish, written by Gemini through the agy CLI, which sees neither rule. r9 and r10 side by side on Opus 5.6, 1 answer each, 2 blind Gemini votes per question with different shuffles. r10 passes if it is measurably more complete (95% interval above zero) and neither measurably less correct nor measurably harder to read.
- **Stage 2, only if stage 1 passes**: r9 and r10 on the 4 coding tasks of our kit, 2 runs each, plus 2 runs of the 10-turn session with no rules. r10 ships if every hidden test passes and its total is at most 3% above r9. The same runs supply the 10-turn figure that r9 lacks.
- If stage 1 fails, r9 stays, and only the 10-turn session runs, with r9 and with no rules.

Stage 1 result (`results/opus56-concepts-tr.csv`): r10 was more complete (+0.95, +0.70 to +1.20), as correct (−0.05, −0.30 to +0.20) and **measurably harder to read** (−0.40, −0.70 to −0.10), with 33% more output tokens. It fails the rule set above, so stage 2 did not run for r10. Its answers listed up to five pitfalls each.

**r11**, one last candidate, written before any r11 answer existed: r9 with "~160 words, in short plain sentences without arrows. Cover how it works, when it matters, and the one pitfall people hit most, with its fix; drop the rest" (`rules/token-diet-r11.md`). Same stage 1 with 10 other questions, same conditions, same stage 2. If it fails, r9 stays and we stop changing this line.

Stage 1 result for r11: worse than r9 on every mark: complete −1.00 (−1.55 to −0.50), readable −0.55 (−0.80 to −0.30), correct −0.35 (−0.70 to +0.05). It fails, so **r9 stays** and this line is not changed again.

**10-turn session with r9** (`results/opus56-kit-r9-session.csv`, 2 runs each, side by side): $0.85 with r9 against $1.00 with no rules, −16%. Both r9 runs were cheaper than both runs without rules, and every hidden check passed (8/8 in all four). Two runs per side are few; no interval is given.

**Shell output, replayed offline, no Claude runs.** We asked whether a filter for every long shell result would pay. We replayed the author's own Claude Code transcripts (332, split in two halves) and cut each Bash result to 6,000 characters. Even if Claude never missed a cut line, that saves 2–4% of the session cost. If every cut line whose words turn up later costs one more step to fetch it, 0.3–1.1% is left. Choosing lines by relevance was no better than keeping the start and the end. So we did not build it. These are one person's sessions and an estimate, not a measurement.

## Eighth round: the unreleased plugin against the published one

Written before any of these runs. The published plugin (`f51f617`) has the same rules for the main session, so only what is new is compared. All runs use the subscription.

- **Subagents.** Claude Haiku 5.5 passes one coding task to one Sonnet 5.6 subagent. Three arms: no hook (published), the `SubagentStart` hook with r9 (`hook`), the same hook plus one line that asks for fewer steps (`hook+batch`). Tasks: debug, refactor and tradebot of our kit, 3 runs each. Measured: the cost and the number of requests of the subagent, hidden tests. A hook ships if every hidden test passes and its subagent total is below the published one; `hook+batch` replaces `hook` only if it is at least 3% cheaper.
- **Coming back after a break.** Two Haiku 5.5 sessions side by side with the same six files read (over 100,000 tokens), left alone for 65 minutes with the default settings, one with `keep-warm`. Measured: the cost of the first message afterwards, with the refresh added. One run per arm, because each takes more than an hour; the price of a cache write and a cache read is fixed, so this checks that the mechanism works at real time, not how much a user saves.

Subagents, first result (`results/opus56-subagents.csv`, round 1): $0.269 with the hook against $0.325 published, −17% (−38% to +10%), every hidden test passed. `hook+batch` cost 4% more than `hook`, so that line is dropped. The interval includes zero and one dear published run gives much of the gap. So, before any further run: a **confirmation** with new runs only, `published` against `hook`, 6 runs per task and arm. Its result is reported on its own and is the one we quote.

Confirmation (round 2, 36 new runs): $0.475 with the hook against $0.642 published, **−26% (−34% to −16%)**, 39% fewer output tokens, 14% fewer requests, every hidden test passed. So **the hook ships**. The gain is not even: tradebot −41%, refactor −22%, debug +16% (a fix of a few lines, about half a cent). The tasks are small and the published arm never loaded the skill by itself; a subagent that is told to load it already has part of this gain.

Coming back after a break (`results/keep-warm-break.csv`): both sessions held 142,650 tokens and were left alone for 68 minutes. Without the hook the next message wrote 123,575 tokens again. With it, one refresh after 52 minutes and the next message together wrote 341 and read the rest. At Haiku's price ratios (read 0.1, one-hour write 2, output 5 times fresh input) the break cost **88% less, refresh included**; at those of Opus 5.6 (read 0.05) it would be 94%. One run per arm.

## Ninth round: are the 1.2.0 figures repeatable?

Written before any of these runs. Every figure below rested on few runs or small tasks. New runs only, on the subscription; whatever comes out is published and replaces the older figure in the README if it is less favorable.

- **10-turn session**, no rules against r9: 4 new runs each. The claim (16% cheaper) holds if the 95% interval of the new runs stays below zero.
- **Subagents on a larger task**: a copy of the boltons library with six planted bugs, one new function, tests and a changelog to write, done by a Sonnet 5.6 subagent. The plugin before 1.2.0 (no hook) against the 1.2.0 hook, 5 runs each, seven hidden tests. It holds if the interval stays below zero and the hook passes as many hidden tests.
- **Coming back after a break**: four more Haiku sessions with `keep-warm`, three with a break of 70 minutes and one of 120 minutes (two refreshes), and one without for each length. It holds if all four are read from the cache on return.
- **What keep-warm is worth in practice**: a replay of the author's sessions, once as if the computer never slept and once with the sleep times from the power log, where the log reaches. This is a simulation, not a proof.

Results so far:

- **10-turn session** (`results/opus56-kit-r9-session.csv`, round 9): −15% (−20% to −11%), 32% shorter answers, 8/8 hidden checks in all eight runs. The claim holds; the README figure becomes 15%.
- **Subagents, larger task** (`results/opus56-subagents.csv`, round 3): $0.44 with the hook against $0.74 without, −40% (−51% to −21%), 7/7 hidden tests in all ten runs. The claim holds; the README keeps the lower 26%.
- **keep-warm, replay**: +5.2% (+3.5% to +7.3%) over all sessions if the computer never slept, +3.0% (+0.3% to +3.5%) over the 8 sessions since 19 December with the real sleep times. That is less than the 5.5% quoted in 1.2.0.
- **Coming back after a break** (`results/keep-warm-break.csv`, round 9): the first attempt was stopped after 35 minutes, before any refresh was due, because the computer was needed. The repeat had three sessions with `keep-warm` and one without, 70 minutes each; the 120-minute sessions were left out for time. All three were read whole from the cache on return (36 tokens written, against 11,828 without). The sessions were small (31,000 tokens), so the saving was 73%, not 88%. With round 8 that is 4 of 4. The claim holds for the mechanism.
- **In daily use** the author's first three long breaks gained nothing: one was half an hour longer than the hook covers, and in two the lid was closed. What it is worth depends on the user's habits, not on the mechanism.

## Tenth round: a fresh start from a handoff

Written before any of these runs. Idea: after a break of more than an hour, a new session with a 9,500-character handoff (`fresh_start.py`, made by a script) replaces the rewrite of the whole conversation. The replay of the author's sessions says −12% to −15% (newer half −6% to −8%) if Claude reads 40,000–80,000 tokens again after each start. A compaction limit of 200,000–300,000 tokens was not reliably cheaper in the same replay and is dropped.

- **Runs**: `run_fresh_start.py`, Opus 5.6, 4 pairs. One session does steps 1–6 of the 10-turn task; then the same state continues twice through steps 7–10: with the whole conversation, and in a new session with only the handoff. Two instructions are given only in the conversation, in steps 2 and 4, and are due in steps 8 and 10.
- **It passes** if the handoff side loses no hidden test in total and follows at least 7 of the 8 instructions, or as many as the other side if that is fewer.
- **Also reported**: tokens and requests of both sides. The session is small, so its cost says little about large ones; what Claude reads again is the number the replay needs.

Result (`results/opus56-fresh-start.csv`): passed. 32/32 hidden tests and 8/8 instructions on both sides. The handoff side wrote 6,100 more tokens to the cache and took 1.5 more requests per run, far below the 40,000–80,000 tokens assumed.

**Large real sessions**, written before the runs: two of the author's own sessions of about 180,000–215,000 tokens, chosen by size only. Each is asked where the work stands, which of the user's decisions still hold and what comes next: once resumed whole, once in a new session with the handoff, both with read-only tools. A blind Claude judge lists the facts of both answers. It passes if in both sessions the handoff answer names the same current task and next step, and contradicts nothing. The answers are private and are not published; only the counts are.

Result (`results/opus56-fresh-start-large.csv`): passed. Both sessions, judged in both orders: same task, same next step, no contradiction. The two answers shared 17–18 of 26–31 facts; the handoff answer missed 5–9 details (mostly house rules and side notes) and had 4–6 the other left out. Coming back cost $0.55 instead of $3.25 for the two, 83% less. The handoff quotes short conversations at greater length since the small test above. Two sessions of one person is a small sample.

## Eleventh round: r9 directly against caveman

Written before any of these runs. The 16% in the README was measured with r3.1; r9 was only compared with no rules. So: r9 against caveman at `95227c7` (its newest commit on 27 December 2026) with skill and proxy at its shipped defaults, cache warming off because nothing pauses. The four coding tasks of our kit (tradebot, debug, refactor, 10-turn session), 3 new runs each, Opus 5.6, both sides at the same time.

- **r9 is cheaper** if the 95% interval of the summed cost (bootstrap over the runs within each task) stays below zero and it passes at least as many hidden tests. Otherwise the README says that there is no measurable difference, or that caveman is cheaper.
- These are our own small tasks. They say nothing about long files, where caveman's proxy was ahead on its own benchmark.

Result (`results/opus56-kit-r9-vs-caveman.csv`): r9 is cheaper, −12% (−17% to −7%), on all four tasks (tradebot −13%, debug −10%, refactor −7%, 10-turn session −13%). Both sides passed every hidden test in all 24 runs. Replies were 24% shorter. In two of its three 10-turn sessions r9 left fewer tests of its own in the project (10 against 22–25). The README now quotes 12% instead of 16%.

## Twelfth round: what a plain /clear forgets

Written before the runs. A reader pointed out that `/clear` alone avoids the cost too. It does. The question is what it loses in the middle of a task: the four half-done projects of the tenth round go through steps 7–10 once more in a new session that gets nothing, on the same rules and checks. Reported: how many of the 8 instructions given only in the conversation are followed (with the handoff: 8), hidden tests (32) and tokens. The two instructions were put there to test memory, so this shows that a gap exists, not how often it matters in practice. When a task is finished there is nothing to lose, and `/clear` is the better choice.

Result (`results/opus56-fresh-start.csv`, arm `cleared`): 0 of 8 instructions followed, against 8 of 8 with the handoff and with the whole conversation. Hidden tests 32 of 32 in all three, so nothing looks wrong. Steps 7–10 cost $0.21 per run after a plain clear and $0.23 with the handoff.

## Re-run it

Needs Claude Code (logged in), Go 1.26, Python 3.10+ with `tiktoken` and `pytest`, and the agy CLI for the judge. The measured runs came to roughly $105 at Opus 5.6 list price.

```bash
git clone https://github.com/JuliusBrussee/caveman cave && git -C cave checkout 95227c7
git -C cave apply ../bench-independent/caveman-harness.patch     # adds the rules arms, changes no task or check
cp cave/skills/caveman/SKILL.md bench-independent/rules/caveman.md
export RULES_CAVEMAN=$PWD/bench-independent/rules/caveman.md RULES_TOKEN_DIET=$PWD/bench-independent/rules/token-diet-r3.1.md \
       RULES_TOKEN_DIET_NEXT=$PWD/bench-independent/rules/token-diet-r4.md CAVEMAN_OFFLINE=1 CAVEMAN_TELEMETRY=0

python bench-independent/run_evals.py cave bench-independent/rules out/a                                   # test A
(cd cave && go run ./benchmarks/trim2-bench --mode claude --model claude-opus-5-6 --trials 1 --out "$OLDPWD/out/b/s1" \
   --arms direct,caveman,caveman_full,token_diet,token_diet_next)                                          # test B
(cd cave && go build -o ../caveman-proxy ./proxy/cmd/caveman-proxy && go build -o ../caveman-mcp ./mcp/cmd/caveman-mcp)
python bench-independent/run_kit.py bench-independent/rules out/c --proxy ./caveman-proxy --mcp ./caveman-mcp   # test C
python bench-independent/fresh/make_tasks.py out/fresh-tasks                                               # test D tasks
for m in "read --reps 2" "free --reps 1"; do python bench-independent/run_fresh.py out/fresh-tasks out/d --proxy ./caveman-proxy --mcp ./caveman-mcp --mode ${=m} --hook bench-independent/read_filter_v2.py --arms none,caveman,token-diet; done   # test D (zsh)
mkdir -p out/e-tasks                                                                                       # test E tasks
for k in a b; do python bench-independent/fresh/make_tasks_$k.py out/e-$k; for t in out/e-$k/*/; do cp -r "$t" "out/e-tasks/$k-$(basename "$t")"; done; done
for m in read free; do python bench-independent/run_fresh.py out/e-tasks out/e --proxy ./caveman-proxy --mcp ./caveman-mcp --mode $m --reps 1 --hook bench-independent/read_filter_v3.py; done   # test E
python bench-independent/fresh/make_tasks_c.py out/f-tasks                                                 # test F
python bench-independent/run_fresh.py out/f-tasks out/f --proxy ./caveman-proxy --mcp ./caveman-mcp --mode read --reps 1 --hook bench-independent/read_filter_v4.py --rules bench-independent/rules/token-diet-r8.md --arms none,caveman-full,token-diet
python bench-independent/run_kit.py bench-independent/rules out/k --tasks debug,refactor,tradebot,long_session --conds "rules r3.1,rules r8"   # coding check
python bench-independent/collect.py cave out && python bench-independent/judge.py cave out/judge
python bench-independent/report.py                                                                         # the README tables
for r in "r10" "r11 out/r10"; do python bench-independent/run_concepts.py out/${r%% *} ${=r}; done                 # seventh round (zsh)
python bench-independent/run_kit.py bench-independent/rules out/s --tasks long_session --conds "No rules,rules r9" --reps 2
python bench-independent/run_subagents.py out/sub1 3 && python bench-independent/run_subagents.py out/sub2 6 published,hook   # eighth round
```

We ran B in 8 parallel shards (`--tasks`), one proxy per shard and arm. `rules/caveman.md` is not copied into this repository.
