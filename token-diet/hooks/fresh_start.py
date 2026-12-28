"""Claude Code hook: after a long break, offer a fresh start from a short handoff instead of a full rewrite.

An hour after the last answer the prompt cache is gone, and the next message processes the whole conversation again.
UserPromptSubmit holds that message back once, says so and writes a handoff from the transcript, without a model call.
After /clear, SessionStart gives the handoff to the new session. Sending the message again continues the old one.
Standard library only, no network.
"""
import json
import os
import re
import sys
import time
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from keep_warm import last_answer  # noqa: E402

HOME = Path(os.getenv("FRESH_START_DIR") or Path.home() / ".token-diet")
AFTER = float(os.getenv("FRESH_START_AFTER") or 60 * 60)  # seconds since the last answer; the cache lives this long
MIN_TOKENS = int(os.getenv("FRESH_START_MIN_TOKENS") or 150_000)
VALID = 30 * 60  # seconds in which /clear picks the handoff up
MAX_PROMPT = 3_000  # characters; a longer message would not fit into the handoff whole
LIMIT = 9_500  # characters; Claude Code cuts hook output at 10,000
TAIL = 16_000_000  # bytes read from the end of the transcript
RULES = 2_000  # characters for rules from further back than the excerpts reach
SCAN = 4  # seconds at most to look for them; the hook has 10
SCHEDULERS = ("CronCreate", "ScheduleWakeup")
MACHINE = re.compile(r"\s*(/|<(?!pasted_content)|Stop hook feedback)")  # commands, notifications, hook messages
PASTED = re.compile(r"<pasted_content.*?(?:</pasted_content[^>]*>|\Z)|```.*?(?:```|\Z)", re.S)
# English and Turkish. The last line is the Turkish "don't": -ma/-me by vowel harmony at the end of a clause.
RULE = re.compile(r"""
    (?:^|[,;:(]\s*|\b(?:and|but|please|so|also)\s+)(?:do\s?n['’]?t|do\s+not|never|always|avoid|make\s+sure|leave|keep)\b
    | \b(?:must|should)(?:\s+not|\s+never|n['’]?t)\b | \bfrom\s+now\s+on\b
    | \b(?:asla|sakın|her\s+zaman|bundan\s+(?:sonra|böyle))\b
    | \b(?!ama\b|\w*(?:time|theme|scheme|extreme)\b)\w*(?:[aıou][^\Waeıioöuü]{0,3}ma|[eiöü][^\Waeıioöuü]{0,3}me)
      (?:y[ıi]n(?:[ıi]z)?|yal[ıi]m|yelim|s[ıi]n(?:lar|ler)?)?\s*(?:[,;.!]|$)""", re.I | re.X)
ASK = (
    "token-diet: you were away for {hours:.1f} h, so the cache of this conversation ({tokens:,} tokens) is gone and "
    "your message would process all of it again.\n"
    "Cheaper: press Esc twice to empty the input, enter /clear, then send \"continue\". Your message and a short "
    "handoff are loaded by themselves, and /resume still opens this conversation.\n"
    "To continue here anyway, press Enter again."
)
INTRO = (
    "token-diet handoff. The user continues earlier work in this fresh session to save tokens. Below are excerpts of "
    "the earlier conversation, oldest first; [...] marks a cut. Use them as background and don't recap them. Files may "
    "have changed since: git status and git log show the state of the work, and read what you need before you edit. If "
    "a decision or detail is missing, search the full transcript with grep and cut the output, never read it whole: "
    "{path}"
)


def cut(text, size):
    text = text.strip()
    return text if len(text) <= size else f"{text[:size * 2 // 3].rstrip()} [...] {text[-size // 3:].lstrip()}"


def said(row):
    """What the user typed in this transcript row, also while Claude was working; "" if it is something else."""
    if not isinstance(row, dict) or row.get("isSidechain") or row.get("isMeta") or row.get("isCompactSummary"):
        return ""
    extra = row.get("attachment") or {}
    if extra.get("type") == "queued_command" and (extra.get("origin") or {}).get("kind") == "human":
        content = extra.get("prompt") or ""
    else:
        content = (row.get("message") or {}).get("content") or "" if row.get("type") == "user" else ""
    if not isinstance(content, str):
        content = "\n".join(b["text"] for b in content if b.get("type") == "text")
    return "" if MACHINE.match(content) else content.strip()


def rules(path):
    """Sentences of the user that sound like a standing rule, from the whole transcript, oldest first."""
    found, stop = {}, time.monotonic() + SCAN
    with open(path, "rb") as f:
        for line in f:
            if time.monotonic() > stop:
                break
            if b'"tool_result"' in line or not (b'"user"' in line or b'"queued_command"' in line):
                continue
            try:
                text = said(json.loads(line))
            except ValueError:
                continue
            for part in re.split(r"(?<=[.!?])\s+|\n+", PASTED.sub("\n", text)):
                part = part.strip(" \t-*•")
                if 8 <= len(part) <= 300 and part[-1] != "?" and RULE.search(part):
                    found.pop(part, None)
                    found[part] = True
    return list(found)


def conversation(path):
    """([[user message, last answer to it], ...], changed files, whether the session schedules its own prompts)."""
    with open(path, "rb") as f:
        f.seek(max(0, os.path.getsize(path) - TAIL))
        lines = f.read().decode("utf-8", "replace").splitlines()
    turns, files, scheduled = [], {}, False
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict) or row.get("isSidechain") or row.get("isMeta") or row.get("isCompactSummary"):
            continue
        user = said(row)
        if user:
            turns.append([user, ""])
        elif row.get("type") == "assistant":
            content = (row.get("message") or {}).get("content") or []
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content
            text = "\n".join(b["text"] for b in blocks if b.get("type") == "text").strip()
            for block in blocks:
                scheduled |= block.get("name") in SCHEDULERS
                name = (block.get("input") or {}).get("file_path") if block.get("name") in ("Edit", "Write") else None
                if name:
                    files.pop(name, None)
                    files[name] = True
            if text and text != "." and turns:
                turns[-1][1] = text
    return turns, list(files)[-15:], scheduled


def handoff(path, turns, files, prompt, standing=()):
    head = INTRO.format(path=path)
    end = "\n\nFiles changed most recently:\n" + "\n".join(files) if files else ""
    end += ("\n\nThe user's latest message. It was held back and is not answered yet, so answer it now, even if the "
            "user only says to continue:\n" + prompt)
    title = "\n\nRules the user gave further back, oldest first; a later message may have changed them:"
    kept, size = [], len(title)
    for rule in reversed(standing):
        if size + len(rule) + 3 > RULES:
            break
        size += len(rule) + 3
        kept.insert(0, rule)
    room = LIMIT - len(head) - len(end) - (size if kept else 0)
    for scale in (4, 2, 1):  # a short conversation is quoted at greater length
        parts, used = [], 0
        for n, (user, answer) in enumerate(reversed(turns)):
            part = f"\n\nUser: {cut(user, scale * (1_200 if n < 2 else 400))}"
            if answer:
                part += f"\nClaude: {cut(answer, scale * (3_000 if n == 0 else 1_200 if n == 1 else 500))}"
            if used + len(part) > room:
                break
            used += len(part)
            parts.append(part)
        else:
            break
    recent = "".join(reversed(parts))
    kept = [rule for rule in kept if rule not in recent]
    return head + (title + "".join(f"\n- {rule}" for rule in kept) if kept else "") + recent + end


def files_for(event):
    def name(kind, key):
        return HOME / f"fresh-start-{kind}-{sha256(str(key).encode()).hexdigest()[:16]}.json"
    return name("asked", event["session_id"]), name("handoff", os.getenv("CLAUDE_PROJECT_DIR") or event["cwd"])


def on_prompt(event, now):
    """Return the text to hold the message back with, or None to let it through."""
    asked, note = files_for(event)
    if asked.exists():  # the user has decided to go on here
        asked.unlink()
        note.unlink(missing_ok=True)
        return None
    if MACHINE.match(event["prompt"]) or len(event["prompt"]) > MAX_PROMPT or event.get("attachments"):
        return None
    answer = last_answer(event["transcript_path"])
    if not answer or not answer[3] or answer[2] < MIN_TOKENS or now - answer[1] < AFTER:
        return None
    turns, files, scheduled = conversation(event["transcript_path"])
    if scheduled or not turns:  # nobody may be there to send a scheduled prompt again
        return None
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    text = handoff(event["transcript_path"], turns, files, event["prompt"], rules(event["transcript_path"]))
    for path, value in ((note, {"time": now, "text": text, "asked": asked.name}), (asked, {})):
        path.write_text(json.dumps(value), encoding="utf-8")
        path.chmod(0o600)
    return ASK.format(hours=(now - answer[1]) / 3600, tokens=answer[2])


def on_clear(event, now):
    note = files_for(event)[1]
    if not note.exists():
        return None
    saved = json.loads(note.read_text(encoding="utf-8"))
    note.unlink()
    (HOME / saved["asked"]).unlink(missing_ok=True)
    return saved["text"] if now - saved["time"] < VALID else None


def main():
    try:
        event = json.load(sys.stdin.buffer)
        if os.getenv("CLAUDE_CODE_ENTRYPOINT") != "cli":
            return
        if event["hook_event_name"] == "UserPromptSubmit":
            reason = on_prompt(event, time.time())
            if reason:
                print(json.dumps({"decision": "block", "reason": reason}))
        elif event.get("source") == "clear":
            text = on_clear(event, time.time())
            if text:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass  # never get in the way of a session


if __name__ == "__main__":
    main()
