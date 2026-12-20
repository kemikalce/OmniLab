import os
import json
import uuid
import sqlite3
import hashlib
import argparse

from datetime import datetime, timezone

DB_PATH = os.path.expanduser(
    "~/OmniLab/memory/omnilab_memory.db"
)


def now():
    return datetime.now(timezone.utc).isoformat()


def connect():
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS experiments (
            id TEXT PRIMARY KEY,
            research_question_id TEXT,
            name TEXT NOT NULL,
            hypothesis TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS experiment_designs (
            id TEXT PRIMARY KEY,
            experiment_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            methodology TEXT NOT NULL,
            variables TEXT NOT NULL,
            controls TEXT NOT NULL,
            parameters TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(experiment_id, version),
            FOREIGN KEY(experiment_id)
                REFERENCES experiments(id)
        );

        CREATE TABLE IF NOT EXISTS experiment_runs (
            id TEXT PRIMARY KEY,
            experiment_id TEXT NOT NULL,
            design_id TEXT NOT NULL,
            run_number INTEGER NOT NULL,
            random_seed INTEGER,
            environment TEXT NOT NULL,
            code_hash TEXT,
            status TEXT NOT NULL,
            started_at TEXT NOT NULL,
            completed_at TEXT,
            UNIQUE(experiment_id, run_number),
            FOREIGN KEY(experiment_id)
                REFERENCES experiments(id),
            FOREIGN KEY(design_id)
                REFERENCES experiment_designs(id)
        );

        CREATE TABLE IF NOT EXISTS experiment_results (
            id TEXT PRIMARY KEY,
            run_id TEXT NOT NULL,
            observations TEXT NOT NULL,
            interpretation TEXT,
            limitations TEXT,
            classification TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            FOREIGN KEY(run_id)
                REFERENCES experiment_runs(id)
        );

        CREATE INDEX IF NOT EXISTS idx_exp_question
        ON experiments(research_question_id);

        CREATE INDEX IF NOT EXISTS idx_exp_runs
        ON experiment_runs(experiment_id, run_number);

        CREATE INDEX IF NOT EXISTS idx_exp_results
        ON experiment_results(run_id);
        """)

    print("Experiment Management Engine initialized.")


def create_experiment(args):
    experiment_id = str(uuid.uuid4())

    with connect() as db:
        if args.question:
            exists = db.execute(
                "SELECT id FROM entities WHERE id = ?",
                (args.question,)
            ).fetchone()

            if not exists:
                raise ValueError(
                    "Research question ID does not exist in memory."
                )

        db.execute("""
            INSERT INTO experiments
            (id, research_question_id, name, hypothesis,
             status, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            experiment_id,
            args.question,
            args.name,
            args.hypothesis,
            "registered",
            now()
        ))

    print("Experiment registered.")
    print("Experiment ID:", experiment_id)


def create_design(args):
    design_id = str(uuid.uuid4())

    with connect() as db:
        experiment = db.execute(
            "SELECT id FROM experiments WHERE id = ?",
            (args.experiment,)
        ).fetchone()

        if not experiment:
            raise ValueError("Experiment not found.")

        version = db.execute("""
            SELECT COALESCE(MAX(version), 0) + 1
            FROM experiment_designs
            WHERE experiment_id = ?
        """, (args.experiment,)).fetchone()[0]

        db.execute("""
            INSERT INTO experiment_designs
            (id, experiment_id, version, methodology,
             variables, controls, parameters, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            design_id,
            args.experiment,
            version,
            args.methodology,
            json.dumps(json.loads(args.variables)),
            json.dumps(json.loads(args.controls)),
            json.dumps(json.loads(args.parameters)),
            now()
        ))

        db.execute("""
            UPDATE experiments
            SET status = 'designed'
            WHERE id = ?
        """, (args.experiment,))

    print("Experiment design saved.")
    print("Design ID:", design_id)
    print("Design version:", version)


def start_run(args):
    run_id = str(uuid.uuid4())

    with connect() as db:
        experiment = db.execute("""
            SELECT id FROM experiments WHERE id = ?
        """, (args.experiment,)).fetchone()

        if not experiment:
            raise ValueError("Experiment not found.")

        design = db.execute("""
            SELECT id FROM experiment_designs
            WHERE experiment_id = ?
            ORDER BY version DESC
            LIMIT 1
        """, (args.experiment,)).fetchone()

        if not design:
            raise ValueError(
                "Create an experiment design before starting a run."
            )

        number = db.execute("""
            SELECT COALESCE(MAX(run_number), 0) + 1
            FROM experiment_runs
            WHERE experiment_id = ?
        """, (args.experiment,)).fetchone()[0]

        db.execute("""
            INSERT INTO experiment_runs
            (id, experiment_id, design_id, run_number,
             random_seed, environment, code_hash,
             status, started_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            run_id,
            args.experiment,
            design[0],
            number,
            args.seed,
            args.environment,
            args.code_hash,
            "running",
            now()
        ))

        db.execute("""
            UPDATE experiments
            SET status = 'running'
            WHERE id = ?
        """, (args.experiment,))

    print("Experiment run started.")
    print("Run ID:", run_id)
    print("Run number:", number)


def record_result(args):
    result_id = str(uuid.uuid4())

    with connect() as db:
        run = db.execute("""
            SELECT id, experiment_id
            FROM experiment_runs WHERE id = ?
        """, (args.run,)).fetchone()

        if not run:
            raise ValueError("Experiment run not found.")

        observations = json.loads(args.observations)

        db.execute("""
            INSERT INTO experiment_results
            (id, run_id, observations, interpretation,
             limitations, classification, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            result_id,
            args.run,
            json.dumps(observations, ensure_ascii=False),
            args.interpretation,
            args.limitations,
            args.classification,
            now()
        ))

        db.execute("""
            UPDATE experiment_runs
            SET status = 'completed', completed_at = ?
            WHERE id = ?
        """, (now(), args.run))

        remaining = db.execute("""
            SELECT COUNT(*)
            FROM experiment_runs
            WHERE experiment_id = ? AND status = 'running'
        """, (run[1],)).fetchone()[0]

        if remaining == 0:
            db.execute("""
                UPDATE experiments
                SET status = 'completed'
                WHERE id = ?
            """, (run[1],))

    print("Experiment result recorded.")
    print("Result ID:", result_id)


def show_experiment(args):
    with connect() as db:
        experiment = db.execute("""
            SELECT * FROM experiments WHERE id = ?
        """, (args.id,)).fetchone()

        if not experiment:
            raise ValueError("Experiment not found.")

        designs = db.execute("""
            SELECT * FROM experiment_designs
            WHERE experiment_id = ?
            ORDER BY version
        """, (args.id,)).fetchall()

        runs = db.execute("""
            SELECT * FROM experiment_runs
            WHERE experiment_id = ?
            ORDER BY run_number
        """, (args.id,)).fetchall()

        results = db.execute("""
            SELECT er.*
            FROM experiment_results er
            JOIN experiment_runs r ON er.run_id = r.id
            WHERE r.experiment_id = ?
            ORDER BY er.recorded_at
        """, (args.id,)).fetchall()

    print(json.dumps({
        "experiment": experiment,
        "designs": designs,
        "runs": runs,
        "results": results
    }, indent=2, ensure_ascii=False))


def verify():
    with connect() as db:
        integrity = db.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        counts = {}

        for table in (
            "experiments",
            "experiment_designs",
            "experiment_runs",
            "experiment_results"
        ):
            counts[table] = db.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

    print(json.dumps({
        "integrity": integrity,
        "records": counts
    }, indent=2))


parser = argparse.ArgumentParser(
    description="OmniLab Experiment Management Engine"
)

sub = parser.add_subparsers(
    dest="command",
    required=True
)

sub.add_parser("init")
sub.add_parser("verify")

p = sub.add_parser("create")
p.add_argument("--name", required=True)
p.add_argument("--hypothesis", required=True)
p.add_argument("--question")
p.set_defaults(func=create_experiment)

p = sub.add_parser("design")
p.add_argument("--experiment", required=True)
p.add_argument("--methodology", required=True)
p.add_argument("--variables", required=True)
p.add_argument("--controls", required=True)
p.add_argument("--parameters", required=True)
p.set_defaults(func=create_design)

p = sub.add_parser("start")
p.add_argument("--experiment", required=True)
p.add_argument("--seed", type=int)
p.add_argument("--environment", default="Python/Termux")
p.add_argument("--code-hash")
p.set_defaults(func=start_run)

p = sub.add_parser("result")
p.add_argument("--run", required=True)
p.add_argument("--observations", required=True)
p.add_argument("--interpretation")
p.add_argument("--limitations")
p.add_argument("--classification", default="observation")
p.set_defaults(func=record_result)

p = sub.add_parser("show")
p.add_argument("--id", required=True)
p.set_defaults(func=show_experiment)

args = parser.parse_args()

if args.command == "init":
    initialize()
elif args.command == "verify":
    verify()
else:
    args.func(args)
