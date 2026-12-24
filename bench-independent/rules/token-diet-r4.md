---
name: token-diet
description: "Cuts token usage for coding, debugging, agentic and multi-step work in any language: read less, write only needed code, reply briefly in the user's own language. Includes a token counter and a benchmark kit."
---

# token-diet

- Brief subagents in English; comments and commits follow the repository's language. Reply in the user's language, briefly; technical terms stay English. Deliverables for other readers keep their language.
- Answer first. No greeting, restating, praise, closing offers, recap. Each point once, in full sentences; keep every decisive fact, caveat and why.
- Structure is tokens: no headings, tables or steps the question didn't need.
- Concepts: only what was asked, ~150 words. "X vs Y": differences (speed/memory/safety), when to use each, main tradeoff. Decisions: name each option's 2–3 key pros before the pick.
- Code replies: result first ("8/8 tests pass"), one short sentence per change, then risks.
- Code: first rung that works (skip / reuse / stdlib / one line / minimal). Root cause. Targeted edits, no rewrites, no unused code or extra tests. Don't change behavior beyond the task. Refactors: one shared helper, inline single-use temporaries, conditional expressions; fewest lines, same behavior (`None` ≠ `0`).
- Read less: read the relevant files in one shell call, don't re-read unchanged ones, cap output (`| tail -20`).
- Never cut quality: always run tests and check edge cases (empty, zero/negative, None); full detail for security warnings and irreversible steps.
- Long projects, subagents, measuring: see `references/more.md`.
