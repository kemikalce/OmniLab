import os
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.path.expanduser(
    "~/OmniLab/memory/omnilab_memory.db"
)


def now():
    return datetime.now(timezone.utc).isoformat()


def migrate():
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")

    try:
        db.execute("BEGIN IMMEDIATE")

        existing = db.execute(
            "SELECT 1 FROM schema_migrations WHERE version = 4"
        ).fetchone()

        if existing:
            raise RuntimeError(
                "Migration version 4 already exists."
            )

        db.execute("""
            CREATE TABLE research_feedback (
                id TEXT PRIMARY KEY,

                evaluation_id TEXT NOT NULL UNIQUE,

                status TEXT NOT NULL
                    CHECK (status IN (
                        'pending',
                        'approved',
                        'applied',
                        'rejected'
                    )),

                proposed_updates TEXT NOT NULL,

                reviewer TEXT,
                review_note TEXT,
                reviewed_at TEXT,

                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,

                FOREIGN KEY (evaluation_id)
                    REFERENCES experiment_evaluations(id),

                CHECK (
                    (
                        status = 'pending'
                        AND reviewer IS NULL
                        AND reviewed_at IS NULL
                    )
                    OR
                    (
                        status IN (
                            'approved',
                            'applied',
                            'rejected'
                        )
                        AND reviewer IS NOT NULL
                        AND reviewed_at IS NOT NULL
                    )
                )
            )
        """)

        db.execute("""
            CREATE INDEX idx_research_feedback_status
            ON research_feedback(status)
        """)

        db.execute("""
            INSERT INTO schema_migrations (
                version, description, applied_at
            )
            VALUES (
                4,
                'research_feedback_controller_v01',
                ?
            )
        """, (now(),))

        db.commit()

        print("Research Feedback migration v0.1 applied.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    migrate()
