"""Pruebas de hooks.json y del gancho de inicio."""
import json
import os
import re
import unittest

from ayuda import Base, HOOK_INICIO, MEMORIA_REPO, PLUGIN, leer

HOOKS_JSON = os.path.join(PLUGIN, "hooks", "hooks.json")


class FormaDeLosGanchos(unittest.TestCase):
    """Cada gancho es `python3` con un script del plugin, como lo pide el directorio."""

    def ganchos(self):
        datos = json.loads(leer(HOOKS_JSON))
        for evento, grupos in datos["hooks"].items():
            for grupo in grupos:
                for gancho in grupo["hooks"]:
                    yield evento, gancho

    def test_interprete_en_command_y_script_en_args(self):
        eventos = set()
        for evento, gancho in self.ganchos():
            with self.subTest(evento=evento):
                eventos.add(evento)
                self.assertEqual(gancho["type"], "command")
                self.assertEqual(gancho["command"], "python3")
                self.assertEqual(len(gancho["args"]), 1)
                ruta = gancho["args"][0]
                self.assertRegex(ruta, r"^\$\{CLAUDE_PLUGIN_ROOT\}/scripts/[a-z]+\.py$")
                local = ruta.replace("${CLAUDE_PLUGIN_ROOT}", PLUGIN)
                self.assertTrue(os.path.isfile(local), local)
        self.assertEqual(eventos, {"SessionStart", "UserPromptExpansion", "Stop"})

    def test_sin_otras_variables_ni_sustituciones(self):
        texto = re.sub(r"\$\{CLAUDE_PLUGIN_ROOT\}", "", leer(HOOKS_JSON))
        self.assertNotRegex(texto, r"\$|`|~/|\*")


class Inicio(Base):
    def contexto(self, entrada, **env):
        r = self.correr(HOOK_INICIO, entrada, **env)
        self.assertEqual(r.returncode, 0, r.stderr)
        salida = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(salida["hookEventName"], "SessionStart")
        return salida["additionalContext"]

    def test_inyecta_la_regla_con_la_ruta_del_script(self):
        texto = self.contexto({"session_id": "abc-123"})
        self.assertIn("# Memoria por repo", texto)
        self.assertIn(f'"{MEMORIA_REPO}" <ruta-del-repo>', texto)
        self.assertNotIn("{{SCRIPT}}", texto)
        self.assertTrue(texto.endswith("Id de esta sesión: `abc-123`."), texto[-80:])

    def test_sin_sesion_no_pone_id(self):
        self.assertNotIn("Id de esta sesión", self.contexto({}))

    def test_fuente_solo_si_existe_la_carpeta(self):
        os.makedirs(self.memorias)
        fuente = self.carpeta("fuente")
        with open(os.path.join(self.memorias, ".fuente"), "w") as f:
            f.write(fuente + "\n")
        self.assertIn(f"la fuente está en `{fuente}`", self.contexto({"session_id": "s"}))
        with open(os.path.join(self.memorias, ".fuente"), "w") as f:
            f.write(os.path.join(self.tmp, "no-existe") + "\n")
        self.assertNotIn("la fuente está", self.contexto({"session_id": "s"}))


if __name__ == "__main__":
    unittest.main()
