"""Play back the saved Claude replies locally for docs/demo.tape."""

import os
import runpy
import sys
import textwrap
import time
from pathlib import Path

from rich.console import Console
from rich.markdown import Markdown
from rich.text import Text
from rich.theme import Theme

HERE = Path(__file__).resolve().parent
COUNTER = runpy.run_path(str(HERE.parents[1] / "token-diet/scripts/count_tokens.py"))
WIDTH, HEIGHT = os.get_terminal_size()
BODY = HEIGHT - 3
MINT, GOLD, WHITE, GREY, LINE = "97;234;194", "255;187;113", "228;237;247", "152;172;198", "48;65;84"
PROMPT = (
    "Python'da list ile tuple arasındaki fark ne, hangisini ne zaman kullanmalıyım? "
    'Bir de "mutable default argument" hatası nedir, nasıl önlenir?'
)
TITLE = "token-diet — same question, fewer tokens"
CONSOLE = Console(
    width=WIDTH - 4,
    force_terminal=True,
    no_color=False,
    color_system="truecolor",
    theme=Theme(
        {
            "markdown.code": "#91caff",
            "markdown.strong": "bold #ffffff",
            "markdown.h1": "bold #ffffff",
            "markdown.h2": "bold #ffffff",
            "markdown.hr": "#304154",
            "markdown.table.header": "bold #91caff",
            "markdown.table.border": "#6484a7",
        }
    ),
)


def put(row, text, color=WHITE, col=None, bold=False):
    if col is None:
        col = (WIDTH - len(text)) // 2 + 1
    style = "1;" if bold else ""
    print(f"\033[{row};{col}H\033[{style}38;2;{color}m{text}\033[0m", end="")


def screen(label, color, page=1, total=1):
    print("\033[?25l\033[2J", end="")
    put(1, "▌ " + label, color, 2, True)
    put(1, "Claude Sonnet 5.5 / TR", GREY)
    number = f"{page}/{total}"
    put(1, number, color, WIDTH - len(number))
    put(2, "─" * (WIDTH - 2), LINE, 2)


def render_page(source):
    with CONSOLE.capture() as output:
        CONSOLE.print(Markdown(source, style="#e4edf7", code_theme="one-dark"))

    # Collapse adjacent blank rows. Prefer paragraph breaks to shaded code padding.
    lines = []
    gaps = {}
    for line in output.get().splitlines():
        if Text.from_ansi(line).plain.strip():
            lines.append(line)
        elif lines and (not line or len(lines) not in gaps):
            gaps[len(lines)] = line
    if not BODY / 2 <= len(lines) <= BODY:
        raise ValueError(f"Page has {len(lines)} content rows for {BODY} available rows")
    gaps.pop(len(lines), None)
    positions = list(gaps)
    if len(lines) + len(gaps) > BODY:
        positions = [pos for pos in gaps if not gaps[pos]]
    keep = min(BODY - len(lines), len(positions))
    for i in reversed(range(keep)):
        pos = positions[int((i + 0.5) * len(positions) / keep)]
        lines.insert(pos, gaps[pos])
    return lines


def reply(name, *breaks):
    text = (HERE / name).read_text(encoding="utf-8")
    encoding = COUNTER["O200K"]
    tokens = COUNTER["gpt_counts"](text, [encoding]).get(encoding[1])
    if not tokens:
        raise SystemExit("Install tiktoken and cache o200k_base to render the demo.")
    # Split at whole Markdown blocks, keeping tables and code examples together.
    cuts = [0, *(text.index(marker) for marker in breaks), len(text)]
    return [render_page(text[start:end]) for start, end in zip(cuts, cuts[1:])], tokens


def play(label, color, pages):
    for page, lines in enumerate(pages, 1):
        start = time.monotonic()
        screen(label, color, page, len(pages))
        top = 4 + (BODY - len(lines)) // 2
        for i, line in enumerate(lines):
            put(top + i, line, col=3)
            if i >= BODY // 2 and i % 2 == 0:
                sys.stdout.flush()
                time.sleep(0.07)
        sys.stdout.flush()
        time.sleep(max(0, start + 1.95 - time.monotonic()))


base, before = reply("no-rules.md", "Pratik kural:", "## Çözüm:")
diet, after = reply("token-diet.md", "```python")
screen("token-diet", MINT)
for i, width in enumerate((18, 12, 6)):
    put(6 + i, "▀" * width, MINT, WIDTH // 2 - 8)
put(11, TITLE, WHITE, bold=True)
put(15, "PROMPT", MINT, bold=True)
for index, line in enumerate(textwrap.wrap(PROMPT, WIDTH - 6)):
    put(17 + index, line)
sys.stdout.flush()
time.sleep(2.65)
play("No rules", GOLD, base)
play("token-diet", MINT, diet)
screen("token-diet", MINT)
put(6, "Reply tokens", WHITE, bold=True)
for row, label, count, color in [(9, "No rules", before, GOLD), (14, "token-diet", after, MINT)]:
    put(row, label, color, 10, True)
    put(row, f"{count:,} tokens", WHITE, WIDTH - 18, True)
    width = WIDTH - 18
    put(row + 1, "▀" * width, LINE, 10)
    put(row + 1, "▀" * round(width * count / max(before, after)), color, 10)
put(20, f"{before - after:,} tokens saved  ·  {1 - after / before:.0%} fewer", MINT, bold=True)
put(23, "count_tokens.py  /  o200k_base", GREY)
sys.stdout.flush()
# Hold the comparison until VHS stops recording.
time.sleep(7)
