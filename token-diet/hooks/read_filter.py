"""Claude Code hook: shorten large Read results to the lines the current request needs.

UserPromptSubmit remembers the request, PostToolUse on Read filters the result. Kept lines are verbatim and in
order. Each gap says which lines are missing and where the request's identifiers occur in them, and Read with offset
and limit is never filtered, so Claude can fetch them. JSON is instead shown complete, with repeated keys written once.
Standard library only, no network.
"""
import json
import math
import os
import re
import shlex
import sys
import tempfile
from collections import Counter
from hashlib import sha256
from pathlib import Path

MIN_CHARS = 2500  # about 1k tokens: below this a re-read costs more than filtering saves
MIN_LINES = 40
PAGED_BYTES = 40_000  # Claude Code starts to cut files somewhere above this
MAX_BYTES = 5_000_000  # leave larger files alone: 5 MB takes about 2 s
KEEP = 0.2  # share of the file's characters to aim for
MAX_KEEP = 12000  # and stop adding lines at this many characters, about 4k tokens
MIN_KEEP = 1200
WEAK = 0.4  # skip lines scoring below this share of the best line
SPREAD = 0.4  # a small text that has to drop more than this share of its matching lines is shown whole
SPREAD_CHARS = 14000
PER_TERM = 3  # best lines kept for every word of the request, so that each part of it is covered
JSON_FACTOR = 0.5  # prefer filtered lines to the complete JSON only when they are less than this share of it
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
EDIT = re.compile(  # an edit needs the original text of the file
    r"\b(?:edit|fix|change|update|add|insert|remove|delete|replace|rename|modify|patch|format)\b"
    r"|düzelt|değiştir|ekle|\bsil|kaldır|güncelle", re.I)
IDENT = re.compile(r"[A-Za-z0-9]+(?:[-_.:/][A-Za-z0-9]+)*")
INSTRUCTIONS = re.compile(r"^(?:CLAUDE|AGENTS|GEMINI|SKILL|MEMORY)\b.*\.md$|\.mdc$", re.I)
STOP = set(
    "a an and any are as at be been but by can could did do does file files find fix for from get give had has have "
    "how i if in into is it its just make me my need no not of on one only or our out please read reply return see "
    "should show so tell than that the their then there these they this to tool up us use used using valid was we were "
    "what when where which who why will with would you your json "
    "bir bu ve ile için ne nasıl neden hangi bak bana dosya dosyayı dosyada oku bul söyle var mı mi olarak".split()
)
WORD = re.compile(r"[^\W_]+", re.U)
DIGITS = re.compile(r"\d+")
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
    return points, must, repetitive


def select(lines, query, budget):
    """Indexes to keep: head, outline, then the best lines with their surroundings until the budget is used."""
    points, must, repetitive = score(lines, query)
    head, tail, near = (2, 1, 1) if repetitive else (5, 3, 2)  # near-identical rows explain nothing
    keep = set(range(min(head, len(lines)))) | set(range(max(0, len(lines) - tail), len(lines)))
    outline = [i for i, line in enumerate(lines) if OUTLINE.search(line)]
    if sum(len(lines[i]) for i in outline) < budget / 2:
        keep.update(outline)
    code = len(outline) >= 5
    if code and not must:
        return None  # nothing says which part of the code matters
    size = sum(len(lines[i]) + 1 for i in keep)
    floor = WEAK * max(points)
    best = [i for i in range(len(lines)) if points[i] > 0 and (points[i] >= floor or i in must)]
    for i in sorted(best, key=lambda i: (i not in must, -points[i], i)):
        if size >= budget:
            break
        around = range(max(0, i - near), min(len(lines), i + near + 1))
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
    prose = sum(lines[i].lstrip()[0] not in "#[" for i in outline) < 5  # headings alone don't make it code
    if prose and sum(map(len, lines)) < SPREAD_CHARS and sum(i not in keep for i in best) > SPREAD * len(best):
        return None  # the request touches the whole text: Claude would fetch the gaps one by one
    return keep


def compact(value):
    """The same data as valid JSON; a list of records with the same keys becomes one row of keys and rows of values."""
    if isinstance(value, list) and len(value) >= 4 and all(
            isinstance(r, dict) and r and list(r) == list(value[0]) for r in value):
        rows = ",\n".join("[" + ",".join(map(compact, r.values())) + "]" for r in value)
        return '{"keys":' + compact(list(value[0])) + ',"rows":[\n' + rows + "]}"
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if len(text) <= 160 or not isinstance(value, (dict, list)):
        return text
    if isinstance(value, dict):
        return "{" + ",\n".join(json.dumps(k, ensure_ascii=False) + ":" + compact(v) for k, v in value.items()) + "}"
    return "[" + ",\n".join(map(compact, value)) + "]"


def exact_float(text):
    if repr(float(text)) != text:
        raise ValueError("would be written differently")
    return float(text)


def unique(pairs):
    if len(dict(pairs)) < len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def complete_json(text):
    """The complete JSON or JSON Lines file in fewer characters, or None if it isn't one or little would be gained."""
    def load(part):
        return json.loads(part, parse_float=exact_float, object_pairs_hook=unique)
    if text.lstrip()[:1] not in ("{", "["):
        return None
    try:
        try:
            value = load(text)
        except json.JSONDecodeError:
            value = [load(line) for line in text.splitlines() if line.strip()]
        short = compact(value)
    except (ValueError, RecursionError):
        return None
    return ("[token-diet: the complete data of this file; records with the same keys are written as keys + rows. "
            "Read it again for the original text]\n" + short) if len(short) < WORTH * len(text) else None


def shorten(text, query, start=1, what="lines"):
    """Return the shortened text, or None to leave the result alone."""
    if len(text) < MIN_CHARS or not query:
        return None
    lines = keep_lines(text, query, start, what)
    whole = None if start != 1 or EDIT.search(query) else complete_json(text)
    return whole if whole and not (lines and len(lines) < JSON_FACTOR * len(whole)) else lines


def identifiers(query, text):
    """Codes and names from the request that occur in the file, such as PARA-IV, S4102 or maxRetries."""
    found = [w for w in dict.fromkeys(IDENT.findall(query)) if len(w) > 2 and w.lower() not in STOP and w in text and (
        any(c.isdigit() for c in w) and any(c.isalpha() for c in w) or re.search(r"[a-z][A-Z]|[A-Z]{3}|\w[-_]\w", w))]
    return found[:3]


def describe(names, gap, first, explain):
    """Where the request's identifiers occur in a gap, so that Claude need not open it to find out."""
    notes = []
    for name in names:
        at = [str(first + n) for n, line in enumerate(gap) if name in line]
        if at:
            notes.append(f"{name} at {', '.join(at[:4])}{' and more' if len(at) > 4 else ''}; ")
    if explain:
        notes.append(f"every gap names its lines with {' or '.join(names)}, if any; ")
    return "".join(notes)


def keep_lines(text, query, start, what):
    if WHOLE.search(query.replace("_", " ")):
        return None
    lines = text.split("\n")
    if len(lines) < MIN_LINES:
        return None
    keep = select(lines, query, max(MIN_KEEP, min(KEEP * len(text), MAX_KEEP)))
    if keep is None:
        return None
    names = identifiers(query, text)
    shown = {DIGITS.sub("#", lines[i]).strip() for i in keep}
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
            same = all(DIGITS.sub("#", line).strip() in shown for line in lines[i:j])
            about = describe(names, lines[i:j], start + i, names and not any(x.startswith("[token-diet:") for x in out))
            out.append(f"[token-diet: {what} {start + i}-{start + j - 1} omitted; {about}" + (
                "each differs from a line shown here only in its numbers]" if same else
                ("Grep, or Read a part with offset and limit]" if what == "lines" else "grep or sed -n shows them]")))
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


def query_of(folder):
    query = folder / "query"
    return query.read_text(encoding="utf-8") if query.exists() else ""


def avoid_paging(event):
    """Claude Code cuts very long files after a page and tells Claude to read on. When we can shorten the whole file, ask
    for one line instead and let filter_read put the result in its place. This makes no permission decision."""
    params = event["tool_input"]
    path = Path(params["file_path"])
    if params.get("offset") is not None or params.get("limit") is not None or INSTRUCTIONS.search(path.name):
        return {}
    folder = state(event)
    if marker(folder, "shown", path).exists() or not PAGED_BYTES < path.stat().st_size <= MAX_BYTES:
        return {}
    if not shorten(path.read_text(encoding="utf-8"), query_of(folder)):
        return {}
    marker(folder, "limited", path).touch()
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": {**params, "limit": 1}}}


def filter_read(event):
    params, response = event["tool_input"], event["tool_response"]
    path, file = params["file_path"], response["file"]
    if response.get("type") != "text" or INSTRUCTIONS.search(Path(path).name):
        return {}
    folder = state(event)
    shown, partial, limited = (marker(folder, kind, path) for kind in ("shown", "partial", "limited"))
    ours = params.get("limit") == 1 and params.get("offset") is None and limited.exists()
    if not ours and (params.get("offset") is not None or params.get("limit") is not None):
        return {}
    limited.unlink(missing_ok=True)
    text = Path(path).read_text(encoding="utf-8") if ours else file["content"]
    # Asked for twice in one request: Claude wants all of it.
    short = None if shown.exists() else shorten(text, query_of(folder), file.get("startLine") or 1)
    if short:
        shown.touch()
        partial.touch()
    elif ours:
        short = text  # never leave Claude with the one line we asked for
    else:
        partial.unlink(missing_ok=True)
        return {}
    if ours:
        file = {**file, "numLines": file["totalLines"]}
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": {
        **response, "file": {**file, "content": short}}}}


def filter_cat(event):
    """`cat FILE` through Bash is a plain read too. Anything with a pipe, option or other command is left alone."""
    command, response = event["tool_input"]["command"], event["tool_response"]
    files = []
    for part in re.split(r"&&|;|\n", command):
        words = shlex.split(part)
        if words[:1] == ["cat"] and words[1:] and not any(w.startswith("-") and w != "-n" for w in words):
            files += [w for w in words[1:] if w != "-n"]
        elif words and words[0] not in ("cd", "echo", "ls", "pwd", "wc"):
            return {}
    if not files or re.search(r"[|<>`$*?&]", command.replace("&&", "")) or any(INSTRUCTIONS.search(Path(f).name) for f in files):
        return {}
    folder = state(event)
    shown = marker(folder, "shown", command)
    if shown.exists():
        return {}
    short = shorten(response["stdout"], query_of(folder), what="output lines")
    if not short:
        return {}
    shown.touch()
    base = Path(event.get("cwd") or ".")
    for f in files:
        marker(folder, "partial", base / f).touch()
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": {**response, "stdout": short}}}


def handle(event):
    if os.getenv("TOKEN_DIET_RAW") == "1" or event.get("agent_id"):
        return {}  # a subagent's request is not the user's prompt
    kind, tool = event.get("hook_event_name"), event.get("tool_name")
    if kind == "UserPromptSubmit":
        return remember(event)
    if kind == "PreToolUse" and tool == "Read":
        return avoid_paging(event)
    if kind == "PreToolUse" and tool == "Write":
        return guard_write(event)
    if kind == "PostToolUse" and tool == "Bash":
        return filter_cat(event)
    if kind == "PostToolUse" and tool == "Read":
        return filter_read(event)
    return {}


if __name__ == "__main__":
    try:
        result = handle(json.load(sys.stdin.buffer))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        result = {}  # never get between Claude and the file
    print(json.dumps(result))
