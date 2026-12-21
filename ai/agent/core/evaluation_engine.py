import sqlite3
import os
import json
import hashlib
import uuid
import argparse
from datetime import datetime, timezone

DB_PATH = os.path.expanduser(
    "~/OmniLab/memory/omnilab_memory.db"
)


def connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def calculate_hash(seed, sequence):
    payload = json.dumps({
        "seed": seed,
        "sequence": sequence
    }, sort_keys=True)

    return hashlib.sha256(
        payload.encode()
    ).hexdigest()


def analyze(experiment_id):
    db = connect()

    experiment = db.execute("""
        SELECT * FROM experiments WHERE id = ?
    """, (experiment_id,)).fetchone()

    if not experiment:
        raise ValueError("Experiment not found")

    design = db.execute("""
        SELECT * FROM experiment_designs
        WHERE experiment_id = ?
        ORDER BY version DESC LIMIT 1
    """, (experiment_id,)).fetchone()

    if not design:
        raise ValueError("Experiment design not found")

    rows = db.execute("""
        SELECT r.*, z.observations, z.interpretation,
               z.limitations,
               x.source_sha256, x.stdout,
               x.stderr, x.exit_code, x.python_version
        FROM experiment_runs r
        JOIN experiment_results z ON z.run_id = r.id
        LEFT JOIN experiment_execution_records x
            ON x.run_id = r.id
        WHERE r.experiment_id = ?
        ORDER BY r.run_number
    """, (experiment_id,)).fetchall()

    db.close()

    findings = {
        "total_runs": len(rows),
        "valid_observations": 0,
        "invalid_observations": [],
        "captured_executions": 0,
        "successful_captured_executions": 0,
        "manual_records": [],
        "primary_runs_match": False,
        "negative_control_differs": False,
        "runs": []
    }

    primary_outputs = []
    negative_outputs = []
    ran = {42: 0, 99: 0}

    for run in rows:
        item = {
            "run_number": run["run_number"],
            "seed": run["random_seed"],
            "valid": False
        }

        try:
            obs = json.loads(run["observations"])

            if run["source_sha256"] is not None:
                output = json.loads(run["stdout"])
                observed_stdout = obs.get("stdout")

                if not observed_stdout:
                    raise ValueError("Missing captured stdout")

                if json.loads(observed_stdout) != output:
                    raise ValueError("Execution/output mismatch")
            else:
                output = obs

            seed = output.get("seed")
            sequence = output.get("sequence")
            recorded_hash = output.get("output_sha256")

            if seed != run["random_seed"]:
                raise ValueError("Seed mismatch")

            if not isinstance(sequence, list) or len(sequence) != 20:
                raise ValueError("Invalid sequence length")

            if not all(
                isinstance(x, int) and 1 <= x <= 100
                for x in sequence
            ):
                raise ValueError("Invalid sequence values")

            calculated = calculate_hash(seed, sequence)

            if calculated != recorded_hash:
                raise ValueError("Output hash mismatch")

            import random
            independent_rng = random.Random(seed)
            independently_generated = [
                independent_rng.randint(1, 100)
                for _ in range(20)
            ]

            if sequence != independently_generated:
                raise ValueError(
                    "Independent sequence regeneration mismatch"
                )

            item["independent_regeneration_valid"] = True

            item["valid"] = True
            item["hash_valid"] = True

            findings["valid_observations"] += 1

            if seed == 42:
                primary_outputs.append(sequence)

            elif seed == 99:
                negative_outputs.append(sequence)

            if run["source_sha256"] is not None:
                findings["captured_executions"] += 1

                execution_valid = (
                    run["exit_code"] == 0
                    and run["stderr"] == ""
                    and run["source_sha256"] == run["code_hash"]
                )

                item["execution_valid"] = execution_valid

                if execution_valid:
                    findings[
                        "successful_captured_executions"
                    ] += 1
                    if seed in ran:
                        ran[seed] += 1

            else:
                findings["manual_records"].append(
                    run["run_number"]
                )

        except Exception as error:
            item["error"] = str(error)
            findings["invalid_observations"].append(
                run["run_number"]
            )

        findings["runs"].append(item)

    findings["primary_runs_match"] = (
        len(primary_outputs) >= 2
        and all(x == primary_outputs[0]
                for x in primary_outputs)
    )

    findings["negative_control_differs"] = (
        bool(primary_outputs)
        and bool(negative_outputs)
        and all(
            x != primary_outputs[0]
            for x in negative_outputs
        )
    )

    if (
        findings["total_runs"] == 0
        or findings["invalid_observations"]
    ):
        verdict = "FAIL"

    elif (
        findings["primary_runs_match"]
        and findings["negative_control_differs"]
        and ran[42] >= 2
        and ran[99] >= 1
    ):
        verdict = "PASS"

    else:
        verdict = "INCONCLUSIVE"

    limitations = [
        "Historical records without execution metadata cannot independently prove execution.",
        "A single captured execution cannot establish repeated execution reproducibility.",
        "The experiment tests a deterministic pseudorandom simulation, not general scientific validity.",
        "Results are limited to the recorded Python environment."
    ]

    return {
        "experiment_id": experiment_id,
        "design_id": design["id"],
        "evaluation_type": "deterministic_reproducibility",
        "verdict": verdict,
        "criteria": {
            "expected_primary_seed": 42,
            "expected_negative_seed": 99,
            "expected_sequence_length": 20,
            "allowed_values": [1, 100],
            "minimum_captured_successful_runs": 3
        },
        "findings": findings,
        "limitations": limitations,
        "analyzed_at": datetime.now(
            timezone.utc
        ).isoformat()
    }



def save_evaluation(report):
    db = connect()

    try:
        design = db.execute("""
            SELECT id FROM experiment_designs
            WHERE id = ? AND experiment_id = ?
        """, (
            report["design_id"],
            report["experiment_id"]
        )).fetchone()

        if not design:
            raise ValueError(
                "Design does not belong to this experiment"
            )

        evaluation_id = str(uuid.uuid4())

        db.execute("BEGIN IMMEDIATE")

        db.execute("""
            INSERT INTO experiment_evaluations (
                id, experiment_id, design_id,
                evaluation_type, criteria, findings,
                verdict, limitations, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            evaluation_id,
            report["experiment_id"],
            report["design_id"],
            report["evaluation_type"],
            json.dumps(report["criteria"]),
            json.dumps(report["findings"]),
            report["verdict"],
            json.dumps(report["limitations"]),
            report["analyzed_at"]
        ))

        db.commit()

        return evaluation_id

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("experiment_id")
    parser.add_argument(
        "--save",
        action="store_true",
        help="Save the evaluation to the OmniLab database"
    )
    args = parser.parse_args()

    report = analyze(args.experiment_id)

    if args.save:
        report["evaluation_id"] = save_evaluation(report)
        report["saved"] = True
    else:
        report["saved"] = False

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
