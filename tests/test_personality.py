"""Perfil de personalidad versionado (Lumi 2.0, Fase 5.3)."""

import asyncio

import pytest
from pydantic import ValidationError

import app.models  # noqa: F401
from app.core.config import Settings
from app.core.database import create_db, init_schema
from app.prompts.personality import (
    DEFAULT_PERSONALITY,
    PERSONALITY_PROFILES,
    personality_fingerprint,
    personality_header,
)
from app.prompts.system_prompts import CAPABILITIES_PREFIX, SYSTEM_PROMPT, chat_system_prompt
from app.repositories.conversation_repository import ConversationRepository
from app.services.assistant_service import AssistantService
from tests.test_assistant_page_context import CapturingOllama

# Huellas de las versiones publicadas. Un perfil publicado no se edita: si cambia el estilo, se añade
# una versión nueva (lumi-2) y se registra aquí su huella.
PUBLISHED = {
    "base": "e3b0c44298fc1c14",
    "lumi-1": "87518ae2d32a61f6",
}


def test_published_profiles_are_immutable() -> None:
    for version, fingerprint in PUBLISHED.items():
        assert personality_fingerprint(version) == fingerprint, f"{version} cambió: crea una versión nueva"
    assert set(PUBLISHED) <= set(PERSONALITY_PROFILES)
    assert DEFAULT_PERSONALITY in PERSONALITY_PROFILES


def test_profile_goes_after_the_base_rules_and_before_capabilities() -> None:
    prompt = chat_system_prompt("- Recordatorios.", "lumi-1")
    assert prompt.startswith(SYSTEM_PROMPT)
    style = prompt.index(personality_header("lumi-1"))
    caps = prompt.index(CAPABILITIES_PREFIX)
    assert len(SYSTEM_PROMPT) < style < caps
    assert "Te llamas Lumi" in prompt[style:caps]
    # Las reglas base siguen y tienen prioridad declarada.
    assert "nunca digas que creaste" in prompt
    assert "las reglas anteriores tienen prioridad" in prompt


def test_base_profile_is_the_previous_behaviour() -> None:
    assert chat_system_prompt(None, "base") == SYSTEM_PROMPT
    assert chat_system_prompt("caps", "base") == chat_system_prompt("caps")


def test_unknown_profile_is_rejected() -> None:
    with pytest.raises(ValueError):
        chat_system_prompt(None, "lumi-99")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, assistant_personality="lumi-99")
    assert Settings(_env_file=None).assistant_personality == DEFAULT_PERSONALITY


def _service(tmp_path, personality: str):
    engine, factory = create_db(f"sqlite:///{(tmp_path / f'{personality}.db').as_posix()}")
    init_schema(engine)
    ollama = CapturingOllama()
    settings = Settings(_env_file=None, assistant_personality=personality)
    svc = AssistantService(settings, ollama, ConversationRepository(factory), research=None)  # type: ignore[arg-type]
    return svc, ollama, engine


@pytest.mark.parametrize("personality", ["lumi-1", "base"])
def test_configured_profile_reaches_the_chat_but_not_generate(tmp_path, personality) -> None:
    svc, ollama, engine = _service(tmp_path, personality)
    try:
        asyncio.run(svc.reply("hola", None, "user-p", 0.7, 64))
        asyncio.run(svc.generate("user-p", "Resume.", "texto", 0.2, 64))
        chat, generate = ollama.sent
        assert chat[0] == {"role": "system", "content": chat_system_prompt(None, personality)}
        assert ("Te llamas Lumi" in chat[0]["content"]) is (personality == "lumi-1")
        assert generate[0] == {"role": "system", "content": "Resume."}
    finally:
        engine.dispose()
