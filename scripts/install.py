"""Install selected token-diet rules and optional shell hooks."""
import argparse
import json
import os
import shlex
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

SOURCE = Path(__file__).resolve().parents[1] / "token-diet"
START = "<!-- token-diet:start -->"
END = "<!-- token-diet:end -->"
TARGETS = ("claude", "codex", "cursor", "gemini")


def write(path, data):
    if path.is_symlink():
        raise ValueError(f"Refusing to replace symlink: {path}")
    if path.exists() and path.read_bytes() == data:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        if path.exists():
            tmp.chmod(path.stat().st_mode & 0o777)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    print(f"Installed {path}")


def rules(path, body):
    text = path.read_bytes().decode() if path.exists() else ""
    block = f"{START}\n{body.rstrip()}\n{END}"
    if START in text or END in text:
        if text.count(START) != 1 or text.count(END) != 1 or text.index(END) < text.index(START):
            raise ValueError(f"Invalid token-diet markers in {path}")
        text = text[:text.index(START)] + block + text[text.index(END) + len(END):]
    else:
        text += ("\n\n" if text else "") + block + "\n"
    write(path, text.encode())


def hook(client, directory):
    config = directory / ("settings.json" if client == "claude" else "hooks.json")
    settings = json.loads(config.read_bytes()) if config.exists() else {}
    if not isinstance(settings, dict) or not isinstance(settings.get("hooks", {}), dict):
        raise ValueError(f"Expected a JSON object with optional hooks in {config}")
    hooks = settings.setdefault("hooks", {})
    event = "PostToolUse" if client == "codex" else "PreToolUse"
    entries = hooks.setdefault(event, [])
    if not isinstance(entries, list):
        raise ValueError(f"Expected a {event} array in {config}")
    dest = directory / "token-diet" / "tool_output.py"
    write(dest, (SOURCE / "hooks" / dest.name).read_bytes())
    command = shlex.join([sys.executable, "-I", str(dest), client])
    handler = {"type": "command", "command": command}
    entry = {"matcher": "Bash", "hooks": [handler]}
    changed = False
    if client == "codex" and "PreToolUse" in hooks:
        previous = hooks["PreToolUse"]
        if not isinstance(previous, list):
            raise ValueError(f"Expected a PreToolUse array in {config}")
        # Remove only this installer's original registration. The new script also
        # ignores stale PreToolUse calls from custom registrations.
        if entry in previous:
            hooks["PreToolUse"] = [item for item in previous if item != entry]
            changed = True
    if entry not in entries:
        entries.append(entry)
        changed = True
    if not changed:
        return
    write(config, (json.dumps(settings, indent=2, ensure_ascii=False) + "\n").encode())


def script_hooks(directory, name, events, **options):
    """Copy one hook script and register it for (event, matcher) pairs, leaving every other hook alone."""
    config = directory / "settings.json"
    settings = json.loads(config.read_bytes()) if config.exists() else {}
    if not isinstance(settings, dict) or not isinstance(settings.get("hooks", {}), dict):
        raise ValueError(f"Expected a JSON object with optional hooks in {config}")
    dest = directory / "token-diet" / name
    command = shlex.join([sys.executable, "-I", str(dest)])
    changed = False
    for event, matcher in events:
        entries = settings.setdefault("hooks", {}).setdefault(event, [])
        if not isinstance(entries, list):
            raise ValueError(f"Expected a {event} array in {config}")
        handler = {"type": "command", "command": command, "timeout": 10, **options.get(event, {})}
        entry = {**({"matcher": matcher} if matcher else {}), "hooks": [handler]}
        if entry not in entries:
            entries.append(entry)
            changed = True
    write(dest, (SOURCE / "hooks" / dest.name).read_bytes())
    if changed:
        write(config, (json.dumps(settings, indent=2, ensure_ascii=False) + "\n").encode())


def read_filter(directory):
    script_hooks(directory, "read_filter.py",
                 (("UserPromptSubmit", None), ("PreToolUse", "Write|Read"), ("PostToolUse", "Read|Bash")))


def keep_warm(directory):
    script_hooks(directory, "keep_warm.py", (("Stop", None), ("PreCompact", None), ("SessionEnd", None)),
                 Stop={"asyncRewake": True, "timeout": 3600})


def fresh_start(directory):
    write(directory / "token-diet" / "keep_warm.py", (SOURCE / "hooks" / "keep_warm.py").read_bytes())  # imported by it
    script_hooks(directory, "fresh_start.py", (("UserPromptSubmit", None), ("SessionStart", "clear")))


def main():
    parser = argparse.ArgumentParser(prog="install.sh", description=__doc__)
    parser.add_argument("agents", nargs="+", choices=(*TARGETS, "all"))
    parser.add_argument("--hooks", action="store_true", help="Filter Claude and Codex shell output")
    parser.add_argument("--read-filter", action="store_true", help="Shorten large files Claude Code reads")
    parser.add_argument("--keep-warm", action="store_true", help="Keep the cache of idle Claude Code sessions alive")
    parser.add_argument("--fresh-start", action="store_true", help="After a long break, offer to go on from a handoff")
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="Cursor project directory (default: cwd)")
    args = parser.parse_args()
    targets = TARGETS if "all" in args.agents else args.agents
    if args.hooks and not {"claude", "codex"}.intersection(targets):
        parser.error("--hooks requires claude or codex")
    if args.read_filter and "claude" not in targets:
        parser.error("--read-filter requires claude")
    if args.keep_warm and "claude" not in targets:
        parser.error("--keep-warm requires claude")
    if args.fresh_start and "claude" not in targets:
        parser.error("--fresh-start requires claude")
    home = Path.home()
    claude = Path(os.getenv("CLAUDE_CONFIG_DIR", home / ".claude")).expanduser().resolve()
    codex = Path(os.getenv("CODEX_HOME", home / ".codex")).expanduser().resolve()
    body = (SOURCE / "SKILL.md").read_text(encoding="utf-8").split("---\n", 2)[2].lstrip()
    for extra in sorted((SOURCE / "references").glob("*.md")):
        body = body.rstrip() + "\n\n" + extra.read_text(encoding="utf-8")
    if "claude" in targets:
        dest = claude / "skills" / "token-diet"
        for file in SOURCE.rglob("*"):
            if file.is_file() and file.suffix != ".pyc" and file.name != ".DS_Store":
                write(dest / file.relative_to(SOURCE), file.read_bytes())
        if args.hooks:
            hook("claude", claude)
        if args.read_filter:
            read_filter(claude)
        if args.keep_warm:
            keep_warm(claude)
        if args.fresh_start:
            fresh_start(claude)
    if "codex" in targets:
        rules(codex / "AGENTS.md", body)
        if args.hooks:
            hook("codex", codex)
    if "gemini" in targets:
        rules(home / ".gemini" / "GEMINI.md", body)
    if "cursor" in targets:
        dest = args.project / ".cursor" / "rules" / "token-diet.mdc"
        write(dest, ("---\nalwaysApply: true\n---\n\n" + body).encode())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"Installation failed: {exc}")
