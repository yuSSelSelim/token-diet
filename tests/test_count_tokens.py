import os
import subprocess
import sys

import pytest

from conftest import SKILL

SCRIPT = os.path.join(SKILL, "scripts", "count_tokens.py")


def run(*args, env=None):
    e = dict(os.environ)
    e.pop("ANTHROPIC_API_KEY", None)
    e.update(env or {})
    return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, env=e)


@pytest.fixture(scope="module", autouse=True)
def need_tiktoken():
    tiktoken = pytest.importorskip("tiktoken")
    try:
        tiktoken.get_encoding("o200k_base")
    except Exception as e:
        pytest.skip(f"o200k unavailable: {e}")


def test_literal_strings():
    r = run("--tr", "Merhaba dünya, nasılsın?", "--en", "Hello world, how are you?")
    assert r.returncode == 0, r.stderr
    assert "o200k" in r.stdout and "cl100k" in r.stdout
    assert "Claude skipped" in r.stdout


def test_files(tmp_path):
    tr, en = tmp_path / "tr.txt", tmp_path / "en.txt"
    tr.write_text("Bot fiyat verisini çekerken hata veriyor.", encoding="utf-8")
    en.write_text("The bot throws an error while fetching price data.", encoding="utf-8")
    r = run("--tr", str(tr), "--en", str(en))
    assert r.returncode == 0, r.stderr
    assert "Characters: native=41  EN=50" in r.stdout


def test_missing_file_is_an_error():
    r = run("--tr", "nope.txt", "--en", "Hello")
    assert r.returncode != 0
    assert "file not found" in r.stderr


def test_empty_input_is_an_error():
    r = run("--tr", "   ", "--en", "Hello")
    assert r.returncode != 0
    assert "must not be empty" in r.stderr


def test_bad_api_key_falls_back_cleanly():
    pytest.importorskip("anthropic")
    r = run("--tr", "Merhaba", "--en", "Hello", env={"ANTHROPIC_API_KEY": "invalid"})
    assert r.returncode == 0
    assert "o200k" in r.stdout


def test_native_flag_and_tr_alias_agree():
    a = run("--native", "Guten Morgen, wie geht es dir?", "--en", "Good morning, how are you?")
    b = run("--tr", "Guten Morgen, wie geht es dir?", "--en", "Good morning, how are you?")
    assert a.returncode == 0 and b.returncode == 0
    assert a.stdout == b.stdout
    assert "Native" in a.stdout
