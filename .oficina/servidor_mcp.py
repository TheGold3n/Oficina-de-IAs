"""Servidor MCP local que delega trabajos a las CLI configuradas."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / '.oficina' / 'config_modelos.json'
ROLES = {'codex': 'arquitecto', 'opencode_qa': 'qa', 'opencode_rescate': 'rescate'}
SCHEMA = {'type': 'object', 'properties': {'tarea': {'type': 'string', 'minLength': 1}}, 'required': ['tarea'], 'additionalProperties': False}


def delegar(nombre, argumentos):
    if nombre not in ROLES or not isinstance(argumentos, dict) or set(argumentos) != {'tarea'}:
        raise ValueError('Herramienta o argumentos inválidos.')
    tarea = argumentos['tarea']
    if not isinstance(tarea, str) or not tarea.strip() or '\0' in tarea:
        raise ValueError('La tarea debe ser texto no vacío.')
    config = json.loads(CONFIG.read_text(encoding='utf-8-sig'))
    plantilla = config[ROLES[nombre]]
    if not isinstance(plantilla, list) or not plantilla or not all(isinstance(x, str) for x in plantilla):
        raise ValueError('Comando inválido en config_modelos.json.')
    ejecutable = shutil.which(plantilla[0])
    if not ejecutable:
        raise FileNotFoundError(f'No se encontró {plantilla[0]}.')
    if Path(ejecutable).suffix.lower() in ('.cmd', '.bat'):
        raise ValueError('Configura la ruta de un ejecutable directo, no un archivo .cmd o .bat.')
    tiene_prompt = '{prompt}' in plantilla[1:]
    comando = [ejecutable] + [tarea if x == '{prompt}' else x for x in plantilla[1:]]
    resultado = subprocess.run(comando, cwd=ROOT, input='' if tiene_prompt else tarea, text=True,
                               encoding='utf-8', errors='replace', capture_output=True, timeout=1200, check=False)
    texto = f'Código de salida: {resultado.returncode}\n{resultado.stdout}\n{resultado.stderr}'.strip()
    return {'content': [{'type': 'text', 'text': texto}], 'isError': resultado.returncode != 0}


def procesar(mensaje):
    metodo = mensaje.get('method')
    if metodo == 'initialize':
        version = mensaje.get('params', {}).get('protocolVersion', '2025-03-26')
        return {'protocolVersion': version, 'capabilities': {'tools': {}}, 'serverInfo': {'name': 'oficina-local', 'version': '1.0.0'}}
    if metodo == 'ping':
        return {}
    if metodo == 'tools/list':
        return {'tools': [{'name': nombre, 'description': f'Delega una tarea al agente {rol} en el proyecto actual. Puede modificar archivos y consumir cuota.', 'inputSchema': SCHEMA} for nombre, rol in ROLES.items()]}
    if metodo == 'tools/call':
        params = mensaje.get('params', {})
        try:
            return delegar(params.get('name'), params.get('arguments'))
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
            return {'content': [{'type': 'text', 'text': f'No se pudo ejecutar: {error}'}], 'isError': True}
    raise LookupError('Método no disponible.')


def main():
    for linea in sys.stdin.buffer:
        try:
            mensaje = json.loads(linea)
            if not isinstance(mensaje, dict):
                raise ValueError('Mensaje inválido')
            if 'id' not in mensaje:
                continue
            try:
                respuesta = {'jsonrpc': '2.0', 'id': mensaje['id'], 'result': procesar(mensaje)}
            except LookupError as error:
                respuesta = {'jsonrpc': '2.0', 'id': mensaje['id'], 'error': {'code': -32601, 'message': str(error)}}
        except (ValueError, UnicodeDecodeError):
            respuesta = {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'JSON inválido'}}
        sys.stdout.buffer.write((json.dumps(respuesta, ensure_ascii=False) + '\n').encode('utf-8'))
        sys.stdout.buffer.flush()


if __name__ == '__main__':
    main()
