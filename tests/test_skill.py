import os
import re

import pytest
import yaml

from conftest import SKILL

SKILL_MD = os.path.join(SKILL, "SKILL.md")


def split():
    with open(SKILL_MD, encoding="utf-8") as f:
        text = f.read()
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    assert m, "SKILL.md must start with a --- frontmatter block"
    return yaml.safe_load(m.group(1)), m.group(2)


def test_frontmatter_is_valid_yaml_with_required_keys():
    fm, _ = split()
    assert isinstance(fm, dict)
    assert set(fm) == {"name", "description"}


def test_name_matches_folder_and_is_kebab_case():
    fm, _ = split()
    assert fm["name"] == os.path.basename(SKILL)
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", fm["name"])
    assert len(fm["name"]) <= 64


def test_description_limits():
    fm, _ = split()
    d = fm["description"]
    assert isinstance(d, str) and 0 < len(d) <= 1024
    assert "<" not in d and ">" not in d


def test_body_stays_small():
    tiktoken = pytest.importorskip("tiktoken")
    _, body = split()
    try:
        n = len(tiktoken.get_encoding("o200k_base").encode(body))
    except Exception as e:  # encoding download unavailable
        pytest.skip(f"o200k unavailable: {e}")
    assert n < 800, f"rule file grew to {n} tokens"


def test_referenced_files_exist():
    _, body = split()
    for rel in re.findall(r"`?(scripts/[\w./-]+\.(?:py|md))", body):
        assert os.path.isfile(os.path.join(SKILL, rel)), rel


def test_no_trailing_whitespace_or_tabs():
    with open(SKILL_MD, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            assert "\t" not in line, f"tab on line {i}"
            assert line.rstrip("\n") == line.rstrip("\n").rstrip(), f"trailing space on line {i}"


def test_core_is_small_and_reference_exists():
    tiktoken = pytest.importorskip("tiktoken")
    _, body = split()
    try:
        enc = tiktoken.get_encoding("o200k_base")
    except Exception as e:
        pytest.skip(f"o200k unavailable: {e}")
    assert len(enc.encode(body)) <= 400, "core rules must stay small: move rarely needed rules to references/"
    assert "references/more.md" in body
    assert os.path.isfile(os.path.join(SKILL, "references", "more.md"))
