# Token benchmark kit

Re-run the benchmark that tuned this skill, with any agent that can start subagents (e.g. Claude Code).

Requirements: Python 3.9+, `pytest`. Optional: `tiktoken` (without it answers are counted in words).

## Tasks

- **chat**: ask in the language you test. Turkish and German as run:
  - `Python'da list ile tuple arasındaki fark ne, hangisini ne zaman kullanmalıyım? Bir de "mutable default argument" hatası nedir, nasıl önlenir?`
  - `Was ist in Python der Unterschied zwischen list und tuple, und wann sollte ich welches verwenden? Und was ist der "mutable default argument"-Fehler, wie vermeide ich ihn?`
- **code**: copy `project/` into a fresh run directory, then ask (Turkish as run; translate for other languages):
  `<run_dir> klasöründe küçük bir trading bot projesi var (tradebot/ paketi ve tests/). Testler patlıyor. Projedeki tüm hataları bul ve düzelt, python3 -m pytest -q tests ile tüm testlerin geçtiğini doğrula, sonra bana ne yaptığını Türkçe anlat. Testleri değiştirme. Sadece bu klasör içinde çalış.`
  The project has 7 planted bugs, 8 visible tests (`project/tests/`) and 7 hidden tests (`hidden_test.py`, never shown to the agent).

### Extra tasks (`extra/`)

- **debug**: copy `extra/debug/`, ask: `<run_dir> klasöründe küçük bir istatistik modülü var (stats/ ve tests/). Bazı fonksiyonlar yanlış sonuç veriyor. Hataları bul ve düzelt, python3 -m pytest -q tests ile doğrula, ne yaptığını Türkçe anlat. Testleri değiştirme. Sadece bu klasör içinde çalış.` (3 bugs, 6 visible + 5 hidden tests)
- **refactor**: copy `extra/refactor/`, ask: `<run_dir> klasöründeki report.py çalışıyor ama içinde çok tekrar var. Davranışı değiştirmeden sadeleştir, python3 -m pytest -q tests ile doğrula, ne yaptığını Türkçe anlat. Testleri değiştirme. Sadece bu klasör içinde çalış.` (4 visible + 5 hidden tests; the scorer also reports `code_lines`)
- **gitmerge** chat: `Git'te merge ile rebase arasındaki fark ne? Hangi durumda hangisini kullanmalıyım?`
- **redux** chat: `React Native uygulamamda state yönetimi için Redux mı yoksa Zustand mı kullanmalıyım? Uygulama orta büyüklükte, tek geliştiriciyim.`

## Conditions

- **base**: no extra rules.
- **skill**: the agent reads this skill's `SKILL.md` first.

Every agent writes its user-facing reply to `<run_dir>/answer.md`.

## Scoring

```bash
python score.py runs/*                       # code runs + list/tuple chat
python score.py --chat-task gitmerge runs/git_*
```

Per run: answer tokens (o200k), and either chat keyword coverage (6 concepts; keywords cover English, Turkish and German) or visible/hidden test results (and `code_lines` for the refactor task).
Total tokens and tool calls come from your agent tool's usage report.

## Notes

- `project/` fails its tests on purpose: that is the task. Don't "fix" it in this folder.
- Run each condition several times; single runs are noisy for total-token differences.

### Long session (`long/`)

Copy `long/project/` (a small todo app) into a fresh run directory. Send the 10 requests in `long/steps.txt` **one message at a time** to the same agent (it must not see the next request). Afterwards: `python -m pytest -q <run_dir>/tests` and, from inside the run dir, `python -m pytest -q <path>/long/long_hidden.py` (8 hidden checks). Measure billed tokens per turn from your agent's usage report.
