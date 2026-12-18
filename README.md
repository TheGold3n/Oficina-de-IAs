# Oficina de IA Local

La Oficina coordina herramientas de IA de línea de comandos para resolver una tarea en la carpeta del proyecto. Una persona escribe el objetivo en el [expediente](.oficina/expediente.md). En cada turno, [el orquestador](orquestador.py) lee el campo `SIGUIENTE_AGENTE`, ejecuta la CLI de ese rol y espera a que termine. Los agentes se pasan el trabajo mediante el expediente, donde quedan el plan, los cambios, las pruebas y los diagnósticos.

## Ejecutar una tarea

1. Usa Python 3.10 o posterior. El orquestador usa la biblioteca estándar. Instala y autentica las CLI de los roles que vayas a ejecutar.
2. Revisa [config_modelos.json](.oficina/config_modelos.json). El orquestador es **agnóstico al proveedor y al modelo**: cada rol ejecuta la CLI que definas ahí (`agy`, `codex`, `claude`, `opencode`, etc.) sin tocar código Python. La configuración actual usa `agy` con distintos modelos según el rol y conserva `_futuro_claude` como referencia inactiva. Comprueba que tu cuenta tenga acceso a los modelos elegidos.
3. Completa «Objetivo de la Tarea» con el alcance y los criterios de aceptación. Para iniciar una tarea nueva, conserva los encabezados y restablece la fase a PLANIFICACION, las dos marcas de aprobación y preparación a NO, el contador a 0 y el siguiente agente a director. Un objetivo vacío detiene la ejecución.
4. Desde la raíz, ejecuta `python orquestador.py`. El script toma su propia carpeta como raíz de trabajo.

Cada comando se configura como una lista de argumentos. Si contiene el argumento literal `{prompt}`, el orquestador lo reemplaza con las instrucciones del turno. Si se omite, las entrega por entrada estándar. Los lanzadores de Windows con extensión `.cmd` o `.bat` requieren argumentos simples y el prompt por entrada estándar.

## Qué sucede durante los turnos

| Rol | Instrucciones que recibe |
| --- | --- |
| Director | Revisa el proyecto y escribe el plan. Envía el trabajo a Arquitecto, QA o Rescate según el estado, o solicita el cierre. Solo debe editar el expediente. |
| Arquitecto | Implementa el plan, hace comprobaciones, registra los archivos y resultados y devuelve el turno a Director. Si queda bloqueado, documenta la causa. |
| QA | Comprueba los criterios, registra la evidencia y devuelve el turno a Director. Si falla una comprobación o falta evidencia, incrementa el contador de fallos y marca el código como pendiente. |
| Rescate | Director lo activa tras dos o más fallos de QA. Diagnostica la causa, propone una corrección, reinicia el contador y deriva el trabajo a Arquitecto. |

Las decisiones de la tabla se describen en las [instrucciones de los roles](.oficina/roles/). Python valida el formato y el orden de los cinco campos del estado. Si un agente indica `FINALIZADO` sin que tanto `CODIGO_LISTO` como `QA_APROBADO` valgan `SI`, el orquestador devuelve el turno a Director. La calidad de la evidencia depende de las comprobaciones que realice QA.

Cada ejecución admite hasta **8 turnos**, con un máximo de **20 minutos por llamada**. Si se agotan los turnos, el proceso devuelve código 1 y deja el siguiente rol en el expediente. Puedes revisar el estado y volver a ejecutar el mismo comando para continuar. Una CLI ausente, un error del proceso o un estado inválido también detienen el flujo.

Cuando existe `.git` en la raíz, después de cada turno completado se ejecuta `git add .` y se crea un commit si hay cambios preparados. Esto puede incluir cambios anteriores al turno. Al finalizar correctamente, el programa indica abrir Antigravity con Carbon para realizar la [auditoría manual de ciberseguridad](.oficina/roles/05_ciberseguridad.md).

## Comprobar los modelos

Ejecuta `python .oficina/prueba_ping.py` para consultar una vez a cada uno de los cuatro roles configurados. Cada CLI dispone de 120 segundos para responder únicamente con un entero del 5 al 10. El script informa el resultado por rol y devuelve código 1 si alguno falla. Es una consulta real que puede consumir cuota.

## Herramientas MCP

**Delegar una tarea puntual.** La [configuración MCP](.agents/mcp_config.json) registra el [servidor oficina-local](.oficina/servidor_mcp.py) por entrada y salida estándar. Si mueves la carpeta, actualiza las rutas del registro. Sus herramientas `codex`, `opencode_qa` y `opencode_rescate` reciben un objeto con el campo de texto `tarea`. Cada llamada ejecuta la CLI correspondiente en la raíz del proyecto y devuelve su salida y código de retorno. Puede modificar archivos y consumir cuota. La llamada entrega la tarea directamente a la CLI y funciona de forma independiente del ciclo de turnos.

**Intercambiar mensajes entre Antigravity App y CLI.** El puente FastMCP conserva mensajes en una base SQLite local. Cada cliente consulta su canal cuando necesita leerlos.

| Herramienta | Operación |
| --- | --- |
| `post_message(channel, from_agent, text)` | Guarda el mensaje y devuelve su identificador. El canal puede ser cualquier nombre con contenido. |
| `check_inbox(channel)` | Lista los pendientes por orden de llegada. Consultarlos conserva su estado. |
| `mark_read(message_id)` | Marca el mensaje como leído y devuelve si hubo un cambio. El texto permanece en SQLite. |

Para usar el buzón, instala FastMCP con `python -m pip install fastmcp` y sigue la [guía de registro por stdio](.oficina/puente_antigravity.md). El servidor vive en [.oficina/bridge_mcp.py](.oficina/bridge_mcp.py) y crea `bridge_messages.db` junto al script. **Ambos clientes deben apuntar a ese mismo archivo** para verse los mensajes. Publicar en un canal deja el mensaje pendiente hasta que un cliente lo consulte. La guía recoge un ensayo bidireccional anterior y su alcance.

## Pruebas

Para ejecutar la suite de pruebas unitarias (biblioteca estándar, sin consumir cuota de modelos):

```powershell
python -m unittest discover -s tests -v
```

## Ejemplo de una tarea

Imagina que le pides a la Oficina un programa que, al abrirlo, muestre el mensaje «Hola, Oficina» en una sola línea. Escribes esa petición en el expediente y pones en marcha la Oficina. El Director lee el encargo, anota qué hay que construir y cómo comprobarlo, y le pasa el turno al Arquitecto.

El Arquitecto crea el programa, lo ejecuta y deja constancia del resultado. Después, el Director envía el trabajo a QA. Si QA encuentra que el programa muestra «Hola» en vez del saludo completo, registra la diferencia y devuelve el turno al Director. Tras ese primer fallo, el Director pide al Arquitecto que corrija el mensaje.

Cuando QA comprueba que el saludo coincide exactamente con lo pedido y que el programa termina correctamente, registra su aprobación. Con el código listo y la revisión aprobada, el Director cierra la tarea. El expediente conserva el plan, la corrección y el resultado de la prueba.

### Ejemplo de salida en consola

```text
> python orquestador.py
Turno 1/8 · director
Respaldo Git guardado para el turno 1.
Turno 2/8 · arquitecto
Respaldo Git guardado para el turno 2.
Turno 3/8 · director
Respaldo Git guardado para el turno 3.
Turno 4/8 · qa
Respaldo Git guardado para el turno 4.
Turno 5/8 · director
Respaldo Git guardado para el turno 5.
Turno 6/8 · arquitecto
Respaldo Git guardado para el turno 6.
Turno 7/8 · qa
Respaldo Git guardado para el turno 7.
Turno 8/8 · director
Respaldo Git guardado para el turno 8.
Flujo finalizado con código listo y QA aprobado.
Abre Antigravity con Carbon y usa .oficina/roles/05_ciberseguridad.md para la auditoría final.
```
