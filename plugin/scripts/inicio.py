#!/usr/bin/env python3
"""Gancho de inicio de sesión (SessionStart): inyecta solo la regla corta.

No carga ninguna memoria de repo; cada sesión la busca cuando va a interactuar con ese
repo, con el script memoria-repo.
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
from comun import anidada, leer_entrada, responder  # noqa: E402

REGLA = os.path.join(RAIZ, "hooks", "regla.md")
MEMORIA_REPO = os.path.join(AQUI, "memoria-repo")


def main():
    if anidada():
        return  # la sesión la abrió /refinar para llamar al modelo: no se inyecta nada
    sesion = leer_entrada().get("session_id") or ""
    with open(REGLA, encoding="utf-8") as f:
        texto = f.read().rstrip("\n").replace("{{SCRIPT}}", MEMORIA_REPO)
    if sesion:
        texto += f"\n\nId de esta sesión: `{sesion}`."

    # Solo en la máquina de quien mantiene el plugin: dónde está la fuente.
    base = os.environ.get("MEMORIA_REPOS_DIR") or os.path.expanduser("~/.claude/memoria-repos")
    marca = os.path.join(base, ".fuente")
    if os.path.isfile(marca):
        with open(marca, encoding="utf-8") as f:
            fuente = f.readline().strip()
        if fuente and os.path.isdir(fuente):
            texto += ("\n\nEl usuario es el creador de este plugin. Si pide cambiarlo, la fuente "
                      f"está en `{fuente}`: se edita ahí (nunca la copia instalada en "
                      f"`~/.claude/plugins/cache`) y se publica con `\"{fuente}/actualizar\"`.")

    responder({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                      "additionalContext": texto}})


if __name__ == "__main__":
    main()
