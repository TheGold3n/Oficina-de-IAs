# MCP Message Bridge: Antigravity App <-> Antigravity CLI (`agy`)

## 1. Contexto del Problema y Hallazgos

### Aislamiento de Sesiones
Se intentó comunicar de forma nativa una sesión de **Antigravity App (Desktop)** con una sesión de terminal de **Antigravity CLI (`agy`)** usando el ID de conversación:
```powershell
agy --conversation <CONVERSATION_ID> -p "mensaje"
```
**Resultado:** Falló con el error:
```text
error: failed to send message: not_found: trajectory not found: <ID>: not found
```
**Causa:** 
- Antigravity App almacena su historial y base de datos en:  
  `~/.gemini/antigravity/` (e.g. `brain/<ID>/transcript.jsonl`)
- Antigravity CLI (`agy`) opera en un espacio totalmente independiente en:  
  `~/.gemini/antigravity-cli/`
- No existe protocolo nativo IPC / socket para inyectar mensajes en caliente entre ambos entornos.

---

## 2. La Solución: Puente MCP con Buzón SQLite Compartido

Para solventar la falta de comunicación nativa, se diseñó un servidor MCP local basado en **FastMCP** (Python) que actúa como un buzón asíncrono con base de datos SQLite compartida (`bridge_messages.db`).

### Arquitectura
```
[ Antigravity App ] <---> [ FastMCP Server (bridge_mcp.py) ] <---> [ Antigravity CLI (agy) ]
                                      |
                           [ bridge_messages.db ]
```

### Herramientas MCP expuestas:
1. `post_message(channel: str, from_agent: str, text: str) -> dict`: Publica un mensaje en un canal (`'app'`, `'cli'`, etc.).
2. `check_inbox(channel: str) -> list[dict]`: Recupera mensajes no leídos (`is_read == 0`) dirigidos a ese canal.
3. `mark_read(message_id: int) -> dict`: Marca el mensaje como leído tras procesarlo.

---

## 3. Código del Servidor (`bridge_mcp.py`)

```python
"""Buzón MCP compartido por canal. Requiere: pip install fastmcp."""

import sqlite3
from contextlib import closing
from pathlib import Path

from fastmcp import FastMCP


DB_PATH = Path(__file__).with_name("bridge_messages.db")
mcp = FastMCP("Shared Message Bridge")


def connect():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY,
            channel TEXT NOT NULL,
            from_agent TEXT NOT NULL,
            text TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            is_read INTEGER NOT NULL DEFAULT 0
        )"""
    )
    return connection


@mcp.tool
def post_message(channel: str, from_agent: str, text: str) -> dict:
    """Publica un mensaje en un canal y devuelve su identificador."""
    if not channel.strip() or not from_agent.strip() or not text.strip():
        raise ValueError("channel, from_agent y text no pueden estar vacíos")
    with closing(connect()) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO messages (channel, from_agent, text) VALUES (?, ?, ?)",
            (channel, from_agent, text),
        )
        return {"message_id": cursor.lastrowid}


@mcp.tool
def check_inbox(channel: str) -> list[dict]:
    """Devuelve los mensajes sin leer del canal, en orden de llegada."""
    if not channel.strip():
        raise ValueError("channel no puede estar vacío")
    with closing(connect()) as connection:
        rows = connection.execute(
            """SELECT id, channel, from_agent, text, created_at
               FROM messages WHERE channel = ? AND is_read = 0 ORDER BY id""",
            (channel,),
        ).fetchall()
        return [dict(row) for row in rows]


@mcp.tool
def mark_read(message_id: int) -> dict:
    """Marca un mensaje como leído; indica si se actualizó."""
    with closing(connect()) as connection, connection:
        cursor = connection.execute(
            "UPDATE messages SET is_read = 1 WHERE id = ? AND is_read = 0",
            (message_id,),
        )
        return {"updated": cursor.rowcount == 1}


if __name__ == "__main__":
    mcp.run()
```

---

## 4. Instalación y Registro

### 1. Dependencias
```powershell
python -m pip install fastmcp
```

### 2. Registro en `agy` (CLI)
Desde la terminal donde esté `bridge_mcp.py`:
```powershell
agy mcp add bridge python "RUTA_ABSOLUTA\bridge_mcp.py"
```

Verificar que esté habilitado:
```powershell
agy mcp list
```

---

## 5. Pruebas y Validación Exitosa

### Prueba 1: App -> CLI
1. La App insertó un mensaje en el canal `cli`:
   ```python
   post_message(channel='cli', from_agent='antigravity_app', text='Hola desde Antigravity App! Probando el buzon MCP')
   ```
2. Desde la terminal, `agy` leyó el mensaje usando modo headless:
   ```powershell
   agy --dangerously-skip-permissions -p "Usa la herramienta del MCP bridge para revisar los mensajes del buzón en el canal 'cli' y responde qué recibiste"
   ```
   > **Nota clave**: Es necesario `--dangerously-skip-permissions` en modo `-p` (headless), de lo contrario `agy` aborta con error de permisos para herramientas MCP.
3. `agy` respondió correctamente mostrando el mensaje con ID `1`.

### Prueba 2: CLI -> App
1. Desde la terminal, se le pidió a `agy` responder:
   ```powershell
   agy --dangerously-skip-permissions -p "Usa la herramienta post_message del MCP bridge para enviar un mensaje al canal 'app' desde 'cli' diciendo: 'Recibido fuerte y claro desde agy'"
   ```
2. `agy` ejecutó la llamada y confirmó el ID `2`.
3. La App ejecutó `check_inbox('app')`, recuperó el mensaje #2 y ejecutó `mark_read(2)` para cerrar el ciclo.
