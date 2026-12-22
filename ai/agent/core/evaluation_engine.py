import sqlite3
import os
import json
import hashlib
import uuid
import argparse
import math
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





def analyze_sqlite_index(experiment_id):
    base = os.path.expanduser("~/OmniLab")

    with connect() as db:
        experiment = db.execute(
            "SELECT * FROM experiments WHERE id = ?",
            (experiment_id,)
        ).fetchone()

        if not experiment:
            raise ValueError("Experiment not found")

        design = db.execute("""
            SELECT * FROM experiment_designs
            WHERE experiment_id = ?
            ORDER BY version DESC LIMIT 1
        """, (experiment_id,)).fetchone()

        rows = db.execute("""
            SELECT r.*, z.observations, z.interpretation,
                   z.limitations
            FROM experiment_runs r
            JOIN experiment_results z ON z.run_id = r.id
            WHERE r.experiment_id = ?
            ORDER BY r.run_number
        """, (experiment_id,)).fetchall()

    if not design:
        raise ValueError("Experiment design not found")

    findings = {
        "total_runs": len(rows),
        "dataset_sizes": [],
        "source_hash_valid": False,
        "report_hash_valid": False,
        "query_plans_valid": False,
        "all_timings_positive": False,
        "indexed_faster_in_both_runs": False,
        "average_speedups": {},
        "errors": []
    }

    criteria = {
        "expected_dataset_sizes": [100, 1000, 10000, 100000],
        "expected_benchmark_runs": 2,
        "expected_lookups_per_measurement": 200,
        "expected_repetitions": 3,
        "require_positive_timings": True,
        "require_indexed_faster_in_both_runs": True,
        "require_source_and_report_hash_match": True,
        "require_query_plan_confirmation": True
    }

    try:
        if len(rows) != 1:
            raise ValueError(
                "Expected exactly one retrospective result record"
            )

        run = rows[0]
        if run["status"] != "completed":
            raise ValueError("Experiment run is not completed")

        observations = json.loads(run["observations"])
        parameters = json.loads(design["parameters"])

        if observations.get("record_type") != "retrospective_benchmark_record":
            raise ValueError("Unexpected benchmark record type")

        expected_source = parameters.get("source_sha256")
        expected_report = parameters.get("report_sha256")

        if not expected_source or run["code_hash"] != expected_source:
            raise ValueError("Source hash metadata mismatch")

        if observations.get("source_sha256") != expected_source:
            raise ValueError("Observation source hash mismatch")

        source_path = os.path.join(
            base, "ai/agent/core/index_benchmark.py"
        )
        report_path = os.path.join(
            base, "research/benchmarks/sqlite_index_benchmark_001.md"
        )

        with open(source_path, "rb") as f:
            actual_source = hashlib.sha256(f.read()).hexdigest()

        with open(report_path, "rb") as f:
            actual_report = hashlib.sha256(f.read()).hexdigest()

        findings["source_hash_valid"] = (
            actual_source == expected_source
        )
        findings["report_hash_valid"] = (
            actual_report == expected_report
        )

        if not findings["source_hash_valid"]:
            raise ValueError("Benchmark source file checksum mismatch")

        if not findings["report_hash_valid"]:
            raise ValueError("Benchmark report checksum mismatch")

        if observations.get("sqlite_version") != "3.55.0":
            raise ValueError("Unexpected SQLite version")

        if observations.get("lookups") != 200:
            raise ValueError("Unexpected lookup count")

        runs = observations.get("runs", {})
        if not {"first_index", "second_plain"}.issubset(runs):
            raise ValueError("Expected both benchmark execution orders")

        if runs["first_index"].get("order") != "index_first":
            raise ValueError("First execution order is invalid")

        if runs["second_plain"].get("order") != "plain_first":
            raise ValueError("Second execution order is invalid")

        expected_sizes = ["100", "1000", "10000", "100000"]
        all_positive = True
        all_faster = True

        for size in expected_sizes:
            timings = []

            for run_name in ("first_index", "second_plain"):
                values = runs[run_name].get("seconds", {}).get(size)

                if not isinstance(values, dict):
                    raise ValueError(
                        f"Missing timing data for {run_name}, size {size}"
                    )

                plain = values.get("plain")
                indexed = values.get("index")

                for value in (plain, indexed):
                    if (
                        isinstance(value, bool)
                        or not isinstance(value, (int, float))
                        or not math.isfinite(value)
                        or value <= 0
                    ):
                        all_positive = False
                        raise ValueError(
                            f"Invalid timing for dataset size {size}"
                        )

                timings.append((plain, indexed))

                if indexed >= plain:
                    all_faster = False

            average_plain = sum(x[0] for x in timings) / 2
            average_indexed = sum(x[1] for x in timings) / 2

            findings["average_speedups"][size] = round(
                average_plain / average_indexed, 2
            )
            findings["dataset_sizes"].append(int(size))

        findings["all_timings_positive"] = all_positive
        findings["indexed_faster_in_both_runs"] = all_faster

        plans = observations.get("query_plans", {})
        without_index = plans.get("without_index", "").upper()
        with_index = plans.get("with_index", "").upper()

        findings["query_plans_valid"] = (
            "SCAN T" in without_index
            and "SEARCH T USING INDEX I" in with_index
        )

        if not findings["query_plans_valid"]:
            raise ValueError("SQLite query-plan validation failed")

        if not all_positive:
            raise ValueError("Non-positive benchmark timing found")

        if not all_faster:
            raise ValueError(
                "Indexed lookup was not faster in both executions"
            )

        verdict = "INCONCLUSIVE"

    except Exception as error:
        findings["errors"].append(str(error))
        verdict = "FAIL"

    limitations = [
        "This is a retrospective benchmark record; the run timestamp is administrative.",
        "Two benchmark executions were recorded, each using three timing repetitions.",
        "The benchmark uses in-memory SQLite and does not establish persistent-database performance.",
        "Index construction cost, write performance, memory use, storage overhead and concurrency were not measured.",
        "The result applies only to the tested workload and environment.",
        "PASS indicates that the recorded benchmark satisfied its validation criteria; it does not establish universal indexing performance."
    ]

    return {
        "experiment_id": experiment_id,
        "design_id": design["id"],
        "evaluation_type": "sqlite_index_performance",
        "verdict": verdict,
        "criteria": criteria,
        "findings": findings,
        "limitations": limitations,
        "analyzed_at": datetime.now(timezone.utc).isoformat()
    }



def analyze_prospective_sqlite(experiment_id):
    base = os.path.realpath(os.path.expanduser("~/OmniLab"))
    source_path = os.path.join(
        base, "ai/agent/core/index_benchmark.py"
    )

    findings = {
        "total_runs": 0,
        "execution_records_valid": False,
        "linked_results_valid": False,
        "source_hash_valid": False,
        "execution_orders_valid": False,
        "sqlite_version": None,
        "lookups": None,
        "dataset_sizes": [],
        "all_timings_positive": False,
        "indexed_faster_in_both_runs": False,
        "average_speedups": {},
        "errors": []
    }

    criteria = {
        "expected_runs": 2,
        "expected_run_orders": ["plain", "index"],
        "expected_dataset_sizes": [100, 1000, 10000, 100000],
        "expected_lookups": 200,
        "expected_repetitions_per_condition": 3,
        "require_completed_runs": True,
        "require_captured_execution_records": True,
        "require_matching_source_hashes": True,
        "require_empty_stderr": True,
        "require_indexed_faster_in_both_runs": True
    }

    with connect() as db:
        experiment = db.execute(
            "SELECT * FROM experiments WHERE id = ?",
            (experiment_id,)
        ).fetchone()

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
            SELECT
                r.id AS run_id,
                r.run_number,
                r.design_id,
                r.status,
                r.code_hash,
                e.id AS execution_id,
                e.script_path,
                e.source_sha256,
                e.stdout,
                e.stderr,
                e.exit_code,
                e.duration_seconds,
                e.command_arguments,
                z.id AS result_id,
                z.observations
            FROM experiment_runs r
            LEFT JOIN experiment_execution_records e
                ON e.run_id = r.id
            LEFT JOIN experiment_results z
                ON z.run_id = r.id
            WHERE r.experiment_id = ?
            ORDER BY r.run_number
        """, (experiment_id,)).fetchall()

    findings["total_runs"] = len(rows)

    try:
        if len(rows) != 2:
            raise ValueError("Expected exactly two experiment runs")

        if [row["run_number"] for row in rows] != [1, 2]:
            raise ValueError("Unexpected run numbering")

        parameters = json.loads(design["parameters"])
        if parameters.get("execution_method") != "controlled_executor":
            raise ValueError("Design does not specify controlled execution")

        if parameters.get("prospective") is not True:
            raise ValueError("Design is not marked prospective")

        if parameters.get("script") != "index_benchmark.py":
            raise ValueError("Unexpected benchmark script in design")

        if parameters.get("runs") != 2:
            raise ValueError("Design does not specify two runs")

        expected_source = hashlib.sha256(
            open(source_path, "rb").read()
        ).hexdigest()

        expected_script_path = os.path.realpath(source_path)

        all_execution_valid = True
        all_results_valid = True
        all_orders_valid = True
        parsed_runs = []

        expected_orders = ["plain", "index"]
        expected_sizes = ["100", "1000", "10000", "100000"]
        sqlite_versions = set()

        for index, row in enumerate(rows):
            if row["design_id"] != design["id"]:
                raise ValueError("Run is linked to an unexpected design")

            if row["status"] != "completed":
                raise ValueError(
                    f"Run {index + 1} is not completed"
                )

            if not row["execution_id"]:
                all_execution_valid = False
                raise ValueError(
                    f"Run {index + 1} has no captured execution record"
                )

            if not row["result_id"]:
                all_results_valid = False
                raise ValueError(
                    f"Run {index + 1} has no linked experiment result"
                )

            if row["exit_code"] != 0:
                all_execution_valid = False
                raise ValueError(
                    f"Run {index + 1} has a non-zero exit code"
                )

            if row["stderr"] not in ("", None):
                all_execution_valid = False
                raise ValueError(
                    f"Run {index + 1} has stderr output"
                )

            if (
                not row["duration_seconds"]
                or not math.isfinite(row["duration_seconds"])
                or row["duration_seconds"] <= 0
            ):
                raise ValueError(
                    f"Run {index + 1} has invalid execution duration"
                )

            if os.path.realpath(row["script_path"]) != expected_script_path:
                raise ValueError(
                    f"Run {index + 1} used an unexpected script path"
                )

            if (
                row["source_sha256"] != expected_source
                or row["code_hash"] != expected_source
            ):
                raise ValueError(
                    f"Run {index + 1} source checksum mismatch"
                )

            arguments = json.loads(row["command_arguments"])
            expected_arguments = ["--first", expected_orders[index]]

            if arguments != expected_arguments:
                all_orders_valid = False
                raise ValueError(
                    f"Run {index + 1} has unexpected execution arguments"
                )

            output = json.loads(row["stdout"])

            if output.get("first") != expected_orders[index]:
                all_orders_valid = False
                raise ValueError(
                    f"Run {index + 1} output order does not match its arguments"
                )

            if output.get("lookups") != 200:
                raise ValueError("Unexpected lookup count")

            if set(output.get("seconds", {})) != set(expected_sizes):
                raise ValueError(
                    f"Run {index + 1} has unexpected dataset sizes"
                )

            if not output.get("sqlite"):
                raise ValueError("SQLite version missing from output")

            sqlite_versions.add(output["sqlite"])

            observations = json.loads(row["observations"])

            if (
                observations.get("execution_id") != row["execution_id"]
                or observations.get("source_sha256") != expected_source
                or observations.get("stdout") != row["stdout"]
                or observations.get("execution_exit_code") != 0
            ):
                all_results_valid = False
                raise ValueError(
                    f"Run {index + 1} result does not match its execution record"
                )

            parsed_runs.append(output)

        if len(sqlite_versions) != 1:
            raise ValueError("SQLite versions differ between executions")

        findings["sqlite_version"] = next(iter(sqlite_versions))
        findings["lookups"] = 200
        findings["execution_records_valid"] = all_execution_valid
        findings["linked_results_valid"] = all_results_valid
        findings["source_hash_valid"] = True
        findings["execution_orders_valid"] = all_orders_valid

        all_positive = True
        all_faster = True

        for size in expected_sizes:
            plain_times = []
            indexed_times = []

            for output in parsed_runs:
                timings = output["seconds"][size]
                plain = timings.get("plain")
                indexed = timings.get("index")

                for value in (plain, indexed):
                    if (
                        isinstance(value, bool)
                        or not isinstance(value, (int, float))
                        or not math.isfinite(value)
                        or value <= 0
                    ):
                        all_positive = False
                        raise ValueError(
                            f"Invalid timing for dataset size {size}"
                        )

                plain_times.append(plain)
                indexed_times.append(indexed)

                if indexed >= plain:
                    all_faster = False

            mean_plain = sum(plain_times) / 2
            mean_indexed = sum(indexed_times) / 2

            findings["average_speedups"][size] = round(
                mean_plain / mean_indexed, 2
            )
            findings["dataset_sizes"].append(int(size))

        findings["all_timings_positive"] = all_positive
        findings["indexed_faster_in_both_runs"] = all_faster

        if not all_positive:
            raise ValueError("Non-positive timing found")

        if not all_faster:
            raise ValueError(
                "Indexed lookup was not faster in both executions"
            )

        verdict = "PASS"

    except Exception as error:
        findings["errors"].append(str(error))
        verdict = "FAIL"

    limitations = [
        "Two prospective controlled executions were captured on one Android Termux environment.",
        "Each benchmark condition uses three timing repetitions and reports the median.",
        "The benchmark uses in-memory SQLite; persistent database performance was not tested.",
        "Index construction cost, write performance, memory consumption, storage overhead and concurrency were not measured.",
        "The benchmark validates the recorded source and execution provenance but does not independently replay the executions.",
        "The result applies to the tested workload and environment, not all SQLite workloads.",
        "PASS means the prospective records satisfied these specific validation criteria; it does not establish universal indexing performance."
    ]

    return {
        "experiment_id": experiment_id,
        "design_id": design["id"],
        "evaluation_type": "prospective_sqlite_index_replication",
        "verdict": verdict,
        "criteria": criteria,
        "findings": findings,
        "limitations": limitations,
        "analyzed_at": datetime.now(timezone.utc).isoformat()
    }


def analyze_experiment(experiment_id):
    db = connect()
    try:
        experiment = db.execute(
            "SELECT name FROM experiments WHERE id = ?",
            (experiment_id,)
        ).fetchone()
    finally:
        db.close()

    if not experiment:
        raise ValueError("Experiment not found")

    if "Prospective SQLite Index Benchmark Replication" in experiment["name"]:
        return analyze_prospective_sqlite(experiment_id)

    if "SQLite Index Performance" in experiment["name"]:
        return analyze_sqlite_index(experiment_id)

    return analyze(experiment_id)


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

    report = analyze_experiment(args.experiment_id)

    if args.save:
        report["evaluation_id"] = save_evaluation(report)
        report["saved"] = True
    else:
        report["saved"] = False

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
