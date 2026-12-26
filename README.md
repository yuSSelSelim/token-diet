# token-diet

**Go to lunch without paying for your whole Claude Code session again. Shorter replies, cheaper coding, no proxy.**

![fresh-start: coming back after a break, whole conversation $1.70, handoff $0.28](docs/fresh-start.gif)

An hour after Claude's last answer its cache is gone, and your next message processes the whole conversation again. `/clear` avoids that, but Claude forgets what you agreed on. The optional `fresh-start` plugin does both: a clean start, and a short handoff that carries the work over.

| Coming back in the middle of a task | Processes everything again | Instructions given only in the conversation, still followed |
|---|---|---|
| Just go on | yes | 8 of 8 |
| Plain `/clear` | no | **0 of 8** |
| `fresh-start` | no | **8 of 8** |

4 half-done coding tasks, two such instructions in each; the code passed all hidden tests every time, so nothing looked wrong after `/clear`. On two real sessions of about 200,000 tokens coming back with `fresh-start` cost 83% less than going on. If your task is finished, plain `/clear` is all you need. ([Numbers](results/opus56-fresh-start.csv), [limits](docs/HOOKS.md). The screen above is re-enacted; the notice and the costs are real.)

**Does this happen to you?** Check your own sessions. It uses no tokens, sends nothing and prints only totals:

```bash
curl -sO https://raw.githubusercontent.com/yuSSelSelim/token-diet/main/token-diet/scripts/break_cost.py
python3 break_cost.py
```

The author's result: 47 such returns in 30 sessions, 31 of them after breaks of only 1 to 4 hours.

The main plugin, `token-diet`, makes everyday work cheaper: [what changes](#what-changes).

## Compared with caveman

[caveman](https://github.com/JuliusBrussee/caveman) is the best-known tool for this. Measured on Claude Opus 5.6, by us:

| | Ahead | Result |
|---|---|---|
| Coding cost | **token-diet** | 12% less on 4 coding tasks (−17% to −7%), all hidden tests passed on both sides |
| Reply length | **token-diet** | 24% shorter on those tasks, 19% shorter on caveman's own 10 questions |
| Coming back after the cache is gone | **token-diet** | `fresh-start`; we found nothing like it in caveman's documentation |
| Setup | **token-diet** | no proxy between you and Claude |
| Long files and logs | caveman | its proxy cut cost by 49% on its own 32 tasks; our rules alone added 4% |
| Complete answers | caveman | 8.7 against 8.1 of 10 in a blind rating |

The optional `read-filter` narrows the gap on long files: [all numbers](docs/BENCHMARKS.md).

## Install

In Claude Code (2.1.275 or later):

```
/plugin install token-diet --marketplace yuSSelSelim/token-diet
```

It is on from the next session, in subagents too. Nothing to call, nothing to configure. Three optional extras:

```
/plugin install fresh-start --marketplace yuSSelSelim/token-diet
/plugin install keep-warm --marketplace yuSSelSelim/token-diet
/plugin install read-filter --marketplace yuSSelSelim/token-diet
```

`fresh-start` and `keep-warm` make coming back after a long break cheap; `read-filter` shortens long logs and JSON. [Details](docs/HOOKS.md).

**[See 8 everyday requests with both answers](docs/EXAMPLES.md)** before you decide.

<details>
<summary>Codex, Gemini, Cursor, Claude apps, older Claude Code</summary>

With Python on macOS or Linux:

```bash
git clone https://github.com/yuSSelSelim/token-diet.git
cd token-diet
./install.sh codex gemini
./install.sh cursor --project /path/to/project
./install.sh claude codex --hooks      # also shorten long shell output
./install.sh claude --read-filter      # the read filter without the plugin
```

`all` selects every target. Codex and Gemini get a managed block in `~/.codex/AGENTS.md` and `~/.gemini/GEMINI.md`, Cursor a rule in `.cursor/rules/`. Rerunning updates them. `./install.sh claude` copies the skill, which Claude loads when it sees fit; the plugin is always on. Details: [hooks](docs/HOOKS.md).

**Claude apps**: download `token-diet.skill` from [Releases](../../releases) (or build it with `python scripts/build_skill.py`) and add it wherever your Claude app lets you add skills.

The skill targets coding, debugging and multi-step work. For quick chat questions a saved preference is cheaper than loading a skill, e.g.:

> Think and work in English internally; reply to me briefly in my language. Keep deliverables for other readers in their language.

</details>

## What changes

![token-diet demo](docs/demo.gif)

Real, unedited Sonnet answers: run 1 of the `listtuple` task in [`results/vs-caveman.csv`](results/vs-caveman.csv) (token-diet with the 1.0.0 rules).

- **Replies get to the point.** The answer comes first, in your language, without greeting, recap or offers. On 10 developer questions the answers were half as long as Claude's own.
- **Coding costs less.** On our 4 coding tasks, 12% less than the current [caveman](https://github.com/JuliusBrussee/caveman) with its proxy (−17% to −7%). A 10-turn session cost 15% less than plain Claude Opus 5.6. Every one of these runs passed its hidden tests.
- **Subagents are included.** They get the same rules from the start. On 3 coding tasks a Sonnet subagent cost 26% less with them, and every hidden test passed; on a larger task (six bugs and a new function) 40% less.
- **Your language stays yours.** Claude thinks and codes in English, where tokens are cheaper, and answers you in Turkish, German, Arabic, Hindi or whatever you write, in everyday words instead of a mix with English jargon.

## When it doesn't help

- You want long, complete explanations. Shorter answers leave things out: a blind judge gave completeness 8.1 of 10, against 9.8 for plain Claude. Ask for detail and you get it.
- Your cost is mostly long files. The rules don't make reading cheaper. There is an optional [read filter](docs/HOOKS.md), but Claude Code usually searches big files with `grep`, and then the filter has nothing to do. It helps when Claude opens long logs or JSON with its Read tool.

**Breaks of more than an hour** make Claude Code process the whole conversation again. Two optional plugins deal with that:

- [fresh-start](docs/HOOKS.md) works even if the computer was off. When you come back to a large session, it holds your message once and offers to go on in a new session from a short handoff, written by a script without spending tokens. On two real sessions of about 200,000 tokens coming back cost 83% less, with the same task and next step in mind. In 4 paired coding sessions, work continued from the handoff passed as many hidden tests as with the whole conversation (32 of 32).
- [keep-warm](docs/HOOKS.md) keeps the old conversation in the cache for up to about 4.5 hours, as long as the lid stays open. After 68 minutes, coming back to 143,000 tokens cost 88% less.

**Nobody else has tested this yet.** We ran these tests ourselves (the folder name `bench-independent` only means that it is separate from the skill) and publish everything, including the five rule sets and three filters that failed: [benchmarks](docs/BENCHMARKS.md), [protocol](bench-independent/PROTOCOL.md). If your numbers differ, please [open an issue](../../issues/new/choose).

## What it does

| Rule | Effect |
|---|---|
| Language | Reasoning, code, commits, subagent briefs in English; reply in the user's language |
| Say less | Answer first; no filler, recap or bonus sections; code replies ≤ 5 lines |
| Think less | Hidden reasoning only to decide, never to draft |
| Write less code | Efficiency ladder: skip → reuse → stdlib → one line → minimal code |
| Read less | ≤ 6 tool calls on small tasks; batched reads; capped test output |
| Never cut quality | Always verify; edge cases; full detail for security and irreversible steps |

The core rule file is ~370 tokens, o200k (1.0.0: ~740; Chisle: ~755). `references/more.md` (~230 tokens) is read only for large repos, subagents, long projects or measuring.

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
