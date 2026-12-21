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

        db.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
        """)

        existing = db.execute(
            "SELECT 1 FROM schema_migrations WHERE version = 3"
        ).fetchone()

        if existing:
            raise RuntimeError(
                "Migration version 3 already exists. "
                "No changes applied."
            )

        db.execute("""
            CREATE TABLE knowledge_evidence (
                id TEXT PRIMARY KEY,
                claim_id TEXT NOT NULL,
                result_id TEXT,
                evaluation_id TEXT,

                evidence_type TEXT NOT NULL
                    CHECK (evidence_type IN (
                        'supports',
                        'challenges',
                        'contextualizes'
                    )),

                explanation TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,

                CHECK (
                    (result_id IS NOT NULL AND evaluation_id IS NULL)
                    OR
                    (result_id IS NULL AND evaluation_id IS NOT NULL)
                ),

                FOREIGN KEY (claim_id)
                    REFERENCES entities(id),

                FOREIGN KEY (result_id)
                    REFERENCES experiment_results(id),

                FOREIGN KEY (evaluation_id)
                    REFERENCES experiment_evaluations(id),

                UNIQUE(claim_id, result_id),
                UNIQUE(claim_id, evaluation_id)
            )
        """)

        db.execute("""
            CREATE TRIGGER trg_knowledge_claim_insert
            BEFORE INSERT ON knowledge_evidence
            FOR EACH ROW
            WHEN NOT EXISTS (
                SELECT 1 FROM entities
                WHERE id = NEW.claim_id
                AND entity_type = 'knowledge_claim'
            )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Evidence must reference a knowledge_claim entity'
                );
            END
        """)

        db.execute("""
            CREATE TRIGGER trg_knowledge_claim_update
            BEFORE UPDATE OF claim_id ON knowledge_evidence
            FOR EACH ROW
            WHEN NOT EXISTS (
                SELECT 1 FROM entities
                WHERE id = NEW.claim_id
                AND entity_type = 'knowledge_claim'
            )
            BEGIN
                SELECT RAISE(
                    ABORT,
                    'Evidence must reference a knowledge_claim entity'
                );
            END
        """)

        db.execute("""
            CREATE INDEX idx_knowledge_evidence_claim
            ON knowledge_evidence(claim_id)
        """)

        db.execute("""
            CREATE INDEX idx_knowledge_evidence_result
            ON knowledge_evidence(result_id)
        """)

        db.execute("""
            CREATE INDEX idx_knowledge_evidence_evaluation
            ON knowledge_evidence(evaluation_id)
        """)

        db.execute("""
            INSERT INTO schema_migrations
            (version, description, applied_at)
            VALUES (3, 'research_knowledge_v01', ?)
        """, (now(),))

        db.commit()

        print("Research Knowledge Engine migration v0.1 applied.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    migrate()
