"""Pruebas unitarias para el orquestador de la Oficina de IA Local."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import orquestador


EXPEDIENTE_BASE = """# Expediente

## 1. Objetivo de la Tarea
{objetivo}

## 2. Estado Actual
FASE_ACTUAL: {fase}
CODIGO_LISTO: {codigo}
QA_APROBADO: {qa}
INTENTOS_FALLIDOS: {fallos}
SIGUIENTE_AGENTE: {siguiente}

## 3. Plan
Pendiente.
"""


def crear_expediente(
    ruta: Path,
    *,
    objetivo: str = "Crear un saludo en consola.",
    fase: str = "PLANIFICACION",
    codigo: str = "NO",
    qa: str = "NO",
    fallos: int = 0,
    siguiente: str = "director",
) -> Path:
    ruta.write_text(
        EXPEDIENTE_BASE.format(
            objetivo=objetivo,
            fase=fase,
            codigo=codigo,
            qa=qa,
            fallos=fallos,
            siguiente=siguiente,
        ),
        encoding="utf-8",
    )
    return ruta


def crear_proyecto_temporal(raiz: Path, *, objetivo: str = "Crear un saludo.") -> Path:
    oficina = raiz / ".oficina"
    roles = oficina / "roles"
    roles.mkdir(parents=True)
    for archivo in orquestador.ROLES.values():
        (roles / archivo).write_text(f"Instrucciones de {archivo}", encoding="utf-8")

    config = {
        rol: ["cli-fake", "--rol", rol, "{prompt}"]
        for rol in orquestador.ROLES
    }
    (oficina / "config_modelos.json").write_text(json.dumps(config), encoding="utf-8")
    crear_expediente(oficina / "expediente.md", objetivo=objetivo)
    return oficina / "expediente.md"


class TestExpedienteYEstado(unittest.TestCase):
    def test_siguiente_agente_valido(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exp = crear_expediente(Path(tmp) / "expediente.md", siguiente="arquitecto")
            self.assertEqual(orquestador.siguiente_agente(exp), "arquitecto")

    def test_finalizado_permitido_con_codigo_y_qa_aprobados(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exp = crear_expediente(
                Path(tmp) / "expediente.md",
                fase="CIERRE",
                codigo="SI",
                qa="SI",
                siguiente="FINALIZADO",
            )
            self.assertEqual(orquestador.siguiente_agente(exp), "FINALIZADO")

    def test_candado_de_cierre_devuelve_a_director_si_falta_qa(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exp = crear_expediente(
                Path(tmp) / "expediente.md",
                fase="CIERRE",
                codigo="SI",
                qa="NO",
                siguiente="FINALIZADO",
            )
            self.assertEqual(orquestador.siguiente_agente(exp), "director")
            contenido = exp.read_text(encoding="utf-8")
            self.assertIn("SIGUIENTE_AGENTE: director", contenido)

    def test_estado_invalido_lanza_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exp = Path(tmp) / "expediente.md"
            exp.write_text("## 2. Estado Actual\nSIGUIENTE_AGENTE: director\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                orquestador.siguiente_agente(exp)

    def test_seccion_duplicada_lanza_error(self) -> None:
        doc = "## 1. Objetivo de la Tarea\nA\n## 1. Objetivo de la Tarea\nB\n"
        with self.assertRaises(ValueError):
            orquestador.seccion(doc, "## 1. Objetivo de la Tarea")


class TestConfiguracion(unittest.TestCase):
    def test_cargar_config_valida(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "config.json"
            data = {rol: ["agy", "-p", "{prompt}"] for rol in orquestador.ROLES}
            ruta.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(orquestador.cargar_config(ruta), data)

    def test_cargar_config_rechaza_prompt_duplicado(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "config.json"
            data = {rol: ["agy", "{prompt}"] for rol in orquestador.ROLES}
            data["qa"] = ["agy", "{prompt}", "{prompt}"]
            ruta.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                orquestador.cargar_config(ruta)

    def test_cargar_config_rechaza_rol_faltante(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "config.json"
            ruta.write_text(json.dumps({"director": ["agy"]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                orquestador.cargar_config(ruta)


class TestEjecutarTurnoYFlujo(unittest.TestCase):
    def test_ejecutar_turno_con_argumento_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            crear_proyecto_temporal(raiz)
            ok = subprocess.CompletedProcess(["cli-fake"], 0, stdout="ok", stderr="")

            with patch.object(orquestador, "which", return_value="/usr/bin/cli-fake"), \
                 patch.object(orquestador, "ejecutar_proceso", return_value=ok) as mock_proc:
                orquestador.ejecutar_turno(
                    raiz, raiz / ".oficina" / "roles", "director", ["cli-fake", "-p", "{prompt}"]
                )

            comando = mock_proc.call_args.args[0]
            self.assertEqual(comando[0], "/usr/bin/cli-fake")
            self.assertEqual(comando[1], "-p")
            self.assertIn("Instrucciones de 01_director.md", comando[2])
            self.assertEqual(mock_proc.call_args.kwargs["input"], "")

    def test_ejecutar_turno_envia_prompt_por_stdin_si_no_hay_marcador(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            crear_proyecto_temporal(raiz)
            ok = subprocess.CompletedProcess(["cli-fake"], 0, stdout="", stderr="")

            with patch.object(orquestador, "which", return_value="/usr/bin/cli-fake"), \
                 patch.object(orquestador, "ejecutar_proceso", return_value=ok) as mock_proc:
                orquestador.ejecutar_turno(
                    raiz, raiz / ".oficina" / "roles", "qa", ["cli-fake", "--stdin"]
                )

            self.assertEqual(mock_proc.call_args.args[0], ["/usr/bin/cli-fake", "--stdin"])
            self.assertIn("Instrucciones de 03_qa.md", mock_proc.call_args.kwargs["input"])

    def test_ejecutar_turno_rechaza_cmd_con_marcador_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            crear_proyecto_temporal(raiz)
            with patch.object(orquestador, "which", return_value="C:\\bin\\cli.cmd"):
                with self.assertRaises(ValueError):
                    orquestador.ejecutar_turno(
                        raiz, raiz / ".oficina" / "roles", "director", ["cli.cmd", "{prompt}"]
                    )

    def test_ejecutar_turno_cli_inexistente(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            crear_proyecto_temporal(raiz)
            with patch.object(orquestador, "which", return_value=None):
                with self.assertRaises(FileNotFoundError):
                    orquestador.ejecutar_turno(
                        raiz, raiz / ".oficina" / "roles", "director", ["no-existe"]
                    )

    def test_ejecutar_turno_error_y_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            crear_proyecto_temporal(raiz)
            fallo = subprocess.CompletedProcess(["cli-fake"], 2, stdout="", stderr="boom")

            with patch.object(orquestador, "which", return_value="/usr/bin/cli-fake"), \
                 patch.object(orquestador, "ejecutar_proceso", return_value=fallo):
                with self.assertRaises(RuntimeError):
                    orquestador.ejecutar_turno(
                        raiz, raiz / ".oficina" / "roles", "arquitecto", ["cli-fake"]
                    )

            with patch.object(orquestador, "which", return_value="/usr/bin/cli-fake"), \
                 patch.object(
                     orquestador,
                     "ejecutar_proceso",
                     side_effect=subprocess.TimeoutExpired(["cli-fake"], 1200),
                 ):
                with self.assertRaises(RuntimeError):
                    orquestador.ejecutar_turno(
                        raiz, raiz / ".oficina" / "roles", "arquitecto", ["cli-fake"]
                    )

    def test_main_rechaza_objetivo_vacio_o_solo_comentarios(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            crear_proyecto_temporal(raiz, objetivo="<!-- completar aqui -->")
            self.assertEqual(orquestador.main(raiz), 1)

    def test_main_completa_flujo_hasta_finalizado(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            exp = crear_proyecto_temporal(raiz)
            turnos_ejecutados: list[str] = []

            def simular_turno(_raiz: Path, _roles: Path, agente: str, _plantilla: list[str]) -> None:
                turnos_ejecutados.append(agente)
                if agente == "director":
                    crear_expediente(exp, fase="IMPLEMENTACION", siguiente="arquitecto")
                elif agente == "arquitecto":
                    crear_expediente(exp, fase="QA", codigo="SI", siguiente="qa")
                elif agente == "qa":
                    crear_expediente(exp, fase="CIERRE", codigo="SI", qa="SI", siguiente="FINALIZADO")

            with patch.object(orquestador, "ejecutar_turno", side_effect=simular_turno), \
                 patch.object(orquestador, "respaldar_turno"):
                codigo_salida = orquestador.main(raiz)

            self.assertEqual(codigo_salida, 0)
            self.assertEqual(turnos_ejecutados, ["director", "arquitecto", "qa"])

    def test_main_devuelve_uno_al_alcanzar_max_turnos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            crear_proyecto_temporal(raiz)
            with patch.object(orquestador, "ejecutar_turno"), \
                 patch.object(orquestador, "respaldar_turno"):
                self.assertEqual(orquestador.main(raiz), 1)


if __name__ == "__main__":
    unittest.main()
