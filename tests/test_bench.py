import os
import shutil
import subprocess
import sys

import pytest

from conftest import BENCH, FIXTURES

PROJECT = os.path.join(BENCH, "project")
SCORE = os.path.join(BENCH, "score.py")
HIDDEN = os.path.join(BENCH, "hidden_test.py")


def pytest_in(cwd, target):
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-o", "addopts=", "-p", "no:cacheprovider", target],
        cwd=cwd, capture_output=True, text=True,
    )


def score(*dirs):
    r = subprocess.run([sys.executable, SCORE, *map(str, dirs)], capture_output=True, text=True)
    return r.returncode, r.stdout


@pytest.fixture
def broken(tmp_path):
    d = tmp_path / "run_broken"
    shutil.copytree(PROJECT, d)
    return d


@pytest.fixture
def fixed(broken):
    shutil.rmtree(broken / "tradebot")
    shutil.copytree(os.path.join(FIXTURES, "solution", "tradebot"), broken / "tradebot")
    return broken


def test_planted_bugs_fail_visible_tests(broken):
    r = pytest_in(broken, "tests")
    assert r.returncode != 0
    assert "7 failed, 1 passed" in r.stdout


def test_planted_bugs_fail_hidden_tests(broken):
    assert pytest_in(broken, HIDDEN).returncode != 0


def test_reference_fix_passes_everything(fixed):
    code, out = score(fixed)
    assert code == 0
    assert "visible=8 passed" in out
    assert "hidden=7 passed" in out


def test_visible_tests_are_unchanged_by_fix(fixed):
    with open(os.path.join(PROJECT, "tests", "test_all.py"), encoding="utf-8") as a, \
            open(fixed / "tests" / "test_all.py", encoding="utf-8") as b:
        assert a.read() == b.read()


def test_chat_scoring(tmp_path):
    d = tmp_path / "run_chat"
    d.mkdir()
    shutil.copy(os.path.join(FIXTURES, "chat_answer.md"), d / "answer.md")
    code, out = score(d)
    assert code == 0
    assert "keywords=6/6" in out


def test_empty_chat_answer_scores_zero(tmp_path):
    d = tmp_path / "run_empty"
    d.mkdir()
    code, out = score(d)
    assert code == 0
    assert "keywords=0/6" in out


def test_score_usage_and_bad_dir(tmp_path):
    r = subprocess.run([sys.executable, SCORE], capture_output=True, text=True)
    assert r.returncode == 2 and "Usage" in r.stdout
    code, out = score(tmp_path / "missing")
    assert code == 0 and "not a directory" in out


def test_bench_project_not_collected_from_repo_root():
    # Running bare `pytest` at the repo root must not pick up the intentionally broken project.
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"],
                       cwd=root, capture_output=True, text=True)
    assert "scripts/bench" not in r.stdout.replace("\\", "/")


def test_scorer_works_from_a_standalone_skill_copy(tmp_path, fixed):
    # Users install only the skill folder, with no repo pytest.ini around it.
    skill_copy = tmp_path / "standalone" / "token-diet"
    shutil.copytree(os.path.dirname(os.path.dirname(BENCH)), skill_copy)
    r = subprocess.run([sys.executable, str(skill_copy / "scripts" / "bench" / "score.py"), str(fixed)],
                       capture_output=True, text=True)
    assert r.returncode == 0
    assert "visible=8 passed" in r.stdout and "hidden=7 passed" in r.stdout


def test_scorer_ignores_hostile_pytest_config(fixed):
    (fixed / "pytest.ini").write_text("[pytest]\naddopts = -qq\n", encoding="utf-8")
    code, out = score(fixed)
    assert code == 0
    assert "visible=8 passed" in out and "hidden=7 passed" in out


EXTRA = os.path.join(BENCH, "extra")


def run_copy(tmp_path, name, src, overlay=None):
    d = tmp_path / name
    shutil.copytree(src, d)
    if overlay:
        for rel, path in overlay.items():
            shutil.copy(path, d / rel)
    return d


def test_debug_task_broken_then_fixed(tmp_path):
    broken = run_copy(tmp_path, "debug_broken", os.path.join(EXTRA, "debug"))
    assert pytest_in(broken, "tests").returncode != 0
    assert pytest_in(broken, os.path.join(EXTRA, "debug_hidden.py")).returncode != 0
    fixed = run_copy(tmp_path, "debug_fixed", os.path.join(EXTRA, "debug"),
                     {"stats/core.py": os.path.join(FIXTURES, "debug_solution", "stats", "core.py")})
    code, out = score(fixed)
    assert code == 0 and "visible=6 passed" in out and "hidden=5 passed" in out


def test_refactor_task_original_and_refactored_both_pass(tmp_path):
    original = run_copy(tmp_path, "refactor_orig", os.path.join(EXTRA, "refactor"))
    code, out = score(original)
    assert code == 0 and "visible=4 passed" in out and "hidden=5 passed" in out and "code_lines=35" in out
    done = run_copy(tmp_path, "refactor_done", os.path.join(EXTRA, "refactor"),
                    {"report.py": os.path.join(FIXTURES, "refactor_solution", "report.py")})
    code, out = score(done)
    assert code == 0 and "visible=4 passed" in out and "hidden=5 passed" in out
    assert int(out.split("code_lines=")[1].split()[0]) < 35


def test_chat_tasks(tmp_path):
    for task, fixture in (("gitmerge", "chat_gitmerge.md"), ("redux", "chat_redux.md")):
        d = tmp_path / task
        d.mkdir()
        shutil.copy(os.path.join(FIXTURES, fixture), d / "answer.md")
        r = subprocess.run([sys.executable, SCORE, "--chat-task", task, str(d)], capture_output=True, text=True)
        assert r.returncode == 0 and "keywords=6/6" in r.stdout, r.stdout


def test_bad_chat_task():
    r = subprocess.run([sys.executable, SCORE, "--chat-task", "nope", "x"], capture_output=True, text=True)
    assert r.returncode == 2 and "must be one of" in r.stdout


def test_long_session_project_starts_broken_and_hidden_checks_fail(tmp_path):
    long_dir = os.path.join(BENCH, "long")
    d = tmp_path / "long_run"
    shutil.copytree(os.path.join(long_dir, "project"), d)
    r = pytest_in(d, "tests")
    assert "1 failed, 1 passed" in r.stdout
    assert pytest_in(d, os.path.join(long_dir, "long_hidden.py")).returncode != 0
    with open(os.path.join(long_dir, "steps.txt"), encoding="utf-8") as f:
        assert len([ln for ln in f if ln.strip()]) == 10
