#!/usr/bin/env python3
"""Tuning set for the read filter (v4; v1 to v3 used earlier versions of it). Offline and free: does the shortened file keep the answer lines?

These cases are ours and were used to tune the filter. caveman's trim2-bench tasks were not looked at while tuning.
"""
import importlib.util
import json
import random
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parent / "read_filter_v4.py"
spec = importlib.util.spec_from_file_location("read_filter", HOOK)
rf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rf)
rng = random.Random(7)


def lib(name):
    return (Path(json.__file__).parent.parent / name).read_text(encoding="utf-8")


def nginx():
    paths = ["/", "/login", "/cart", "/img/a.png", "/api/items", "/api/user"]
    rows = [f'10.0.{rng.randint(0, 9)}.{rng.randint(1, 250)} - - [12/Nov/2026:10:{i // 20 % 60:02d}:{i % 60:02d}] '
            f'"GET {rng.choice(paths)} HTTP/1.1" {rng.choice([200, 200, 200, 304])} {rng.randint(200, 9000)}' for i in range(900)]
    rows[611] = '10.0.4.77 - - [12/Nov/2026:10:30:31] "POST /api/checkout HTTP/1.1" 502 157 upstream=pay-3'
    return "\n".join(rows)


def app_log():
    rows = [f"2026-11-02T08:{i // 60 % 60:02d}:{i % 60:02d}Z INFO  worker-{i % 8} job={rng.randint(10**5, 10**6)} done in {rng.randint(3, 90)}ms"
            for i in range(700)]
    rows[402] = "2026-11-02T08:06:42Z INFO  scheduler lease lost, new leader is node-c"
    rows[403] = "2026-11-02T08:06:43Z ERROR worker-3 job=553201 duplicate key value violates unique constraint \"orders_pkey\""
    return "\n".join(rows)


def csv_rows():
    rows = ["sku,warehouse,qty,price_eur"] + [
        f"SKU-{i:05d},{rng.choice(['BER', 'IST', 'PAR'])},{rng.randint(1, 400)},{rng.randint(100, 9999) / 100}" for i in range(800)]
    rows[533] = "SKU-00532,IST,-14,31.20"
    return "\n".join(rows)


def package_lock():
    pk = {f"node_modules/pkg-{i}": {"version": f"{i % 9}.{i % 7}.{i % 5}", "resolved": f"https://registry.npmjs.org/pkg-{i}.tgz"} for i in range(250)}
    pk["node_modules/left-shift"] = {"version": "2.4.1", "resolved": "https://registry.npmjs.org/left-shift.tgz"}
    return json.dumps({"name": "shop", "packages": pk}, indent=2)


def handbook():
    text = []
    for i in range(60):
        text += [f"## {i + 1}. Policy section {i + 1}", "", "Employees follow the general process described by their team lead. "
                 "Requests are handled within the usual time and recorded in the portal.", ""]
    text[4 * 41 + 2] = "Parental leave is 26 weeks at full pay, and must be requested 60 days ahead through the HR portal."
    return "\n".join(text)


def dockerfile_log():
    rows = [f"#{i % 14} {i / 10:.1f} npm http fetch GET 200 https://registry.npmjs.org/p{i} {rng.randint(20, 400)}ms" for i in range(600)]
    rows[588] = "#12 58.9 src/billing/invoice.ts(48,17): error TS2345: Argument of type 'string' is not assignable to parameter of type 'Money'."
    return "\n".join(rows)


def audit():
    who = ["svc-backup", "svc-deploy", "ines", "omar", "li"]
    rows = [json.dumps({"ts": f"2026-10-05T{i // 60 % 24:02d}:{i % 60:02d}:00Z", "actor": rng.choice(who), "action": rng.choice(["login", "read", "list"]),
                        "target": f"bucket-{rng.randint(1, 9)}", "ip": f"10.1.{rng.randint(0, 9)}.{rng.randint(1, 250)}"}) for i in range(500)]
    rows[210] = json.dumps({"ts": "2026-10-05T03:30:00Z", "actor": "omar", "action": "login", "target": "console", "ip": "185.220.4.9"})
    rows[214] = json.dumps({"ts": "2026-10-05T03:34:00Z", "actor": "omar", "action": "create_token", "target": "svc-report", "ip": "185.220.4.9"})
    rows[371] = json.dumps({"ts": "2026-10-05T06:11:00Z", "actor": "svc-report", "action": "export", "target": "bucket-payroll", "ip": "185.220.4.9"})
    return "\n".join(rows)


def ledger():
    rows = ["entry,date,account,dept,amount,memo"] + [
        f"E-{i:04d},2026-08-{i % 28 + 1:02d},{rng.choice([6100, 6200, 7100])},{rng.choice(['ops', 'sales', 'hr'])},{rng.randint(50, 9000)},"
        f"{rng.choice(['monthly invoice', 'travel', 'software licence'])}" for i in range(400)]
    rows[88] = "E-0087,2026-08-04,6200,ops,48210,annual insurance premium"
    rows[301] = "E-0300,2026-08-21,6200,ops,48210,annual insurance premium (posted twice)"
    rows[250] = "E-0249,2026-08-26,7100,sales,3120,warehouse forklift repair - wrong dept"
    return "\n".join(rows)


def runbook():
    text = []
    for i in range(45):
        text += [f"### Step group {i + 1}", "Check the dashboard, note the result in the channel and tell the on-call lead before moving on.", ""]
    text[3 * 9 + 1] = "The failover target is the replica in Dublin. Promote it only after replication lag is under five seconds."
    text[3 * 30 + 1] = "Rollback window: 40 minutes from promotion. After that, restore from the nightly snapshot instead."
    text[3 * 38 + 1] = "Page Marta Oyelaran if promotion does not finish; she owns the database platform."
    return "\n".join(text)


CASES = [  # name, text, request, strings that must survive
    ("py-method", lib("textwrap.py"), "In textwrap, why does fill drop my indentation? Look at how dedent computes the margin.", ["def dedent(", "margin"]),
    ("py-func", lib("shutil.py"), "copytree fails when the destination exists. Where is dirs_exist_ok handled?", ["def copytree(", "os.makedirs(dst, exist_ok=dirs_exist_ok)"]),
    ("py-class", lib("queue.py"), "How does PriorityQueue decide what to return first?", ["class PriorityQueue(", "return heappop(self.queue)"]),
    ("py-big", lib("argparse.py"), "Where does argparse build the 'invalid choice' error message?", ["invalid choice", "def _check_value("]),
    ("py-behaviour", lib("sched.py"), "Fix: scheduler.run with blocking=False should return the delay until the next event.", ["def run(self, blocking=True)", "return time - now"]),
    ("py-vocab", lib("functools.py"), "Our memoized function never evicts old entries. How is maxsize enforced?", ["def _lru_cache_wrapper(", "full = (cache_len() >= maxsize)"]),
    ("py-tr", lib("shutil.py"), "disk_usage fonksiyonu macOS'ta hangi alanları döndürüyor?", ["def disk_usage(", "return _ntuple_diskusage("]),
    ("py-tarfile", lib("tarfile.py"), "Which filter blocks absolute symlink targets when extracting?", ["AbsoluteLinkError", "def _get_filtered_attrs("]),
    ("nginx-5xx", nginx(), "Users say checkout is broken. Which upstream returned the error?", ["upstream=pay-3"]),
    ("app-leader", app_log(), "What happened just before the duplicate key error?", ["duplicate key", "new leader is node-c"]),
    ("app-vague", app_log(), "Something went wrong this morning, find it.", ["duplicate key"]),
    ("csv-negative", csv_rows(), "A stock quantity in IST is negative. Which SKU?", ["SKU-00532,IST,-14"]),
    ("lock-version", package_lock(), "Which version of left-shift is installed?", ["left-shift", '"version": "2.4.1"']),
    ("doc-leave", handbook(), "How long is parental leave and how early must I ask?", ["26 weeks"]),
    ("audit-chain", audit(), "Reconstruct the account compromise: attacker ip, the identity first used, the token created and what was exported.",
     ["185.220.4.9", "create_token", "bucket-payroll"]),
    ("ledger-two", ledger(), "Which entry was posted twice and which one has the wrong dept? Give entry, amount.", ["E-0300", "E-0249"]),
    ("runbook-3", runbook(), "Where do we fail over to, how long can we roll back, and who is paged if promotion hangs?",
     ["replica in Dublin", "40 minutes", "Marta Oyelaran"]),
    ("docker-ts", dockerfile_log(), "Why did the docker build fail?", ["error TS2345"]),
]
WHOLE = [  # must pass through untouched
    ("sum", csv_rows(), "What is the total qty per warehouse?"),
    ("review", lib("queue.py") * 2, "Review this file line by line."),
    ("tr-summary", handbook(), "Bu belgeyi özetle."),
    ("code-no-hint", lib("shutil.py"), "Bunu açıklar mısın?"),
]


def main():
    bad = total = kept = 0
    for name, text, query, needles in CASES:
        out = rf.shorten(text, query)
        lost = [n for n in needles if n not in (text if out is None else out)]
        absent = [n for n in needles if n not in text]
        if absent and name.startswith("py-"):
            print(f"{name:14} skipped: this Python's source has no {absent}")
            continue
        assert not absent, (name, absent)
        total += len(text)
        kept += len(out or text)
        bad += bool(lost)
        print(f"{name:14} {len(text):7} -> {'full' if out is None else f'{len(out) / len(text):.0%}':5} {'LOST ' + str(lost) if lost else 'ok'}")
    for name, text, query in WHOLE:
        out = rf.shorten(text, query)
        bad += out is not None
        print(f"{name:14} {'ok, untouched' if out is None else 'WRONGLY SHORTENED'}")
    print(f"kept {kept / total:.0%} of characters, {bad} problems")
    return bad


if __name__ == "__main__":
    sys.exit(bool(main()))
