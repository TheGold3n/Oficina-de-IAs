"""Pruebas unitarias para los servidores MCP locales (.oficina/)."""

import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


RAIZ = Path(__file__).resolve().parent.parent


def cargar_modulo(nombre: str, ruta: Path):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


servidor_mcp = cargar_modulo("servidor_mcp", RAIZ / ".oficina" / "servidor_mcp.py")

try:
    bridge_mcp = cargar_modulo("bridge_mcp", RAIZ / ".oficina" / "bridge_mcp.py")
except ImportError:
    bridge_mcp = None


def unwrap_tool(tool):
    """Devuelve la función subyacente de un tool decorado con FastMCP."""
    return getattr(tool, "fn", tool)


class TestServidorMcp(unittest.TestCase):
    def test_initialize_ping_y_tools_list(self) -> None:
        init = servidor_mcp.procesar({"method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
        self.assertEqual(init["serverInfo"]["name"], "oficina-local")
        self.assertEqual(servidor_mcp.procesar({"method": "ping"}), {})

        herramientas = servidor_mcp.procesar({"method": "tools/list"})["tools"]
        nombres = {h["name"] for h in herramientas}
        self.assertEqual(nombres, {"codex", "opencode_qa", "opencode_rescate"})

    def test_metodo_desconocido_lanza_lookup_error(self) -> None:
        with self.assertRaises(LookupError):
            servidor_mcp.procesar({"method": "no/existe"})

    def test_tools_call_rechaza_argumentos_invalidos(self) -> None:
        res = servidor_mcp.procesar({
            "method": "tools/call",
            "params": {"name": "codex", "arguments": {"tarea": "   "}},
        })
        self.assertTrue(res["isError"])

    def test_delegar_ejecuta_cli_con_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config_modelos.json"
            cfg.write_text(json.dumps({"arquitecto": ["agy", "-p", "{prompt}"]}), encoding="utf-8")
            ok = subprocess.CompletedProcess(["agy"], 0, stdout="hecho", stderr="")

            with patch.object(servidor_mcp, "CONFIG", cfg), \
                 patch.object(servidor_mcp.shutil, "which", return_value="/usr/bin/agy"), \
                 patch.object(servidor_mcp.subprocess, "run", return_value=ok) as mock_run:
                res = servidor_mcp.delegar("codex", {"tarea": "Revisar módulo"})

            self.assertFalse(res["isError"])
            self.assertIn("hecho", res["content"][0]["text"])
            self.assertEqual(mock_run.call_args.args[0], ["/usr/bin/agy", "-p", "Revisar módulo"])

    def test_delegar_rechaza_lanzador_cmd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config_modelos.json"
            cfg.write_text(json.dumps({"qa": ["tool.cmd", "-p"]}), encoding="utf-8")

            with patch.object(servidor_mcp, "CONFIG", cfg), \
                 patch.object(servidor_mcp.shutil, "which", return_value="C:\\bin\\tool.cmd"):
                with self.assertRaises(ValueError):
                    servidor_mcp.delegar("opencode_qa", {"tarea": "Probar"})


@unittest.skipIf(bridge_mcp is None, "fastmcp no está instalado en este entorno")
class TestBridgeMcp(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(bridge_mcp, "DB_PATH", Path(self.tmpdir.name) / "test_bridge.db")
        self.db_patch.start()
        self.post_message = unwrap_tool(bridge_mcp.post_message)
        self.check_inbox = unwrap_tool(bridge_mcp.check_inbox)
        self.mark_read = unwrap_tool(bridge_mcp.mark_read)

    def tearDown(self) -> None:
        self.db_patch.stop()
        self.tmpdir.cleanup()

    def test_ciclo_publicar_leer_y_marcar_leido(self) -> None:
        r1 = self.post_message("cli", "app", "Primer mensaje")
        r2 = self.post_message("cli", "app", "Segundo mensaje")
        self.post_message("app", "cli", "Mensaje en otro canal")

        pendientes_cli = self.check_inbox("cli")
        self.assertEqual([m["text"] for m in pendientes_cli], ["Primer mensaje", "Segundo mensaje"])

        self.assertEqual(self.mark_read(r1["message_id"]), {"updated": True})
        self.assertEqual(self.mark_read(r1["message_id"]), {"updated": False})

        restantes = self.check_inbox("cli")
        self.assertEqual([m["id"] for m in restantes], [r2["message_id"]])

    def test_validacion_campos_vacios(self) -> None:
        with self.assertRaises(ValueError):
            self.post_message(" ", "app", "hola")
        with self.assertRaises(ValueError):
            self.check_inbox("")


if __name__ == "__main__":
    unittest.main()
