# Probar Parche en otro computador

Guía para instalarlo desde GitHub y comprobar cada función. Toma unos 15 minutos.

## Antes de empezar

- **Claude Code actualizado** (`claude update`). Se probó en la versión 2.1.332. `/parche:refinar` usa el gancho `UserPromptExpansion`, que no existe en versiones viejas.
- **macOS o Linux**, con `bash`, `git` y `python3` (`python3 --version`).
- **Acceso a Fable u Opus** en la cuenta de Claude: `/parche:refinar` escribe el prompt con Fable y, si Fable no responde (por ejemplo, porque se acabó su cupo), con Opus.

## 1. Instalar

```
claude plugin marketplace add wilmaribg/parche
claude plugin install parche@parche
```

También sirve dentro de Claude: `/plugin marketplace add wilmaribg/parche` y luego `/plugin install parche@parche`.

Las sesiones que ya estaban abiertas no lo cargan: abre una nueva. Para comprobar que quedó:

- `claude plugin list` muestra `parche`.
- En una sesión, al escribir `/parche:` aparece `refinar`.

## 2. Memoria por repo

1. Abre Claude dentro de un repo git que tenga remoto (llamémoslo repo A).
2. Dile una decisión del repo y pídele que la guarde. Por ejemplo: «En este repo los mensajes de commit van en español. Guárdalo en la memoria del repo».
3. Comprueba que se creó: `ls ~/.claude/memoria-repos/`. Debe aparecer una carpeta con la llave del repo (por ejemplo `github.com-org-repo-a`), con un `MEMORY.md` y un archivo por dato.
4. Abre otra sesión **en otra carpeta**, fuera del repo A, y pregúntale algo de ese repo: «En el repo /ruta/al/repo-a, ¿en qué idioma van los commits?».

**Esperado:** la segunda sesión corre el script de memoria, lee la carpeta del repo A y responde sin preguntarte.

## 3. `/parche:refinar`

1. En una sesión dentro de un repo con tests, escribe `/parche:refinar` y una tarea como te salga. Por ejemplo: `/parche:refinar que el login no se caiga si el correo trae espacios`.
2. **Esperado:** en unos 10 segundos aparece `UserPromptExpansion operation blocked by hook:` y debajo el prompt, que empieza con `## Tarea`. El mismo prompt queda en el portapapeles. Si lo escribió Opus, al final sale «(Lo escribió opus. Antes falló fable: …)»; esa nota no se copia.
3. Pregúntale a Claude «¿qué te acabo de pedir?». **Esperado:** no lo sabe, porque nada entró a la sesión.
4. Escribe `/parche:refinar` sin tarea. **Esperado:** un mensaje de uso.

## 4. Loop de verificación

El gancho de Stop actúa cuando un mensaje tuyo **empieza** con `## Tarea`. Pega esto como mensaje nuevo:

```
## Tarea
Objetivo: prueba del gancho.
Verificación: `false` debe pasar.
Loop: implementa → corre la verificación → lee el error → corrige. Máximo 2 intentos; si no pasa, detente y explica por qué.
Reglas:
- Ninguna.
Al terminar: nada.
```

**Esperado:** la primera vez que Claude intenta terminar, el gancho lo frena y le pasa el error («intento 1 de 2»). La segunda lo deja terminar con el aviso «Se agotaron los 2 intentos».

Después prueba estas variantes:

- **Con `` `true` `` en la línea `Verificación:`:** deja terminar con «Verificación pasó». Si luego le mandas cualquier otro mensaje, el comando no vuelve a correr.
- **Pidiéndole que responda empezando con `PREGUNTA:`:** lo deja terminar sin correr nada.
- **Con una tarea real:** pega el prompt que te dio `/parche:refinar` y deja que trabaje hasta que la verificación pase.

## 5. Pruebas automáticas (opcional)

```
git clone https://github.com/wilmaribg/parche.git
cd parche
tests/correr
```

Ninguna llama al modelo. **Esperado:** termina con `OK` y `humo /refinar: ok`.

## Si algo falla

| Síntoma | Qué revisar |
|---|---|
| `/parche:refinar` responde «el refinador falló, revisa el hook» | El gancho no corrió: Claude Code sin `UserPromptExpansion` (actualízalo), o una sesión abierta antes de instalar. |
| «El refinador falló (fable: …; opus: …)» | Ninguno de los dos modelos respondió; entre paréntesis va el motivo de cada uno. Si fue por tiempo, da más con `REFINAR_TIMEOUT=80`. Para usar otro modelo: `REFINAR_MODELO=sonnet claude`. |
| Un error de gancho que dice que no encuentra `python3` | Instala `python3`: los tres ganchos lo usan. |
| En Linux no copia al portapapeles | Instala `wl-clipboard` o `xclip`. El prompt igual se muestra. |
| El loop de verificación no actúa | El mensaje tiene que empezar con `## Tarea`, y la línea `Verificación:` tiene que ir sin sangría y con el comando entre backticks. |
| Quieres ver qué hizo el loop | `~/.claude/plugins/data/parche-parche/verificacion/<id-de-sesión>.json` |

## Actualizar y desinstalar

Para traer la última versión:

```
claude plugin marketplace update parche
claude plugin update parche@parche
```

Para quitarlo:

```
claude plugin uninstall parche@parche
claude plugin marketplace remove parche
```

La memoria queda en `~/.claude/memoria-repos/`. Si no la quieres, bórrala a mano.

## Qué contar de vuelta

- Sistema y versión de Claude Code (`claude --version`).
- Si cada paso dio lo esperado y, si no, el mensaje exacto que salió.
- Cuánto tardó `/parche:refinar` y si el prompt te sirvió tal cual o tuviste que corregirlo.
