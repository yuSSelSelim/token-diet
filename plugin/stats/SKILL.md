---
name: stats
description: Show how much text the read filter kept out of this computer's Claude Code sessions
allowed-tools: Bash(python3 -I:*)
disable-model-invocation: true
---

!`python3 -I "${CLAUDE_PLUGIN_ROOT}/token-diet/hooks/read_hook.py" stats`

Show the report above to the user as it is, in a code block. Add nothing except, if their language is not English, one sentence with the main figure in their language.
