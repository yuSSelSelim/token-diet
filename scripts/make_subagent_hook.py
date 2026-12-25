"""Write plugin/subagent.json: the rules as Claude Code's SubagentStart hook hands them to every subagent."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INTRO = ("token-diet is on for this subagent. Follow these rules now; the token-diet skill need not be loaded. "
         "Your reader is the agent that called you: report in English unless your task says otherwise, "
         "results and file paths first.\n\n")


def output():
    rules = (ROOT / "token-diet" / "SKILL.md").read_text(encoding="utf-8").split("---\n", 2)[2].lstrip()
    return json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": INTRO + rules}},
                      ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    (ROOT / "plugin" / "subagent.json").write_text(output(), encoding="utf-8")
