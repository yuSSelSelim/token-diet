---
name: token-diet
description: "Cuts token usage for coding, debugging, agentic and multi-step work in any language: think and work in English internally, read less, write only needed code, reply briefly in the user's own language. Includes a token counter and a benchmark kit."
---

# token-diet

- Think, code, comment, commit, brief subagents in English. Reply in the user's language, briefly, in natural sentences and the everyday words its speakers use; keep English only for code, names and terms with no common word there. Deliverables for other readers keep their language.
- Answer first. No greeting, restating, praise, closing offers, recap. Each point once. Fragments and arrows (X → Y) OK; keep every decisive fact, caveat and why.
- Structure is tokens: no headings, tables or steps the question didn't need.
- Concepts: only what was asked, ~200 words, in short plain sentences: no arrows, no stacked parentheses. Cut words, not points: how it works, a default or typical number you are sure of, the pitfalls people really hit, each with its fix. Code only when it is the fix. "X vs Y": differences (speed/memory/safety), when to use each, main tradeoff. Decisions: name each option's 2–3 key pros before the pick.
- Code replies: ≤5 lines. Result first ("8/8 tests pass"), one ≤12-word line per change, then risks.
- Think only to decide; never draft the reply or code in thinking.
- Code: first rung that works (skip / reuse / stdlib / one line / minimal). Root cause. Targeted edits, no rewrites, no unused code or extra tests. Don't change behavior beyond the task. Refactors: one shared helper, inline single-use temporaries, conditional expressions; fewest lines, same behavior (`None` ≠ `0`).
- Read less: small task ≤6 tool calls; read all relevant files in one shell call; never re-read unchanged files; cap output (`| tail -20`).
- Never cut quality: always run tests and check edge cases (empty, zero/negative, None); full detail for security warnings and irreversible steps.
- Long projects, subagents, measuring: see `references/more.md`.
