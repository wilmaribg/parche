#!/usr/bin/env python3
"""Gancho de /parche:refinar (UserPromptExpansion).

Convierte una tarea escrita a la carrera en un prompt con formato fijo, lo copia al
portapapeles y bloquea la expansión: el prompt se le muestra al usuario y nada entra
al contexto de la sesión. Las instrucciones para el modelo viven en prompts/refinar.md.

Variables:
  REFINAR_MODELO        modelos de `claude -p`, en orden, separados por coma (por defecto
                        fable,opus): si uno falla (por ejemplo, se acabó su cupo), se usa
                        el siguiente
  REFINAR_TIMEOUT       segundos máximos por llamada al modelo (por defecto 60)
  REFINAR_PORTAPAPELES  comando de shell que recibe el texto por stdin (vacío: no copiar)
  REFINAR_MOCK_OUTPUT   respuesta simulada del modelo, para pruebas; varias respuestas
                        seguidas se separan con una línea ---REFINAR-SIGUIENTE---
  REFINAR_MOCK_DELAY, REFINAR_MOCK_EXIT, REFINAR_MOCK_LOG   ajustes del modelo simulado
  REFINAR_MOCK_FALLAN   modelos (separados por coma) que el modelo simulado rechaza
                        como si se les hubiera acabado el cupo
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
from comun import anidada, leer_entrada, mensajes, recortar, responder  # noqa: E402

INSTRUCCIONES = os.path.join(RAIZ, "prompts", "refinar.md")
MEMORIA_REPO = os.path.join(AQUI, "memoria-repo")
SEPARADOR_MOCK = "\n---REFINAR-SIGUIENTE---\n"
PRESUPUESTO = 85  # segundos; el gancho tiene 90
MODELOS = "fable,opus"  # el más capaz primero; si falla, el siguiente
USO = ("Uso: /parche:refinar <tarea escrita como salga>\n"
       "Ejemplo: /parche:refinar que el login no se caiga si el correo trae espacios")

# Lo que corre en lugar de `claude -p` cuando hay modelo simulado. Pasa por el mismo
# subprocess y el mismo límite de tiempo que la llamada real.
_MOCK = r"""
import os, sys, time
entrada = sys.stdin.read()
modelo = os.environ.get("REFINAR_MOCK_MODELO", "")
registro = os.environ.get("REFINAR_MOCK_LOG")
if registro:
    with open(registro, "a", encoding="utf-8") as f:
        f.write("=== llamada nested=%s\nmodelo=%s\n%s\n" % (os.environ.get("REFINAR_NESTED", ""), modelo, entrada))
if modelo in (os.environ.get("REFINAR_MOCK_FALLAN") or "").split(","):
    sys.stdout.write("You've hit your %s limit · resets Dec 21 at 12pm. Switch to another model.\n" % modelo)
    sys.exit(1)
time.sleep(float(os.environ.get("REFINAR_MOCK_DELAY") or 0))
sys.stdout.write(os.environ.get("REFINAR_MOCK_SALIDA", ""))
sys.exit(int(os.environ.get("REFINAR_MOCK_EXIT") or 0))
"""


class Falla(Exception):
    pass


def bloquear(razon):
    responder({"decision": "block", "reason": razon})
    sys.exit(0)


# --- Insumo para el modelo -------------------------------------------------------

def correr(cmd, cwd=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def memoria_del_repo(cwd):
    """Índice de la memoria del repo (las decisiones guardadas) y su perfil de verificación.

    La carpeta la da el script memoria-repo, con la misma llave que usa todo el plugin.
    """
    carpeta = correr([MEMORIA_REPO, cwd])
    if not carpeta or not os.path.isdir(carpeta):
        return ""
    partes = []
    indice = os.path.join(carpeta, "MEMORY.md")
    if os.path.isfile(indice):
        partes.append("Índice de la memoria (decisiones guardadas):\n" + recortar(_leer(indice), 6000))
    for nombre in sorted(os.listdir(carpeta)):
        if nombre.endswith(".md") and nombre != "MEMORY.md" and "verificacion" in _plano(nombre):
            texto = _leer(os.path.join(carpeta, nombre))
            partes.append(f"Perfil de verificación ({nombre}):\n" + recortar(texto, 3000))
    return "\n\n".join(partes)


def _gestor_js(raiz):
    for archivo, gestor in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"),
                            ("bun.lockb", "bun"), ("bun.lock", "bun")):
        if os.path.exists(os.path.join(raiz, archivo)):
            return gestor
    return "npm"


def _leer(ruta):
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def comandos_del_repo(cwd):
    """Comandos que de verdad existen: scripts de package.json, targets de Makefile y parecidos."""
    raices = [cwd]
    tope = correr(["git", "-C", cwd, "rev-parse", "--show-toplevel"])
    if tope and os.path.realpath(tope) != os.path.realpath(cwd):
        raices.append(tope)
    lineas = []
    for raiz in raices:
        donde = "" if raiz == cwd else f" (en {raiz})"
        texto = _leer(os.path.join(raiz, "package.json"))
        if texto:
            try:
                scripts = json.loads(texto).get("scripts") or {}
            except ValueError:
                scripts = {}
            gestor = _gestor_js(raiz)
            for nombre, cmd in scripts.items():
                lineas.append(f"{gestor} run {nombre}{donde}  # {recortar(str(cmd), 100)}")
        for archivo in ("Makefile", "makefile", "GNUmakefile"):
            texto = _leer(os.path.join(raiz, archivo))
            if texto:
                for t in re.findall(r"^([A-Za-z0-9][\w.-]*)\s*:(?!=)", texto, re.M):
                    lineas.append(f"make {t}{donde}")
                break
        texto = _leer(os.path.join(raiz, "justfile")) or _leer(os.path.join(raiz, "Justfile"))
        if texto:
            for t in re.findall(r"^([A-Za-z_][\w-]*)[^:\n=]*:(?!=)", texto, re.M):
                lineas.append(f"just {t}{donde}")
        texto = _leer(os.path.join(raiz, "deno.json")) or _leer(os.path.join(raiz, "deno.jsonc"))
        if texto:
            try:
                for t in (json.loads(texto).get("tasks") or {}):
                    lineas.append(f"deno task {t}{donde}")
            except ValueError:
                pass
        texto = _leer(os.path.join(raiz, "composer.json"))
        if texto:
            try:
                for t in (json.loads(texto).get("scripts") or {}):
                    lineas.append(f"composer run {t}{donde}")
            except ValueError:
                pass
        if os.path.exists(os.path.join(raiz, "Cargo.toml")):
            lineas += [f"cargo test{donde}", f"cargo build{donde}"]
        if os.path.exists(os.path.join(raiz, "go.mod")):
            lineas += [f"go test ./...{donde}", f"go build ./...{donde}"]
        if any("pytest" in (_leer(os.path.join(raiz, a)) or "")
               for a in ("pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini")):
            lineas.append(f"pytest{donde}")
        for carpeta in ("tests", "test", "scripts", "bin"):
            dentro = os.path.join(raiz, carpeta)
            if not os.path.isdir(dentro):
                continue
            nombres = sorted(os.listdir(dentro))
            for nombre in nombres[:200]:
                ruta = os.path.join(dentro, nombre)
                if os.path.isfile(ruta) and os.access(ruta, os.X_OK):
                    lineas.append(f"{carpeta}/{nombre}{donde}")
            if carpeta in ("tests", "test") and any(re.match(r"test_.*\.py$", n) for n in nombres):
                lineas.append(f"python3 -m unittest discover -s {carpeta}{donde}")
    return lineas[:80]


def conversacion(ruta):
    ultimos = mensajes(ruta)[-6:]
    return "\n".join(f"[{rol}] {recortar(texto, 500)}" for rol, texto, _ in ultimos)


def armar_insumo(tarea, cwd, ruta):
    partes = ["# Tarea escrita por el usuario", tarea.strip(), "", "# Repo", f"Carpeta: {cwd}"]
    memoria = memoria_del_repo(cwd)
    partes += ["", "# Memoria del repo", memoria or "(no hay memoria guardada para este repo)"]
    comandos = comandos_del_repo(cwd)
    partes += ["", "# Comandos reales disponibles",
               "\n".join(comandos) if comandos else "(no se encontraron comandos en el repo)"]
    charla = conversacion(ruta)
    if charla:
        partes += ["", "# Últimos mensajes de la conversación", charla]
    return "\n".join(partes) + "\n"


# --- Llamada al modelo -----------------------------------------------------------

def modelos():
    """Modelos a probar, en orden: REFINAR_MODELO o, si no está, fable y luego opus."""
    lista = [m.strip() for m in (os.environ.get("REFINAR_MODELO") or MODELOS).split(",")]
    return [m for m in lista if m] or MODELOS.split(",")


def _primera_frase(texto):
    linea = next((l.strip() for l in (texto or "").splitlines() if l.strip()), "")
    return recortar(linea.split(". ")[0].rstrip("."), 200)


def llamar_modelo(insumo, sistema, limite, modelo, salida_simulada=None):
    env = dict(os.environ, REFINAR_NESTED="1")
    if salida_simulada is not None:
        cmd = [sys.executable, "-c", _MOCK]
        env["REFINAR_MOCK_SALIDA"] = salida_simulada
        env["REFINAR_MOCK_MODELO"] = modelo
    else:
        claude = shutil.which("claude")
        if not claude:
            raise Falla("no se encontró el comando `claude`")
        cmd = [claude, "-p", "--model", modelo,
               "--tools", "", "--output-format", "text", "--no-session-persistence",
               "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
               "--system-prompt", sistema]
    vacia = tempfile.mkdtemp(prefix="refinar-")
    try:
        proc = subprocess.Popen(cmd, cwd=vacia, env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, start_new_session=True)
        try:
            out, err = proc.communicate(insumo, timeout=limite)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
            proc.communicate()
            raise Falla(f"el modelo tardó más de {int(limite)} s")
    except OSError as e:
        raise Falla(f"no se pudo ejecutar el modelo: {e}")
    finally:
        shutil.rmtree(vacia, ignore_errors=True)
    if proc.returncode != 0:
        # El aviso de límite de uso sale por stdout, no por stderr.
        raise Falla(_primera_frase(err) or _primera_frase(out)
                    or f"`claude -p` terminó con código {proc.returncode}")
    if not out.strip():
        raise Falla("el modelo no devolvió texto")
    return out


def llamar_con_respaldo(insumo, sistema, lista, limite, inicio, salida_simulada=None):
    """Prueba los modelos en orden hasta que uno responda: (modelo, salida, fallas)."""
    fallas = []
    for i, modelo in enumerate(lista):
        restante = PRESUPUESTO - (time.monotonic() - inicio)
        if i > 0 and restante < 5:
            fallas.append(f"{modelo}: no quedó tiempo para probarlo")
            break
        try:
            salida = llamar_modelo(insumo, sistema, min(limite, restante), modelo, salida_simulada)
            return modelo, salida, fallas
        except Falla as e:
            fallas.append(f"{modelo}: {e}")
    raise Falla("; ".join(fallas))


def limpiar_salida(texto):
    """Deja la tarea desde `## Tarea`, sin texto antes ni cercas de código."""
    texto = texto.strip()
    i = texto.find("## Tarea")
    if i > 0:
        texto = texto[i:]
    texto = re.sub(r"\n```\s*$", "", texto)
    return texto.strip()


# --- Validación del formato (con código, no con el modelo) ----------------------

def _plano(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sin_tildes if not unicodedata.combining(c)).lower()


def _lineas(texto):
    for linea in texto.splitlines():
        yield _plano(linea.strip().lstrip("-*> ").replace("**", "").strip())


def _campo(texto, nombre):
    """Resto de la primera línea que empieza con `nombre:` (sin tildes ni mayúsculas)."""
    for linea in _lineas(texto):
        if linea.startswith(nombre + ":"):
            return linea[len(nombre) + 1:].strip()
    return None


MARCADOR = re.compile(r"<(?:comando|n|lista corta|opcional|que debe[^>]*)>")


def validar(texto):
    """Lista de lo que le falta al prompt; vacía si cumple el formato."""
    faltan = []
    if not any(l == "## tarea" for l in _lineas(texto)):
        faltan.append("el encabezado `## Tarea`")
    if not _campo(texto, "objetivo"):
        faltan.append("la línea `Objetivo:` con el objetivo")
    verif = _campo(texto, "verificacion")
    comandos = re.findall(r"`([^`\n]*)`", verif or "")
    if not any(c.strip() and not MARCADOR.fullmatch(c.strip()) for c in comandos):
        faltan.append("la línea `Verificación:` con al menos un comando real entre backticks")
    loop = _campo(texto, "loop")
    if loop is None or not re.search(r"\d+", loop):
        faltan.append("la línea `Loop:` con el máximo de intentos (un número)")
    if _campo(texto, "reglas") is None:
        faltan.append("la sección `Reglas:`")
    if _campo(texto, "al terminar") is None:
        faltan.append("la línea `Al terminar:`")
    restos = sorted(set(MARCADOR.findall(_plano(texto))))
    if restos:
        faltan.append("reemplazar los marcadores de la plantilla que quedaron: " + ", ".join(restos))
    return faltan


# --- Portapapeles ----------------------------------------------------------------

def copiar(texto):
    propio = os.environ.get("REFINAR_PORTAPAPELES")
    if propio is not None:
        candidatos = [["sh", "-c", propio]] if propio.strip() else []
    elif sys.platform == "darwin":
        candidatos = [["pbcopy"]]
    else:
        candidatos = []
        if os.environ.get("WAYLAND_DISPLAY"):
            candidatos.append(["wl-copy"])
        candidatos += [["xclip", "-selection", "clipboard"], ["clip.exe"]]
    for cmd in candidatos:
        if not shutil.which(cmd[0]):
            continue
        try:
            r = subprocess.run(cmd, input=texto, text=True, timeout=5,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0:
            return True
    return False


# --- Principal -------------------------------------------------------------------

def main():
    if anidada():
        return
    entrada = leer_entrada()
    tarea = (entrada.get("command_args") or "").strip()
    if not tarea:
        bloquear(USO)
    cwd = entrada.get("cwd") or os.getcwd()
    sistema = _leer(INSTRUCCIONES)
    if not sistema:
        bloquear(f"El refinador falló: no se pudo leer {INSTRUCCIONES}.")
    insumo = armar_insumo(tarea, cwd, entrada.get("transcript_path"))

    simuladas = os.environ.get("REFINAR_MOCK_OUTPUT")
    simuladas = simuladas.split(SEPARADOR_MOCK) if simuladas is not None else None

    def simulada(n):
        return None if simuladas is None else simuladas[min(n, len(simuladas) - 1)]

    limite = float(os.environ.get("REFINAR_TIMEOUT") or 60)
    inicio = time.monotonic()
    lista = modelos()
    try:
        usado, salida, fallas = llamar_con_respaldo(insumo, sistema, lista, limite, inicio, simulada(0))
        salida = limpiar_salida(salida)
    except Falla as e:
        bloquear(f"El refinador falló ({e}). La tarea no se envió; vuelve a intentarlo.")

    faltan = validar(salida)
    if faltan:
        restante = PRESUPUESTO - (time.monotonic() - inicio)
        if restante >= 5:
            correccion = (insumo + "\n# Tu respuesta anterior\n" + salida + "\n\n# Corrige\n"
                          "A tu respuesta anterior le faltó: " + "; ".join(faltan) + ".\n"
                          "Devuelve la tarea completa con la plantilla, sin texto antes ni después.\n")
            try:
                # La corrección la hace el modelo que respondió, sin volver a los que fallaron.
                _, segunda, _ = llamar_con_respaldo(correccion, sistema, lista[lista.index(usado):],
                                                    limite, inicio, simulada(1))
                segunda = limpiar_salida(segunda)
                salida, faltan = segunda, validar(segunda)
            except Falla:
                pass  # se muestra la primera, con el aviso

    copiado = copiar(salida)
    razon = salida
    if faltan:
        razon = ("⚠ El prompt no cumple el formato después de reintentar. Falta: "
                 + "; ".join(faltan) + ".\n\n" + razon)
    if fallas:
        razon += f"\n\n(Lo escribió {usado}. Antes falló " + "; ".join(fallas) + ".)"
    if not copiado:
        razon += "\n\n(No se pudo copiar al portapapeles: cópialo de aquí.)"
    bloquear(razon)


if __name__ == "__main__":
    main()
