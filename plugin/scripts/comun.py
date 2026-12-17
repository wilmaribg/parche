"""Piezas comunes de los ganchos de /refinar y de verificación."""
import json
import os
import re
import sys

# El aviso de pegado que Claude Code deja en el transcript alrededor de un texto pegado.
_PEGADO_INICIO = re.compile(r"^\s*<pasted_content[^>]*>\s*")
_PEGADO_FIN = re.compile(r"\s*</pasted_content[^>]*>\s*$")


def anidada():
    """La sesión la abrió /refinar para llamar al modelo: los ganchos no hacen nada."""
    return bool(os.environ.get("REFINAR_NESTED"))


def leer_entrada():
    try:
        return json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return {}


def responder(objeto):
    sys.stdout.write(json.dumps(objeto, ensure_ascii=False) + "\n")


def sin_pegado(texto):
    """Quita las marcas de texto pegado que rodean un mensaje."""
    return _PEGADO_FIN.sub("", _PEGADO_INICIO.sub("", texto or "")).strip()


def _texto(contenido):
    if isinstance(contenido, str):
        return contenido
    if isinstance(contenido, list):
        partes = [b.get("text", "") for b in contenido
                  if isinstance(b, dict) and b.get("type") == "text"]
        return "\n".join(partes) if partes else None
    return None


def mensajes(ruta, filtro=None):
    """Mensajes de texto del transcript, en orden: (rol, texto, id).

    Deja fuera los resultados de herramientas, los mensajes internos y los de subagentes.
    `filtro`, si se da, es un texto que la línea cruda debe contener (para no leer de más).
    """
    if not ruta or not os.path.isfile(ruta):
        return []
    salida = []
    with open(ruta, encoding="utf-8", errors="replace") as f:
        for linea in f:
            if filtro and filtro not in linea:
                continue
            try:
                fila = json.loads(linea)
            except ValueError:
                continue
            tipo = fila.get("type")
            if tipo not in ("user", "assistant") or fila.get("isMeta") or fila.get("isSidechain"):
                continue
            texto = _texto((fila.get("message") or {}).get("content"))
            if not texto or not texto.strip():
                continue
            rol = "usuario" if tipo == "user" else "asistente"
            salida.append((rol, texto, fila.get("uuid") or ""))
    return salida


def recortar(texto, maximo):
    texto = (texto or "").strip()
    return texto if len(texto) <= maximo else texto[:maximo].rstrip() + " […]"


def carpeta_estado():
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(
        os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "parche")
    return base
