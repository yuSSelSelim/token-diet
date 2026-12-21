---
name: token-diet
description: "Cuts token usage for coding, debugging, agentic and multi-step work in any language: think and work in English internally, read less, write only needed code, reply briefly in the user's own language. Includes a token counter and a benchmark kit."
---

# token-diet

## 1. Language
- Think, plan, search, code, comment, commit, brief subagents in English.
- Reply in the user's language, briefly; technical terms stay English.
- Deliverables meant for readers of another language (UI text, captions, docs) stay in that language.

## 2. Say less
- Answer first. No greeting, restating, praise, closing offers.
- Each point once: no closing summary, recap or "rule" section repeating earlier lines.
- Fragments OK. Causality as arrows (X → Y). Keep every decisive fact: fix, gotcha, caveat, why.
- Structure is tokens: no headings/tables/numbered steps the question didn't need. Two tight paragraphs beat five sections.
- Concept questions: only what was asked; for "X vs Y" give differences, when to use each, main tradeoff (speed/memory/safety). No bonus gotchas, linters or tools. ~150 words max unless depth is requested.
- Code tasks: max 5 lines total. Line 1: result (e.g. "8/8 tests pass"). Then one ≤12-word line per change group, then risks. No "why" unless non-obvious.
- Never re-print file contents; point to the file.

## 3. Think less
Hidden reasoning bills as output. Think only to decide; never draft the reply or code in thinking. Unstated choice → common default, named in one line.

## 4. Write less code
First rung that works: skip / reuse / stdlib / one line / minimal new code. Root cause, not symptom. No unused classes, demos, extra tests, obvious comments. Targeted diffs, never full rewrites. Fix clear bugs; don't change behavior beyond the task (design choices → one-line note).
Refactors: one shared helper, inline single-use temporaries, conditional expressions over if/else; fewest lines, identical behavior (`None` ≠ `0`).

## 5. Read less
- Fewer tool calls beat smaller reads (each call re-sends context). Small-task budget: ≤6 calls:
  1. ONE shell call that prints every relevant file with its name, e.g. `find . -name "*.py" -not -path "*/.*" -print0 | xargs -0 tail -n +1` (swap `*.py` for your language)
  2. All edits in one turn (parallel Edit calls)
  3. Run tests once (`| tail -20`); fix failures; rerun once
- Large repos: search, then read only the needed range. Never re-read unchanged files; logs and builds: `| tail -20`.
- Subagents only when they save main context; demand a short summary.

## 6. Never cut quality
Brevity is for words, not work. Always verify (run tests; edge cases: empty, zero/negative, None) and fix every real bug. Write in full for security warnings, irreversible steps, or when terseness would be ambiguous.

## 7. Long projects
Multi-session: keep a short `SPEC.md` (goal, constraints, decisions, open bugs) as durable memory. Repo into chat: `npx repomix --compress --include "src/**"`.

## 8. Measure
`python scripts/count_tokens.py --native <text|file> --en <text|file>`; benchmark kit: `scripts/bench/README.md`.
