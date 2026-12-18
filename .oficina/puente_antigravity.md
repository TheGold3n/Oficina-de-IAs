# Buzón MCP entre Antigravity App y Antigravity CLI

En la prueba original, `agy --conversation <ID>` devolvió `trajectory not found` al recibir un ID de Antigravity App. Cada cliente mantenía su propio historial. El puente permitió intercambiar mensajes sin compartir el ID de conversación.

Ambos clientes arrancan el mismo [servidor FastMCP](bridge_mcp.py) por stdio. Los procesos leen y escriben en el mismo archivo SQLite, `bridge_messages.db`, que se crea junto al script al usar el buzón. El intercambio es asíncrono y cada cliente consulta su canal. El servidor de delegación de la Oficina sigue en [servidor_mcp.py](servidor_mcp.py).

## Instalación y registro

Desde la raíz de la Oficina, ejecuta en PowerShell:

```powershell
python -m pip install fastmcp
$bridge = (Resolve-Path '.oficina\bridge_mcp.py').Path
agy mcp add bridge python "$bridge"
agy mcp list
```

En la configuración MCP de Antigravity App, agrega el servidor local `bridge` con transporte stdio. Usa `python` como comando y la ruta absoluta que contiene `$bridge` como único argumento. Si la App usa otro entorno de Python, indica la ruta absoluta del intérprete que tiene FastMCP. Ambos clientes deben apuntar a la misma copia del script para compartir la base SQLite.

## Herramientas

| Herramienta | Comportamiento |
| --- | --- |
| `post_message(channel, from_agent, text)` | Publica en el canal del destinatario y devuelve el ID. |
| `check_inbox(channel)` | Lista los mensajes sin leer del canal en orden de llegada. |
| `mark_read(message_id)` | Marca como leído un mensaje pendiente e indica si lo actualizó. |

Los canales del ensayo fueron `cli` para la terminal y `app` para la aplicación. `from_agent` es un dato que declara el remitente. Usa mensajes de prueba, ya que SQLite conserva el texto localmente.

## Ensayo bidireccional

1. En la App, pide que publique en `cli` mediante `post_message` con remitente `antigravity_app`.
2. En `agy`, pide que ejecute `check_inbox('cli')`, confirme el mensaje recibido y aplique `mark_read` al ID correspondiente después de procesarlo.
3. En `agy`, pide que publique una respuesta en `app` mediante `post_message` con remitente `cli`.
4. En la App, pide que ejecute `check_inbox('app')` y marque como leída la respuesta después de procesarla.

En la prueba original, la CLI encontró el mensaje ID 1 y la App recibió y marcó como leída la respuesta ID 2. Los IDs dependen del contenido de la base. En ese entorno, `agy -p` rechazó el uso de herramientas MCP por permisos y el ensayo headless pasó con `--dangerously-skip-permissions`, opción que omite confirmaciones de permisos. Los pasos anteriores pueden solicitarse desde una sesión interactiva con aprobación de herramientas. La transferencia de archivos a la Oficina no volvió a ejecutar la prueba con ambos clientes.
