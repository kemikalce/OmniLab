import os
import sqlite3
import json
from datetime import datetime, timezone

DB = os.path.expanduser(
    "~/OmniLab/memory/omnilab_memory.db"
)

def migrate():
    db = sqlite3.connect(DB)
    db.execute("PRAGMA foreign_keys = ON")

    try:
        db.execute("BEGIN IMMEDIATE")

        db.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
        """)

        existing = db.execute("""
            SELECT version FROM schema_migrations
            WHERE version = 2
        """).fetchone()

        if existing:
            print("Migration v0.2 already applied.")
            db.rollback()
            return

        # Prevent duplicate result records per run.
        db.execute("""
            CREATE UNIQUE INDEX
            IF NOT EXISTS idx_unique_experiment_result_run
            ON experiment_results(run_id)
        """)

        # Prevent a run from using another experiment's design.
        db.execute("""
            CREATE TRIGGER IF NOT EXISTS
            trg_run_design_match_insert
            BEFORE INSERT ON experiment_runs
            WHEN NOT EXISTS (
                SELECT 1
                FROM experiment_designs d
                WHERE d.id = NEW.design_id
                  AND d.experiment_id = NEW.experiment_id
            )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Run design must belong to the same experiment'
                );
            END
        """)

        db.execute("""
            CREATE TRIGGER IF NOT EXISTS
            trg_run_design_match_update
            BEFORE UPDATE OF experiment_id, design_id
            ON experiment_runs
            WHEN NOT EXISTS (
                SELECT 1
                FROM experiment_designs d
                WHERE d.id = NEW.design_id
                  AND d.experiment_id = NEW.experiment_id
            )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Run design must belong to the same experiment'
                );
            END
        """)

        db.execute("""
            CREATE TABLE experiment_execution_records (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL UNIQUE,
                script_path TEXT NOT NULL,
                source_sha256 TEXT NOT NULL,
                stdout TEXT,
                stderr TEXT,
                exit_code INTEGER,
                duration_seconds REAL,
                python_version TEXT,
                command_arguments TEXT,
                captured_at TEXT NOT NULL,
                FOREIGN KEY(run_id)
                    REFERENCES experiment_runs(id)
            )
        """)

        db.execute("""
            CREATE TABLE experiment_evaluations (
                id TEXT PRIMARY KEY,
                experiment_id TEXT NOT NULL,
                design_id TEXT NOT NULL,
                evaluation_type TEXT NOT NULL,
                criteria TEXT NOT NULL,
                findings TEXT NOT NULL,
                verdict TEXT NOT NULL,
                limitations TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(experiment_id)
                    REFERENCES experiments(id),
                FOREIGN KEY(design_id)
                    REFERENCES experiment_designs(id)
            )
        """)

        db.execute("""
            INSERT INTO schema_migrations
            (version, description, applied_at)
            VALUES (?, ?, ?)
        """, (
            2,
            "Experiment Management Engine v0.2 schema",
            datetime.now(timezone.utc).isoformat()
        ))

        db.commit()

        print(json.dumps({
            "migration": "v0.2",
            "status": "applied",
            "new_tables": [
                "schema_migrations",
                "experiment_execution_records",
                "experiment_evaluations"
            ],
            "constraints_added": [
                "unique result per run",
                "run and design ownership validation"
            ]
        }, indent=2))

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

if __name__ == "__main__":
    migrate()
