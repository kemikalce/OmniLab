import argparse
import json
import random
import sqlite3
import statistics
import time

parser = argparse.ArgumentParser()
parser.add_argument("--first", choices=["plain", "index"], default="plain")
args = parser.parse_args()

SIZES = [100, 1000, 10000, 100000]
LOOKUPS = 200
REPEATS = 3


def make(size, indexed):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE t (key INTEGER, value TEXT)")
    keys = list(range(size))
    random.Random(1).shuffle(keys)
    db.executemany("INSERT INTO t VALUES (?, 'x')", ((k,) for k in keys))
    if indexed:
        db.execute("CREATE INDEX i ON t(key)")
    db.commit()
    return db


def measure(db, wanted):
    times = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        for key in wanted:
            db.execute("SELECT value FROM t WHERE key = ?", (key,)).fetchall()
        times.append(time.perf_counter() - start)
    return statistics.median(times)


results = {}
order = ["plain", "index"] if args.first == "plain" else ["index", "plain"]
for size in SIZES:
    rng = random.Random(2)
    wanted = [rng.randrange(size) for _ in range(LOOKUPS)]
    timing = {}
    for name in order:
        db = make(size, name == "index")
        timing[name] = measure(db, wanted)
        db.close()
    results[str(size)] = timing

print(json.dumps({
    "sqlite": sqlite3.sqlite_version,
    "lookups": LOOKUPS,
    "first": args.first,
    "seconds": results,
}))
