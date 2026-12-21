import sys

from .storage import add_task, load_tasks


def main(argv, path="tasks.json"):
    if argv[0] == "add":
        print(add_task(path, " ".join(argv[1:])))
    elif argv[0] == "list":
        for t in load_tasks(path):
            print(("[x] " if t.done else "[ ] ") + str(t.id) + " " + t.title)


if __name__ == "__main__":
    main(sys.argv[1:])
