# Local AI Assistant — Fases 1, 2 y 3

API FastAPI que reutiliza la infraestructura existente del servidor: Ollama, SearXNG y Redis. No crea contenedores para ninguno de ellos.

## Direcciones de conexión

El contenedor **no** usa `network_mode: host` ni publica puertos: se une a las redes Docker de los servicios que usa (ver `docker-compose.yml`) y solo el servidor de Lumia le habla, desde la red `server_lumia-network`.

| Servicio | Dirección típica en Docker | Variable |
|---|---|---|
| Ollama (host, systemd) | IP del puente de `server_lumia-network`, puerto 11434 | `OLLAMA_BASE_URL` |
| SearXNG | `http://searxng-core:8080` (red `searxng_default`) | `SEARXNG_BASE_URL` |
| Redis del servidor | `server-redis-1:6379` (red `server_lumia-network`) | `REDIS_HOST`, `REDIS_PORT` |

Ejecutado directamente con Python en el host, los valores por defecto (`127.0.0.1`) siguen siendo válidos.

Requisitos del servidor:
- SearXNG debe tener `json` en `search.formats` de `settings.yml`.
- Redis debe tener contraseña configurada en `REDIS_PASSWORD`.

## Configuración

```bash
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

Pega el resultado en `API_KEY` dentro de `.env`.

**Permisos de la carpeta `data/`** (obligatorio con Docker): el contenedor corre con UID 1000 y la base de datos se guarda en `./data`.

```bash
mkdir -p data
sudo chown 1000:1000 data
```

## Ejecución con Docker (recomendada en el servidor)

```bash
docker compose up -d --build
docker compose logs -f api
```

Tras cambiar código: `git pull` y después `docker compose up -d --build`.

## Ejecución directa con Python

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Endpoints

Swagger: http://127.0.0.1:8000/docs

| Método | Ruta | Auth | Descripción |
|---|---|---|---|
| GET | `/api/v1/health` | No | Estado de la API |
| GET | `/api/v1/health/dependencies` | Sí | Estado de Redis, Ollama y SearXNG |
| GET | `/api/v1/models` | Sí | Modelos de Ollama, disponibilidad del configurado y perfil de personalidad activo (`personality`) |
| POST | `/api/v1/chat` | Sí + usuario | Responde y guarda el turno. Con `use_web: true` busca en la web antes. `context` (datos de pantalla) y `capabilities` (qué puede hacer el sistema, lo envía el servidor de Lumia) van al prompt y no se guardan |
| POST | `/api/v1/chat/stream` | Sí + usuario | Igual que `/chat`, en streaming SSE |
| POST | `/api/v1/select` | Sí + usuario | Selector de herramientas de Lumi (etapa 2): con el catálogo y los módulos que envía el servidor, devuelve `{status, intents, need, module}` con salida JSON restringida, temperatura 0 y sin razonamiento. No guarda historial; registra el consumo. Prompt en `app/prompts/selector_prompt.py` (el banco `bench/` usa el mismo) |
| POST | `/api/v1/research` | Sí + usuario | Investiga una pregunta y devuelve respuesta con fuentes |
| GET | `/api/v1/conversations` | Sí + usuario | Lista las conversaciones del usuario (`limit`, `offset`) |
| GET | `/api/v1/conversations/{id}` | Sí + usuario | Conversación con todos sus mensajes |
| DELETE | `/api/v1/conversations/{id}` | Sí + usuario | Elimina la conversación y sus mensajes |
| GET | `/api/v1/usage?days=30` | Sí + usuario | Consumo de inferencia del usuario (peticiones y tokens) |
| GET | `/api/v1/search?q=...` | Sí | Búsqueda directa en SearXNG (sin leer las páginas) |
| GET | `/api/v1/music/tools` | Sí | Catálogo de herramientas de música (forma de `/select` + `module` y `permission`) |
| POST | `/api/v1/music/commands` | Sí + usuario | Ejecuta un comando de música `{tool, args}` y responde con texto determinista y el estado |
| GET | `/api/v1/music/search?q=...` | Sí + usuario | Busca canciones (yt-dlp) sin reproducirlas |
| GET | `/api/v1/music/state` | Sí + usuario | Estado del reproductor, cola, posición y salida |
| POST / DELETE | `/api/v1/music/queue` | Sí + usuario | Añade una canción (`query` o `video_id`; 409 si ya está en la cola) / vacía la cola |
| GET | `/api/v1/music/events` | Sí + usuario | SSE del estado: uno al conectar y otro solo cuando algo visible cambia (`: ping` cada 15 s) |
| GET | `/api/v1/music/recommendations?video_id=` | Sí + usuario | Relacionadas reales (Mix de YouTube), más del mismo artista y artistas relacionados (de la actual si no se indica) |
| GET | `/api/v1/music/history` | Sí + usuario | Últimas canciones que sonaron (la más reciente primero) |
| GET | `/api/v1/music/output` | Sí + usuario | Salida elegida y salidas que ofrece el host (503 si no hay servidor de sonido) |
| PUT | `/api/v1/music/output` | Sí + usuario | Cambia la salida: `{"mode": "aux"}` o `{"mode": "bluetooth"}` (409 si no está disponible) |

Autenticación: cabecera `X-API-Key: <tu clave>`. Si `API_KEY` está vacía, los endpoints protegidos responden 503.

Identidad por usuario: las rutas marcadas "+ usuario" exigen la cabecera `X-User-Ref: <id>` (1–64 caracteres `A-Z a-z 0-9 _ -`). La envía solo el servidor de Lumia, que ya autorizó al usuario; esta API no la verifica por sí misma. Cada usuario tiene sus propias conversaciones y solo ve su consumo. Las conversaciones anteriores a este cambio no tienen dueño y no son accesibles.

Consumo: cada respuesta correcta del modelo registra tokens de entrada y salida en `usage_events`. Los registros más antiguos que `USAGE_RETENTION_DAYS` (90 por defecto) se borran al arrancar.

### Ejemplos

Investigación con fuentes:

```bash
curl -X POST -H "X-API-Key: TU_CLAVE" -H "Content-Type: application/json" \
  -d '{"question": "¿quién es el presidente de Colombia?"}' http://127.0.0.1:8000/api/v1/research
```

Chat con investigación web:

```bash
curl -X POST -H "X-API-Key: TU_CLAVE" -H "Content-Type: application/json" \
  -d '{"message": "¿Quién es el presidente de Colombia?", "use_web": true}' \
  http://127.0.0.1:8000/api/v1/chat
```

## Módulo de música (suena en el servidor: cable auxiliar o Bluetooth)

Busca canciones con yt-dlp, obtiene la URL de audio y la reproduce con FFmpeg en el propio servidor. El sonido sale por el jack auxiliar (cable) o por un parlante Bluetooth emparejado con el servidor; se elige hablando con Lumi («pon la música por Bluetooth»). Está desactivado por defecto (`MUSIC_ENABLED=false`).

Código en `app/services/music/`:

| Archivo | Responsabilidad |
|---|---|
| `types.py` | `Track`, `AudioSource` y validación de IDs de YouTube |
| `extract.py` | Único uso de yt-dlp: búsqueda (`ytsearchN:`), relacionadas (Mix `list=RD<id>`, solo con IDs validados) e información de audio. Solo extractores de YouTube (sin SSRF) |
| `search.py` | Reglas de búsqueda: límite de resultados y duración máxima |
| `queue.py` | Cola con posición actual: anterior/siguiente, saltar, quitar, mover, vaciar, «a continuación», mezclar y volver al principio; tamaño acotado |
| `player.py` | Estado (`idle`/`playing`/`paused`, `generation`) |
| `output.py` | Salidas del host con `pactl`: elige el sink de `aux` o `bluetooth` |
| `stream.py` | FFmpeg en subproceso que reproduce en un sink (`-f pulse`) |
| `controller.py` | Coordina todo y mantiene el bucle de reproducción; una instancia por proceso (`app.state.music`) |
| `commands.py` | Herramientas para el asistente: validación, permiso y texto de respuesta |

**Asistente:** el servidor de Lumia obtiene el catálogo en `GET /music/tools`, lo añade a `/select` si el usuario tiene permiso (`music.read` para `search`, `current`, `output_status`; `music.control` para `play`, `pause`, `resume`, `next`, `previous`, `output`) y ejecuta lo que proponga el modelo con `POST /music/commands`. La respuesta es texto fijo, sin modelo. `MUSIC_CONTROL_USER_REFS` limita además quién puede controlar.

**Cómo suena:** un bucle en segundo plano mantiene un FFmpeg reproduciendo la pista actual en la salida elegida. Pausar o cambiar de salida termina ese FFmpeg y al reanudar se abre otro desde la misma posición (tarda uno o dos segundos en volver a sonar). Al terminar una pista decide el servidor (no el navegador): repetir la canción (`repeat_mode=one`), seguir con la cola, volver al principio (`all`) o, con la reproducción automática activada, añadir una canción relacionada real (Mix de YouTube) que no haya sonado hace poco ni esté en la cola, validándola antes (si no se puede resolver prueba hasta 3; si ninguna sirve, se detiene). Como máximo añade `MUSIC_AUTOPLAY_MAX_TRACKS` seguidas sin una orden del usuario. Si la salida desaparece (parlante apagado), la música queda en pausa con el aviso en `error`; si una pista falla, se salta.

**Comandos** (`POST /music/commands`): `play` (`query` o `video_id`), `search`, `enqueue`, `play_next`, `queue`, `jump`, `remove`, `move`, `clear_queue`, `pause`, `resume`, `stop`, `next`, `previous`, `volume`, `seek`, `shuffle` (`state: on|off`), `repeat` (`repeat: off|one|all`), `autoplay` (`state: on|off`), `recommend`, `history`, `current`, `output`, `output_status`. El estado incluye `shuffle`, `repeat_mode`, `autoplay`, `version` (sube con cada cambio visible) y `updated_at` (ms).

**Por qué yt-dlp alimenta a FFmpeg por una tubería:** YouTube responde 403 a la URL de audio si la abre cualquier cliente que no sea el descargador de yt-dlp (incluido FFmpeg). El controlador extrae la información una vez (`extract_info`, archivo privado 0600) y cada tramo ejecuta `yt-dlp --load-info-json … -o -` → `ffmpeg -i pipe:0 … -f pulse`. YouTube puede limitar la descarga a casi tiempo real: saltar hacia adelante puede tardar unos segundos.

### Preparar el servidor (una sola vez)

El contenedor no usa la tarjeta de sonido ni el Bluetooth directamente: le pasa el audio al **servidor de sonido del host** (PipeWire en Ubuntu 22.10 o posterior, o PulseAudio). Estos pasos se hacen en el host, no en Docker.

1. Comprueba que hay servidor de sonido y qué salidas tiene:

   ```bash
   pactl list short sinks
   ```

   Si el comando no existe: `sudo apt install pulseaudio-utils`. Si dice *Connection refused*, instala PipeWire: `sudo apt install pipewire pipewire-pulse wireplumber`.

2. Si el servidor no tiene sesión gráfica, deja que el sonido de tu usuario funcione sin iniciar sesión:

   ```bash
   sudo loginctl enable-linger $USER
   ```

3. **Cable auxiliar:** conecta el cable al jack verde (salida de línea o auriculares). En `pactl list short sinks` aparece como `alsa_output....analog-stereo`.

4. **Bluetooth:** instala el soporte (`sudo apt install bluez libspa-0.2-bluetooth`), enciende el parlante en modo emparejamiento y en el host:

   ```bash
   bluetoothctl
   power on
   scan on            # espera a ver el nombre del parlante y copia su dirección (AA:BB:CC:...)
   pair AA:BB:CC:DD:EE:FF
   trust AA:BB:CC:DD:EE:FF
   connect AA:BB:CC:DD:EE:FF
   exit
   ```

   Con `trust`, el parlante se reconecta solo cuando lo enciendes. Conectado, aparece en `pactl list short sinks` como `bluez_output....`.

   En un servidor sin sesión gráfica, WirePlumber puede no activar el Bluetooth (el parlante conecta, pero no aparece en `pactl`). Solución con WirePlumber 0.5 (`wireplumber --version`): crea `~/.config/wireplumber/wireplumber.conf.d/80-bluetooth-headless.conf` con

   ```
   wireplumber.profiles = { main = { monitor.bluez.seat-monitoring = disabled } }
   ```

   y reinicia con `systemctl --user restart wireplumber`.

5. Activa la música en el `.env` y monta el sonido del host en el contenedor:

   ```
   MUSIC_ENABLED=true
   COMPOSE_FILE=docker-compose.yml:docker-compose.music.yml
   ```

   Si tu usuario no tiene UID 1000 (`id -u`), añade también `MUSIC_PULSE_SOCKET=/run/user/<tu UID>/pulse/native`.

6. Arranca como siempre y comprueba que el contenedor ve las salidas:

   ```bash
   docker compose up -d --build
   docker compose exec api pactl list short sinks
   ```

Si hay varias salidas por cable (por ejemplo HDMI y analógica) y no elige la correcta, copia su nombre exacto en `MUSIC_AUX_SINK` (lo mismo con `MUSIC_BLUETOOTH_SINK`). Con PulseAudio clásico (no PipeWire), si sale *Access denied*, monta también la cookie de `~/.config/pulse/cookie` y define `PULSE_COOKIE`.

**Recursos:** un solo FFmpeg a la vez, con un hilo, que descarga y decodifica al ritmo de la música. El volumen de la música es `MUSIC_VOLUME_PERCENT` sobre el del sistema.

**Aviso legal:** descargar o reproducir audio de YouTube con yt-dlp va contra los Términos de Servicio de YouTube y puede infringir derechos de autor. Úsalo solo para uso personal en tu red local, sin redistribuir. YouTube cambia a menudo y puede romper yt-dlp: actualiza su versión en `requirements.txt` cuando ocurra.

## Cómo funciona la investigación (Fase 3)

1. SearXNG devuelve hasta 10 resultados para la pregunta.
2. Se descartan redes sociales y URLs duplicadas (con o sin `www`, con parámetros de rastreo, etc.).
3. Se priorizan fuentes oficiales (`.gov`, `.gob`, `.edu`, `.mil`, `.int`) y de referencia (Wikipedia). Máximo 2 páginas por dominio.
4. Se descargan las 4 mejores páginas (configurable) con timeouts y límite de tamaño, y se extrae el contenido principal con Trafilatura.
5. El modelo responde solo con esas fuentes, cita con `[n]` y el backend valida las citas: las que apuntan a fuentes inexistentes se eliminan.

Cada fuente devuelve `title`, `url`, `domain`, `category` (`oficial`, `referencia` u `otro`), `published_date` cuando la página la indica, y `cited`.

### Seguridad de la descarga de páginas

- Solo `http` y `https`, sin credenciales en la URL y solo puertos 80 y 443.
- Se bloquean destinos no públicos (loopback, redes privadas, link-local como `169.254.169.254`). Así el asistente no puede leer Redis, Ollama ni otros servicios internos.
- Cada redirección se valida de nuevo; máximo 3 redirecciones.
- Se descargan como máximo 2 MB por página, con timeout de 10 s.

## Verificación de respuestas (Fase 3b)

La verificación la hace el backend con reglas deterministas. El modelo solo redacta la respuesta; no decide si está verificada.

1. **Consultas alternativas** (`QueryGenerator`): la pregunta original siempre va primero. Después se añaden consultas por plantilla (`{tema}`, `{tema} estadísticas`, etc.). Se normalizan espacios, se eliminan duplicados y se limita el total con `RESEARCH_MAX_QUERIES`. No usa el modelo.
2. **Validación de referencias** (`CitationValidator`): cada `[n]` debe apuntar a una fuente recuperada, y cada URL debe coincidir con una fuente recuperada. Las inventadas se eliminan del texto. Que haya una URL no basta para considerar la respuesta verificada.
3. **Extracción de afirmaciones** (`claim_extractor`): la respuesta se divide en frases. Cada frase conserva las fuentes que cita. Las frases sin contenido suficiente no cuentan como afirmaciones.
4. **Contraste** (`SourceComparator`): para cada afirmación con cita, compara sus términos y números con el texto de la fuente citada:
   - `supported`: suficiente coincidencia de términos y todos los números de la afirmación aparecen en la fuente, con al menos un dominio independiente.
   - `contradicted`: coincidencia alta de términos pero números completamente distintos (p. ej. "en 2022" frente a "en 2018"). Solo se aplica con esta regla estricta.
   - `unsupported`: sin evidencia suficiente.
   - `no_citation`: la afirmación no cita ninguna fuente.
5. **Estado final** (`VerificationService`):
   - `VERIFIED`: todas las afirmaciones están respaldadas.
   - `PARTIALLY_VERIFIED`: algunas están respaldadas y otras no.
   - `UNVERIFIED`: ninguna está respaldada, no hay citas válidas o no hay fuentes.

Ejemplo de respuesta de `/research`:

```json
{
  "answer": "El presidente asumió el cargo el 7 de agosto de 2022 [1].",
  "verification": {
    "status": "VERIFIED",
    "valid_citations": 1,
    "total_citations": 1,
    "unsupported_claims": [],
    "claims": [
      {
        "text": "El presidente asumió el cargo el 7 de agosto de 2022.",
        "status": "supported",
        "cited_sources": [1],
        "supporting_sources": [1],
        "contradicting_sources": []
      }
    ]
  }
}
```

Las reglas de umbral son configurables con las variables `VERIFICATION_*`.

### Fragmentos de evidencia (Fase 3c)

- Cada página se limpia (líneas de menú y repetidas fuera), se divide en fragmentos de `EVIDENCE_FRAGMENT_CHARS` caracteres con `EVIDENCE_FRAGMENT_OVERLAP_CHARS` de solape y se compara entera, hasta `RESEARCH_PAGE_MAX_CHARS`.
- Cada afirmación recupera como máximo `EVIDENCE_MAX_FRAGMENTS_PER_CLAIM` fragmentos por fuente citada. Un texto idéntico no se repite dentro de la misma página.
- Al modelo solo se le envían los fragmentos más relevantes para la pregunta (`RESEARCH_CONTEXT_MAX_CHARS` por fuente, aproximado). Cada fuente conserva su número `[n]`.

### Contraste de cifras y contradicciones

Dos cifras distintas no son una contradicción por sí solas. Solo se comparan cuando coinciden **indicador, período, región y unidad**:

| Caso | Resultado |
|---|---|
| Mismo indicador, período y región; valor distinto (p. ej. 10% frente a 12%) | `contradicted` (`percentage` o `numeric`) |
| Mismo suceso con otro año, sin cifras (p. ej. "asumió en 2022" frente a "en 2018") | `contradicted` (`date`) |
| Aumento frente a disminución, verdadero frente a falso, existencia frente a ausencia, mayor frente a menor, positivo frente a negativo | `contradicted` |
| Otra región o período, o no se puede determinar | Discrepancia en `reasons`; no es contradicción |

Los motivos aparecen en `claims[].reasons`.

### Límites conocidos

- La comparación es léxica (términos y cifras), sin modelos. Una paráfrasis sin términos comunes queda como `unsupported`. Es la contrapartida de no usar embeddings.
- Las reglas de contradicción son heurísticas. Las regiones se detectan como palabras con mayúscula fuera del inicio de la frase, así que siglas o nombres compuestos pueden dar falsos positivos o negativos. Un "PIB 2022 creció" frente a "PIB 2018 creció" (sin cifras) se marca como fecha incompatible.
- Las contradicciones de polaridad (aumento/disminución, mayor/menor, etc.) dependen de palabras clave; una negación o una ironía puede confundirlas.
- El tiempo máximo (`VERIFICATION_MAX_SECONDS`) se comprueba entre afirmaciones; una afirmación individual no se interrumpe a mitad.
- El modelo de 1.5B no siempre cita bien. Revisa `verification` y las URLs antes de confiar en un dato importante.
- Páginas que cargan su contenido con JavaScript no tienen texto extraíble y se omiten.
- En el streaming los tokens llegan tal cual los genera el modelo. Las citas inválidas se eliminan solo del texto guardado y del evento `done`.
- La protección contra redirecciones a destinos internos depende de la resolución DNS en el momento de la petición; un atacante con control de su DNS podría intentar un rebinding. Para este uso personal el riesgo es bajo, pero no es una defensa perfecta.

## Personalidad de Lumi (Lumi 2.0, Fase 5.3)

- El prompt del chat es: reglas base (`SYSTEM_PROMPT`, tienen prioridad) → perfil de personalidad → capacidades que envía el servidor.
- Los perfiles están en `app/prompts/personality.py` y se eligen con `ASSISTANT_PERSONALITY` (`lumi-1` por defecto; `base` = sin perfil, el comportamiento anterior). Un valor desconocido impide arrancar.
- Un perfil publicado no se edita: se añade una versión nueva (`lumi-2`) y su huella en `tests/test_personality.py`. Volver atrás = cambiar la variable y reiniciar.
- Solo afecta al chat normal: el modo web, `/generate` (resúmenes, descripciones) y `/select` usan sus propios prompts.

## Cómo funciona la memoria (Fase 2)

- Cada turno (pregunta + respuesta) se guarda en SQLite (`data/assistant.db`) en una sola transacción, y solo cuando el modelo respondió.
- Al modelo se le envían como máximo `CHAT_HISTORY_MESSAGES` mensajes recientes y `CHAT_MAX_CONTEXT_CHARS` caracteres. El historial más antiguo se descarta primero.
- En streaming, si el cliente se desconecta antes de terminar, el turno no se guarda.
- Las tablas se crean al arrancar (`create_all`). Cuando cambie el esquema, se añadirá Alembic.

## Tests

Las dependencias de prueba están en `requirements-dev.txt` y no se instalan en la imagen Docker.

```bash
pip install -r requirements-dev.txt
pytest
```

## Limitaciones actuales

- Sin memoria a largo plazo ni resúmenes de conversaciones: Fase 4.
- Sin migraciones Alembic todavía; las tablas se crean con `create_all`.
- Llamadas al modelo limitadas por proceso (`OLLAMA_MAX_CONCURRENT`, 2 por defecto). Si no hay plaza libre en `OLLAMA_QUEUE_TIMEOUT_SECONDS`, la API responde 503 (el servidor de Lumia lo muestra como "asistente no disponible").
- El Redis del `docker-compose.yml` del servidor no tiene contraseña; solo es accesible dentro de la red Docker. Si se publica fuera, configurar `requirepass` y `REDIS_PASSWORD`.

## Banco del selector (`bench/`)

Mide el selector con el **mismo prompt que producción** contra un Ollama real. Bancos:
- `bench/cases.json` (entrenamiento, se usa para ajustar);
- `bench/validation.json` (validación, nunca se ajusta con él);
- `bench/control.json` (frases reales del equipo, solo para medir).

```bash
python -m bench.run --base-url http://HOST:11434 --model qwen3.5:2b-q4_K_M --cases bench/validation.json --skip-cancel
```

- `--knowledge bench/knowledge.json` aplica interpretaciones aprendidas (fase F de Lumi):
  - una coincidencia exacta se resuelve sin modelo;
  - hasta 3 parecidas van como ejemplos al selector.

  `bench/knowledge.json` se escribe **solo** con frases de entrenamiento; una prueba (`tests/test_bench_learning.py`) impide que contenga frases de validación o de control. Para medir el efecto del aprendizaje, ejecuta el mismo banco con y sin `--knowledge` y compara el acierto, la herramienta falsa y la latencia.
- El informe (`bench/results/*.md`) incluye las métricas de seguridad (herramienta falsa ≤ 5 %, capacidades que faltan detectadas), las llamadas al modelo por cada 100 mensajes y la latencia p50/p95.
