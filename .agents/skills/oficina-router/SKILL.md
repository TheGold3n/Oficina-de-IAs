---
name: oficina-router
description: Detecta la fase actual de una tarea en la Oficina de IA Local y enruta el turno al rol y modelo correspondiente (Director, Arquitecto, QA, Rescate o Ciberseguridad) usando .oficina/expediente.md, .oficina/roles/ y el servidor MCP oficina-local.
---

# Oficina Router

Enruta el trabajo de una sesión interactiva según el estado real del proyecto, reutilizando las reglas de `.oficina/roles/` y la configuración de modelos de `.oficina/config_modelos.json`.

## Cuándo activarse

- Cuando el usuario pida continuar, avanzar o delegar una tarea gestionada por la Oficina.
- Cuando exista `.oficina/expediente.md` con un objetivo activo y haya que decidir el siguiente rol.

## 1. Detección determinista de fase

1. Lee `.oficina/expediente.md` si existe:
   - Verifica `FASE_ACTUAL`, `CODIGO_LISTO`, `QA_APROBADO`, `INTENTOS_FALLIDOS` y `SIGUIENTE_AGENTE`.
   - Si `SIGUIENTE_AGENTE` es `FINALIZADO`, comprueba el **candado de cierre**: tanto `CODIGO_LISTO` como `QA_APROBADO` deben valer `SI`. Si alguno es `NO`, devuelve el turno a `director`.
   - Si `INTENTOS_FALLIDOS >= 2` y el problema sigue sin resolverse, prioriza `rescate`.
2. Si no existe expediente o la tarea aún no está registrada, infiere la fase con señales observables:
   - Sin alcance ni plan claro → `director`.
   - Plan definido con código pendiente → `arquitecto`.
   - Cambios implementados sin verificación reciente (`git status` / tests pendientes) → `qa`.
   - Dos o más fallos consecutivos en validación → `rescate`.
   - `CODIGO_LISTO: SI` y `QA_APROBADO: SI` → `ciberseguridad` (auditoría manual final).

## 2. Tabla de enrutamiento por rol

| Rol | Archivo de reglas | Cuándo delegar / ejecutar | Herramienta MCP (`oficina-local`) |
| --- | --- | --- | --- |
| `director` | `.oficina/roles/01_director.md` | Planificar, coordinar turnos o cerrar la tarea (solo edita el expediente). | Ejecución local en sesión actual |
| `arquitecto` | `.oficina/roles/02_arquitecto.md` | Implementar cambios y ejecutar comprobaciones básicas. | `codex` |
| `qa` | `.oficina/roles/03_qa.md` | Verificar criterios de aceptación y registrar evidencia. | `opencode_qa` |
| `rescate` | `.oficina/roles/04_rescate.md` | Diagnosticar bloqueos tras `>= 2` fallos de QA y proponer corrección. | `opencode_rescate` |
| `ciberseguridad` | `.oficina/roles/05_ciberseguridad.md` | Auditoría final una vez aprobados código y QA. | Revisión manual |

## 3. Ejecución del turno

1. Lee el archivo de instrucciones del rol elegido en `.oficina/roles/`.
2. Si el servidor MCP `oficina-local` está disponible y el rol tiene herramienta asignada, delega la tarea con un resumen claro del objetivo y la sección actual de `.oficina/expediente.md`. Si no está conectado, ejecuta el rol localmente o sugiere correr `python orquestador.py`.
3. Al terminar el turno, actualiza `.oficina/expediente.md` respetando los encabezados y los cinco campos de estado en su orden exacto.
4. No saltes el candado de cierre ni ocultes fallos de pruebas.
