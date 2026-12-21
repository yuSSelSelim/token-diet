"""Play back the saved Claude replies locally for docs/demo.tape."""

import os
import runpy
import textwrap
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
COUNTER = runpy.run_path(str(HERE.parents[1] / "token-diet/scripts/count_tokens.py"))
WIDTH, HEIGHT = os.get_terminal_size()
MINT, GOLD, WHITE, GREY, LINE = "97;234;194", "255;187;113", "228;237;247", "152;172;198", "48;65;84"
PROMPT = (
    "Python'da list ile tuple arasındaki fark ne, hangisini ne zaman kullanmalıyım? "
    'Bir de "mutable default argument" hatası nedir, nasıl önlenir?'
)
TITLE = "token-diet — same answer, fewer tokens"


def put(row, text, color=WHITE, col=None, bold=False):
    if col is None:
        col = (WIDTH - len(text)) // 2 + 1
    style = "1;" if bold else ""
    print(f"\033[{row};{col}H\033[{style}38;2;{color}m{text}\033[0m", end="", flush=True)


def screen(label, color, right):
    print("\033[?25l\033[2J", end="")
    put(1, "▌ " + label, color, 1, True)
    put(1, right, GREY, WIDTH - len(right))
    put(2, "─" * (WIDTH - 1), LINE, 1)


def reply(name):
    text = (HERE / name).read_text(encoding="utf-8")
    encoding = COUNTER["O200K"]
    tokens = COUNTER["gpt_counts"](text, [encoding]).get(encoding[1])
    if not tokens:
        raise SystemExit("Install tiktoken and cache o200k_base to render the demo.")
    lines = []
    for line in text.splitlines():
        lines.extend(textwrap.wrap(line, WIDTH - 4, break_on_hyphens=False) or [""])
    return lines, tokens


def play(label, color, lines, seconds):
    size = HEIGHT - 3
    pages = [lines[i : i + size] for i in range(0, len(lines), size)]
    for page, chunk in enumerate(pages, 1):
        duration = seconds / len(pages)
        start = time.monotonic()
        screen(label, color, f"Sonnet 5.5    /    {page} of {len(pages)}")
        for row, line in enumerate(chunk, 4):
            put(row, line, color if line.startswith(("#", "**")) else WHITE, 2)
            time.sleep(duration * 0.52 / len(chunk))
        time.sleep(max(0, start + duration - time.monotonic()))


base, before = reply("no-rules.md")
diet, after = reply("token-diet.md")
screen("token-diet", MINT, "Claude Sonnet 5.5    /    TR")
for i, width in enumerate((18, 12, 6)):
    put(5 + i, "▀" * width, MINT, WIDTH // 2 - 8)
put(9, TITLE, WHITE, bold=True)
put(13, "PROMPT", MINT, bold=True)
for index, line in enumerate(textwrap.wrap(PROMPT, WIDTH - 6)):
    put(15 + index, line)
time.sleep(2.5)
play("No rules", GOLD, base, 5.6)
play("token-diet", MINT, diet, 3.5)
screen("token-diet", MINT, "Claude Sonnet 5.5    /    TR")
put(5, "Reply tokens", WHITE, bold=True)
for row, label, count, color in [(8, "No rules", before, GOLD), (12, "token-diet", after, MINT)]:
    put(row, label, color, 10, True)
    put(row, f"{count:,} tokens", WHITE, WIDTH - 18, True)
    width = WIDTH - 18
    put(row + 1, "▀" * width, LINE, 10)
    put(row + 1, "▀" * round(width * count / max(before, after)), color, 10)
put(17, f"{before - after:,} tokens saved  ·  {1 - after / before:.0%} fewer", MINT, bold=True)
put(20, "count_tokens.py  /  o200k_base", GREY)
# Hold the comparison until VHS stops recording.
time.sleep(6)
