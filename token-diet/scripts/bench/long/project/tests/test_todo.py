import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from todo.storage import add_task, complete_task, load_tasks  # noqa: E402


def make(tmp_path, items):
    p = tmp_path / "t.json"
    p.write_text(json.dumps(items))
    return str(p)


def test_add_and_load(tmp_path):
    p = make(tmp_path, [])
    assert add_task(p, "a") == 1
    assert [t.title for t in load_tasks(p)] == ["a"]


def test_complete(tmp_path):
    p = make(tmp_path, [{"id": 1, "title": "a"}, {"id": 2, "title": "b"}])
    complete_task(p, 1)
    assert [t.done for t in load_tasks(p)] == [True, False]
