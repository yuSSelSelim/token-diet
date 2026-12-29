# Optional hooks

The read filter is a plugin of its own: `/plugin install read-filter --marketplace yuSSelSelim/token-diet`. Its command `/read-filter:stats` shows what it kept out of your sessions, minus everything Claude opened again. `./install.sh claude --read-filter` installs the same filter without the counter. In our [trial of 8 everyday requests](EXAMPLES.md) it never had anything to do. The shell output filter needs `./install.sh` from a checkout.

**Optional read filter (Claude Code)**

`./install.sh claude --read-filter` adds the [read filter](../token-diet/hooks/read_filter.py). When Claude reads a large file, it gets the lines that fit your request, word for word, and a note for every gap with the missing line numbers. JSON stays complete, with repeated keys written once. Requests that need the whole file (a summary, a total, a full review) are left alone apart from that. Claude can open any gap, and reading the file a second time shows all of it. It works locally, sends nothing anywhere and keeps your last request in a private temp folder. Turn it off with `TOKEN_DIET_RAW=1`, or remove its three entries from `settings.json`. It pays off on long logs and JSON; on other files expect no saving.

**Start fresh after a long break (Claude Code)**

`/plugin install fresh-start --marketplace yuSSelSelim/token-diet`, or `./install.sh claude --fresh-start`. Use one of the two.

An hour after Claude's last answer the cache is gone, and your next message processes the whole conversation again. This [hook](../token-diet/hooks/fresh_start.py) holds that message back once and tells you so. Then you choose:

- **Go on from a handoff**: press Esc twice, enter `/clear`, send "continue". The new session gets your message, the latest parts of the conversation, rules you gave earlier, the files changed, the output of `git status` and the path of the old transcript, 9,500 characters at most, or twice that after a long session. `/resume` still opens the old session.
- **Go on as before**: press Enter again.

A script writes the handoff, so it costs no tokens. It is kept in `~/.token-diet`, readable only by you, and deleted when it is used or when you go on as before. Nothing is sent anywhere else.

It leaves alone: sessions under 150,000 tokens, the 5-minute cache that API keys use, `claude -p`, commands, messages over 3,000 characters or with images, and sessions that schedule their own prompts.

Measured on Opus 5.6: two real sessions of about 200,000 tokens cost 83% less to come back to (0.55 instead of 3.25 dollars), and Claude named the same task and next step (`results/opus56-fresh-start-large.csv`). In 4 paired coding sessions both sides passed 32 of 32 hidden tests and followed 8 of 8 instructions given only in the conversation (`results/opus56-fresh-start.csv`). A plain `/clear` in the same place followed 0 of the 8. `git status` covers the repositories the session worked in, three at most. It shows what is not committed yet, also files changed by a shell command or a subagent, so that a half-done refactor is visible as one.

A long session gets a second part of up to 9,500 characters, added to your first message after `/clear`: all of your earlier messages that did not fit, repeated ones once, long ones shortened. In the author's 12 long sessions all 904 messages arrive this way; one part alone holds about 550. Only in sessions of several hundred long messages are the oldest left out, and the handoff then says how many.

Checked in Claude Code with Haiku 5.5 and a session of 143 messages, where two limits were only named at the very start ("durations are counted in milliseconds", "the commit subject starts with the ticket"): with both parts Claude followed them in 5 of 5 runs, with the first part alone in 0 of 5.

Rules in messages that are not in the first part, such as "don't touch this pivot" or "always run the tests", and failed attempts, such as "we tried Redis and it broke prod", are also listed there word for word, up to 2,000 characters. The script recognises them by their wording in English and Turkish. Pasted text does not count.

With several sessions open in one folder, `/clear` loads the handoff of the session you are in. On Windows it loads the newest one if that session has none.

A handoff does leave out details: Claude can look them up in the old transcript, but may not know that something is missing. Replayed on all of the author's sessions, always choosing the handoff would have saved about 12–15% of the total cost, 6–8% in the newer half. That is an estimate for one person.

To see how often this happens to you, run [`break_cost.py`](../token-diet/scripts/break_cost.py): no tokens, no network, totals only.

With `keep-warm` installed too, this one only speaks up when the cache could not be kept.

Settings, as environment variables: `FRESH_START_MIN_TOKENS` (150000), `FRESH_START_AFTER` (3600 seconds).

**Keep a session warm during breaks (Claude Code)**

`/plugin install keep-warm --marketplace yuSSelSelim/token-diet`, or `./install.sh claude --keep-warm`. Use one of the two.

Claude Code keeps your conversation in a cache for one hour. Come back later and your next message writes all of it again, at about 40 times the price of reading it once (Opus 5.6). This [hook](../token-diet/hooks/keep_warm.py) waits in the background and wakes Claude 52 minutes after its last answer. Claude replies with a single period, and the hour starts again. It does so at most 4 times, which covers breaks of about 4.5 hours.

It leaves alone: sessions under 100,000 tokens, the 5-minute cache that API keys use, `claude -p` and other non-terminal sessions, and a computer that slept past the hour. `/clear`, a compaction and closing the session end the wait.

In a real test with two sessions of 143,000 tokens and a break of 68 minutes, coming back cost 88% less with it, the refresh included (Haiku 5.5, one run each, `results/keep-warm-break.csv`). In three more sessions the cache was whole again after 70 minutes. **It cannot work while the lid is closed**: if you usually close the computer during breaks, use `fresh-start` instead.

What it saves depends on your breaks. Replayed on the author's own sessions, it would have saved about 5% of the total cost at list price with the refreshes already deducted, and about 3% in the latest week, where the times the computer slept are known. That is an estimate for one person, not a measurement. If you rarely return to a large session after an hour, it costs a little and saves nothing. The refreshes count towards your usage limits while you are away, and each leaves about 300 tokens in the conversation.

Settings, as environment variables: `KEEP_WARM_MAX` (4), `KEEP_WARM_MIN_TOKENS` (100000). Refreshes are listed in `~/.token-diet/keep-warm.csv`, with a time and a token count only. To turn it off, disable the plugin or remove the three `keep_warm.py` entries from `settings.json`.

**Optional shell output filter**

Use a persistent Python installation. Review the [hook source](../token-diet/hooks/tool_output.py), run the installer with `--hooks`, restart the client and review the hook in `/hooks`. The handler uses the interpreter that ran the installer.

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
