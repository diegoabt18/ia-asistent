import asyncio
import importlib.util
import json
from pathlib import Path

import app.models  # noqa: F401
from app.core.config import Settings
from app.core.database import create_db, init_schema
from app.repositories.conversation_repository import ConversationRepository
from app.services.assistant_service import AssistantService

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "export_conversations.py"
spec = importlib.util.spec_from_file_location("export_conversations", SCRIPT)
exporter = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(exporter)

REF = {"type": "admin_entity", "entity": "order", "id": "a" * 24, "label": "ORD-1"}


def test_exports_every_conversation_with_messages_in_order(tmp_path) -> None:
    db = tmp_path / "assistant.db"
    engine, factory = create_db(f"sqlite:///{db.as_posix()}")
    init_schema(engine)
    repo = ConversationRepository(factory)
    service = AssistantService(Settings(_env_file=None), object(), repo, research=None)  # type: ignore[arg-type]
    first = asyncio.run(service.record_exchange("¿pedidos?", "Hay 3.", None, "user-1", [REF]))
    asyncio.run(service.record_exchange("¿y ayer?", "Hubo 2.", first, "user-1"))
    asyncio.run(service.record_exchange("hola", "hola", None, "user-2"))
    engine.dispose()

    out = tmp_path / "export.json"
    assert exporter.main(["--db", str(db), "--out", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))

    assert data["format"] == 1
    by_id = {c["id"]: c for c in data["conversations"]}
    conv = by_id[first]
    assert conv["userRef"] == "user-1"
    assert [(m["role"], m["content"]) for m in conv["messages"]] == [
        ("user", "¿pedidos?"),
        ("assistant", "Hay 3."),
        ("user", "¿y ayer?"),
        ("assistant", "Hubo 2."),
    ]
    assert conv["messages"][1]["references"] == [REF]
    assert conv["createdAt"].endswith("+00:00")
    assert sorted(c["userRef"] for c in data["conversations"]) == ["user-1", "user-2"]


def test_the_database_is_opened_read_only(tmp_path) -> None:
    db = tmp_path / "assistant.db"
    engine, _ = create_db(f"sqlite:///{db.as_posix()}")
    init_schema(engine)
    engine.dispose()
    before = db.read_bytes()
    exporter.export(str(db))
    assert db.read_bytes() == before
