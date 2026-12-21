import os
import sys
import json
import sqlite3
import hashlib
import argparse
import uuid
from datetime import datetime, timezone

DB_DIR = os.path.expanduser("~/OmniLab/memory")
DB_PATH = os.path.join(DB_DIR, "omnilab_memory.db")


def now():
    return datetime.now(timezone.utc).isoformat()


def connect():
    os.makedirs(DB_DIR, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS entities (
            id TEXT PRIMARY KEY,
            entity_type TEXT NOT NULL,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS revisions (
            id TEXT PRIMARY KEY,
            entity_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            content TEXT NOT NULL,
            classification TEXT NOT NULL,
            source TEXT,
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL,
            checksum TEXT NOT NULL,
            UNIQUE(entity_id, version),
            FOREIGN KEY(entity_id) REFERENCES entities(id)
        );

        CREATE TABLE IF NOT EXISTS relationships (
            id TEXT PRIMARY KEY,
            source_id TEXT NOT NULL,
            relation TEXT NOT NULL,
            target_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(source_id) REFERENCES entities(id),
            FOREIGN KEY(target_id) REFERENCES entities(id)
        );

        CREATE TABLE IF NOT EXISTS audit_events (
            id TEXT PRIMARY KEY,
            action TEXT NOT NULL,
            entity_id TEXT,
            details TEXT,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_entity_type
        ON entities(entity_type);

        CREATE INDEX IF NOT EXISTS idx_revision_entity
        ON revisions(entity_id, version);

        CREATE INDEX IF NOT EXISTS idx_revision_class
        ON revisions(classification);
        """)
    print("OmniLab memory database initialized.")
    print(DB_PATH)


def audit(db, action, entity_id=None, details=None):
    db.execute(
        """INSERT INTO audit_events
        VALUES (?, ?, ?, ?, ?)""",
        (str(uuid.uuid4()), action, entity_id,
         details, now())
    )


def add_entity(args):
    entity_id = str(uuid.uuid4())
    timestamp = now()
    content = json.dumps({"text": args.content}, ensure_ascii=False)
    checksum = hashlib.sha256(content.encode()).hexdigest()

    with connect() as db:
        db.execute(
            "INSERT INTO entities VALUES (?, ?, ?, ?)",
            (entity_id, args.type, args.name, timestamp)
        )
        db.execute(
            """INSERT INTO revisions
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (str(uuid.uuid4()), entity_id, 1, content,
             args.classification, args.source,
             args.author, timestamp, checksum)
        )
        audit(db, "entity_created", entity_id, args.name)

    print("Memory entry created.")
    print("ID:", entity_id)
    print("Type:", args.type)
    print("Name:", args.name)


def revise(args):
    content = json.dumps({"text": args.content}, ensure_ascii=False)
    checksum = hashlib.sha256(content.encode()).hexdigest()

    with connect() as db:
        exists = db.execute(
            "SELECT id FROM entities WHERE id = ?",
            (args.id,)
        ).fetchone()

        if not exists:
            print("Entity not found.")
            return

        version = db.execute(
            "SELECT COALESCE(MAX(version), 0) + 1 FROM revisions WHERE entity_id = ?",
            (args.id,)
        ).fetchone()[0]

        db.execute(
            """INSERT INTO revisions
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (str(uuid.uuid4()), args.id, version, content,
             args.classification, args.source,
             args.author, now(), checksum)
        )
        audit(db, "revision_created", args.id, str(version))

    print("New revision saved. Version:", version)


def show(args):
    with connect() as db:
        entity = db.execute(
            "SELECT * FROM entities WHERE id = ?",
            (args.id,)
        ).fetchone()

        if not entity:
            print("Entity not found.")
            return

        revision = db.execute(
            """SELECT version, content, classification,
            source, created_by, created_at, checksum
            FROM revisions WHERE entity_id = ?
            ORDER BY version DESC LIMIT 1""",
            (args.id,)
        ).fetchone()

    print(json.dumps({
        "id": entity[0],
        "type": entity[1],
        "name": entity[2],
        "created_at": entity[3],
        "latest_revision": {
            "version": revision[0],
            "content": json.loads(revision[1]),
            "classification": revision[2],
            "source": revision[3],
            "created_by": revision[4],
            "created_at": revision[5],
            "checksum": revision[6]
        }
    }, indent=2, ensure_ascii=False))


def history(args):
    with connect() as db:
        rows = db.execute(
            """SELECT version, content, classification,
            source, created_by, created_at, checksum
            FROM revisions WHERE entity_id = ?
            ORDER BY version""",
            (args.id,)
        ).fetchall()

    if not rows:
        print("No revision history found.")
        return

    for row in rows:
        print(json.dumps({
            "version": row[0],
            "content": json.loads(row[1]),
            "classification": row[2],
            "source": row[3],
            "created_by": row[4],
            "created_at": row[5],
            "checksum": row[6]
        }, indent=2, ensure_ascii=False))


def search(args):
    term = f"%{args.query}%"
    with connect() as db:
        rows = db.execute(
            """SELECT e.id, e.entity_type, e.name,
            r.version, r.classification
            FROM entities e
            JOIN revisions r ON e.id = r.entity_id
            WHERE (e.name LIKE ? OR r.content LIKE ?)
            AND r.version = (
                SELECT MAX(r2.version)
                FROM revisions r2 WHERE r2.entity_id = e.id
            )
            ORDER BY e.created_at DESC""",
            (term, term)
        ).fetchall()

    for row in rows:
        print(" | ".join(str(value) for value in row))

    if not rows:
        print("No matching memories.")


def list_entities(args):
    with connect() as db:
        rows = db.execute(
            """SELECT id, entity_type, name
            FROM entities ORDER BY created_at DESC"""
        ).fetchall()

    for row in rows:
        print(" | ".join(row))

    if not rows:
        print("Memory is empty.")


def link(args):
    with connect() as db:
        for entity_id in (args.source, args.target):
            if not db.execute(
                "SELECT 1 FROM entities WHERE id = ?",
                (entity_id,)
            ).fetchone():
                print("Entity not found:", entity_id)
                return

        db.execute(
            "INSERT INTO relationships VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), args.source, args.relation,
             args.target, now())
        )
        audit(db, "relationship_created", args.source, args.relation)

    print("Relationship saved.")


def backup(args):
    destination = os.path.expanduser(
        args.destination or "~/OmniLab/backups/memory_backup.db"
    )
    os.makedirs(os.path.dirname(destination), exist_ok=True)

    source_db = connect()
    target_db = sqlite3.connect(destination)
    source_db.backup(target_db)
    target_db.close()
    source_db.close()

    print("Backup created:", destination)


def verify(args):
    with connect() as db:
        result = db.execute("PRAGMA integrity_check").fetchone()[0]
        entities = db.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
        revisions = db.execute("SELECT COUNT(*) FROM revisions").fetchone()[0]
        relationships = db.execute("SELECT COUNT(*) FROM relationships").fetchone()[0]
        events = db.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]

    print("Database integrity:", result)
    print("Entities:", entities)
    print("Revisions:", revisions)
    print("Relationships:", relationships)
    print("Audit events:", events)



def related(args):
    with connect() as db:
        entity = db.execute(
            "SELECT id, entity_type, name FROM entities WHERE id = ?",
            (args.id,)
        ).fetchone()

        if not entity:
            print("Entity not found.")
            return

        rows = db.execute("""
            SELECT
                r.relation,
                CASE WHEN r.source_id = ? THEN 'outgoing'
                     ELSE 'incoming' END,
                e.id,
                e.entity_type,
                e.name,
                v.version,
                v.content,
                v.classification,
                v.source,
                v.created_at
            FROM relationships r
            JOIN entities e
              ON e.id = CASE WHEN r.source_id = ?
                             THEN r.target_id
                             ELSE r.source_id END
            LEFT JOIN revisions v
              ON v.entity_id = e.id
             AND v.version = (
                 SELECT MAX(v2.version)
                 FROM revisions v2
                 WHERE v2.entity_id = e.id
             )
            WHERE r.source_id = ? OR r.target_id = ?
            ORDER BY e.name
        """, (args.id, args.id, args.id, args.id)).fetchall()

    result = {
        "entity": {
            "id": entity[0],
            "type": entity[1],
            "name": entity[2]
        },
        "connected_entities": []
    }

    for row in rows:
        result["connected_entities"].append({
            "relationship": row[0],
            "direction": row[1],
            "id": row[2],
            "type": row[3],
            "name": row[4],
            "latest_revision": {
                "version": row[5],
                "content": json.loads(row[6]) if row[6] else None,
                "classification": row[7],
                "source": row[8],
                "created_at": row[9]
            }
        })

    result["connection_count"] = len(rows)
    print(json.dumps(result, indent=2, ensure_ascii=False))

parser = argparse.ArgumentParser(
    description="OmniLab Persistent Memory Engine"
)
sub = parser.add_subparsers(dest="command", required=True)

sub.add_parser("init")

p = sub.add_parser("add")
p.add_argument("--type", required=True)
p.add_argument("--name", required=True)
p.add_argument("--content", required=True)
p.add_argument("--classification", default="unresolved")
p.add_argument("--source", default=None)
p.add_argument("--author", default="omnilab")
p.set_defaults(func=add_entity)

p = sub.add_parser("revise")
p.add_argument("--id", required=True)
p.add_argument("--content", required=True)
p.add_argument("--classification", default="unresolved")
p.add_argument("--source", default=None)
p.add_argument("--author", default="omnilab")
p.set_defaults(func=revise)

p = sub.add_parser("show")
p.add_argument("--id", required=True)
p.set_defaults(func=show)

p = sub.add_parser("history")
p.add_argument("--id", required=True)
p.set_defaults(func=history)

p = sub.add_parser("search")
p.add_argument("--query", required=True)
p.set_defaults(func=search)

p = sub.add_parser("list")
p.set_defaults(func=list_entities)

p = sub.add_parser("link")
p.add_argument("--source", required=True)
p.add_argument("--relation", required=True)
p.add_argument("--target", required=True)
p.set_defaults(func=link)

p = sub.add_parser("backup")
p.add_argument("--destination")
p.set_defaults(func=backup)

p = sub.add_parser("verify")
p.set_defaults(func=verify)


p = sub.add_parser("related")
p.add_argument("--id", required=True)
p.set_defaults(func=related)

args = parser.parse_args()

if args.command == "init":
    initialize()
else:
    args.func(args)
