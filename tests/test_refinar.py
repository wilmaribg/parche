"""Pruebas del gancho de /refinar, con modelo simulado (REFINAR_MOCK_OUTPUT)."""
import json
import os
import subprocess
import sys
import time
import unittest

from ayuda import (Base, HOOK_INICIO, HOOK_REFINAR, MEMORIA_REPO, PLUGIN, TAREA_VALIDA, leer,
                   transcript)

sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
import refinar  # noqa: E402

SIGUIENTE = "\n---REFINAR-SIGUIENTE---\n"


def salida_json(prueba, r):
    prueba.assertEqual(r.returncode, 0, r.stderr)
    return json.loads(r.stdout)


class NormalizacionDeURL(Base):
    """La llave de la memoria sale de la URL del remoto, con el script de siempre."""

    CASOS = [
        "https://github.com/Acme/Tienda-Front.git",
        "https://github.com/acme/tienda-front/",
        "git@github.com:acme/tienda-front.git",
        "ssh://git@github.com:22/acme/tienda-front",
        "https://usuario:TOKEN-SECRETO@github.com/acme/tienda-front.git",
    ]

    def test_misma_llave_para_cada_forma_de_la_url(self):
        esperado = os.path.join(self.memorias, "github.com-acme-tienda-front")
        for i, url in enumerate(self.CASOS):
            with self.subTest(url=url):
                repo = self.repo_git(f"repo{i}", url)
                r = subprocess.run([MEMORIA_REPO, repo], capture_output=True, text=True, env=self.env)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout.strip(), esperado)
                self.assertNotIn("TOKEN", r.stdout)

    def test_url_pasada_directamente(self):
        r = subprocess.run([MEMORIA_REPO, "git@github.com:Acme/Tienda-Front.git"],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.stdout.strip(), os.path.join(self.memorias, "github.com-acme-tienda-front"))

    def test_sin_remoto_no_hay_llave(self):
        repo = self.repo_git("sin-remoto")
        r = subprocess.run([MEMORIA_REPO, repo], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")

    def test_refinar_lee_la_memoria_del_repo_por_su_url(self):
        repo = self.repo_git("tienda", "https://usuario:TOKEN@github.com/Acme/Tienda-Front.git")
        memoria = os.path.join(self.memorias, "github.com-acme-tienda-front")
        os.makedirs(memoria)
        with open(os.path.join(memoria, "MEMORY.md"), "w") as f:
            f.write("- [Publicar desde release](publicar.md) — el front se publica solo desde release\n")
        with open(os.path.join(memoria, "perfil-de-verificacion.md"), "w") as f:
            f.write("Antes de terminar se corre `npm run test:unit`.\n")
        with open(os.path.join(memoria, "otra-nota.md"), "w") as f:
            f.write("CONTENIDO-QUE-NO-VA\n")
        r = self.correr(HOOK_REFINAR, {"command_args": "arreglar login", "cwd": repo},
                        REFINAR_MOCK_OUTPUT=TAREA_VALIDA)
        salida_json(self, r)
        insumo = self.llamadas()[0]
        self.assertIn("el front se publica solo desde release", insumo)
        self.assertIn("npm run test:unit", insumo)
        self.assertNotIn("CONTENIDO-QUE-NO-VA", insumo)
        self.assertNotIn("TOKEN", insumo)


class Validador(unittest.TestCase):
    def test_tarea_valida(self):
        self.assertEqual(refinar.validar(TAREA_VALIDA), [])

    def test_acepta_negritas_viñetas_y_sin_tildes(self):
        texto = TAREA_VALIDA.replace("Objetivo:", "**Objetivo:**").replace(
            "Verificación:", "- Verificacion:")
        self.assertEqual(refinar.validar(texto), [])

    def assertFalta(self, texto, palabra):
        faltan = refinar.validar(texto)
        self.assertTrue(any(palabra in f for f in faltan), faltan)

    def test_sin_encabezado(self):
        self.assertFalta(TAREA_VALIDA.replace("## Tarea\n", ""), "## Tarea")

    def test_sin_objetivo(self):
        self.assertFalta(TAREA_VALIDA.replace("Objetivo: que el login", "Meta: que el login"), "Objetivo")

    def test_objetivo_vacio(self):
        texto = "\n".join("Objetivo:" if l.startswith("Objetivo:") else l
                          for l in TAREA_VALIDA.splitlines())
        self.assertFalta(texto, "Objetivo")

    def test_verificacion_sin_comando(self):
        self.assertFalta(TAREA_VALIDA.replace("`npm test`", "npm test"), "Verificación")

    def test_verificacion_con_backticks_vacios(self):
        self.assertFalta(TAREA_VALIDA.replace("`npm test`", "` `"), "Verificación")

    def test_sin_verificacion(self):
        texto = "\n".join(l for l in TAREA_VALIDA.splitlines() if not l.startswith("Verificación"))
        self.assertFalta(texto, "Verificación")

    def test_verificacion_con_el_marcador_de_la_plantilla(self):
        self.assertFalta(TAREA_VALIDA.replace("`npm test`", "`<comando>`"), "Verificación")

    def test_marcadores_sin_reemplazar(self):
        self.assertFalta(TAREA_VALIDA.replace("hay que cambiar la API", "<lista corta>"), "marcadores")
        self.assertFalta(TAREA_VALIDA.replace("Máximo 5", "Máximo 5 (<N>)"), "marcadores")

    def test_loop_sin_maximo(self):
        self.assertFalta(TAREA_VALIDA.replace("Máximo 5 intentos", "hasta que pase"), "Loop")

    def test_sin_reglas(self):
        self.assertFalta(TAREA_VALIDA.replace("Reglas:", "Normas"), "Reglas")

    def test_sin_al_terminar(self):
        self.assertFalta(TAREA_VALIDA.replace("Al terminar:", "Fin"), "Al terminar")

    def test_texto_cualquiera(self):
        self.assertEqual(len(refinar.validar("arregla el login")), 6)


class Gancho(Base):
    def entrada(self, tarea="arreglar el login con espacios", **extra):
        datos = {"command_args": tarea, "cwd": self.carpeta("proyecto"),
                 "session_id": "s1", "transcript_path": ""}
        datos.update(extra)
        return datos

    def test_salida_json_con_decision_block(self):
        r = self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_OUTPUT=TAREA_VALIDA)
        salida = salida_json(self, r)
        self.assertEqual(salida["decision"], "block")
        self.assertTrue(salida["reason"].startswith("## Tarea"), salida["reason"])
        self.assertEqual(leer(self.clip), TAREA_VALIDA)
        self.assertEqual(len(self.llamadas()), 1)

    def test_quita_texto_antes_y_cercas_de_codigo(self):
        r = self.correr(HOOK_REFINAR, self.entrada(),
                        REFINAR_MOCK_OUTPUT="Aquí va:\n```markdown\n" + TAREA_VALIDA + "\n```\n")
        self.assertEqual(salida_json(self, r)["reason"], TAREA_VALIDA)

    def test_argumentos_vacios(self):
        for vacio in ("", "   \n "):
            with self.subTest(args=repr(vacio)):
                r = self.correr(HOOK_REFINAR, self.entrada(vacio), REFINAR_MOCK_OUTPUT=TAREA_VALIDA)
                salida = salida_json(self, r)
                self.assertEqual(salida["decision"], "block")
                self.assertIn("Uso: /parche:refinar", salida["reason"])
        self.assertEqual(self.llamadas(), [])

    def test_reintenta_cuando_falta_la_verificacion(self):
        sin_verificacion = "\n".join(l for l in TAREA_VALIDA.splitlines()
                                     if not l.startswith("Verificación"))
        r = self.correr(HOOK_REFINAR, self.entrada(),
                        REFINAR_MOCK_OUTPUT=sin_verificacion + SIGUIENTE + TAREA_VALIDA)
        salida = salida_json(self, r)
        self.assertEqual(salida["reason"], TAREA_VALIDA)
        llamadas = self.llamadas()
        self.assertEqual(len(llamadas), 2)
        self.assertIn("le faltó", llamadas[1])
        self.assertIn("Verificación:", llamadas[1].split("le faltó")[1])

    def test_si_vuelve_a_fallar_la_muestra_con_aviso(self):
        sin_verificacion = "\n".join(l for l in TAREA_VALIDA.splitlines()
                                     if not l.startswith("Verificación"))
        r = self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_OUTPUT=sin_verificacion)
        salida = salida_json(self, r)
        self.assertEqual(len(self.llamadas()), 2)
        self.assertTrue(salida["reason"].startswith("⚠"), salida["reason"])
        self.assertIn("Verificación", salida["reason"].splitlines()[0])
        self.assertTrue(salida["reason"].endswith(sin_verificacion))
        self.assertEqual(leer(self.clip), sin_verificacion)

    def test_timeout_del_modelo(self):
        inicio = time.monotonic()
        r = self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_OUTPUT=TAREA_VALIDA,
                        REFINAR_MOCK_DELAY=5, REFINAR_TIMEOUT=1)
        salida = salida_json(self, r)
        self.assertLess(time.monotonic() - inicio, 4)
        self.assertEqual(salida["decision"], "block")
        self.assertIn("tardó más de 1 s", salida["reason"])
        self.assertFalse(salida["reason"].startswith("## Tarea"))
        self.assertFalse(os.path.exists(self.clip))

    def test_falla_del_modelo(self):
        r = self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_OUTPUT="", REFINAR_MOCK_EXIT=1)
        salida = salida_json(self, r)
        self.assertEqual(salida["decision"], "block")
        self.assertIn("El refinador falló", salida["reason"])

    def test_la_llamada_al_modelo_va_marcada_como_anidada(self):
        self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_OUTPUT=TAREA_VALIDA)
        self.assertTrue(self.llamadas()[0].startswith(" nested=1\n"))

    def test_en_sesion_anidada_no_hace_nada(self):
        for gancho in (HOOK_REFINAR, HOOK_INICIO):
            with self.subTest(gancho=os.path.basename(gancho)):
                r = self.correr(gancho, self.entrada(), REFINAR_NESTED=1, REFINAR_MOCK_OUTPUT=TAREA_VALIDA)
                self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertEqual(self.llamadas(), [])

    def test_sin_portapapeles_sigue_sin_error(self):
        r = self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_OUTPUT=TAREA_VALIDA,
                        REFINAR_PORTAPAPELES="")
        salida = salida_json(self, r)
        self.assertTrue(salida["reason"].startswith("## Tarea"))
        self.assertIn("No se pudo copiar", salida["reason"])

    def test_insumo_con_comandos_reales_y_ultimos_mensajes(self):
        proyecto = self.carpeta("proyecto")
        with open(os.path.join(proyecto, "package.json"), "w") as f:
            json.dump({"scripts": {"test": "vitest run", "lint": "eslint ."}}, f)
        open(os.path.join(proyecto, "pnpm-lock.yaml"), "w").close()
        with open(os.path.join(proyecto, "Makefile"), "w") as f:
            f.write(".PHONY: check\ncheck:\n\tnpm test\nVAR := 1\n")
        ruta = transcript(os.path.join(self.tmp, "t.jsonl"),
                          [("usuario", f"mensaje {i}") if i % 2 else ("asistente", f"mensaje {i}")
                           for i in range(1, 9)] + [("herramienta", "resultado de herramienta")])
        self.correr(HOOK_REFINAR, self.entrada(cwd=proyecto, transcript_path=ruta),
                    REFINAR_MOCK_OUTPUT=TAREA_VALIDA)
        insumo = self.llamadas()[0]
        self.assertIn("arreglar el login con espacios", insumo)
        self.assertIn("pnpm run test", insumo)
        self.assertIn("pnpm run lint", insumo)
        self.assertIn("make check", insumo)
        self.assertNotIn("make VAR", insumo)
        self.assertNotIn("mensaje 2\n", insumo)
        for i in range(3, 9):
            self.assertIn(f"mensaje {i}", insumo)
        self.assertNotIn("resultado de herramienta", insumo)

    def test_insumo_con_scripts_ejecutables_y_unittest(self):
        proyecto = self.carpeta("proyecto")
        os.makedirs(os.path.join(proyecto, "tests"))
        correr = os.path.join(proyecto, "tests", "correr")
        with open(correr, "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(correr, 0o755)
        open(os.path.join(proyecto, "tests", "test_algo.py"), "w").close()
        open(os.path.join(proyecto, "tests", "datos.txt"), "w").close()
        self.correr(HOOK_REFINAR, self.entrada(cwd=proyecto), REFINAR_MOCK_OUTPUT=TAREA_VALIDA)
        insumo = self.llamadas()[0]
        self.assertIn("tests/correr", insumo)
        self.assertIn("python3 -m unittest discover -s tests", insumo)
        self.assertNotIn("tests/datos.txt", insumo)
        self.assertNotIn("tests/test_algo.py", insumo)


class RespaldoDeModelo(Base):
    """Si Fable no responde (por ejemplo, se acabó su cupo), escribe el siguiente modelo."""

    def entrada(self):
        return {"command_args": "arreglar el login con espacios", "cwd": self.carpeta("proyecto"),
                "session_id": "s1", "transcript_path": ""}

    def modelos_llamados(self):
        return [l.split("\n")[1] for l in self.llamadas()]

    def test_por_defecto_usa_fable_y_nada_mas(self):
        r = self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_OUTPUT=TAREA_VALIDA)
        self.assertEqual(salida_json(self, r)["reason"], TAREA_VALIDA)
        self.assertEqual(self.modelos_llamados(), ["modelo=fable"])

    def test_sin_cupo_de_fable_lo_escribe_opus(self):
        r = self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_OUTPUT=TAREA_VALIDA,
                        REFINAR_MOCK_FALLAN="fable")
        salida = salida_json(self, r)
        self.assertEqual(self.modelos_llamados(), ["modelo=fable", "modelo=opus"])
        self.assertTrue(salida["reason"].startswith(TAREA_VALIDA), salida["reason"])
        self.assertIn("Lo escribió opus", salida["reason"])
        self.assertIn("hit your fable limit", salida["reason"])
        self.assertEqual(leer(self.clip), TAREA_VALIDA)

    def test_la_correccion_la_hace_el_modelo_que_respondio(self):
        sin_verificacion = "\n".join(l for l in TAREA_VALIDA.splitlines()
                                     if not l.startswith("Verificación"))
        r = self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_FALLAN="fable",
                        REFINAR_MOCK_OUTPUT=sin_verificacion + SIGUIENTE + TAREA_VALIDA)
        salida = salida_json(self, r)
        self.assertEqual(self.modelos_llamados(), ["modelo=fable", "modelo=opus", "modelo=opus"])
        self.assertTrue(salida["reason"].startswith(TAREA_VALIDA), salida["reason"])

    def test_si_todos_fallan_dice_por_que(self):
        r = self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_OUTPUT=TAREA_VALIDA,
                        REFINAR_MOCK_FALLAN="fable,opus")
        salida = salida_json(self, r)
        self.assertTrue(salida["reason"].startswith("El refinador falló"), salida["reason"])
        self.assertIn("fable: You've hit your fable limit", salida["reason"])
        self.assertIn("opus: You've hit your opus limit", salida["reason"])
        self.assertFalse(os.path.exists(self.clip))

    def test_refinar_modelo_cambia_la_lista(self):
        r = self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_OUTPUT=TAREA_VALIDA,
                        REFINAR_MOCK_FALLAN="sonnet", REFINAR_MODELO="sonnet, haiku")
        self.assertIn("Lo escribió haiku", salida_json(self, r)["reason"])
        self.assertEqual(self.modelos_llamados(), ["modelo=sonnet", "modelo=haiku"])

    def test_un_solo_modelo_no_tiene_respaldo(self):
        r = self.correr(HOOK_REFINAR, self.entrada(), REFINAR_MOCK_OUTPUT=TAREA_VALIDA,
                        REFINAR_MOCK_FALLAN="sonnet", REFINAR_MODELO="sonnet")
        self.assertIn("El refinador falló", salida_json(self, r)["reason"])
        self.assertEqual(self.modelos_llamados(), ["modelo=sonnet"])


if __name__ == "__main__":
    unittest.main()
