# Changelog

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
