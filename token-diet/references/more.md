# token-diet: more

Read only when the task needs it.

## Large repos and many files
- Search first, then read only the needed line range.
- Logs and builds: failures + summary only (`| tail -20`, `grep`).
- Example one-call read of a small project: `find . -name "*.py" -not -path "*/.*" -print0 | xargs -0 tail -n +1` (swap `*.py` for your language).

## Subagents
Only when they save main context. Brief them in English; demand a short summary back (results + file paths, no dumps).

## Long projects
Multi-session work: keep a short `SPEC.md` (goal, constraints, decisions, open bugs) as durable memory and reload it instead of re-explaining. Feeding a repo into chat: `npx repomix --compress --include "src/**"`.

## Measure
- Native vs English cost: `python scripts/count_tokens.py --native <text|file> --en <text|file>`
- Benchmark kit: `scripts/bench/README.md`.
