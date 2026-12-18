"""Coordina los turnos de la Oficina de IA Local."""

import json
from pathlib import Path
import re
from shutil import which
import subprocess
import sys

MAX_TURNOS = 8
LIMITE_CLI_SEGUNDOS = 20 * 60
ROLES = {
    "director": "01_director.md",
    "arquitecto": "02_arquitecto.md",
    "qa": "03_qa.md",
    "rescate": "04_rescate.md",
}
ESTADO = re.compile(
    r"(?:[ \t]*\n)*"
    r"FASE_ACTUAL:[ \t]*[^\n]+?\n"
    r"CODIGO_LISTO:[ \t]*(?P<codigo>SI|NO)[ \t]*\n"
    r"QA_APROBADO:[ \t]*(?P<qa>SI|NO)[ \t]*\n"
    r"INTENTOS_FALLIDOS:[ \t]*[0-9]+[ \t]*\n"
    r"SIGUIENTE_AGENTE:[ \t]*(?P<siguiente>director|arquitecto|qa|rescate|FINALIZADO)[ \t]*"
    r"(?:\n[ \t]*)*"
)


def seccion(documento: str, encabezado: str) -> re.Match[str]:
    patron = rf"^{re.escape(encabezado)}[ \t]*\n(?P<cuerpo>.*?)(?=^##[ \t]|\Z)"
    coincidencias = list(re.finditer(patron, documento, re.MULTILINE | re.DOTALL))
    if len(coincidencias) != 1:
        raise ValueError(f"El expediente debe tener una sola sección «{encabezado}».")
    return coincidencias[0]


def siguiente_agente(expediente: Path) -> str:
    documento = expediente.read_text(encoding="utf-8-sig")
    bloque = seccion(documento, "## 2. Estado Actual")
    estado = ESTADO.fullmatch(bloque["cuerpo"])
    if estado is None:
        raise ValueError(
            "Estado inválido. Conserva el orden y los valores de la plantilla, "
            "incluido SIGUIENTE_AGENTE."
        )

    agente = estado["siguiente"]
    if agente == "FINALIZADO" and (estado["codigo"] != "SI" or estado["qa"] != "SI"):
        inicio, fin = estado.span("siguiente")
        base = bloque.start("cuerpo")
        documento = documento[:base + inicio] + "director" + documento[base + fin:]
        expediente.write_text(documento, encoding="utf-8")
        print("Candado de cierre: falta aprobación o código listo. Regreso a director.")
        return "director"
    return agente


def cargar_config(ruta: Path) -> dict[str, list[str]]:
    config = json.loads(ruta.read_text(encoding="utf-8-sig"))
    if not isinstance(config, dict):
        raise ValueError("config_modelos.json debe contener un objeto JSON.")
    comandos = {}
    for rol in ROLES:
        args = config.get(rol)
        if (
            not isinstance(args, list)
            or not args
            or not all(isinstance(arg, str) and "\0" not in arg for arg in args)
            or not args[0].strip()
            or args[0] == "{prompt}"
            or args.count("{prompt}") > 1
        ):
            raise ValueError(f"Plantilla de comando inválida para {rol} en config_modelos.json.")
        comandos[rol] = args
    return comandos


def ejecutar_proceso(
    comando: list[str], *, cwd: Path, input: str | None = None, timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        comando, cwd=cwd, input=input, capture_output=True, text=True,
        encoding="utf-8", errors="replace", check=False, timeout=timeout,
    )


def ejecutar_turno(raiz: Path, roles: Path, agente: str, plantilla: list[str]) -> None:
    ejecutable = which(plantilla[0])
    if ejecutable is None:
        raise FileNotFoundError(f"No se encontró la CLI de {agente}: {plantilla[0]}.")

    instrucciones = (roles / ROLES[agente]).read_text(encoding="utf-8-sig")
    prompt = (
        f"{instrucciones}\n"
        "Trabaja desde la raíz del proyecto. Lee .oficina/expediente.md antes de actuar "
        "y guarda ahí tus cambios. Respeta el alcance del objetivo y las reglas del rol. "
        "Conserva los encabezados y los cinco campos de estado en su orden, "
        "como líneas de texto sin listas ni bloques de código."
    )

    argumentos = plantilla[1:]
    usa_argumento = "{prompt}" in argumentos
    if Path(ejecutable).suffix.lower() in {".cmd", ".bat"} and (
        usa_argumento or any(not re.fullmatch(r"[A-Za-z0-9_./: +\-]*", arg) for arg in argumentos)
    ):
        raise ValueError(f"El lanzador por lotes de {agente} requiere argumentos simples y prompt por stdin.")

    comando = [ejecutable, *(prompt if arg == "{prompt}" else arg for arg in argumentos)]
    try:
        resultado = ejecutar_proceso(
            comando, cwd=raiz, input="" if usa_argumento else prompt,
            timeout=LIMITE_CLI_SEGUNDOS,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"La CLI de {agente} superó el límite de 20 minutos.") from error

    if resultado.stdout.strip():
        print(resultado.stdout.rstrip())
    if resultado.stderr.strip():
        print(resultado.stderr.rstrip(), file=sys.stderr)
    if resultado.returncode:
        raise RuntimeError(f"La CLI de {agente} terminó con código {resultado.returncode}.")


def respaldar_turno(raiz: Path, turno: int, agente: str) -> None:
    if not (raiz / ".git").exists():
        return
    for args in (
        ["add", "."],
        ["diff", "--cached", "--quiet"],
        ["commit", "-m", f"oficina-ia: turno {turno} - {agente}"],
    ):
        resultado = ejecutar_proceso(["git", *args], cwd=raiz, input="")
        if args[0] == "diff":
            if resultado.returncode == 0:
                return
            if resultado.returncode == 1:
                continue
        if resultado.returncode:
            detalle = (resultado.stderr or resultado.stdout).strip()
            raise RuntimeError(f"Falló Git ({args[0]}): {detalle or resultado.returncode}.")
    print(f"Respaldo Git guardado para el turno {turno}.")


def main(raiz: Path | None = None) -> int:
    if raiz is None:
        raiz = Path(__file__).resolve().parent
    oficina = raiz / ".oficina"
    expediente = oficina / "expediente.md"
    try:
        config = cargar_config(oficina / "config_modelos.json")
        objetivo = seccion(expediente.read_text(encoding="utf-8-sig"), "## 1. Objetivo de la Tarea")
        if not re.sub(r"<!--.*?-->", "", objetivo["cuerpo"], flags=re.DOTALL).strip():
            raise ValueError("Completa «Objetivo de la Tarea» en .oficina/expediente.md.")
        agente = siguiente_agente(expediente)

        for turno in range(1, MAX_TURNOS + 1):
            if agente == "FINALIZADO":
                break
            print(f"Turno {turno}/{MAX_TURNOS} · {agente}", flush=True)
            ejecutar_turno(raiz, oficina / "roles", agente, config[agente])
            proximo = siguiente_agente(expediente)
            respaldar_turno(raiz, turno, agente)
            agente = proximo

        if agente != "FINALIZADO":
            print(
                f"Alcanzado el límite de {MAX_TURNOS} turnos. "
                f"El expediente conserva el siguiente turno: {agente}.",
                file=sys.stderr,
            )
            return 1
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"Oficina detenida: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nOficina interrumpida.", file=sys.stderr)
        return 130

    print("Flujo finalizado con código listo y QA aprobado.")
    print("Abre Antigravity con Carbon y usa .oficina/roles/05_ciberseguridad.md para la auditoría final.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
