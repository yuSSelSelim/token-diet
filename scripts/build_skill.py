#!/usr/bin/env python3
"""Build dist/token-diet.skill (a zip with the skill folder at its top level)."""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = "token-diet"
SKIP_DIRS = {"__pycache__", ".pytest_cache"}


def build(out_dir=None):
    out_dir = out_dir or os.path.join(ROOT, "dist")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, SKILL + ".skill")
    src = os.path.join(ROOT, SKILL)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(src):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                if name.endswith(".pyc") or name == ".DS_Store":
                    continue
                path = os.path.join(base, name)
                z.write(path, os.path.relpath(path, ROOT).replace(os.sep, "/"))
    return out


if __name__ == "__main__":
    print(build(*sys.argv[1:2]))
