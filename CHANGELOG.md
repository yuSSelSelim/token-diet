# Changelog

## 1.4.0
- `fresh-start` keeps rules you gave early in a long session ("don't touch this pivot"), word for word, even when their message no longer fits into the handoff. Recognised in English and Turkish. Reported by a reader on Reddit.
- The `fresh-start` handoff lists uncommitted files from `git status`, also those changed by a command or a subagent, and keeps failed attempts you named ("we tried Redis and it broke prod"). Suggested by a reader on Reddit.
- After a long session the `fresh-start` handoff comes in two parts, so that all your earlier messages arrive, not only the latest: 904 of 904 in the author's 12 long sessions, 366 before. In 5 of 5 runs Claude followed limits named 140 messages earlier; with the first part alone in 0 of 5 (Haiku 5.5, one session, `docs/HOOKS.md`).
- `fresh-start` no longer gives a session the handoff of another one in the same folder, and one unreadable transcript row no longer costs the handoff.
- `fresh-start` no longer loses messages you sent while Claude was working.
- `token-diet/scripts/break_cost.py` shows from your own transcripts how often you come back to a large session after its cache is gone, how long you were away and what it cost. No tokens, no network.
- Measured what a plain `/clear` forgets in the middle of a task: 0 of 8 instructions given only in the conversation were still followed, against 8 of 8 with the `fresh-start` handoff.

## 1.3.0
- New, opt-in: the `fresh-start` plugin (or `./install.sh claude --fresh-start`). After a break of more than an hour in a large session it offers to continue in a new session from a short handoff, written by a script without a model call. Coming back to two real sessions of about 200,000 tokens cost 83% less; in 4 paired coding sessions no hidden test and no instruction was lost. It also works when the computer was asleep, where `keep-warm` cannot.
- Rules r9, unchanged in this release, directly against the current caveman (`95227c7`, skill and proxy at its defaults) on our 4 coding tasks: 12% cheaper (−17% to −7%, 3 runs each), every hidden test passed on both sides. The 16% quoted before was measured with r3.1.
- A lower compaction limit was not built: in the replay it was not reliably cheaper, because Claude reads again what it forgot.
- The 1.2.0 figures were measured again with new runs. 10-turn session: 15% cheaper than no rules (−20% to −11%, 4 runs each; 1.2.0 said 16%). Subagent on a larger task: 40% cheaper than without the hook (−51% to −21%, 5 runs each). `keep-warm` replayed on real sessions: about 3–5% (1.2.0 said 5.5%). Its cache survived the break in 4 of 4 real tests, but it gains nothing while the lid is closed; `docs/HOOKS.md` says so now.

## 1.2.0
- New, opt-in: the `keep-warm` plugin (or `./install.sh claude --keep-warm`). It refreshes the cache of a large idle session before it expires, so that coming back after a break does not write the whole conversation again. In a real test with a 68-minute break, coming back cost 88% less, refresh included. Replayed on the author's sessions it would save about 5.5% after its own cost; details and limits in `docs/HOOKS.md`.
- The plugin now gives the rules to subagents too (`SubagentStart` hook). Before, a subagent had to load the skill itself, which took an extra step, and many didn't. On 3 coding tasks done by a Sonnet subagent this cost 26% less than the plugin before it (−34% to −16%, 36 runs, every hidden test passed; `results/opus56-subagents.csv`).
- Rules r9 measured on the 10-turn coding session: 16% cheaper than no rules (2 runs each), every hidden check passed.
- Two more candidates for more complete answers were not released: r10 was more complete but harder to read, r11 was worse on every mark (`results/opus56-concepts-tr.csv`).
- A filter for every long shell output was not built: replayed on real sessions it would save about 1% or less.
- Rules r9: one sentence changed. Replies in your language now use natural sentences and everyday words instead of English jargon. Turkish answers used to say "component" and "dependency"; now they say "bileşen" and "bağımlılık".
- `docs/EXAMPLES.md`: 8 everyday requests with both answers, unedited.
- Claude Code plugins: `/plugin install token-diet --marketplace yuSSelSelim/token-diet`. The rules are now on from the start of every session; with the copied skill alone, Claude decided whether to load them. `read-filter` is a second, optional plugin, and `/read-filter:stats` shows what it kept out.
- The README is short now; details moved to `docs/BENCHMARKS.md` and `docs/HOOKS.md`.
- Opus 5.6 benchmark against caveman (`95227c7`), on caveman's own benchmarks and on ours (`bench-independent/`, `results/opus56-*.csv`). On our 7 tasks token-diet cost 14% less than no rules and 16% less than caveman. On caveman's 32 large-input tasks caveman's proxy cut cost by 49%, token-diet cost 4% more than no rules. On new large-file tasks written by other models caveman was not measurably cheaper than no rules.
- README: dropped "without cutting quality" and any general "better than caveman" reading. On Opus 5.6 the shorter answers were judged less complete (completeness 9.8 with no rules, 8.7 caveman, 8.1 token-diet).
- New, opt-in: `./install.sh claude --read-filter`, a Claude Code hook that shortens large files Claude reads. On 12 blind tasks token-diet with it cost 22% less than full caveman and about the same as no rules; on caveman's 32 tasks, which we tuned on, 43% less than no rules (`token-diet/hooks/read_filter.py`, measured with rules r8).
- Candidate rules r4 was measured and not released: it cost more than r3.1 on our kit. Three candidates for more complete answers (r5–r7) were not released either: they were longer and harder to read, or not more complete. r8 was more complete and as readable, but cost 6% more on our coding tasks.

## 1.1.0
- Rules r3.1: two-tier skill. Core `SKILL.md` ~350 tokens (was ~740) + `references/more.md` read only when needed. Decision questions name each option's key pros; "X vs Y" covers speed/memory/safety.
- Benchmark (84 runs, `results/r3.csv`): 10-turn coding session −35% cost vs no rules (−7% vs 1.0.0); replies 39–61% shorter; 5 of 6 one-shot tasks cost no more than no rules (worst +8%); chat coverage 53/54 (no rules 54/54).
- caveman proxy benchmark (`results/vs-caveman-proxy.csv`): vs caveman with its proxy (full products, commit `c5fea1e`): cheaper on 4 of 4 coding tasks; 10-turn session −18% cost vs caveman (token-diet −28%, caveman −12% vs no rules).
- Haiku/Opus benchmark (`results/models.csv`): Opus 5.5: cheaper on 7 of 7 tasks, 10-turn session −39% cost. Fable 5.2: cheaper on 6 of 7, session −21%. Haiku 5.5: replies shorter on every task but cost about the same (session −3%, cheaper on 2 of 7).
- Multilingual benchmark (`results/i18n.csv`): In Arabic, Russian, Chinese, Spanish and Hindi: chat replies 53–66% shorter, code replies 24–44% shorter, 90/90 chat concepts, every code run passed, 60/60 replies in the user's language.
- Shell output filter (Claude Code): flutter/dart test, gradle, jest/vitest/npm/yarn/pnpm test, go test/build, expo export/doctor. No new auto-approval.
- `token-diet/scripts/compress_md.py`: offline, meaning-safe shrinking of CLAUDE.md / AGENTS.md (dry run by default, `.orig` backup).

## 1.0.0 — ilk yayın

The first public release ships **rules r2**, the multilingual skill, the token counter, the benchmark kit and the multi-agent installer. Optional hooks shorten tool output. CI checks the published benchmark tables and verifies that the shipped rules match the tested file.

### Geliştirme sırasında

The following milestones describe work leading up to the first release. Their numbers were internal development labels.

#### 1.2 — Installation, hooks and billed usage

- Added `install.sh` for Claude Code, Codex, Gemini and Cursor. Repeated installs update managed entries.
- Added optional Claude Code `PreToolUse` filtering for tests and listings, including `cd x && pytest` and `| tail`. Only standard pytest invocations in an explicitly trusted project can receive automatic approval.
- Limited Codex to `PostToolUse` filtering for `git log`, recursive `ls` and `find`. The hook makes no approval decisions.
- Measured billed usage in repeated long sessions and a skill-only comparison with caveman. Documented the cost of loading a skill for one-shot tasks.

#### 1.1 — rules r2

- Removed repeated conclusions from replies and added guidance for shorter, behavior-preserving refactors.
- Reduced the rule file from about 740 to 738 tokens.
- Compared with Chisle over 15 runs. Replies were shorter on all five tasks and covered 53 of 54 chat concepts.

#### 1.0 — rules r1

- Renamed `token-saver-tr` to `token-diet` and added multilingual replies. The counter accepts `--native` and keeps `--tr` as an alias.
- Added Turkish and German benchmarks, repeated runs against Chisle, debugging and refactoring tasks, and additional chat questions.
- Added German keywords and `--chat-task` to the scorer, supported Windows and isolated scoring from project pytest options.
- Rejected a stricter chat experiment after it reduced concept coverage. Added CI checks for benchmark claims and rule consistency.

#### Earlier prototypes — token-saver-tr

- v4 introduced concise replies, smaller reads, behavior-preserving edits, `SPEC.md` and repomix.
- v5 added Chisle's efficiency ladder and guidance on reasoning costs.
- v5.1 limited code replies and tool calls on small tasks, narrowed concept answers and fixed the YAML frontmatter.
