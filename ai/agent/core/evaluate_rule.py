"""Judge captured runs using the rule stored in their experiment design."""
import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from evaluation_engine import connect, save_evaluation

CORE = Path(__file__).resolve().parent


def number(output, path):
    for key in path.split("."):
        output = output[key]
    if (isinstance(output, bool) or not isinstance(output, (int, float))
            or not math.isfinite(output) or output <= 0):
        raise ValueError(f"{path} is not a positive number")
    return output


def evaluate(experiment_id):
    db = connect()
    try:
        rows = db.execute(
            "SELECT r.design_id, e.exit_code, e.source_sha256, e.script_path, "
            "e.command_arguments, e.stdout FROM experiment_runs r "
            "LEFT JOIN experiment_execution_records e ON e.run_id = r.id "
            "WHERE r.experiment_id = ? ORDER BY r.run_number",
            (experiment_id,)).fetchall()
        if not rows:
            raise ValueError("No runs found")
        # The design the runs were started under, not the newest one.
        design = db.execute(
            "SELECT * FROM experiment_designs WHERE id = ?",
            (rows[0]["design_id"],)).fetchone()
    finally:
        db.close()

    spec = json.loads(design["parameters"])
    if not spec.get("checks"):
        raise ValueError("This design has no rule to evaluate")

    measured, errors = [], []
    try:
        if len({row["design_id"] for row in rows}) != 1:
            raise ValueError("Runs use different designs")
        if spec["runs"] < 3 or len(rows) != spec["runs"]:
            raise ValueError("Wrong number of runs (at least 3 required)")
        script = CORE / spec["script"]
        source = hashlib.sha256(script.read_bytes()).hexdigest()
        if source != spec["source_sha256"]:
            raise ValueError("Script differs from the design")
        outputs = []
        for row, arguments in zip(rows, spec["arguments"], strict=True):
            if (row["exit_code"] != 0 or row["source_sha256"] != source
                    or Path(row["script_path"]).resolve() != script):
                raise ValueError("A run failed or used different code")
            if json.loads(row["command_arguments"]) != arguments:
                raise ValueError("Run arguments differ from the design")
            outputs.append(json.loads(row["stdout"]))

        passed = True
        for check in spec["checks"]:
            values = []
            for output in outputs:
                value = number(output, check["value"])
                if "divide_by" in check:
                    value /= number(output, check["divide_by"])
                values.append(value)
            every_run = all(v >= check["at_least"] for v in values)
            met = every_run == check["expect"]
            passed = passed and met
            measured.append({**check, "measured": values, "met": met})
        verdict = "PASS" if passed else "FAIL"
    except (ValueError, KeyError, TypeError, OSError) as error:
        errors.append(str(error))
        verdict = "INCONCLUSIVE"

    return {
        "experiment_id": experiment_id,
        "design_id": design["id"],
        "evaluation_type": "design_rule",
        "verdict": verdict,
        "criteria": {"runs": spec.get("runs"), "checks": spec["checks"]},
        "findings": {"checks": measured, "errors": errors},
        "limitations": [
            "Applies only to the recorded script, arguments and device.",
            "PASS means the design's rule was met, not that the rule is "
            "scientifically adequate.",
        ],
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("experiment_id")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    try:
        report = evaluate(args.experiment_id)
        if args.save:
            report["evaluation_id"] = save_evaluation(report)
        print(json.dumps(report, indent=2))
    except (ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"ERROR: {error}\n")
