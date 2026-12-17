"""Utilidades de las pruebas: rutas, entorno aislado y transcripts falsos."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(REPO, "plugin")
# Los ganchos son los scripts que hooks.json le pasa a python3.
HOOK_REFINAR = os.path.join(PLUGIN, "scripts", "refinar.py")
HOOK_VERIFICAR = os.path.join(PLUGIN, "scripts", "verificar.py")
HOOK_INICIO = os.path.join(PLUGIN, "scripts", "inicio.py")
MEMORIA_REPO = os.path.join(PLUGIN, "scripts", "memoria-repo")
# `claude` falso que va primero en el PATH: ninguna prueba llama al modelo de verdad.
FALSO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "falso")

TAREA_VALIDA = """## Tarea
Objetivo: que el login acepte correos con espacios al inicio o al final.
Verificación: `npm test` debe pasar. (Si el test no existe: escríbelo primero y confirma que falla antes de implementar.)
Loop: implementa → corre la verificación → lee el error → corrige. Máximo 5 intentos; si no pasa, detente y explica por qué.
Reglas:
- No modifiques ni borres tests existentes para que pasen.
- Si algo es ambiguo, elige lo más simple, anótalo y sigue.
- Detente y pregúntame solo si: hay que cambiar la API. Para detenerte a preguntar, empieza tu mensaje con `PREGUNTA:`.
Al terminar: qué cambiaste, salida final de la verificación, supuestos."""


def leer(ruta):
    with open(ruta, encoding="utf-8") as f:
        return f.read()


class Base(unittest.TestCase):
    """Cada prueba corre con carpetas propias: memoria, estado, portapapeles y `claude` falsos."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="parche-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.memorias = os.path.join(self.tmp, "memorias")
        self.datos = os.path.join(self.tmp, "datos")
        self.clip = os.path.join(self.tmp, "portapapeles.txt")
        self.registro = os.path.join(self.tmp, "llamadas.log")
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("REFINAR_", "VERIFICAR_", "CLAUDE_PLUGIN_"))}
        self.env.update({
            "MEMORIA_REPOS_DIR": self.memorias,
            "CLAUDE_PLUGIN_DATA": self.datos,
            "REFINAR_PORTAPAPELES": f"cat > '{self.clip}'",
            "REFINAR_MOCK_LOG": self.registro,
            "PATH": FALSO + os.pathsep + os.environ.get("PATH", ""),
        })

    def carpeta(self, nombre):
        ruta = os.path.join(self.tmp, nombre)
        os.makedirs(ruta, exist_ok=True)
        return ruta

    def repo_git(self, nombre, url=None):
        ruta = self.carpeta(nombre)
        subprocess.run(["git", "init", "-q", ruta], check=True)
        if url:
            subprocess.run(["git", "-C", ruta, "remote", "add", "origin", url], check=True)
        return ruta

    def correr(self, script, entrada, **env):
        e = dict(self.env)
        e.update({k: str(v) for k, v in env.items()})
        datos = entrada if isinstance(entrada, str) else json.dumps(entrada)
        cmd = ["python3", script] if script.endswith(".py") else [script]  # como en hooks.json
        return subprocess.run(cmd, input=datos, capture_output=True, text=True, env=e, timeout=120)

    def llamadas(self):
        if not os.path.exists(self.registro):
            return []
        return leer(self.registro).split("=== llamada")[1:]


def transcript(ruta, mensajes):
    """Escribe un transcript .jsonl con mensajes (rol, texto) como los guarda Claude Code."""
    with open(ruta, "w", encoding="utf-8") as f:
        for i, (rol, texto) in enumerate(mensajes):
            if rol == "usuario":
                fila = {"type": "user", "uuid": f"u{i}",
                        "message": {"role": "user", "content": texto}}
            elif rol == "herramienta":
                fila = {"type": "user", "uuid": f"t{i}", "message": {"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": "x", "content": texto}]}}
            else:
                fila = {"type": "assistant", "uuid": f"a{i}", "message": {
                    "role": "assistant", "content": [{"type": "text", "text": texto}]}}
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
    return ruta
