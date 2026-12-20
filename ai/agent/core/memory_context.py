import os
import json
import sqlite3

DB_PATH = os.path.expanduser(
    "~/OmniLab/memory/omnilab_memory.db"
)

PROJECT_NAME = "OmniLab Core Research Environment"
MAX_ENTRIES = 8
MAX_CONTENT_LENGTH = 1400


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

    try:
        content = json.loads(row[1])
    except (TypeError, json.JSONDecodeError):
        content = row[1]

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


def get_project_context():
    if not os.path.exists(DB_PATH):
        return {
            "status": "unavailable",
            "error": "Memory database does not exist.",
            "entries": []
        }

    try:
        with sqlite3.connect(DB_PATH) as db:
            db.row_factory = sqlite3.Row

            root = db.execute("""
                SELECT id, entity_type, name
                FROM entities
                WHERE entity_type = 'project'
                AND name = ?
                ORDER BY created_at DESC
                LIMIT 1
            """, (PROJECT_NAME,)).fetchone()

            if not root:
                return {
                    "status": "not_found",
                    "error": "OmniLab project memory not found.",
                    "entries": []
                }

            entries = []
            seen = set()

            def add_entry(entity, relationship=None):
                if entity["id"] in seen:
                    return

                revision = latest_revision(db, entity["id"])

                entry = {
                    "id": entity["id"],
                    "type": entity["entity_type"],
                    "name": entity["name"],
                    "relationship": relationship,
                    "latest_revision": revision
                }

                entries.append(entry)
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

            return {
                "status": "available",
                "error": None,
                "entries": entries
            }

    except Exception as error:
        return {
            "status": "unavailable",
            "error": type(error).__name__,
            "entries": []
        }
