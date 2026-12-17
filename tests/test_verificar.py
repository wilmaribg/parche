"""Pruebas del gancho de Stop que obliga a cumplir el loop de verificación."""
import json
import os
import unittest

from ayuda import Base, HOOK_VERIFICAR, leer, transcript


def tarea(comando, maximo=3, verificacion=None):
    linea = verificacion if verificacion is not None else f"`{comando}` debe pasar."
    return (f"## Tarea\nObjetivo: algo.\nVerificación: {linea}\n"
            f"Loop: implementa → corre la verificación → lee el error → corrige. "
            f"Máximo {maximo} intentos; si no pasa, detente y explica por qué.\n"
            "Reglas:\n- No modifiques tests.\nAl terminar: qué cambiaste.")


class Verificar(Base):
    def setUp(self):
        super().setUp()
        self.proyecto = self.carpeta("proyecto")
        self.marca = os.path.join(self.tmp, "corrio.txt")
        self.ruta = os.path.join(self.tmp, "t.jsonl")

    def con_marca(self, comando):
        """El comando deja una línea en un archivo cada vez que corre."""
        return f"echo x >> '{self.marca}'; {comando}"

    def veces(self):
        return len(leer(self.marca).splitlines()) if os.path.exists(self.marca) else 0

    def stop(self, mensajes, sesion="s1", **extra):
        transcript(self.ruta, mensajes)
        datos = {"session_id": sesion, "transcript_path": self.ruta, "cwd": self.proyecto,
                 "hook_event_name": "Stop", "stop_hook_active": False}
        datos.update(extra)
        r = self.correr(HOOK_VERIFICAR, datos)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def estado(self, sesion="s1"):
        return json.loads(leer(os.path.join(self.datos, "verificacion", sesion + ".json")))

    def test_verificacion_que_pasa_deja_terminar(self):
        salida = self.stop([("usuario", tarea("true")), ("asistente", "Listo.")])
        self.assertNotEqual((salida or {}).get("decision"), "block")
        self.assertEqual(self.estado()["estado"], "verificada")

    def test_verificacion_que_falla_bloquea_y_suma_un_intento(self):
        salida = self.stop([("usuario", tarea("echo boom-del-test >&2; false")), ("asistente", "Listo.")])
        self.assertEqual(salida["decision"], "block")
        self.assertIn("intento 1 de 3", salida["reason"])
        self.assertIn("boom-del-test", salida["reason"])
        self.assertEqual(self.estado()["intentos"], 1)

    def test_al_llegar_al_maximo_deja_terminar(self):
        mensajes = [("usuario", tarea("false", maximo=2)), ("asistente", "Listo.")]
        self.assertEqual(self.stop(mensajes)["decision"], "block")
        salida = self.stop(mensajes)
        self.assertNotEqual(salida.get("decision"), "block")
        self.assertIn("Se agotaron los 2 intentos", salida["systemMessage"])
        self.assertEqual(self.estado()["estado"], "agotada")

    def test_maximo_por_defecto_es_5(self):
        texto = tarea("false").replace("Máximo 3 intentos", "hasta que pase")
        mensajes = [("usuario", texto), ("asistente", "Listo.")]
        for i in range(4):
            self.assertEqual(self.stop(mensajes)["decision"], "block")
        self.assertNotEqual(self.stop(mensajes).get("decision"), "block")

    def test_sin_tarea_no_hace_nada(self):
        salida = self.stop([("usuario", "arregla el login\nVerificación: `false`"),
                            ("asistente", "Listo.")])
        self.assertIsNone(salida)
        self.assertFalse(os.path.exists(os.path.join(self.datos, "verificacion")))

    def test_pregunta_deja_terminar_sin_correr_el_comando(self):
        salida = self.stop([("usuario", tarea(self.con_marca("false"))),
                            ("asistente", "PREGUNTA: ¿cambio la API?")])
        self.assertIsNone(salida)
        self.assertEqual(self.veces(), 0)

    def test_pregunta_por_el_campo_del_gancho(self):
        salida = self.stop([("usuario", tarea(self.con_marca("false"))), ("asistente", "otra cosa")],
                           last_assistant_message="PREGUNTA: ¿sigo?")
        self.assertIsNone(salida)
        self.assertEqual(self.veces(), 0)

    def test_tarea_ya_verificada_no_vuelve_a_correr(self):
        mensajes = [("usuario", tarea(self.con_marca("true"))), ("asistente", "Listo.")]
        self.stop(mensajes)
        self.assertEqual(self.veces(), 1)
        mensajes += [("usuario", "gracias"), ("asistente", "De nada.")]
        self.assertIsNone(self.stop(mensajes))
        self.assertEqual(self.veces(), 1)

    def test_tarea_nueva_reinicia_el_contador(self):
        primera = [("usuario", tarea("false", maximo=3)), ("asistente", "Listo.")]
        self.stop(primera)
        self.stop(primera)
        self.assertEqual(self.estado()["intentos"], 2)
        segunda = primera + [("usuario", tarea("false", maximo=3).replace("algo", "otra cosa")),
                             ("asistente", "Listo.")]
        salida = self.stop(segunda)
        self.assertIn("intento 1 de 3", salida["reason"])
        self.assertEqual(self.estado()["intentos"], 1)

    def test_verificacion_ninguna_no_hace_nada(self):
        salida = self.stop([("usuario", tarea("", verificacion="ninguna")), ("asistente", "Listo.")])
        self.assertIsNone(salida)

    def test_lineas_con_sangria_se_ignoran(self):
        texto = ("## Tarea\nObjetivo: agregar un comando con esta plantilla:\n"
                 "   Verificación: `false` debe pasar.\n   Loop: Máximo 9 intentos.\n"
                 "Verificación: `true` debe pasar.\nLoop: Máximo 2 intentos.\nReglas:\nAl terminar: x")
        salida = self.stop([("usuario", texto), ("asistente", "Listo.")])
        self.assertNotEqual((salida or {}).get("decision"), "block")
        self.assertEqual(self.estado()["estado"], "verificada")

    def test_verificacion_en_negrita_o_con_vineta(self):
        for prefijo in ("**Verificación:**", "- Verificación:"):
            with self.subTest(prefijo=prefijo):
                texto = tarea("false").replace("Verificación:", prefijo)
                salida = self.stop([("usuario", texto), ("asistente", "Listo.")], sesion=prefijo[:2])
                self.assertEqual(salida["decision"], "block")

    def test_marcador_de_la_plantilla_no_se_corre(self):
        salida = self.stop([("usuario", tarea("<comando>")), ("asistente", "Listo.")])
        self.assertIsNone(salida)

    def test_tarea_pegada_con_marcas_de_pegado(self):
        texto = '\n\n<pasted_content id="ab12">\n' + tarea("false") + '\n</pasted_content id="ab12">'
        salida = self.stop([("usuario", texto), ("asistente", "Listo.")])
        self.assertEqual(salida["decision"], "block")

    def test_contador_por_sesion(self):
        mensajes = [("usuario", tarea("false")), ("asistente", "Listo.")]
        self.stop(mensajes, sesion="a")
        self.stop(mensajes, sesion="b")
        self.assertEqual(self.estado("a")["intentos"], 1)
        self.assertEqual(self.estado("b")["intentos"], 1)

    def test_corre_en_la_carpeta_de_la_sesion(self):
        open(os.path.join(self.proyecto, "solo-aqui.txt"), "w").close()
        salida = self.stop([("usuario", tarea("test -f solo-aqui.txt")), ("asistente", "Listo.")])
        self.assertNotEqual((salida or {}).get("decision"), "block")

    def test_en_sesion_anidada_no_hace_nada(self):
        transcript(self.ruta, [("usuario", tarea("false")), ("asistente", "Listo.")])
        r = self.correr(HOOK_VERIFICAR, {"session_id": "s1", "transcript_path": self.ruta,
                                         "cwd": self.proyecto}, REFINAR_NESTED=1)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
