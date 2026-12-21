import os
import json
import sqlite3

DB_PATH = os.path.expanduser(
    "~/OmniLab/memory/omnilab_memory.db"
)

PROJECT_NAME = "OmniLab Core Research Environment"
MAX_ENTRIES = 8
MAX_CONTENT_LENGTH = 1400
MAX_KNOWLEDGE_CLAIMS = 12


def decode_json(value, fallback=None):
    if fallback is None:
        fallback = value

    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return fallback


def clip(value, limit=500):
    text = json.dumps(value, ensure_ascii=False)
    if len(text) <= limit:
        return value
    return text[:limit] + "...[truncated]"


def latest_revision(db, entity_id):
    row = db.execute("""
        SELECT version, content, classification, source, created_at
        FROM revisions
        WHERE entity_id = ?
        ORDER BY version DESC
        LIMIT 1
    """, (entity_id,)).fetchone()

    if not row:
        return None

    content = decode_json(row[1])

    content_text = json.dumps(
        content, ensure_ascii=False
    )

    if len(content_text) > MAX_CONTENT_LENGTH:
        content = content_text[:MAX_CONTENT_LENGTH] + "..."

    return {
        "version": row[0],
        "content": content,
        "classification": row[2],
        "source": row[3],
        "created_at": row[4]
    }


def get_knowledge_claims(db):
    claims = db.execute("""
        SELECT
            e.id,
            e.name,
            e.created_at,
            r.version,
            r.content,
            r.classification,
            r.source,
            r.created_at AS revision_created_at
        FROM entities e
        JOIN revisions r ON r.entity_id = e.id
        WHERE e.entity_type = 'knowledge_claim'
        AND r.version = (
            SELECT MAX(r2.version)
            FROM revisions r2
            WHERE r2.entity_id = e.id
        )
        ORDER BY r.created_at DESC
        LIMIT ?
    """, (MAX_KNOWLEDGE_CLAIMS,)).fetchall()

    output = []

    for claim in claims:
        content = decode_json(claim[4], {})

        if not isinstance(content, dict):
            content = {"raw_content": str(content)}

        evidence_rows = db.execute("""
            SELECT
                ke.id,
                ke.evidence_type,
                ke.explanation,
                ke.created_at,
                ke.result_id,
                ke.evaluation_id,
                er.observations,
                er.interpretation,
                er.limitations,
                er.classification,
                ev.evaluation_type,
                ev.criteria,
                ev.findings,
                ev.verdict,
                ev.limitations
            FROM knowledge_evidence ke
            LEFT JOIN experiment_results er
                ON er.id = ke.result_id
            LEFT JOIN experiment_evaluations ev
                ON ev.id = ke.evaluation_id
            WHERE ke.claim_id = ?
            ORDER BY ke.created_at
        """, (claim[0],)).fetchall()

        evidence = []

        for item in evidence_rows:
            record = {
                "evidence_id": item[0],
                "evidence_type": item[1],
                "explanation": item[2],
                "created_at": item[3]
            }

            if item[4]:
                record["result"] = {
                    "result_id": item[4],
                    "observations": clip(decode_json(item[6])),
                    "interpretation": item[7],
                    "limitations": decode_json(item[8]),
                    "classification": item[9]
                }

            if item[5]:
                record["evaluation"] = {
                    "evaluation_id": item[5],
                    "evaluation_type": item[10],
                    "criteria": clip(decode_json(item[11])),
                    "findings": clip(decode_json(item[12])),
                    "verdict": item[13],
                    "limitations": decode_json(item[14])
                }

            evidence.append(record)

        output.append({
            "id": claim[0],
            "type": "knowledge_claim",
            "name": claim[1],
            "revision": claim[3],
            "classification": claim[5],
            "source": claim[6],
            "created_at": claim[7],
            "content": content,
            "evidence": evidence
        })

    return output


def get_project_context():
    if not os.path.exists(DB_PATH):
        return {
            "status": "unavailable",
            "error": "Memory database does not exist.",
            "entries": [],
            "knowledge_claims": []
        }

    try:
        with sqlite3.connect(DB_PATH) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")

            root = db.execute("""
                SELECT id, entity_type, name
                FROM entities
                WHERE entity_type = 'project'
                AND name = ?
                ORDER BY created_at DESC
                LIMIT 1
            """, (PROJECT_NAME,)).fetchone()

            entries = []

            if root:
                seen = set()

                def add_entry(entity, relationship=None):
                    if entity["id"] in seen:
                        return

                    revision = latest_revision(db, entity["id"])

                    entries.append({
                        "id": entity["id"],
                        "type": entity["entity_type"],
                        "name": entity["name"],
                        "relationship": relationship,
                        "latest_revision": revision
                    })

                    seen.add(entity["id"])

                add_entry(root, "project_root")

                connections = db.execute("""
                    SELECT
                        r.relation,
                        CASE WHEN r.source_id = ?
                             THEN 'outgoing'
                             ELSE 'incoming' END AS direction,
                        e.id,
                        e.entity_type,
                        e.name
                    FROM relationships r
                    JOIN entities e
                      ON e.id = CASE
                          WHEN r.source_id = ? THEN r.target_id
                          ELSE r.source_id
                      END
                    WHERE r.source_id = ? OR r.target_id = ?
                    ORDER BY e.name
                """, (
                    root["id"], root["id"],
                    root["id"], root["id"]
                )).fetchall()

                for connection in connections:
                    if len(entries) >= MAX_ENTRIES:
                        break

                    entity = {
                        "id": connection["id"],
                        "entity_type": connection["entity_type"],
                        "name": connection["name"]
                    }

                    relationship = (
                        connection["direction"]
                        + ":"
                        + connection["relation"]
                    )

                    add_entry(entity, relationship)

            knowledge_claims = get_knowledge_claims(db)

            return {
                "status": "available" if root else "partial",
                "error": None if root else
                    "Project root not found; knowledge retrieval remains available.",
                "entries": entries,
                "knowledge_claims": knowledge_claims
            }

    except Exception as error:
        return {
            "status": "unavailable",
            "error": type(error).__name__,
            "entries": [],
            "knowledge_claims": []
        }


if __name__ == "__main__":
    print(json.dumps(
        get_project_context(),
        ensure_ascii=False,
        indent=2
    ))
