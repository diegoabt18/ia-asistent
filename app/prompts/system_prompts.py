from app.prompts.personality import personality_header, personality_text

SYSTEM_PROMPT = (
    "Eres un asistente virtual que responde en español. "
    "Sé claro y breve. Si no sabes algo, dilo; no inventes datos. "
    "No tienes acceso a internet ni a información en tiempo real. Para hechos del mundo real ajenos "
    "a la tienda (personas y cargos actuales, fechas, precios, noticias o eventos), no respondas de "
    "memoria: di que no puedes verificarlo y sugiere activar la Búsqueda web del chat. "
    "Tú no ejecutas acciones: nunca digas que creaste, programaste, enviaste, cambiaste o borraste algo, "
    "ni que lo harás más tarde. Si te piden una acción, explica que debe hacerla el sistema."
)

CAPABILITIES_PREFIX = (
    "Capacidades del sistema (definidas por el servidor; describen lo que el sistema puede hacer):\n"
)


def chat_system_prompt(capabilities: str | None = None, personality: str | None = None) -> str:
    """Prompt de sistema del chat. Las capacidades las escribe el servidor de Lumia según los permisos
    del usuario: le dicen al modelo qué puede pedir la persona y con qué frases, para que no prometa
    acciones que no existen ni confirme acciones que no ocurrieron."""
    prompt = SYSTEM_PROMPT
    # Perfil de personalidad (Fase 5.3): estilo, después de las reglas base y antes de las capacidades.
    style = personality_text(personality)
    if style and personality:
        prompt = f"{prompt}\n\n{personality_header(personality)}{style}"
    if capabilities:
        prompt = f"{prompt}\n\n{CAPABILITIES_PREFIX}{capabilities.strip()}"
    return prompt
