#!/usr/bin/env python3
"""Preview conservative, offline edits to an instruction file. Use --write to save."""
import argparse
import difflib
import hashlib
import os
import re
import stat
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

FILLER = re.compile(
    r"(?<!\S)(?:please note that|it is important to|make sure to|(?P<tr>lütfen|unutma ki)),?[ \t]+"
    r"(?P<first>\S?)", re.I
)
ORDERED = re.compile(r" {0,3}\d+[.)][ \t]+")
SHORTEN = re.compile(r"\b[Ii]n order to\b")
PREFIX = re.compile(r" {0,3}(?:[-*+] +)?")
MARKUP = re.compile(r"(?:[#>]|[-+*](?:\s|$)|[-=]{2,}|\d+[.)]\s|[`~]{3})")
FENCE = re.compile(r"^\s*(?:>\s*)*(?:[-+*]\s+|\d+[.)]\s+)?(`{3,}|~{3,})")
DIRECTIVE = re.compile(r"\b(?:must|never|always|do[ \t]+not)\b", re.I)
QUOTE = re.compile(r"""(?<!\\)(?:`+|["“‘«]|(?<!\w)')""")
PAIRS = {"“": "”", "‘": "’", "«": "»"}
# Protect the entire suffix starting at the first literal. This also covers
# command arguments and paths containing spaces without parsing a shell.
LITERAL = re.compile(
    r"""(?<!\S)\S*(?:[\d/\\@]|\.\w)|[`"'“”‘’«»<>$;&\[\]{}=]|(?:^|\s)--?\w"""
    r"|\b(?:git|npm|npx|pnpm|yarn|node|uv|pip|python|pytest|cargo|go|gradle|flutter|dart|docker|kubectl|"
    r"bash|sh|zsh|sudo|cd|echo|printf|curl|wget|rm|cp|mv|ls|cat|find|grep|rg|chmod|make(?! sure to\b))\b",
    re.I,
)


def open_quote(line, closing):
    """Track code spans and quotes across newlines, including variable backtick widths."""
    pos = 0
    while pos < len(line):
        if closing is None:
            match = QUOTE.search(line, pos)
            if not match:
                break
            closing = PAIRS.get(match[0], match[0])
            pos = match.end()
        delimiter = re.escape(closing)
        if closing.startswith("`"):
            delimiter = f"(?<!`){delimiter}(?!`)"
        end = re.compile(r"(?<!\\)" + delimiter).search(line, pos)
        if not end:
            break
        pos = end.end()
        closing = None
    return closing


def parts(text):
    """Yield (editable prose, protected suffix, line ending) in source order."""
    if text.startswith("\ufeff"):
        yield "", "\ufeff", ""
        text = text[1:]
    lines = text.splitlines(keepends=True)
    # A Setext underline can turn a whole paragraph into a heading.
    headings = set()
    paragraph = 0
    for i, raw in enumerate(lines):
        if re.fullmatch(r"(?:=+|-+)", raw.strip()):
            headings.update(range(paragraph, i + 1))
            paragraph = i + 1
        elif not raw.strip():
            paragraph = i + 1
    fence = quote = None
    front = bool(lines and lines[0].rstrip() == "---")
    for i, raw in enumerate(lines):
        line = raw.rstrip("\r\n")
        ending = raw[len(line):]
        fixed = ("", raw, "")
        if front:
            if i and line.rstrip() in {"---", "..."}:
                front = False
            yield fixed
            continue
        if fence:
            if fence.fullmatch(line):
                fence = None
            yield fixed
            continue
        marker = FENCE.match(line)
        if marker and not quote:
            run = marker[1]
            fence = re.compile(r"\s*(?:>\s*)*" + run[0] + "{%d,}" % len(run) + r"\s*")
            yield fixed
            continue
        inside = quote is not None
        quote = open_quote(line, quote)
        if (inside or quote or i in headings or line.startswith(("    ", "\t"))
                or line.lstrip().startswith(("#", ">")) or "|" in line or DIRECTIVE.search(line)
                or (line.endswith("  ") and line.strip())):
            yield fixed
            continue
        # Keep the number protected while treating the item as a new sentence.
        if marker := ORDERED.match(line):
            yield "", marker[0], ""
            line = line[marker.end():]
        literal = LITERAL.search(line)
        cut = literal.start() if literal else len(line)
        yield line[:cut], line[cut:], ending


def shorten(prose, suffix):
    prefix = PREFIX.match(prose)[0]
    body = prose[len(prefix):]

    chunks = []
    cursor = 0
    for match in FILLER.finditer(body):
        first = match["first"]
        if not first and not suffix:
            break
        if MARKUP.match(body[match.start("first"):] + suffix):
            return prose
        chunks.append(body[cursor:match.start()])
        sentence_start = not match.start() or body[:match.start()].rstrip().endswith((".", "!", "?"))
        if sentence_start and match[0][0].isupper():
            first = "İ" if match["tr"] and first == "i" else first.upper()
        chunks.append(first)
        cursor = match.end()
    body = "".join(chunks) + body[cursor:]
    body = SHORTEN.sub(lambda m: "To" if m[0].startswith("I") else "to", body)
    result = prefix + body
    return result if suffix else result.rstrip(" \t")


def rewrite(text):
    """Collapse only adjacent identical prose lines and repeated blank lines."""
    output = []
    previous = None
    for prose, fixed, ending in parts(text):
        line = shorten(prose, fixed) + fixed
        if not fixed and previous == line:
            continue
        output.append(line + ending)
        previous = None if fixed else line
    return "".join(output)


def compress(text):
    # A rewrite can expose a second introductory phrase. Each edit shortens the
    # text, so successive passes converge without an arbitrary iteration limit.
    while True:
        result = rewrite(text)
        if result == text:
            return result
        text = result


def verify_protected(source, result):
    """Consume each occurrence in order so a repeated literal cannot silently disappear."""
    cursor = 0
    for _, span, _ in parts(source):
        if span:
            start = result.find(span, cursor)
            if start < 0:
                raise ValueError("protected text changed or disappeared")
            cursor = start + len(span)


def cached_only(url, expected_hash=None):
    # tiktoken normally downloads cache misses and removes corrupt files. Read only.
    cache = os.getenv("TIKTOKEN_CACHE_DIR", os.getenv("DATA_GYM_CACHE_DIR"))
    if cache == "":
        raise OSError("tokenizer cache disabled")
    directory = Path(cache) if cache else Path(tempfile.gettempdir()) / "data-gym-cache"
    data = (directory / hashlib.sha1(url.encode()).hexdigest()).read_bytes()
    if not expected_hash or hashlib.sha256(data).hexdigest() != expected_hash:
        raise ValueError("unverified tokenizer vocabulary")
    return data


def counts(before, after):
    try:
        import tiktoken.load
        from count_tokens import O200K, gpt_counts
    except ImportError:
        pass
    else:
        with patch.object(tiktoken.load, "read_file_cached", cached_only):
            first = gpt_counts(before, (O200K,)).get(O200K[1])
            if first is not None:
                second = gpt_counts(after, (O200K,)).get(O200K[1])
                if second is not None:
                    return first, second, "o200k"
    return (len(before) + 3) // 4, (len(after) + 3) // 4, "estimated chars/4, offline o200k unavailable"


def save(path, backup, original, updated):
    if path.is_symlink() or path.read_bytes() != original:
        raise ValueError("refusing to replace a symlink or modified file")
    mode = stat.S_IMODE(path.stat().st_mode)
    # O_EXCL refuses existing files, including dangling symlinks.
    with os.fdopen(os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(original)
        f.flush()
        os.fsync(f.fileno())
    pending = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    tmp = Path(pending.name)
    try:
        with pending:
            pending.write(updated)
            pending.flush()
            os.fsync(pending.fileno())
        tmp.chmod(mode)
        if path.is_symlink() or path.read_bytes() != original:
            raise ValueError("file changed during backup")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to a legacy code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, nargs="?", default=Path("CLAUDE.md"))
    parser.add_argument("--write", action="store_true", help="back up to FILE.orig, then replace FILE")
    args = parser.parse_args(argv)
    path = args.file
    try:
        if not path.is_file():
            raise ValueError(f"not a regular file: {path}")
        backup = path.with_name(path.name + ".orig")
        if args.write and os.path.lexists(backup):
            raise FileExistsError(f"backup already exists: {backup}")
        original = path.read_bytes()
        before = original.decode("utf-8")
        after = compress(before)
        verify_protected(before, after)
        a, b, label = counts(before, after)
        print(f"Tokens ({label}): before {a}, after {b}")
        for line in difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                         fromfile=str(path), tofile=str(path) + " (compressed)"):
            sys.stdout.write(line)
            if not line.endswith("\n"):
                print("\n\\ No newline at end of file")
        if args.write and before != after:
            save(path, backup, original, after.encode("utf-8"))
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main())
