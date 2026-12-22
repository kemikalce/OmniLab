"""Experiment 004 rule, fixed before the runs."""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from evaluation_engine import connect, save_evaluation

ORDERS = ["plain", "index", "plain", "index", "plain"]
SCRIPT = Path(__file__).with_name("index_benchmark.py")


def evaluate(experiment_id):
    db = connect()
    try:
        design = db.execute(
            "SELECT * FROM experiment_designs WHERE experiment_id = ? "
            "ORDER BY version DESC LIMIT 1", (experiment_id,)).fetchone()
        rows = db.execute(
            "SELECT r.run_number, e.exit_code, e.source_sha256, "
            "e.command_arguments, e.stdout FROM experiment_runs r "
            "LEFT JOIN experiment_execution_records e ON e.run_id = r.id "
            "WHERE r.experiment_id = ? ORDER BY r.run_number",
            (experiment_id,)).fetchall()
    finally:
        db.close()

    if not design:
        raise ValueError("Design not found")

    source = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    speedups = {"100": [], "1000": []}
    errors = []
    try:
        if json.loads(design["parameters"]).get("source_sha256") != source:
            raise ValueError("Script differs from the design")
        if len(rows) != 5:
            raise ValueError("Exactly five runs are required")
        for row, order in zip(rows, ORDERS):
            if row["exit_code"] != 0 or row["source_sha256"] != source:
                raise ValueError("A run failed or used different code")
            if json.loads(row["command_arguments"]) != ["--first", order]:
                raise ValueError("Wrong execution order")
            seconds = json.loads(row["stdout"])["seconds"]
            for size in speedups:
                t = seconds[size]
                speedups[size].append(t["plain"] / t["index"])
        if all(x >= 2 for x in speedups["1000"]) and not all(
                x >= 2 for x in speedups["100"]):
            verdict = "PASS"
        else:
            verdict = "FAIL"
    except (ValueError, KeyError, TypeError, ZeroDivisionError) as error:
        errors.append(str(error))
        verdict = "INCONCLUSIVE"

    return {
        "experiment_id": experiment_id,
        "design_id": design["id"],
        "evaluation_type": "index_2x_threshold",
        "verdict": verdict,
        "criteria": {
            "runs": 5,
            "at_1000_rows": "at least 2x faster in all runs",
            "at_100_rows": "not at least 2x faster in all runs",
        },
        "findings": {
            "speedups": {k: [round(x, 2) for x in v]
                         for k, v in speedups.items()},
            "errors": errors,
        },
        "limitations": [
            "Confirmation test: earlier results had already been seen.",
            "In-memory lookups on one phone and SQLite version.",
            "Index build cost, writes and storage were not measured.",
        ],
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }


if __name__ == "__main__":
    report = evaluate(sys.argv[1])
    report["evaluation_id"] = save_evaluation(report)
    print(json.dumps(
        {k: report[k] for k in ("verdict", "findings", "evaluation_id")}))
