import argparse
import json
import hashlib
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path.home() / "OmniLab"
DB_PATH = BASE_DIR / "memory" / "omnilab_memory.db"

KNOWLEDGE_TYPES = {
    "hypothesis",
    "observation",
    "interpretation",
    "finding",
}

CLAIM_STATUSES = {
    "unresolved",
    "provisional",
    "established",
    "contradicted",
}

EVIDENCE_TYPES = {
    "supports",
    "challenges",
    "contextualizes",
}

RELATION_TYPES = {
    "supports",
    "contradicts",
    "refines",
    "depends_on",
}


def now():
    return datetime.now(timezone.utc).isoformat()


def new_id():
    return str(uuid.uuid4())


def connect():
    if not DB_PATH.exists():
        raise RuntimeError(
            f"OmniLab database not found: {DB_PATH}"
        )

    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA busy_timeout = 5000")

    return db


@contextmanager
def read_connection():
    db = connect()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def transaction():
    db = connect()

    try:
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def validate_text(value, field, maximum=10000):
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text.")

    value = value.strip()

    if not value:
        raise ValueError(f"{field} cannot be empty.")

    if len(value) > maximum:
        raise ValueError(
            f"{field} exceeds {maximum} characters."
        )

    return value


def validate_json_object(value, field="content"):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"{field} must contain valid JSON."
            ) from exc

    if not isinstance(value, dict):
        raise ValueError(
            f"{field} must be a JSON object."
        )

    return value


def audit(db, action, entity_id, details=None):
    db.execute(
        """
        INSERT INTO audit_events (
            id, action, entity_id, details, created_at
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            new_id(),
            action,
            entity_id,
            json.dumps(details or {}, sort_keys=True),
            now(),
        ),
    )


def require_claim(db, claim_id):
    claim = db.execute(
        """
        SELECT id, entity_type, name, created_at
        FROM entities
        WHERE id = ?
        """,
        (claim_id,),
    ).fetchone()

    if claim is None:
        raise ValueError("Claim does not exist.")

    if claim["entity_type"] != "knowledge_claim":
        raise ValueError(
            "The selected entity is not a knowledge claim."
        )

    return claim


def require_result(db, result_id):
    result = db.execute(
        """
        SELECT id, run_id, observations, interpretation,
               limitations, classification, recorded_at
        FROM experiment_results
        WHERE id = ?
        """,
        (result_id,),
    ).fetchone()

    if result is None:
        raise ValueError(
            "Experimental result does not exist."
        )

    return result


def require_evaluation(db, evaluation_id):
    evaluation = db.execute(
        """
        SELECT id, experiment_id, design_id,
               evaluation_type, verdict, findings,
               limitations, created_at
        FROM experiment_evaluations
        WHERE id = ?
        """,
        (evaluation_id,),
    ).fetchone()

    if evaluation is None:
        raise ValueError(
            "Experiment evaluation does not exist."
        )

    return evaluation


def latest_revision(db, claim_id):
    return db.execute(
        """
        SELECT id, entity_id, version, content,
               classification, source, created_by,
               created_at, checksum
        FROM revisions
        WHERE entity_id = ?
        ORDER BY version DESC
        LIMIT 1
        """,
        (claim_id,),
    ).fetchone()


# CLI startup is defined at the end of this module.


def require_experiment(db, experiment_id):
    if experiment_id and not db.execute(
        "SELECT 1 FROM experiments WHERE id = ?", (experiment_id,)
    ).fetchone():
        raise ValueError("Experiment does not exist.")


def create_claim(args):
    name = validate_text(args.name, "Claim name", 300)
    statement = validate_text(
        args.statement, "Claim statement"
    )
    knowledge_type = args.knowledge_type
    status = args.status

    if knowledge_type not in KNOWLEDGE_TYPES:
        raise ValueError("Invalid knowledge type.")

    if status not in CLAIM_STATUSES:
        raise ValueError("Invalid claim status.")

    if status == "established":
        if not args.human_approved or not args.reviewer:
            raise ValueError(
                "Establishing a claim requires "
                "--human-approved and --reviewer."
            )

    if status == "established":
        raise ValueError(
            "Create the claim as provisional, attach evidence, "
            "then use revise-claim."
        )

    reviewer = (
        validate_text(args.reviewer, "Reviewer", 200)
        if args.reviewer else None
    )

    content = {
        "statement": statement,
        "knowledge_type": knowledge_type,
        "status": status,
        "limitations": args.limitations or [],
        "reviewer": reviewer,
        "human_approved": bool(args.human_approved),
        "experiment_id": args.experiment,
    }

    serialized = json.dumps(
        content, sort_keys=True, separators=(",", ":")
    )

    checksum = hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()

    claim_id = new_id()
    revision_id = new_id()
    timestamp = now()

    with transaction() as db:
        require_experiment(db, args.experiment)

        db.execute(
            """
            INSERT INTO entities (
                id, entity_type, name, created_at
            )
            VALUES (?, 'knowledge_claim', ?, ?)
            """,
            (claim_id, name, timestamp),
        )

        db.execute(
            """
            INSERT INTO revisions (
                id, entity_id, version, content,
                classification, source, created_by,
                created_at, checksum
            )
            VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?)
            """,
            (
                revision_id,
                claim_id,
                serialized,
                knowledge_type,
                args.source,
                args.created_by,
                timestamp,
                checksum,
            ),
        )

        audit(
            db,
            "knowledge_claim_created",
            claim_id,
            {
                "knowledge_type": knowledge_type,
                "status": status,
                "revision": 1,
            },
        )

    print(json.dumps({
        "success": True,
        "claim_id": claim_id,
        "revision_id": revision_id,
        "version": 1,
        "status": status,
    }, indent=2))


def revise_claim(args):
    claim_id = validate_text(args.claim_id, "Claim ID", 100)
    statement = validate_text(
        args.statement, "Claim statement"
    )

    if args.knowledge_type not in KNOWLEDGE_TYPES:
        raise ValueError("Invalid knowledge type.")

    reviewer = (
        validate_text(args.reviewer, "Reviewer", 200)
        if args.reviewer else None
    )

    with transaction() as db:
        require_claim(db, claim_id)

        previous = latest_revision(db, claim_id)

        if previous is None:
            raise ValueError(
                "Claim has no revision history."
            )

        old_content = validate_json_object(
            previous["content"]
        )

        old_status = old_content.get(
            "status", "unresolved"
        )

        if old_status not in CLAIM_STATUSES:
            raise ValueError(
                "Previous claim has an invalid status."
            )

        new_status = args.status or old_status

        experiment_id = old_content.get("experiment_id")
        if args.experiment:
            if experiment_id and experiment_id != args.experiment:
                raise ValueError(
                    "Claim is already linked to another experiment."
                )
            require_experiment(db, args.experiment)
            experiment_id = args.experiment

        if new_status not in CLAIM_STATUSES:
            raise ValueError("Invalid claim status.")

        if new_status == "established":
            if not args.human_approved or not reviewer:
                raise ValueError(
                    "Establishing or retaining an established "
                    "claim requires explicit human approval "
                    "and a reviewer."
                )

        if new_status == "established" and not db.execute(
            """SELECT 1 FROM knowledge_evidence k
               JOIN experiment_evaluations v ON v.id = k.evaluation_id
               WHERE k.claim_id = ? AND k.evidence_type = 'supports'
               AND v.verdict = 'PASS' AND v.experiment_id = ?
               AND v.evaluation_type != 'sqlite_index_performance'""",
            (claim_id, experiment_id),
        ).fetchone():
            raise ValueError(
                "Established needs supporting PASS evidence from the "
                "experiment this claim is linked to."
            )

        if new_status != "established" and old_status == "established":
            if not args.human_approved or not reviewer:
                raise ValueError(
                    "Changing an established claim requires "
                    "human approval and a reviewer."
                )

        content = {
            "statement": statement,
            "knowledge_type": args.knowledge_type,
            "status": new_status,
            "limitations": (
                args.limitations
                if args.limitations is not None
                else old_content.get("limitations", [])
            ),
            "reviewer": reviewer,
            "human_approved": bool(args.human_approved),
            "experiment_id": experiment_id,
        }

        serialized = json.dumps(
            content, sort_keys=True, separators=(",", ":")
        )

        checksum = hashlib.sha256(
            serialized.encode("utf-8")
        ).hexdigest()

        version = previous["version"] + 1
        revision_id = new_id()
        timestamp = now()

        db.execute(
            """
            INSERT INTO revisions (
                id, entity_id, version, content,
                classification, source, created_by,
                created_at, checksum
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                revision_id,
                claim_id,
                version,
                serialized,
                args.knowledge_type,
                args.source,
                args.created_by,
                timestamp,
                checksum,
            ),
        )

        audit(
            db,
            "knowledge_claim_revised",
            claim_id,
            {
                "revision": version,
                "previous_status": old_status,
                "new_status": new_status,
                "reviewer": reviewer,
            },
        )

    print(json.dumps({
        "success": True,
        "claim_id": claim_id,
        "revision_id": revision_id,
        "version": version,
        "previous_status": old_status,
        "new_status": new_status,
    }, indent=2))


def add_claim_commands(subparsers):
    create = subparsers.add_parser(
        "create-claim",
        help="Create a research knowledge claim."
    )
    create.add_argument("--name", required=True)
    create.add_argument("--statement", required=True)
    create.add_argument(
        "--knowledge-type",
        required=True,
        choices=sorted(KNOWLEDGE_TYPES),
    )
    create.add_argument(
        "--status",
        choices=sorted(CLAIM_STATUSES),
        default="unresolved",
    )
    create.add_argument("--source", default="manual")
    create.add_argument("--created-by", default="human")
    create.add_argument("--limitations", nargs="*", default=[])
    create.add_argument("--human-approved", action="store_true")
    create.add_argument("--reviewer")
    create.add_argument("--experiment")
    create.set_defaults(func=create_claim)

    revise = subparsers.add_parser(
        "revise-claim",
        help="Create a new version of an existing claim."
    )
    revise.add_argument("--claim-id", required=True)
    revise.add_argument("--statement", required=True)
    revise.add_argument(
        "--knowledge-type",
        required=True,
        choices=sorted(KNOWLEDGE_TYPES),
    )
    revise.add_argument(
        "--status",
        choices=sorted(CLAIM_STATUSES),
    )
    revise.add_argument("--source", default="manual")
    revise.add_argument("--created-by", default="human")
    revise.add_argument("--limitations", nargs="*")
    revise.add_argument("--human-approved", action="store_true")
    revise.add_argument("--reviewer")
    revise.add_argument("--experiment")
    revise.set_defaults(func=revise_claim)

    add_evidence_commands(subparsers)
    add_retrieval_commands(subparsers)


def main():
    parser = argparse.ArgumentParser(
        description="OmniLab Research Knowledge Engine v0.1"
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    add_claim_commands(subparsers)

    args = parser.parse_args()

    try:
        args.func(args)
    except (ValueError, sqlite3.Error, RuntimeError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")




def attach_evidence(args):
    claim_id = validate_text(args.claim_id, "Claim ID", 100)
    explanation = validate_text(
        args.explanation, "Evidence explanation"
    )

    if args.evidence_type not in EVIDENCE_TYPES:
        raise ValueError("Invalid evidence type.")

    if bool(args.result_id) == bool(args.evaluation_id):
        raise ValueError(
            "Provide exactly one of --result-id or --evaluation-id."
        )

    evidence_id = new_id()
    timestamp = now()

    with transaction() as db:
        require_claim(db, claim_id)

        if args.result_id:
            require_result(db, args.result_id)
        else:
            require_evaluation(db, args.evaluation_id)

        db.execute(
            """
            INSERT INTO knowledge_evidence (
                id, claim_id, result_id, evaluation_id,
                evidence_type, explanation, created_by, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                evidence_id,
                claim_id,
                args.result_id,
                args.evaluation_id,
                args.evidence_type,
                explanation,
                args.created_by,
                timestamp,
            ),
        )

        audit(
            db,
            "knowledge_evidence_attached",
            claim_id,
            {
                "evidence_id": evidence_id,
                "evidence_type": args.evidence_type,
                "result_id": args.result_id,
                "evaluation_id": args.evaluation_id,
            },
        )

    print(json.dumps({
        "success": True,
        "evidence_id": evidence_id,
        "claim_id": claim_id,
        "evidence_type": args.evidence_type,
    }, indent=2))


def relate_claims(args):
    source_id = validate_text(
        args.source_id, "Source claim ID", 100
    )
    target_id = validate_text(
        args.target_id, "Target claim ID", 100
    )

    if source_id == target_id:
        raise ValueError(
            "A claim cannot be related to itself."
        )

    if args.relation not in RELATION_TYPES:
        raise ValueError("Invalid claim relationship.")

    relationship_id = new_id()
    timestamp = now()

    with transaction() as db:
        require_claim(db, source_id)
        require_claim(db, target_id)

        existing = db.execute(
            """
            SELECT id FROM relationships
            WHERE source_id = ?
              AND relation = ?
              AND target_id = ?
            """,
            (source_id, args.relation, target_id),
        ).fetchone()

        if existing:
            raise ValueError(
                "This claim relationship already exists."
            )

        db.execute(
            """
            INSERT INTO relationships (
                id, source_id, relation, target_id, created_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                relationship_id,
                source_id,
                args.relation,
                target_id,
                timestamp,
            ),
        )

        audit(
            db,
            "knowledge_claims_related",
            source_id,
            {
                "relationship_id": relationship_id,
                "relation": args.relation,
                "target_id": target_id,
            },
        )

    print(json.dumps({
        "success": True,
        "relationship_id": relationship_id,
        "source_id": source_id,
        "relation": args.relation,
        "target_id": target_id,
    }, indent=2))


def add_evidence_commands(subparsers):
    evidence = subparsers.add_parser(
        "attach-evidence",
        help="Attach an experimental result or evaluation to a claim."
    )
    evidence.add_argument("--claim-id", required=True)
    evidence.add_argument("--result-id")
    evidence.add_argument("--evaluation-id")
    evidence.add_argument(
        "--evidence-type",
        required=True,
        choices=sorted(EVIDENCE_TYPES),
    )
    evidence.add_argument("--explanation", required=True)
    evidence.add_argument("--created-by", default="human")
    evidence.set_defaults(func=attach_evidence)

    relation = subparsers.add_parser(
        "relate-claims",
        help="Create a relationship between two knowledge claims."
    )
    relation.add_argument("--source-id", required=True)
    relation.add_argument("--target-id", required=True)
    relation.add_argument(
        "--relation",
        required=True,
        choices=sorted(RELATION_TYPES),
    )
    relation.set_defaults(func=relate_claims)


def decode_content(raw):
    try:
        value = json.loads(raw)
        if isinstance(value, dict):
            return value
        return {
            "raw_content": raw,
            "parse_error": True,
            "reason": "Content is not a JSON object.",
        }
    except (TypeError, json.JSONDecodeError):
        return {
            "raw_content": raw,
            "parse_error": True,
        }


def show_claim(args):
    with read_connection() as db:
        claim = require_claim(db, args.claim_id)

        revisions = db.execute(
            """
            SELECT version, content, classification,
                   source, created_by, created_at, checksum
            FROM revisions
            WHERE entity_id = ?
            ORDER BY version ASC
            """,
            (args.claim_id,),
        ).fetchall()

        evidence = db.execute(
            """
            SELECT ke.id, ke.result_id, ke.evaluation_id,
                   ke.evidence_type, ke.explanation,
                   ke.created_by, ke.created_at
            FROM knowledge_evidence ke
            WHERE ke.claim_id = ?
            ORDER BY ke.created_at ASC
            """,
            (args.claim_id,),
        ).fetchall()

        relationships = db.execute(
            """
            SELECT r.id, r.relation, r.created_at,
                   e.id AS related_id, e.name AS related_name
            FROM relationships r
            JOIN entities e
              ON e.id = CASE
                  WHEN r.source_id = ? THEN r.target_id
                  ELSE r.source_id
              END
            WHERE r.source_id = ? OR r.target_id = ?
            ORDER BY r.created_at ASC
            """,
            (args.claim_id, args.claim_id, args.claim_id),
        ).fetchall()

        output = {
            "claim": dict(claim),
            "latest_revision": (
                decode_content(revisions[-1]["content"])
                if revisions else None
            ),
            "revision_count": len(revisions),
            "revisions": [
                {
                    **dict(row),
                    "content": decode_content(row["content"]),
                }
                for row in revisions
            ],
            "evidence": [dict(row) for row in evidence],
            "relationships": [dict(row) for row in relationships],
        }

    print(json.dumps(output, indent=2))


def claim_history(args):
    with read_connection() as db:
        require_claim(db, args.claim_id)

        rows = db.execute(
            """
            SELECT version, content, classification,
                   source, created_by, created_at, checksum
            FROM revisions
            WHERE entity_id = ?
            ORDER BY version ASC
            """,
            (args.claim_id,),
        ).fetchall()

    print(json.dumps([
        {
            **dict(row),
            "content": decode_content(row["content"]),
        }
        for row in rows
    ], indent=2))


def search_claims(args):
    term = validate_text(args.term, "Search term", 300)

    if not isinstance(args.limit, int) or not 1 <= args.limit <= 200:
        raise ValueError("Search limit must be between 1 and 200.")

    pattern = f"%{term}%"

    with read_connection() as db:
        rows = db.execute(
            """
            SELECT e.id, e.name, e.created_at,
                   r.version, r.content, r.classification,
                   r.source, r.created_by, r.created_at AS revised_at
            FROM entities e
            JOIN revisions r ON r.entity_id = e.id
            WHERE e.entity_type = 'knowledge_claim'
              AND r.version = (
                  SELECT MAX(r2.version)
                  FROM revisions r2
                  WHERE r2.entity_id = e.id
              )
              AND (
                  e.name LIKE ?
                  OR r.content LIKE ?
              )
            ORDER BY r.created_at DESC
            LIMIT ?
            """,
            (pattern, pattern, args.limit),
        ).fetchall()

    results = []

    for row in rows:
        item = dict(row)
        item["content"] = decode_content(item["content"])
        results.append(item)

    print(json.dumps({
        "search_term": term,
        "result_count": len(results),
        "results": results,
    }, indent=2))


def unresolved_claims(args):
    with read_connection() as db:
        rows = db.execute(
            """
            SELECT e.id, e.name, e.created_at,
                   r.version, r.content, r.classification,
                   r.created_at AS revised_at
            FROM entities e
            JOIN revisions r ON r.entity_id = e.id
            WHERE e.entity_type = 'knowledge_claim'
              AND r.version = (
                  SELECT MAX(r2.version)
                  FROM revisions r2
                  WHERE r2.entity_id = e.id
              )
            ORDER BY r.created_at ASC
            """
        ).fetchall()

    results = []

    for row in rows:
        item = dict(row)
        item["content"] = decode_content(item["content"])

        status = item["content"].get("status")

        if status in ("unresolved", "provisional"):
            item["status"] = status
            results.append(item)

    print(json.dumps({
        "unresolved_count": len(results),
        "claims": results,
    }, indent=2))


def add_retrieval_commands(subparsers):
    show = subparsers.add_parser(
        "show-claim",
        help="Display a claim and its complete evidence trail."
    )
    show.add_argument("--claim-id", required=True)
    show.set_defaults(func=show_claim)

    history = subparsers.add_parser(
        "history",
        help="Display all revisions of a claim."
    )
    history.add_argument("--claim-id", required=True)
    history.set_defaults(func=claim_history)

    search = subparsers.add_parser(
        "search-claims",
        help="Search the latest versions of knowledge claims."
    )
    search.add_argument("--term", required=True)
    search.add_argument("--limit", type=int, default=50)
    search.set_defaults(func=search_claims)

    unresolved = subparsers.add_parser(
        "unresolved",
        help="List unresolved and provisional claims."
    )
    unresolved.set_defaults(func=unresolved_claims)


if __name__ == "__main__":
    main()
