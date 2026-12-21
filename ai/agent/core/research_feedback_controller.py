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



def list_feedback(args):
    db = connect()
    try:
        rows = db.execute("""
            SELECT id, evaluation_id, status, reviewer,
                   review_note, created_at, updated_at
            FROM research_feedback
            ORDER BY created_at DESC
        """).fetchall()

        print(json.dumps([dict(row) for row in rows], indent=2))
    finally:
        db.close()


def review_feedback(args, decision):
    if not args.reviewer.strip():
        raise ValueError("Reviewer name cannot be blank.")

    db = connect()
    try:
        db.execute("BEGIN IMMEDIATE")

        row = db.execute("""
            SELECT id, status
            FROM research_feedback
            WHERE id = ?
        """, (args.feedback,)).fetchone()

        if not row:
            raise ValueError("Feedback record not found.")

        if row["status"] != "pending":
            raise ValueError(
                f"Only pending feedback can be reviewed. "
                f"Current status: {row['status']}"
            )

        timestamp = now()

        cursor = db.execute("""
            UPDATE research_feedback
            SET status = ?,
                reviewer = ?,
                review_note = ?,
                reviewed_at = ?,
                updated_at = ?
            WHERE id = ? AND status = 'pending'
        """, (
            decision,
            args.reviewer.strip(),
            args.note,
            timestamp,
            timestamp,
            args.feedback
        ))

        if cursor.rowcount != 1:
            raise RuntimeError("Feedback review was not recorded.")

        db.commit()

        print(json.dumps({
            "success": True,
            "feedback_id": args.feedback,
            "status": decision,
            "reviewer": args.reviewer.strip(),
            "reviewed_at": timestamp
        }, indent=2))

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()



def apply_feedback(args):
    db = connect()

    try:
        db.execute("BEGIN IMMEDIATE")

        feedback = db.execute("""
            SELECT id, evaluation_id, status,
                   proposed_updates, reviewer
            FROM research_feedback
            WHERE id = ?
        """, (args.feedback,)).fetchone()

        if not feedback:
            raise ValueError("Feedback record not found.")

        if feedback["status"] != "approved":
            raise ValueError(
                "Only approved feedback can be applied. "
                f"Current status: {feedback['status']}"
            )

        proposal = json.loads(feedback["proposed_updates"])
        results = []

        if not proposal.get("relevant_claims"):
            raise ValueError("No linked claims, so there is nothing to apply.")

        for claim in proposal.get("relevant_claims", []):
            claim_id = claim["claim_id"]

            latest = db.execute("""
                SELECT version
                FROM revisions
                WHERE entity_id = ?
                ORDER BY version DESC
                LIMIT 1
            """, (claim_id,)).fetchone()

            if not latest:
                raise ValueError(
                    f"Claim {claim_id} has no revision."
                )

            if latest["version"] != claim["version"]:
                raise ValueError(
                    f"Claim {claim_id} changed after proposal creation. "
                    "Feedback application cancelled."
                )

            evidence = db.execute("""
                SELECT id, evidence_type
                FROM knowledge_evidence
                WHERE claim_id = ? AND evaluation_id = ?
            """, (claim_id, feedback["evaluation_id"])).fetchone()

            if not evidence:
                raise ValueError(
                    f"Expected evidence link is missing for claim "
                    f"{claim_id}. Application cancelled."
                )

            results.append({
                "claim_id": claim_id,
                "claim_version": latest["version"],
                "evidence_id": evidence["id"],
                "evidence_type": evidence["evidence_type"],
                "knowledge_revision_created": False,
                "result": "existing_evidence_confirmed"
            })

        timestamp = now()

        cursor = db.execute("""
            UPDATE research_feedback
            SET status = 'applied',
                updated_at = ?
            WHERE id = ? AND status = 'approved'
        """, (timestamp, args.feedback))

        if cursor.rowcount != 1:
            raise RuntimeError(
                "Feedback application was not recorded."
            )

        db.commit()

        print(json.dumps({
            "success": True,
            "feedback_id": args.feedback,
            "status": "applied",
            "knowledge_changes": results,
            "new_claim_revisions": 0,
            "message": (
                "Existing evidence was confirmed. No new claim "
                "revision or duplicate evidence was created."
            )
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

    sub.add_parser("list")

    p = sub.add_parser("apply")
    p.add_argument("--feedback", required=True)

    for decision in ("approve", "reject"):
        p = sub.add_parser(decision)
        p.add_argument("--feedback", required=True)
        p.add_argument("--reviewer", required=True)
        p.add_argument("--note", default="")

    args = parser.parse_args()

    try:
        if args.command == "propose":
            propose(args)
        elif args.command == "list":
            list_feedback(args)
        elif args.command == "apply":
            apply_feedback(args)
        elif args.command == "approve":
            review_feedback(args, "approved")
        elif args.command == "reject":
            review_feedback(args, "rejected")
    except (ValueError, sqlite3.Error, RuntimeError) as error:
        parser.exit(1, f"ERROR: {error}\n")


if __name__ == "__main__":
    main()
