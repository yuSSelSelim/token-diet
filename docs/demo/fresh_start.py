"""Draw docs/fresh-start.gif: python docs/demo/fresh_start.py (needs Pillow, uses the macOS font Menlo).

A re-enactment, not a recording. The notice is the hook's own text; tokens and costs are session 1 in
results/opus56-fresh-start-large.csv. The conversation shown is made up.
"""
import csv
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "token-diet/hooks"))
import fresh_start  # noqa: E402

with open(ROOT / "results/opus56-fresh-start-large.csv", encoding="utf-8", newline="") as f:
    OLD, NEW = list(csv.DictReader(f))[:2]
assert (OLD["arm"], NEW["arm"]) == ("resumed", "fresh")
TOKENS, BEFORE, AFTER = int(OLD["cache_creation_tokens"]), float(OLD["cost_usd"]), float(NEW["cost_usd"])
W, H, LEFT, STEP = 1000, 520, 34, 27
BACK, WHITE, GREY, MINT, GOLD, LINE = "#0d1117", "#e4edf7", "#98acc6", "#61eac2", "#ffbb71", "#304154"
FONT, BOLD, BIG = (ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", size, index=i)
                   for size, i in ((18, 0), (18, 1), (30, 1)))
MESSAGE = "Now add the export button we agreed on."
frames, times = [], []


def frame(ms, lines=(), typed=None, paint=None):
    image = Image.new("RGB", (W, H), BACK)
    draw = ImageDraw.Draw(image)
    for n, (text, color, font) in enumerate(lines):
        draw.text((LEFT, 26 + n * STEP), text, color, font)
    if typed is not None:
        draw.rounded_rectangle((LEFT - 12, H - 76, W - LEFT + 12, H - 28), 8, outline=LINE, width=2)
        draw.text((LEFT + 4, H - 64), f"> {typed}▏", WHITE, FONT)
    if paint:
        paint(draw)
    frames.append(image)
    times.append(ms)


def typing(lines, text):
    for n in range(0, len(text), 3):
        frame(60, lines, text[:n])
    frame(700, lines, text)


def costs(draw):
    draw.text((LEFT, 40), "Coming back to the same conversation", WHITE, BIG)
    for y, label, cost, color in ((130, "Whole conversation again", BEFORE, GOLD),
                                  (240, "Fresh start from a handoff", AFTER, MINT)):
        draw.text((LEFT, y), label, color, BOLD)
        draw.text((W - LEFT - 70, y), f"${cost:.2f}", WHITE, BOLD)
        draw.rectangle((LEFT, y + 34, W - LEFT, y + 56), LINE)
        draw.rectangle((LEFT, y + 34, LEFT + (W - 2 * LEFT) * cost / BEFORE, y + 56), color)
    draw.text((LEFT, 350), f"{1 - AFTER / BEFORE:.0%} less. Same task, same next step.", MINT, BIG)
    draw.text((LEFT, 420), "One of two real sessions, Claude Opus 5.6, list price. Re-enacted screen.", GREY, FONT)


old = [("Back from lunch, same Claude Code session", GREY, BOLD), ("", WHITE, FONT)]
frame(1300, old, "")
typing(old, MESSAGE)
notice = [(line, GOLD if n == 0 else WHITE, FONT)
          for n, part in enumerate(fresh_start.ASK.format(hours=1.2, tokens=TOKENS).split("\n"))
          for line in [*textwrap.wrap(part, 84), ""]]
frame(6500, old + notice, MESSAGE)
frame(500, old + notice, "")
typing(old + notice, "/clear")
new = [("New session", GREY, BOLD), ("", WHITE, FONT)]
frame(700, new, "")
typing(new, "continue")
frame(3500, [*new, ("> continue", GREY, FONT), ("", WHITE, FONT),
             ("The export button goes next to Print, as we agreed. Adding it now.", WHITE, FONT)], "")
frame(6000, paint=costs)
frames = [f.quantize(32, dither=Image.Dither.NONE) for f in frames]
out = ROOT / "docs/fresh-start.gif"
frames[0].save(out, save_all=True, append_images=frames[1:], duration=times, loop=0, optimize=True)
print(out, out.stat().st_size, "bytes", sum(times) / 1000, "s")
