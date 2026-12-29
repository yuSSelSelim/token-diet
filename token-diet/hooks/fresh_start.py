"""Claude Code hook: after a long break, offer a fresh start from a short handoff instead of a full rewrite.

An hour after the last answer the prompt cache is gone, and the next message processes the whole conversation again.
UserPromptSubmit holds that message back once, says so and writes a handoff from the transcript, without a model call.
After /clear, SessionStart gives the handoff to the new session, and what did not fit follows with its first message.
Sending the message again continues the old one.
Standard library only, no network.
"""
import json
import os
import re
import subprocess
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
FILES = CHANGES = 1_200  # characters for the files changed most recently, and for the uncommitted ones
SCAN = 4  # seconds at most to look for them; the hook has 10
SCHEDULERS = ("CronCreate", "ScheduleWakeup")
MACHINE = re.compile(r"\s*(/|<(?!pasted_content)|Stop hook feedback)")  # commands, notifications, hook messages
PASTED = re.compile(r"<pasted_content.*?(?:</pasted_content[^>]*>|\Z)|```.*?(?:```|\Z)", re.S)
# How people word a rule or a failed attempt, in English and Turkish. A false alarm costs a line, a miss costs the rule.
RULE = re.compile(r"""
    (?:^|[,;:(]\s*|\b(?:and|but|please|so|also)\s+)
      (?:do\s?n['’]?t|do\s+not|never|always|avoid|make\s+sure|leave|keep|only|stop\s+\w+ing|remember|stay\s+away|hands\s+off
        |(?:you\s+|we\s+)?can(?:\s?not|['’]?t)|no\s+(?!problem|idea|worries|one\b|need)\w+)\b
    | \b(?:must|should\s?n['’]?t|should\s+(?:not|never|always|only|stay|remain)|from\s+now\s+on|(?:use|with)\s+only)\b
    | \bdo\s?n['’]?t\s+want\b | \bunder\s+(?:no|any|all)\s+(?:circumstances|conditions)\b | \buse\b.*,\s*not\b
    | \b(?:has|have|needs?)\s+to\s+(?:stay|remain|keep|work|be)\b | \bread[- ]only\b | \bbackwards?[- ]compatib
    | \bsaid\s+(?:no|not|never)\b | \bnot\s+(?:allowed|an\s+option)\b | \boff[- ]limits\b | \bforbidden\b
    | \b(?:nothing|nobody)\s+(?:should|may|gets?)\b | \brather\s+not\b | \bwithout\s+(?:my|asking)\b
    | \bask\s+(?:me\s+)?(?:before|first)\b | \b(?:stick|stay)\s+(?:with|to)\b
    | \b(?:asla|sakın|kesinlikle|her\s+zaman|bundan\s+(?:sonra|böyle)|kals[ıi]n|istemiyorum|istemem|gerek\s+yok)\b
    | \b(?:yasak|aynen|bana\s+sor)\b
    | \w(?:m[ae]d[ae]n|m[ae]y[ae]c[ae][gkğ]\w*|m[ıiuü]yoruz|mal[ıi]|meli)\s*(?:[,;.!]|$|\b(?:yap|bitti)\b)
    | (?:^|[,;:(]\s*)(?:sadece|yaln[ıi]zca)\b
    | (?<!\bbir\s)\b(?!ama\b|\w*(?:time|theme|scheme|extreme)\b
        |(?:g[uü]ncelle|incele|[cç]al[ıi][sş]|derle|uygula|y[uü]kle|ara|[oö]de|dene|listele
          |geli[sş]tir|a[cç][ıi]kla|oku)m[ae]\b)
      \w*(?:[aıou][^\Waeıioöuü]{0,3}ma|[eiöü][^\Waeıioöuü]{0,3}me)
      (?:y[ıi]n(?:[ıi]z)?|yal[ıi]m|yelim|s[ıi]n(?:lar|ler)?)?
      \s*(?:[,;.!]|$|\b(?:l[uü]tfen|art[ıi]k|ama|ben|bana|sak[ıi]n|ona|onu|onlara|buna|bunu|bir\s+daha|hi[cç])\b)
    | \btried\b.*\b(?:fail\w*|crash\w*|worse|slower|revert\w*|(?:did|does)(?:\s?n['’]?t|\s+not))\b
    | \btried\b.*\bkept\s+\w+ing\b | \bmade\s+(?:it|things|everything)\s+(?:worse|slower)\b
    | \bbroke\b | \bbreaks\s+(?:prod\w*|everything|the\s+build)\b | \bfailed\s+(?:last|before|again|already)\b
    | \bdid(?:\s?n['’]?t|\s+not)\s+(?:work|help)\b
    | \bdene(?:dim|dik|mi[sş]tim|mi[sş]tik|yince)\b.*
      \b(?:boz|kopt|kopu|hata\s+ver|çalışmad|calismad|olmad|yaramad|patlad|çökt|coktu|kötü)\w*
    | \bi[sş]e\s+yaramad\w* | \bsormadan\b
    """, re.I | re.X)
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


def size(text):
    """Length as Claude Code counts it, in UTF-16 units: an emoji is two."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def part_of(row, key):
    value = row.get(key)
    return value if isinstance(value, dict) else {}


def blocks_of(row):
    content = part_of(row, "message").get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def text_of(blocks):
    texts = (b.get("text") for b in blocks if b.get("type") == "text")
    return "\n".join(text for text in texts if isinstance(text, str)).strip()


def said(row):
    """What the user typed in this transcript row, also while Claude was working; "" if it is something else."""
    if not isinstance(row, dict) or row.get("isSidechain") or row.get("isMeta") or row.get("isCompactSummary"):
        return ""
    extra = part_of(row, "attachment")
    if extra.get("type") == "queued_command" and part_of(extra, "origin").get("kind") == "human":
        row = {"message": {"content": extra.get("prompt")}}
    elif row.get("type") != "user":
        return ""
    text = text_of(blocks_of(row))
    return "" if MACHINE.match(text) else text


def typed(path):
    """All messages of the user in the transcript, oldest first; it can be over a gigabyte."""
    found, stop = [], time.monotonic() + SCAN
    with open(path, "rb") as f:
        for line in f:
            if time.monotonic() > stop:
                break
            if b'"tool_result"' in line or not (b'"user"' in line or b'"queued_command"' in line):
                continue
            try:
                found.append(said(json.loads(line)))
            except ValueError:
                pass
    return [text for text in found if text]


def rules(turns):
    """Sentences of the user that sound like a standing rule, oldest first."""
    found = {}
    for text, _ in turns:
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
            blocks = blocks_of(row)
            text = text_of(blocks)
            for block in blocks:
                scheduled |= block.get("name") in SCHEDULERS
                name = part_of(block, "input").get("file_path") if block.get("name") in ("Edit", "Write") else None
                if name and isinstance(name, str):
                    files.pop(name, None)
                    files[name] = True
            if text and text != "." and turns:
                turns[-1][1] = text
    recent = {user for user, _ in turns}
    older = [[text, ""] for text in typed(path) if text not in recent]  # from before the end that was read
    return older + turns, list(files)[-15:], scheduled


def uncommitted(files, cwd):
    """git status of the repositories this session worked in, also for files changed by a command or a subagent."""
    roots, text, stop = [], "", time.monotonic() + 3  # seconds for all of them together
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1")
    for folder in [os.path.dirname(name) for name in reversed(files)] + [cwd]:
        while folder and not os.path.isdir(folder) and folder != os.path.dirname(folder):  # deleted since
            folder = os.path.dirname(folder)
        if any(folder == root or folder.startswith(root + os.sep) for root in roots) or not os.path.isdir(folder):
            continue
        git = ["git", "-C", folder, "-c", "core.fsmonitor=false", "-c", "core.quotePath=false"]
        try:
            root, status = (subprocess.run(
                git + args, capture_output=True, timeout=max(0.01, stop - time.monotonic()), check=True,
                stdin=subprocess.DEVNULL, env=env).stdout.decode("utf-8", "replace").rstrip()
                for args in (["rev-parse", "--show-toplevel"], ["status", "--porcelain", "--untracked-files=normal"]))
        except (OSError, subprocess.SubprocessError):
            continue
        root = os.path.normpath(root)
        if root in roots:
            continue
        roots.append(root)
        rows = status.splitlines()
        shown = rows[:25]
        while shown and len(text) + len(root) + sum(len(row) + 1 for row in shown) + 80 > CHANGES:
            shown.pop()
        if shown:
            more = f"\n... and {len(rows) - len(shown)} more" if len(rows) > len(shown) else ""
            text += f"\n\nNot committed yet in {root} (git status):\n" + "\n".join(shown) + more
        if len(roots) == 3:
            break
    return text


def newest(items, room):
    """The last items that fit into room, with 3 characters each for the list."""
    kept = []
    for item in reversed(items):
        room -= size(item) + 3
        if room < 0:
            break
        kept.insert(0, item)
    return kept


def second_part(turns):
    """The user's messages that the first part has no room for, each cut as little as possible so that all fit."""
    head = "token-diet handoff, second part: earlier messages of the user, oldest first. Later ones may differ."
    texts = list(dict.fromkeys(user for user, _ in reversed(turns)))[::-1]  # "go on" once is enough
    for length in (1_200, 400, 250, 160, 100, 60):
        lines = [f"- {cut(text, length)}" for text in texts]
        kept = newest(lines, LIMIT - size(head) - 100)
        if len(kept) == len(lines):
            break
    if len(kept) < len(lines):
        head += f" {len(lines) - len(kept)} still older ones are only in the transcript."
    return "\n".join([head, *kept])


def handoff(path, turns, files, prompt, standing=(), changes=""):
    """The text for the new session in one part, or in two if not all messages of the user fit into one."""
    head = INTRO.format(path=path)
    files = newest(files, FILES)
    end = "\n\nFiles changed most recently:\n" + "\n".join(files) if files else ""
    end += changes
    end += ("\n\nThe user's latest message. It was held back and is not answered yet, so answer it now, even if the "
            "user only says to continue:\n" + prompt)
    title = "\n\nRules and failed attempts the user named further back, oldest first; later messages may differ{}:"
    more = "; {} older ones did not fit, search the transcript for them"
    title_size = size(title + more)
    left_out = "\n\n{} earlier messages of the user did not fit here and follow in a second part."
    room = LIMIT - size(head + left_out + end)
    for_rules = min(RULES, room // 3, title_size + 3 + sum(size(rule) + 3 for rule in standing)) if standing else 0
    room -= for_rules
    for scale in (4, 2, 1):  # a short conversation is quoted at greater length
        users, answers = [], []  # newest first
        for n, (user, answer) in enumerate(reversed(turns)):
            users.append(f"\n\nUser: {cut(user, scale * (1_200 if n < 2 else 400))}")
            answers.append(f"\nClaude: {cut(answer, scale * (3_000 if n == 0 else 1_200 if n == 1 else 500))}"
                           if answer else "")
        if sum(map(size, users + answers)) <= room:
            break
    # In a long one the user's own words come first, then as many answers as still fit.
    count = used = 0
    for n, user in enumerate(users):
        used += size(user) + (size(answers[n]) if n < 3 else 0)
        if used > room:
            break
        count = n + 1
    if not count and users:  # never leave out the latest exchange
        latest = users[0] + answers[0]
        users, answers, count = ["\n\n" + cut(latest, room // (1 if size(latest) == len(latest) else 2) - 10)], [""], 1
    quoted = "".join(users[:count])
    unquoted = [rule for rule in standing if rule not in quoted]
    kept = newest(unquoted, for_rules - title_size - 3)
    title = title.format(more.format(len(unquoted) - len(kept)) if len(unquoted) > len(kept) else "")
    listed = title + "".join(f"\n- {rule}" for rule in kept) if kept else ""
    if count < len(users):
        listed += left_out.format(len(users) - count)
    room = LIMIT - size(head + listed + quoted + end) - sum(map(size, answers[:min(count, 3)]))
    for n in range(3, count):
        room -= size(answers[n])
        if room < 0:
            answers[n:] = [""] * (len(answers) - n)
            break
    recent = "".join(user + answer for user, answer in reversed(list(zip(users[:count], answers))))
    first = head + listed + recent + end
    return [first, second_part(turns[:len(turns) - count])] if count < len(turns) else [first]


def digest(text):
    return sha256(str(text).encode()).hexdigest()[:16]


def asked_file(event):
    return HOME / f"fresh-start-asked-{digest(event['session_id'])}.json"


def notes(event):
    """Name that all handoffs of this folder start with. The rest is the process that asked: Claude Code itself."""
    return f"fresh-start-handoff-{digest(os.getenv('CLAUDE_PROJECT_DIR') or event['cwd'])}-"


def second_file(event):
    return HOME / f"fresh-start-second-{digest(event['session_id'])}.json"


def running(process):
    if os.name == "nt":  # os.kill would end it there
        return False
    try:
        os.kill(int(process), 0)
    except (ValueError, ProcessLookupError):
        return False
    except OSError:
        pass
    return True


def save(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    path.chmod(0o600)


def on_first_prompt(event):
    """The second part of the handoff, with the first message after /clear."""
    path = second_file(event)
    if not path.exists():
        return None
    text = json.loads(path.read_text(encoding="utf-8"))
    path.unlink()
    return text


def on_prompt(event, now):
    """Return the text to hold the message back with, or None to let it through."""
    asked = asked_file(event)
    if asked.exists():  # the user has decided to go on here
        old = json.loads(asked.read_text(encoding="utf-8")).get("note")
        asked.unlink()
        if old:
            (HOME / old).unlink(missing_ok=True)
        return None
    if MACHINE.match(event["prompt"]) or size(event["prompt"]) > MAX_PROMPT or event.get("attachments"):
        return None
    answer = last_answer(event["transcript_path"])
    if not answer or not answer[3] or answer[2] < MIN_TOKENS or now - answer[1] < AFTER:
        return None
    turns, files, scheduled = conversation(event["transcript_path"])
    if scheduled or not turns:  # nobody may be there to send a scheduled prompt again
        return None
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    for kind, age in (("handoff", VALID), ("second", 24 * 60 * 60)):
        for old in HOME.glob(f"fresh-start-{kind}-*"):
            if time.time() - old.stat().st_mtime > age:
                old.unlink(missing_ok=True)
    parts = handoff(event["transcript_path"], turns, files, event["prompt"], rules(turns),
                    uncommitted(files, event["cwd"]))
    note = HOME / f"{notes(event)}{os.getppid()}.json"
    save(note, {"time": now, "parts": parts, "asked": asked.name})
    save(asked, {"note": note.name})
    return ASK.format(hours=(now - answer[1]) / 3600, tokens=answer[2])


def on_clear(event, now):
    found = {path.stem.rsplit("-", 1)[1]: path for path in HOME.glob(notes(event) + "*.json")}
    mine = str(os.getppid())
    # a note of another session that is still open is not for this one
    usable = [path for process, path in found.items() if process == mine or not running(process)]
    if not usable:
        return None
    note = found.get(mine) or max(usable, key=lambda path: path.stat().st_mtime)
    saved = json.loads(note.read_text(encoding="utf-8"))
    note.unlink()
    (HOME / saved["asked"]).unlink(missing_ok=True)
    if now - saved["time"] >= VALID:
        return None
    first, *more = saved["parts"]
    if more:
        save(second_file(event), more[0])
    return first


def main():
    try:
        event = json.load(sys.stdin.buffer)
        if os.getenv("CLAUDE_CODE_ENTRYPOINT") != "cli":
            return
        text = None
        if event["hook_event_name"] == "UserPromptSubmit":
            text = on_first_prompt(event)
            reason = None if text else on_prompt(event, time.time())
            if reason:
                print(json.dumps({"decision": "block", "reason": reason}))
        elif event.get("source") == "clear":
            text = on_clear(event, time.time())
        if text:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": event["hook_event_name"],
                                                     "additionalContext": text}}))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass  # never get in the way of a session


if __name__ == "__main__":
    main()
