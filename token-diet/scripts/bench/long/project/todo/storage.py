import json

from .models import Task


def load_tasks(path):
    f = open(path)
    data = json.load(f)
    f.close()
    tasks = []
    for d in data:
        tasks.append(Task.from_dict(d))
    return tasks


def save_tasks(path, tasks):
    data = []
    for t in tasks:
        data.append(t.to_dict())
    f = open(path, "w")
    json.dump(data, f)
    f.close()


def add_task(path, title):
    f = open(path)
    data = json.load(f)
    f.close()
    tasks = []
    for d in data:
        tasks.append(Task.from_dict(d))
    new_id = len(tasks) + 1
    tasks.append(Task(new_id, title))
    save_tasks(path, tasks)
    return new_id


def complete_task(path, task_id):
    tasks = load_tasks(path)
    tasks[task_id].done = True
    save_tasks(path, tasks)
