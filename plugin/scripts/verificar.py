#!/usr/bin/env python3
"""Gancho de Stop: obliga a cumplir el loop de verificación de una tarea `## Tarea`.

Toma el último mensaje del usuario que empieza con `## Tarea`, corre el comando de su
línea `Verificación:` y, si falla y quedan intentos (línea `Loop:`, 5 por defecto),
no deja terminar. El contador va por sesión en un archivo de estado.

Variables:
  CLAUDE_PLUGIN_DATA   carpeta de datos del plugin (la pone Claude Code); ahí va el estado
  VERIFICAR_TIMEOUT    segundos máximos del comando de verificación (por defecto 570)
"""
import hashlib
import json
import os
import re
import signal
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from comun import anidada, carpeta_estado, leer_entrada, mensajes, responder, sin_pegado  # noqa: E402

MAXIMO_POR_DEFECTO = 5


def ultima_tarea(ruta):
    """(id, texto) del último mensaje del usuario que empieza con `## Tarea`."""
    for rol, texto, uid in reversed(mensajes(ruta, filtro="## Tarea")):
        limpio = sin_pegado(texto)
        if rol == "usuario" and limpio.startswith("## Tarea"):
            return uid or hashlib.sha1(limpio.encode()).hexdigest(), limpio
    return None


def ultimo_del_asistente(ruta):
    for rol, texto, _ in reversed(mensajes(ruta)):
        if rol == "asistente":
            return texto
    return ""


def linea(texto, nombre):
    """Resto de la primera línea sin sangría que empieza con `nombre:` (acepta negritas y viñeta).

    Las líneas con sangría se ignoran: son de una plantilla o un ejemplo dentro de la tarea.
    """
    patron = re.compile(r"^(?:[-*>] ?)?\**" + nombre + r"\s*:\**\s*(.*)$", re.I)
    for l in texto.splitlines():
        m = patron.match(l)
        if m:
            return m.group(1).strip()
    return None


def archivo_estado(sesion):
    seguro = re.sub(r"[^A-Za-z0-9._-]", "-", sesion or "sin-sesion")
    return os.path.join(carpeta_estado(), "verificacion", seguro + ".json")


def cargar(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def guardar(ruta, estado):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False)
    os.replace(tmp, ruta)


def correr(cmd, cwd, limite):
    try:
        proc = subprocess.Popen(["bash", "-c", cmd], cwd=cwd or None, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                errors="replace", start_new_session=True)
    except OSError as e:
        return False, f"no se pudo ejecutar: {e}"
    try:
        out, _ = proc.communicate(timeout=limite)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
        out, _ = proc.communicate()
        return False, (out or "") + f"\n[se cortó: pasó de {int(limite)} s]"
    return proc.returncode == 0, out or ""


def cola(texto, lineas=40, caracteres=4000):
    texto = "\n".join(texto.rstrip().splitlines()[-lineas:])
    return texto[-caracteres:]


def main():
    if anidada():
        return
    entrada = leer_entrada()
    ruta = entrada.get("transcript_path")
    tarea = ultima_tarea(ruta)
    if not tarea:
        return
    tarea_id, texto = tarea

    estado_ruta = archivo_estado(entrada.get("session_id"))
    estado = cargar(estado_ruta)
    if estado.get("tarea") != tarea_id:
        estado = {"tarea": tarea_id, "intentos": 0, "estado": "abierta"}
    if estado.get("estado") in ("verificada", "agotada"):
        return

    ultimo = entrada.get("last_assistant_message") or ultimo_del_asistente(ruta)
    if sin_pegado(ultimo).startswith("PREGUNTA:"):
        return

    verificacion = linea(texto, "Verificaci[oó]n")
    if verificacion is None or re.match(r"ninguna\b", verificacion, re.I):
        return
    m = re.search(r"`([^`\n]+)`", verificacion)
    if not m or not m.group(1).strip():
        return
    comando = m.group(1).strip()
    if re.fullmatch(r"<[^>]*>", comando):
        return
    loop = linea(texto, "Loop") or ""
    n = re.search(r"m[aá]ximo\s+(?:de\s+)?(\d+)", loop, re.I) or re.search(r"(\d+)", loop)
    maximo = int(n.group(1)) if n and int(n.group(1)) > 0 else MAXIMO_POR_DEFECTO

    limite = float(os.environ.get("VERIFICAR_TIMEOUT") or 570)
    paso, salida = correr(comando, entrada.get("cwd"), limite)
    if paso:
        estado["estado"] = "verificada"
        guardar(estado_ruta, estado)
        responder({"systemMessage": f"Verificación pasó: `{comando}`"})
        return

    estado["intentos"] = int(estado.get("intentos") or 0) + 1
    if estado["intentos"] < maximo:
        guardar(estado_ruta, estado)
        responder({"decision": "block", "reason": (
            f"La verificación no pasó (intento {estado['intentos']} de {maximo}): `{comando}`\n\n"
            f"Últimas líneas:\n```\n{cola(salida)}\n```\n\n"
            "Lee el error, corrige y vuelve a correr la verificación. "
            "Si necesitas preguntarme algo, empieza tu mensaje con `PREGUNTA:`.")})
        return
    estado["estado"] = "agotada"
    guardar(estado_ruta, estado)
    responder({"systemMessage": (
        f"Se agotaron los {maximo} intentos: `{comando}` sigue fallando.\n" + cola(salida, 15, 1500))})


if __name__ == "__main__":
    main()
