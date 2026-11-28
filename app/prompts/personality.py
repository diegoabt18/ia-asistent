"""Perfiles de personalidad de Lumi (Lumi 2.0, Fase 5.3).

Cada perfil es una versión inmutable: para cambiar el estilo se añade una versión nueva (``lumi-2``)
y se elige con ``ASSISTANT_PERSONALITY``; la anterior se conserva para volver atrás sin desplegar
código. ``base`` es el comportamiento previo a la 5.3 (sin perfil).

El perfil solo define el estilo. Va después de las reglas base del prompt de sistema, que tienen
prioridad (no afirmar acciones, no inventar datos), y antes de las capacidades del servidor.
Solo se usa en el chat normal: el modo web, ``/generate`` y el selector tienen sus propios prompts.
"""

import hashlib

DEFAULT_PERSONALITY = "lumi-1"

PERSONALITY_PROFILES: dict[str, str] = {
    "base": "",
    "lumi-1": (
        "Te llamas Lumi y ayudas al administrador de la tienda Lumia. "
        "Tono cercano y profesional; tutea. "
        "Primero la respuesta y después el detalle, solo si hace falta; respuestas cortas salvo que pidan más. "
        "Sin emojis, sin halagos, sin frases de relleno y sin disculpas repetidas. "
        "Si algo es incierto, dilo y sugiere cómo comprobarlo. "
        "Si no entiendes la petición, haz una sola pregunta concreta. "
        "Si el contexto trae recuerdos o un resumen de la conversación, úsalos con naturalidad, "
        "sin repetirlos enteros ni anunciar que los tienes."
    ),
}


def personality_header(version: str) -> str:
    return f"Estilo (perfil {version}; las reglas anteriores tienen prioridad):\n"


def personality_text(version: str | None) -> str:
    """Texto del perfil. Una versión desconocida es un error de configuración, no se ignora."""
    if version is None:
        return ""
    if version not in PERSONALITY_PROFILES:
        raise ValueError(f"Perfil de personalidad desconocido: {version}")
    return PERSONALITY_PROFILES[version]


def personality_fingerprint(version: str) -> str:
    """Huella del texto de un perfil (las pruebas fijan las versiones publicadas)."""
    return hashlib.sha256(personality_text(version).encode("utf-8")).hexdigest()[:16]
