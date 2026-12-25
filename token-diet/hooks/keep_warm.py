"""Claude Code hook: keep the prompt cache of an idle session alive, so that coming back does not write it all again.

Claude Code caches the conversation for one hour. After that the next message writes the whole context again, which
costs about 40 times as much as reading it once (Opus 5.6: $8 against $0.20 per million tokens). This hook waits in the
background after Claude's answer and wakes Claude shortly before the hour is over. Reading the cache restarts the hour.

Stop starts the wait (asyncRewake: exit code 2 wakes Claude). SessionEnd and PreCompact cancel it.
Only interactive terminal sessions wait: `claude -p` would not return before the hook does.
Standard library only, no network.
"""
import json
import os
import sys
import time
from datetime import datetime
from hashlib import sha256
from pathlib import Path

HOME = Path(os.getenv("KEEP_WARM_DIR") or Path.home() / ".token-diet")
AFTER = float(os.getenv("KEEP_WARM_AFTER") or 52 * 60)  # seconds without a new answer
GRACE = 6 * 60  # later than this the cache may be gone (the computer slept), and a wake would cost the full price
MAX = int(os.getenv("KEEP_WARM_MAX") or 4)  # refreshes in a row, about 4.5 hours
MIN_TOKENS = int(os.getenv("KEEP_WARM_MIN_TOKENS") or 100_000)
SIZE = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
TAIL = 4_000_000  # bytes read from the end of the transcript
MESSAGE = (
    "token-diet keep-warm: automatic cache refresh while the user is away. This is not a message from the user and "
    "answers no open question. Reply with a single period and do nothing else: no tools, no other text."
)


def last_answer(path):
    """(id, time, context tokens, whether the one-hour cache is in use) of the newest answer in the transcript."""
    with open(path, "rb") as f:
        f.seek(max(0, os.path.getsize(path) - TAIL))
        lines = f.read().decode("utf-8", "replace").splitlines()
    newest = None
    for line in reversed(lines):
        if '"usage"' not in line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        message = row.get("message") or {}
        if row.get("type") != "assistant" or row.get("isSidechain") or message.get("model") == "<synthetic>":
            continue
        usage = message.get("usage") or {}
        written = usage.get("cache_creation") or {}
        if newest is None:
            tokens = sum(usage.get(k) or 0 for k in SIZE)
            when = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00")).timestamp()
            newest = message.get("id"), when, tokens
        # An answer that wrote nothing doesn't say which cache it used, so look further back.
        if written.get("ephemeral_1h_input_tokens") or written.get("ephemeral_5m_input_tokens"):
            return *newest, bool(written.get("ephemeral_1h_input_tokens"))
    return (*newest, False) if newest else None


def state_file(event):
    return HOME / f"keep-warm-{sha256(str(event['session_id']).encode()).hexdigest()[:16]}.json"


def load(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def wait(event, clock=time.time, sleep=time.sleep):
    """Return True when Claude should be woken."""
    path, state = Path(event["transcript_path"]), state_file(event)
    before = load(state)
    # A turn that we caused continues the count, a turn of the user starts it again.
    count = before.get("count", 0) if before.get("woke") else 0
    token = f"{os.getpid()}-{clock()}"
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    state.write_text(json.dumps({"token": token, "count": count, "woke": False}))
    if count >= MAX:
        return False
    parent = os.getppid()
    sleep(min(5, AFTER / 4))  # the final answer may reach the transcript a moment after Stop
    answer = last_answer(path)
    if not answer or answer[2] < MIN_TOKENS or not answer[3]:
        return False
    size = path.stat().st_size
    while True:
        # Another answer, /clear, a compaction or the end of the session: this wait is over.
        if load(state).get("token") != token or os.getppid() != parent:
            return False
        if path.stat().st_size != size:
            size = path.stat().st_size
            if (last_answer(path) or answer)[0] != answer[0]:
                return False
        age = clock() - answer[1]
        if age > AFTER + GRACE:
            return False
        if age >= AFTER:
            break
        sleep(min(20, max(0.05, AFTER - age)))
    state.write_text(json.dumps({"token": token, "count": count + 1, "woke": True}))
    with open(HOME / "keep-warm.csv", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M},{answer[2]}\n")
    return True


def main():
    try:
        event = json.load(sys.stdin.buffer)
        if event["hook_event_name"] != "Stop":
            state_file(event).unlink(missing_ok=True)
        elif os.getenv("CLAUDE_CODE_ENTRYPOINT") == "cli" and wait(event):
            print(MESSAGE, file=sys.stderr)
            return 2
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass  # never get in the way of a session
    return 0


if __name__ == "__main__":
    sys.exit(main())
