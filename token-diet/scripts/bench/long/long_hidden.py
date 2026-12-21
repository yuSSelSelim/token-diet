import json
import os
import sys

import pytest

sys.path.insert(0, os.getcwd())

from todo.models import Task  # noqa: E402
from todo.storage import add_task, complete_task, load_tasks  # noqa: E402
from todo import cli  # noqa: E402


def mk(tmp_path, items):
    p = tmp_path / "t.json"
    p.write_text(json.dumps(items))
    return str(p)


def test_complete_by_id(tmp_path):
    p = mk(tmp_path, [{"id": 1, "title": "a"}, {"id": 2, "title": "b"}])
    complete_task(p, 2)
    assert [t.done for t in load_tasks(p)] == [False, True]


def test_priority_default_and_roundtrip(tmp_path):
    assert Task(1, "a").priority == "normal"
    t = Task.from_dict({"id": 1, "title": "a", "priority": "high"})
    assert t.priority == "high" and t.to_dict()["priority"] == "high"


def test_priority_invalid():
    with pytest.raises(ValueError):
        Task(1, "a", priority="urgent")


def test_old_file_without_priority(tmp_path):
    p = mk(tmp_path, [{"id": 1, "title": "a"}])
    assert load_tasks(p)[0].priority == "normal"


def test_missing_and_empty_file(tmp_path):
    assert load_tasks(str(tmp_path / "nope.json")) == []
    e = tmp_path / "e.json"
    e.write_text("")
    assert load_tasks(str(e)) == []


def test_add_to_missing_file(tmp_path):
    p = str(tmp_path / "new.json")
    assert add_task(p, "x") == 1


def test_ids_unique_after_gap(tmp_path):
    p = mk(tmp_path, [{"id": 1, "title": "a"}, {"id": 3, "title": "c"}])
    assert add_task(p, "d") == 4


def test_cli_done(tmp_path, capsys):
    p = mk(tmp_path, [{"id": 1, "title": "a"}])
    cli.main(["done", "1"], path=p)
    assert load_tasks(p)[0].done is True
