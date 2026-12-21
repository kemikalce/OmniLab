import os
import sys
import uuid
import json
import time
import hashlib
import sqlite3
import argparse
import subprocess
from datetime import datetime, timezone

BASE = os.path.realpath(
    os.path.expanduser("~/OmniLab/ai/agent/core")
)
DB_PATH = os.path.expanduser(
    "~/OmniLab/memory/omnilab_memory.db"
)

TIMEOUT = 30
MAX_OUTPUT = 1_000_000


def now():
    return datetime.now(timezone.utc).isoformat()


def connect():
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.execute("PRAGMA foreign_keys = ON")
    return db


def calculate_hash(path):
    digest = hashlib.sha256()

    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(65536), b""):
            digest.update(chunk)

    return digest.hexdigest()


def validate_script(path):
    real_path = os.path.realpath(os.path.expanduser(path))

    if os.path.commonpath([BASE, real_path]) != BASE:
        raise ValueError("Script outside approved directory")

    if not os.path.isfile(real_path):
        raise FileNotFoundError(real_path)

    if not real_path.endswith(".py"):
        raise ValueError("Only Python scripts allowed")

    if os.path.getsize(real_path) > MAX_OUTPUT:
        raise ValueError("Script exceeds 1 MB")

    return real_path


def get_run(run_id):
    db = connect()
    try:
        return db.execute("""
            SELECT id, experiment_id, status
            FROM experiment_runs
            WHERE id = ?
        """, (run_id,)).fetchone()
    finally:
        db.close()


def finalize_execution(execution_id):
    db = connect()

    try:
        db.execute("BEGIN IMMEDIATE")

        record = db.execute("""
            SELECT e.id, e.run_id, e.stdout, e.stderr,
                   e.exit_code, e.source_sha256,
                   r.experiment_id, r.status
            FROM experiment_execution_records e
            JOIN experiment_runs r ON r.id = e.run_id
            WHERE e.id = ?
        """, (execution_id,)).fetchone()

        if not record:
            raise ValueError("Execution record not found")

        (
            record_id, run_id, stdout, stderr,
            exit_code, source_hash, experiment_id, status
        ) = record

        if status != "running":
            raise ValueError(
                f"Cannot finalize run with status: {status}"
            )

        existing = db.execute("""
            SELECT id FROM experiment_results
            WHERE run_id = ?
        """, (run_id,)).fetchone()

        if existing:
            raise ValueError("Result already exists for this run")

        success = exit_code == 0

        observations = {
            "stdout": stdout or "",
            "stderr": stderr or "",
            "source_sha256": source_hash,
            "execution_exit_code": exit_code,
            "execution_id": record_id
        }

        db.execute("""
            INSERT INTO experiment_results (
                id, run_id, observations,
                interpretation, limitations,
                classification, recorded_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            str(uuid.uuid4()),
            run_id,
            json.dumps(observations),
            "Execution completed successfully."
            if success else "Execution failed.",
            "Execution success does not establish scientific validity.",
            "observation",
            now()
        ))

        db.execute("""
            UPDATE experiment_runs
            SET code_hash = ?, status = ?, completed_at = ?
            WHERE id = ?
        """, (
            source_hash,
            "completed" if success else "failed",
            now(),
            run_id
        ))

        remaining = db.execute("""
            SELECT COUNT(*)
            FROM experiment_runs
            WHERE experiment_id = ?
              AND status IN ('running', 'pending')
        """, (experiment_id,)).fetchone()[0]

        failed = db.execute("""
            SELECT COUNT(*)
            FROM experiment_runs
            WHERE experiment_id = ?
              AND status = 'failed'
        """, (experiment_id,)).fetchone()[0]

        if remaining == 0:
            experiment_status = (
                "failed" if failed else "completed"
            )

            db.execute("""
                UPDATE experiments
                SET status = ?
                WHERE id = ?
            """, (experiment_status, experiment_id))

        db.commit()

        print(json.dumps({
            "finalized": True,
            "run_id": run_id,
            "run_status": "completed" if success else "failed",
            "experiment_status_updated": remaining == 0,
            "scientific_validity": "not_evaluated"
        }, indent=2))

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def store_execution(record):
    db = connect()

    try:
        db.execute("""
            INSERT INTO experiment_execution_records (
                id, run_id, script_path, source_sha256,
                stdout, stderr, exit_code,
                duration_seconds, python_version,
                command_arguments, captured_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            record["id"],
            record["run_id"],
            record["script_path"],
            record["source_sha256"],
            record["stdout"],
            record["stderr"],
            record["exit_code"],
            record["duration_seconds"],
            record["python_version"],
            json.dumps(record["arguments"]),
            record["captured_at"]
        ))

        db.commit()

    finally:
        db.close()


def execute(args):
    script = validate_script(args.script)

    run = get_run(args.run)

    if not run:
        raise ValueError("Experiment run not found")

    if run[2] != "running":
        raise ValueError("Experiment run must be running")

    source_hash = calculate_hash(script)

    command = [
        sys.executable, "-I", script, *args.script_args
    ]

    started = time.monotonic()

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            cwd=BASE,
            env={
                "PATH": os.environ.get("PATH", ""),
                "LANG": "C.UTF-8",
                "PYTHONIOENCODING": "utf-8"
            }
        )

        stdout = result.stdout
        stderr = result.stderr
        exit_code = result.returncode

    except subprocess.TimeoutExpired as error:
        stdout = error.stdout or ""
        stderr = error.stderr or ""

        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", errors="replace")

        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace")

        stderr += "\nExecution timed out."
        exit_code = 124

    stdout = stdout[:MAX_OUTPUT]
    stderr = stderr[:MAX_OUTPUT]

    record = {
        "id": str(uuid.uuid4()),
        "run_id": args.run,
        "script_path": script,
        "source_sha256": source_hash,
        "stdout": stdout,
        "stderr": stderr,
        "exit_code": exit_code,
        "duration_seconds": round(
            time.monotonic() - started, 4
        ),
        "python_version": sys.version,
        "arguments": args.script_args,
        "captured_at": now()
    }

    store_execution(record)

    print(json.dumps({
        "execution_id": record["id"],
        "run_id": args.run,
        "source_sha256": source_hash,
        "exit_code": exit_code,
        "duration_seconds": record["duration_seconds"],
        "stored": True
    }, indent=2))

    finalize_execution(record["id"])


parser = argparse.ArgumentParser(
    description="OmniLab Controlled Executor"
)

sub = parser.add_subparsers(
    dest="command",
    required=True
)

p = sub.add_parser("execute")
p.add_argument("--run", required=True)
p.add_argument("--script", required=True)
p.add_argument("--script-args", nargs=argparse.REMAINDER, default=[])

p = sub.add_parser("finalize")
p.add_argument("--execution", required=True)

args = parser.parse_args()

if args.command == "execute":
    execute(args)
elif args.command == "finalize":
    finalize_execution(args.execution)
