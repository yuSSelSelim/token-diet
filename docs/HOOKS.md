# Optional hooks

The read filter is a plugin of its own: `/plugin install read-filter --marketplace yuSSelSelim/token-diet`. Its command `/read-filter:stats` shows what it kept out of your sessions, minus everything Claude opened again. `./install.sh claude --read-filter` installs the same filter without the counter. In our [trial of 8 everyday requests](EXAMPLES.md) it never had anything to do. The shell output filter needs `./install.sh` from a checkout.

**Optional read filter (Claude Code)**

`./install.sh claude --read-filter` adds the [read filter](../token-diet/hooks/read_filter.py). When Claude reads a large file, it gets the lines that fit your request, word for word, and a note for every gap with the missing line numbers. JSON stays complete, with repeated keys written once. Requests that need the whole file (a summary, a total, a full review) are left alone apart from that. Claude can open any gap, and reading the file a second time shows all of it. It works locally, sends nothing anywhere and keeps your last request in a private temp folder. Turn it off with `TOKEN_DIET_RAW=1`, or remove its three entries from `settings.json`. It pays off on long logs and JSON; on other files expect no saving.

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
