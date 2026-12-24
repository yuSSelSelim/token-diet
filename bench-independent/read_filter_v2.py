"""Claude Code hook: shorten large Read results to the lines the current request needs.

UserPromptSubmit remembers the request, PostToolUse on Read filters the result. Kept lines are verbatim and in
order. Each gap says which lines are missing, and Read with offset and limit is never filtered, so Claude can
fetch them. Standard library only, no network.
"""
import json
import math
import os
import re
import sys
import tempfile
from collections import Counter
from hashlib import sha256
from pathlib import Path

MIN_CHARS = 6000  # about 2k tokens: below this a re-read costs more than filtering saves
KEEP = 0.2  # share of the file's characters to aim for
MAX_KEEP = 12000  # and stop adding lines at this many characters, about 4k tokens
WEAK = 0.4  # skip lines scoring below this share of the best line
PER_TERM = 3  # best lines kept for every word of the request, so that each part of it is covered
WORTH = 0.7  # pass the file through unless the result is smaller than this share

# Requests that need every line, in the languages we can read. When in doubt, don't filter.
WHOLE = re.compile(
    r"\b(?:line[- ]by[- ]line|every (?:line|row|entry|record|function|file)|"
    r"each (?:line|row|entry|record|function)|"
    r"entire|whole|in full|all (?:the )?(?:lines|rows|entries|records|functions|issues|bugs|problems)|"
    r"exhaustive\w*|summar\w+|refactor\w*|rewrite|simplify|translate|proofread|convert|sum|total|average|mean|median|"
    r"count|how many)\b"
    r"|satır satır|her satır|tamamını|tümünü|bütün|baştan sona|özetle|sadeleştir|çevir"
    r"|kaç (?:tane|adet)|toplam|ortalama",
    re.I,
)
INSTRUCTIONS = re.compile(r"^(?:CLAUDE|AGENTS|GEMINI|SKILL|MEMORY)\b.*\.md$|\.mdc$", re.I)
STOP = set(
    "a an and any are as at be been but by can could did do does file files find fix for from get give had has have "
    "how i if in into is it its just make me my need no not of on one only or our out please read reply return see "
    "should show so tell than that the their then there these they this to tool up us use used using valid was we were "
    "what when where which who why will with would you your json "
    "bir bu ve ile için ne nasıl neden hangi bak bana dosya dosyayı dosyada oku bul söyle var mı mi olarak".split()
)
WORD = re.compile(r"[^\W_]+", re.U)
VALUE = re.compile(r"[\w.@/-]{5,}")
CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
PROBLEM = re.compile(
    r"\b(?:fail(?:ed|ure|ures|ing)?|errors?|fatal|panic\w*|traceback|exception|critical|denied|refused|timed? ?out|"
    r"warn(?:ing)?|\w+(?:Error|Exception))\b", re.I)
OUTLINE = re.compile(
    r"^\s*(?:(?:export|default|public|private|protected|internal|static|final|abstract|async|pub(?:\(\w+\))?|"
    r"unsafe|override)\s+)*"
    r"(?:def|class|func|fn|function|interface|struct|enum|trait|impl|type|module|namespace|resource|"
    r"create (?:table|policy|function|index|view)|alter table)\b"
    r"|^#{1,6} |^\[[\w. -]+\]\s*$|^(?:export )?const \w+ = (?:async )?\(",
    re.I)


def terms(text):
    """Lowercase words, with identifiers also split into their parts and a light plural strip."""
    for word in WORD.findall(CAMEL.sub(" ", text)):
        word = word.lower()
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        yield word


def template(line):
    """A line with its variable parts removed, so repeated log or data rows look alike."""
    line = re.sub(r"\"[^\"]*\"|'[^']*'", "S", line)
    line = re.sub(r"\b(?=\w*\d)[\w.:-]+", "N", line)
    return re.sub(r"\s+", " ", line).strip()


def indent(line):
    return len(line) - len(line.lstrip())


def score(lines, query):
    wanted = {t for t in terms(query) if t not in STOP and len(t) > 1}
    found = [wanted & set(terms(line)) for line in lines]
    n = len(lines)
    df = Counter(t for hits in found for t in hits)
    shapes = [template(line) for line in lines]
    count = Counter(shapes)
    repetitive = sum(c for c in count.values() if c >= 5) > 0.5 * n
    words = [set(WORD.findall(line)) for line in lines]
    seen = Counter(w for ws in words for w in ws)
    odd = max(2, n // 100)
    points = []
    for i, line in enumerate(lines):
        if not line.strip():
            points.append(0.0)
            continue
        p = sum(math.log(1 + n / df[t]) for t in found[i])
        if len(found[i]) > 1:
            p *= 1 + 0.25 * (len(found[i]) - 1)  # several request terms on one line beat one repeated term
        if PROBLEM.search(line):
            p += 3
        if repetitive and count[shapes[i]] <= max(2, n // 200):
            p += 3  # the odd one out among thousands of similar rows
        elif repetitive:
            p += min(3, sum(seen[w] <= odd for w in words[i] if w.isalpha()))  # a rare status, action or name
        points.append(p)
    # Follow the trail: a rare value on the best lines (an address, an id) also points at its other lines.
    top = sorted((i for i in range(n) if points[i] > 0), key=lambda i: (-points[i], i))[:8]
    trail = {w for i in top for w in VALUE.findall(lines[i]) if any(c.isdigit() for c in w)}
    where = {w: [i for i in range(n) if w in lines[i]] for w in trail}
    for hits in where.values():
        if 1 < len(hits) <= max(5, odd):
            for i in hits:
                points[i] += 3
    must = set()
    for t in df:
        ranked = sorted((i for i in range(n) if t in found[i]), key=lambda i: (-points[i], i))
        must.update(ranked[:PER_TERM])
    return points, must


def select(lines, query, budget):
    """Indexes to keep: head, outline, then the best lines with their surroundings until the budget is used."""
    points, must = score(lines, query)
    keep = set(range(min(5, len(lines)))) | set(range(max(0, len(lines) - 3), len(lines)))
    outline = [i for i, line in enumerate(lines) if OUTLINE.search(line)]
    if sum(len(lines[i]) for i in outline) < budget / 2:
        keep.update(outline)
    code = len(outline) >= 5
    if code and not must:
        return None  # nothing says which part of the code matters
    size = sum(len(lines[i]) + 1 for i in keep)
    floor = WEAK * max(points)
    best = (i for i in range(len(lines)) if points[i] > 0 and (points[i] >= floor or i in must))
    for i in sorted(best, key=lambda i: (i not in must, -points[i], i)):
        if size >= budget:
            break
        around = range(max(0, i - 2), min(len(lines), i + 3))
        if code:  # the whole enclosing block when it is short, else a wider window
            top = i
            while top > 0 and not (OUTLINE.search(lines[top]) and indent(lines[top]) <= indent(lines[i])):
                top -= 1
            end = i + 1
            while end < len(lines) and not (OUTLINE.search(lines[end]) and indent(lines[end]) <= indent(lines[top])):
                end += 1
            around = range(top, end) if end - top <= 60 else range(max(0, i - 8), min(len(lines), i + 13))
            around = {top, *around}  # always name the function a line belongs to
        new = [j for j in around if j not in keep]
        keep.update(new)
        size += sum(len(lines[j]) + 1 for j in new)
    return keep


def shorten(text, query, start=1):
    """Return the shortened text, or None to leave the result alone."""
    if len(text) < MIN_CHARS or not query or WHOLE.search(query):
        return None
    lines = text.split("\n")
    if len(lines) < 60:
        return None
    keep = select(lines, query, min(KEEP * len(text), MAX_KEEP))
    if keep is None:
        return None
    out, i = [], 0
    while i < len(lines):
        if i in keep:
            out.append(lines[i])
            i += 1
            continue
        j = i
        while j < len(lines) and j not in keep:
            j += 1
        if j - i <= 2:  # a marker would be longer than the gap
            out.extend(lines[i:j])
        else:
            out.append(f"[token-diet: lines {start + i}-{start + j - 1} omitted; "
                       "Grep, or Read a part with offset and limit]")
        i = j
    result = "\n".join(out)
    return result if len(result) < WORTH * len(text) else None


def state(event):
    """This session's private folder: the request, and one marker per file shortened or read in full since."""
    user = os.getuid() if hasattr(os, "getuid") else "user"
    base = Path(tempfile.gettempdir()) / f"token-diet-{user}"
    folder = base / sha256(str(event.get("session_id")).encode()).hexdigest()[:24]
    for part in (base, folder):
        part.mkdir(mode=0o700, exist_ok=True)
        if part.is_symlink() or (hasattr(os, "getuid") and part.stat().st_uid != os.getuid()):
            raise OSError("unsafe state folder")
    return folder


def marker(folder, kind, path):
    return folder / f"{kind}-{sha256(os.path.realpath(path).encode()).hexdigest()[:24]}"


def remember(event):
    folder = state(event)
    for old in folder.glob("shown-*"):  # a new request may need other lines
        old.unlink(missing_ok=True)
    query = folder / "query"
    query.touch(mode=0o600)
    query.write_text(str(event.get("prompt", ""))[:20000], encoding="utf-8")
    return {}


def guard_write(event):
    """Claude only saw part of the file, so replacing all of it could lose lines."""
    path = event["tool_input"]["file_path"]
    folder = state(event)
    if not marker(folder, "partial", path).exists() or not os.path.exists(path):
        return {}
    marker(folder, "shown", path).touch()  # the next plain Read shows every line
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": "token-diet shortened this file when you read it. Use Edit, or Read it "
                                    "again without offset or limit (you will get every line) before replacing it."}}


def filter_read(event):
    params, response = event["tool_input"], event["tool_response"]
    path, file = params["file_path"], response["file"]
    if response.get("type") != "text" or params.get("offset") is not None or params.get("limit") is not None:
        return {}
    if INSTRUCTIONS.search(Path(path).name):
        return {}
    folder = state(event)
    if not (folder / "query").exists():
        return {}
    shown, partial = marker(folder, "shown", path), marker(folder, "partial", path)
    # Asked for twice in one request: Claude wants all of it.
    short = None if shown.exists() else shorten(
        file["content"], (folder / "query").read_text(encoding="utf-8"), file.get("startLine") or 1)
    if short is None:
        partial.unlink(missing_ok=True)
        return {}
    shown.touch()
    partial.touch()
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": {
        **response, "file": {**file, "content": short}}}}


def handle(event):
    if os.getenv("TOKEN_DIET_RAW") == "1" or event.get("agent_id"):
        return {}  # a subagent's request is not the user's prompt
    kind, tool = event.get("hook_event_name"), event.get("tool_name")
    if kind == "UserPromptSubmit":
        return remember(event)
    if kind == "PreToolUse" and tool == "Write":
        return guard_write(event)
    if kind == "PostToolUse" and tool == "Read":
        return filter_read(event)
    return {}


if __name__ == "__main__":
    try:
        result = handle(json.load(sys.stdin.buffer))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        result = {}  # never get between Claude and the file
    print(json.dumps(result))
