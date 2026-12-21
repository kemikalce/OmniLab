import argparse
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path.home() / "OmniLab"
DB_PATH = BASE_DIR / "memory" / "omnilab_memory.db"


def now():
    return datetime.now(timezone.utc).isoformat()


def connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA busy_timeout = 5000")
    return db


def build_proposal(db, evaluation):
    claims = db.execute("""
        SELECT e.id, e.name, r.version,
               r.classification, r.content
        FROM entities e
        JOIN revisions r ON r.entity_id = e.id
        WHERE e.entity_type = 'knowledge_claim'
          AND r.version = (
              SELECT MAX(r2.version)
              FROM revisions r2
              WHERE r2.entity_id = e.id
          )
        ORDER BY r.created_at DESC
    """).fetchall()

    relevant = []

    for claim in claims:
        content = json.loads(claim["content"])

        evidence = db.execute("""
            SELECT 1 FROM knowledge_evidence
            WHERE claim_id = ? AND evaluation_id = ?
        """, (claim["id"], evaluation["id"])).fetchone()

        if evidence:
            relevant.append({
                "claim_id": claim["id"],
                "name": claim["name"],
                "version": claim["version"],
                "knowledge_type": content.get("knowledge_type"),
                "status": content.get("status"),
                "statement": content.get("statement"),
                "already_linked": True
            })

    findings = json.loads(evaluation["findings"] or "{}")
    limitations = json.loads(evaluation["limitations"] or "[]")

    return {
        "evaluation_id": evaluation["id"],
        "experiment_id": evaluation["experiment_id"],
        "evaluation_type": evaluation["evaluation_type"],
        "verdict": evaluation["verdict"],
        "findings": findings,
        "limitations": limitations,
        "relevant_claims": relevant,
        "recommendation": {
            "action": "conduct_follow_up_experiment",
            "reason": (
                "The evaluation is inconclusive and does not "
                "meet the PASS criteria."
                if evaluation["verdict"] == "INCONCLUSIVE"
                else "Human review of the evaluation is required."
            ),
            "minimum_captured_seed_42_runs": 2,
            "minimum_captured_seed_99_runs": 1,
            "automatic_claim_revision": False,
            "automatic_establishment": False
        }
    }


def propose(args):
    db = connect()

    try:
        evaluation = db.execute("""
            SELECT * FROM experiment_evaluations
            WHERE id = ?
        """, (args.evaluation,)).fetchone()

        if not evaluation:
            raise ValueError("Evaluation not found.")

        existing = db.execute("""
            SELECT id, status FROM research_feedback
            WHERE evaluation_id = ?
        """, (args.evaluation,)).fetchone()

        if existing:
            print(json.dumps({
                "success": True,
                "duplicate": True,
                "feedback_id": existing["id"],
                "status": existing["status"]
            }, indent=2))
            return

        proposal = build_proposal(db, evaluation)
        timestamp = now()
        feedback_id = str(uuid.uuid4())

        db.execute("BEGIN IMMEDIATE")

        db.execute("""
            INSERT INTO research_feedback (
                id, evaluation_id, status,
                proposed_updates, created_at, updated_at
            )
            VALUES (?, ?, 'pending', ?, ?, ?)
        """, (
            feedback_id,
            args.evaluation,
            json.dumps(proposal, sort_keys=True),
            timestamp,
            timestamp
        ))

        db.commit()

        print(json.dumps({
            "success": True,
            "duplicate": False,
            "feedback_id": feedback_id,
            "status": "pending",
            "proposal": proposal
        }, indent=2))

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(
        description="OmniLab Research Feedback Controller"
    )

    sub = parser.add_subparsers(
        dest="command",
        required=True
    )

    p = sub.add_parser("propose")
    p.add_argument("--evaluation", required=True)

    args = parser.parse_args()

    try:
        if args.command == "propose":
            propose(args)
    except (ValueError, sqlite3.Error, RuntimeError) as error:
        parser.exit(1, f"ERROR: {error}\n")


if __name__ == "__main__":
    main()
