"""Pregunta a los modelos configurados un número entre 5 y 10."""

from pathlib import Path
import re
import shutil
import subprocess
import sys

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from orquestador import cargar_config, ejecutar_proceso

PROMPT = "Elige al azar un número entero entre 5 y 10, incluidos ambos. Responde únicamente con el número."


def main() -> int:
    try:
        modelos = cargar_config(RAIZ / ".oficina" / "config_modelos.json")
    except (OSError, ValueError) as error:
        print(f"No se pudo cargar la configuración: {error}", file=sys.stderr)
        return 1

    fallos = 0
    for rol, plantilla in modelos.items():
        print(f"Consultando a {rol}...", flush=True)
        ejecutable = shutil.which(plantilla[0])
        if not ejecutable:
            print(f"{rol}: no se encontró la CLI {plantilla[0]}")
            fallos += 1
            continue
        usa_argumento = "{prompt}" in plantilla
        if Path(ejecutable).suffix.lower() in {".cmd", ".bat"} and usa_argumento:
            print(f"{rol}: el lanzador por lotes no admite el prompt de forma segura.")
            fallos += 1
            continue
        comando = [ejecutable, *(PROMPT if arg == "{prompt}" else arg for arg in plantilla[1:])]
        try:
            resultado = ejecutar_proceso(
                comando, cwd=RAIZ, input="" if usa_argumento else PROMPT, timeout=120
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"{rol}: falló la consulta: {error}")
            fallos += 1
            continue
        respuesta = resultado.stdout.strip()
        if resultado.returncode or not re.fullmatch(r"[5-9]|10", respuesta):
            detalle = (resultado.stderr or respuesta).strip()
            print(f"{rol}: respuesta inválida o error (código {resultado.returncode}): {detalle}")
            fallos += 1
            continue
        print(f"{rol}: {respuesta}")
    return 1 if fallos else 0


if __name__ == "__main__":
    raise SystemExit(main())
