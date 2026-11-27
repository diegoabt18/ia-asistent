"""Exporta el historial de conversaciones de la SQLite de la IA Assistant a JSON.

Lumi 2.0, Fase 1: el historial pasa al Server (MongoDB). Este script solo lee; el Server lo importa
con `server/scripts/migrate-lumi-conversations.ts`, que valida y verifica los recuentos.

    python scripts/export_conversations.py --db data/assistant.db --out conversations-export.json

Solo usa la biblioteca estándar. El archivo contiene conversaciones privadas: guárdalo como un dato
sensible y bórralo tras la migración.
"""

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone

FORMAT_VERSION = 1


def _iso(value: str | None) -> str | None:
    """Fechas de SQLAlchemy (sin zona, en UTC) a ISO 8601 con zona."""
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.isoformat()


def _references(raw: str | None) -> list:
    if not raw:
        return []
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return value if isinstance(value, list) else []


def export(db_path: str) -> dict:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        conversations = []
        skipped_without_owner = 0
        for conv in conn.execute(
            "SELECT id, title, user_ref, created_at, updated_at FROM conversations ORDER BY created_at, id"
        ):
            if not conv["user_ref"]:
                skipped_without_owner += 1
                continue
            messages = [
                {
                    "role": m["role"],
                    "content": m["content"],
                    "references": _references(m["references_json"]),
                    "createdAt": _iso(m["created_at"]),
                }
                for m in conn.execute(
                    "SELECT role, content, references_json, created_at FROM messages "
                    "WHERE conversation_id = ? ORDER BY id",
                    (conv["id"],),
                )
            ]
            conversations.append(
                {
                    "id": conv["id"],
                    "userRef": conv["user_ref"],
                    "title": conv["title"],
                    "createdAt": _iso(conv["created_at"]),
                    "updatedAt": _iso(conv["updated_at"]),
                    "messages": messages,
                }
            )
        return {
            "format": FORMAT_VERSION,
            "exportedAt": datetime.now(timezone.utc).isoformat(),
            "conversations": conversations,
            "skippedWithoutOwner": skipped_without_owner,
        }
    finally:
        conn.close()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default="data/assistant.db")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    data = export(args.db)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    total = sum(len(c["messages"]) for c in data["conversations"])
    print(
        f"exported conversations={len(data['conversations'])} messages={total} "
        f"skipped_without_owner={data['skippedWithoutOwner']} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
