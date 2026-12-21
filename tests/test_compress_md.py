import os
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import FIXTURES, SKILL

SCRIPTS = Path(SKILL) / "scripts"
SCRIPT = SCRIPTS / "compress_md.py"
FIXTURE = Path(FIXTURES) / "instructions" / "CLAUDE.md"
sys.path.insert(0, str(SCRIPTS))
import compress_md as md  # noqa: E402


def run(path, *args):
    env = dict(os.environ, TIKTOKEN_CACHE_DIR="", ANTHROPIC_API_KEY="must-never-be-used")
    return subprocess.run([sys.executable, str(SCRIPT), *args, str(path)], env=env, cwd=path.parent,
                          capture_output=True, text=True, encoding="utf-8")


def test_fixture():
    source = FIXTURE.read_text(encoding="utf-8")
    result = md.compress(source)
    assert md.compress(result) == result
    assert len(result) < len(source)
    assert result.count("Review comments should be concise.") == 1
    assert "Run the tests before submitting changes." in result
    assert "Explain the reason for each change." in result
    assert "Sadece gerekli dosyaları değiştir." in result
    assert "Lütfen" not in result and "Unutma ki" not in result
    assert "Read the logs to identify" in result
    assert "in order to" not in result
    assert "\n\n\n" not in result
    for line in source.splitlines():
        if any(marker in line for marker in ("MUST", "NEVER", "ALWAYS", "DO NOT", "|", "#", "https://")):
            assert line in result
    assert source.split("```")[1] == result.split("```")[1]
    assert source.split("---")[1] == result.split("---")[1]


@pytest.mark.parametrize("block", [
    "---\nname: please note that this is YAML  \n\n\nvalue: 42\n...\n",
    "~~~sh\nplease note that echo ok  \n\n\n~~~\n",
    "````md\n```\nMake sure to leave this intact.  \n```\n````\n",
    "```text\nPlease note that this fence is open  \n",
    "    Make sure to keep indented code.  \n",
    "> Please note that this is quoted.  \n",
    "# Please note that this is a heading  \n",
    "Please note that this is a heading\n====\n",
    "Make sure to preserve this title\n---\n",
    "Please note that this title\nspans two lines\n===\n",
    "Please note that this is a cell | Unutma ki bu da bir hücre  \n",
    "Please note that you MUST keep  every space.  \n",
    "Make sure to NEVER print secrets.  \n",
    "Lütfen ALWAYS keep backups.  \n",
    "Unutma ki DO NOT remove this.  \n",
    "git commit -m 'in order to fix a bug'  \n",
    "echo in order to debug\n",
    "Please note that this is a Markdown hard break.  \n",
    "A ``code span\nplease note that `x` is quoted\nends here``.\n",
    "He wrote “first line\nLütfen bunu koru.\nlast line”.\n",
])
def test_protected_blocks(block):
    assert md.compress(block) == block


@pytest.mark.parametrize("span", [
    "`make sure to run`", "``use `v2` in order to test``", '"in order to do this"', "'please note that'",
    "“lütfen unutma ki”", "‘make sure to run’", "https://example.org/v2?a=10&b=3",
    "/tmp/please note that/file", r"C:\Users\A\docs\v1.md", "../lib/in order to/file.md",
    "SPEC.md", "v1.2.3-beta.4", "3.14", "42", "npm run build", "git status",
])
def test_protected_tokens_and_duplicate_occurrences(span):
    source = f"Please note that keep {span} unchanged.\n" * 2
    result = md.compress(source)
    assert result.count(span) == 2
    assert md.compress(result) == result
    with pytest.raises(ValueError):
        md.verify_protected(source, result.replace(span, "", 1))


def test_only_adjacent_plain_duplicates_and_fixed_point():
    source = "Please note that make sure to review logs. \nReview logs.\n\n\n# Next\nreview logs.\n"
    result = md.compress(source)
    assert result == "Review logs.\n\n# Next\nreview logs.\n"
    assert md.compress(result) == result


def test_dry_run_and_missing_cache(tmp_path):
    path = tmp_path / "AGENTS.md"
    source = b"Please note that run tests.\n"
    path.write_bytes(source)
    result = run(path)
    assert result.returncode == 0, result.stderr
    assert "before" in result.stdout and "after" in result.stdout
    assert "chars/4" in result.stdout
    assert "--- " in result.stdout and "+++ " in result.stdout and "@@" in result.stdout
    assert "-Please note that run tests." in result.stdout and "+Run tests." in result.stdout
    assert path.read_bytes() == source
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("name", ["CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursorrules", "SPEC.md"])
def test_write_and_backup(tmp_path, name):
    path = tmp_path / name
    original = b"\xef\xbb\xbfPlease note that run tests.\r\nDO NOT change this.  \r\n"
    path.write_bytes(original)
    path.chmod(0o640)
    result = run(path, "--write")
    assert result.returncode == 0, result.stderr
    backup = tmp_path / (name + ".orig")
    assert backup.read_bytes() == original
    assert path.read_bytes() == original.replace(b"Please note that run", b"Run")
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o640
    path.write_bytes(b"L\xc3\xbctfen test et.\n")
    again = run(path, "--write")
    assert again.returncode != 0 and ".orig" in again.stderr
    assert backup.read_bytes() == original
    assert path.read_bytes() == b"L\xc3\xbctfen test et.\n"


def test_verification_fails_before_any_write(tmp_path, monkeypatch):
    path = tmp_path / "GEMINI.md"
    source = b"NEVER delete this.\n"
    path.write_bytes(source)
    monkeypatch.setattr(md, "compress", lambda text: "")
    assert md.main(["--write", str(path)]) != 0
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == source


def test_unchanged_needs_no_backup(tmp_path):
    path = tmp_path / ".cursorrules"
    path.write_text("Run tests.")
    assert run(path, "--write").returncode == 0
    assert list(tmp_path.iterdir()) == [path]


def test_no_optional_packages_needed(tmp_path):
    path = tmp_path / "CLAUDE.md"
    path.write_bytes(b"Please note that check spelling.")
    result = subprocess.run([sys.executable, "-S", str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0 and "chars/4" in result.stdout
    assert "+Check spelling." in result.stdout
    assert list(tmp_path.iterdir()) == [path]


def test_offline_cache_miss_does_not_download_or_repair(tmp_path):
    pytest.importorskip("tiktoken")
    # An isolated interpreter starts with an empty in-memory tokenizer registry.
    program = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import compress_md
import tiktoken.load
def forbidden(*args, **kwargs):
    raise SystemExit("network loader called")
tiktoken.load.read_file = forbidden
def audit(name, args):
    if name in {"socket.connect", "socket.getaddrinfo"}:
        raise SystemExit("network attempted")
sys.addaudithook(audit)
for _ in range(2):
    a, b, note = compress_md.counts("test", "test")
    assert a == b == 1 and "chars/4" in note
    import hashlib
    key = hashlib.sha1(b"https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken").hexdigest()
    if _ == 0:
        Path(key).write_bytes(b"damaged cache")
"""
    env = dict(os.environ, TIKTOKEN_CACHE_DIR=str(tmp_path), ANTHROPIC_API_KEY="unused")
    result = subprocess.run([sys.executable, "-B", "-c", program, str(SCRIPTS)], cwd=tmp_path, env=env,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    cache, = tmp_path.iterdir()
    assert cache.read_bytes() == b"damaged cache"


def test_existing_backup_refused_even_after_success(tmp_path):
    path = tmp_path / "CLAUDE.md"
    path.write_bytes(b"Make sure to keep backups.\n")
    assert run(path, "--write").returncode == 0
    expected = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert run(path, "--write").returncode != 0
    assert expected == {p.name: p.read_bytes() for p in tmp_path.iterdir()}


@pytest.mark.skipif(os.name == "nt", reason="requires symlinks")
def test_never_follow_a_backup_symlink(tmp_path):
    path = tmp_path / "SPEC.md"
    path.write_bytes(b"Make sure to keep backups.\n")
    backup = tmp_path / "SPEC.md.orig"
    backup.symlink_to(tmp_path / "absent")
    assert run(path, "--write").returncode != 0
    assert not (tmp_path / "absent").exists()
    assert backup.is_symlink()
    assert path.read_bytes() == b"Make sure to keep backups.\n"


def test_invalid_utf8_leaves_file_alone(tmp_path):
    path = tmp_path / ".cursorrules"
    path.write_bytes(b"Please note that \xff.\n")
    assert run(path, "--write").returncode != 0
    assert path.read_bytes() == b"Please note that \xff.\n"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("line", [
    "Please note that # this is a literal hash",
    "Lütfen - Make sure to keep this dash",
    "Please note that > this is a comparison",
    "Unutma ki 1. example",
])
def test_does_not_introduce_markdown_structure(line):
    assert md.compress(line) == line


def test_exclusive_create_handles_a_backup_race(tmp_path):
    path = tmp_path / "CLAUDE.md"
    backup = tmp_path / "CLAUDE.md.orig"
    path.write_bytes(b"original")
    backup.write_bytes(b"earlier")
    with pytest.raises(FileExistsError):
        md.save(path, backup, b"original", b"replacement")
    assert backup.read_bytes() == b"earlier"
    assert path.read_bytes() == b"original"


@pytest.mark.parametrize(("source", "expected"), [
    ("Please note that inspect HTTP headers.", "Inspect HTTP headers."),
    ("Check first. Make sure to inspect the logs.", "Check first. Inspect the logs."),
    ("Lütfen incele.", "İncele."),
    ("Unutma ki ışık açık.", "Işık açık."),
    ("Hazır mı? Unutma ki işlem sürüyor.", "Hazır mı? İşlem sürüyor."),
    ("  - Lütfen, izinleri doğrula.", "  - İzinleri doğrula."),
    ("* It is important to review logs.", "* Review logs."),
    ("1. Make sure to review logs.", "1. Review logs."),
    ("please note that inspect the logs.", "inspect the logs."),
    ("Before merging, please note that tests take time.", "Before merging, tests take time."),
    ("Sonra lütfen incele.", "Sonra incele."),
    ("Make sure to run tests in order to catch errors.", "Run tests to catch errors."),
    ("Please note that `inspect()` is a function.", "`inspect()` is a function."),
    ("Lütfen git status", "git status"),
    ("Lütfen 'incele' yaz.", "'incele' yaz."),
])
def test_filler_capitalization(source, expected):
    result = md.compress(source)
    assert result == expected
    md.verify_protected(source, result)
    assert md.compress(result) == result
