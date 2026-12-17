![Agentes de IA en el mismo parche, en la esquina de un estanco](assets/parche-banner.jpg)

# Parche

*Todas tus sesiones en el mismo parche.*

¿Lo vas a probar? Sigue [PROBAR.md](PROBAR.md).

Plugin de Claude Code para trabajar con muchas sesiones y muchos repos a la vez como si tu computador fuera una sola sesión. Cada repo git tiene una memoria propia que comparten todas las sesiones, además de la memoria por carpeta que Claude ya trae. Trae también `/parche:refinar`, que convierte una tarea escrita a la carrera en un prompt verificable, y un loop que no deja terminar una tarea hasta que su verificación pasa.

## Qué resuelve

La memoria de Claude Code se ata a la carpeta donde se abre la sesión. Si un mismo trabajo toca varios repos, o se abren sesiones en carpetas distintas, lo que se decidió en una no lo ve la otra y Claude vuelve a preguntar.

Con el plugin:

- Cada repo tiene su memoria en `~/.claude/memoria-repos/<llave>/`. La llave sale de la URL del remoto, así que no depende de la ruta donde esté clonado.
- Al iniciar cada sesión se inyecta una regla corta: leer la memoria del repo al tocarlo, buscar antes de preguntar al usuario y guardar lo que se decide en el momento.
- Al arrancar no se carga ninguna memoria de repo, aunque la sesión se abra dentro de uno: cada sesión la busca cuando va a interactuar con ese repo.
- Cada dato guardado lleva su origen (id de la sesión, nombre de mensajería y fecha), para saber a qué sesión pedirle más contexto.

La memoria es local de cada máquina. No se sube al repo ni se comparte entre desarrolladores.

## /parche:refinar

`/parche:refinar <tarea escrita como salga>` convierte la tarea en un prompt con formato fijo (`## Tarea`, Objetivo, Verificación, Loop, Reglas, Al terminar), lo muestra y lo copia al portapapeles. Nada entra al contexto de la sesión: el gancho bloquea el comando y responde con el prompt. Para usarlo, se pega como mensaje nuevo.

- Lo arma Fable (`claude -p`, sin herramientas: no investiga nada, solo escribe). Si Fable no responde, por ejemplo porque se acabó su cupo, lo arma Opus, y al final del prompt sale «Lo escribió opus» con el motivo. Recibe la tarea, la memoria del repo (su índice y, si hay, la nota cuyo nombre lleva «verificacion»), los comandos que existen en el repo y los últimos 6 mensajes de la conversación.
- Las instrucciones y la plantilla están en `plugin/prompts/refinar.md`; se cambian ahí, sin tocar código.
- El formato se valida con código. Si falta algo, se le pide una vez al modelo que lo corrija; si sigue faltando, se muestra igual con un aviso arriba.
- Si el modelo tarda más de 60 s o falla, el comando se bloquea con el error: la tarea nunca pasa sin refinar.
- El nombre corto `/refinar` no basta en `claude -p`; en la sesión se escribe con el prefijo del plugin.

## Verificación al terminar

Un gancho de Stop toma el último mensaje del usuario que empieza con `## Tarea` y, cada vez que Claude va a terminar, corre el comando de su línea `Verificación:`.

- Si pasa, deja terminar y no vuelve a correrlo hasta que llegue otra `## Tarea`.
- Si falla y quedan intentos (el número de la línea `Loop:`, 5 si no hay), no deja terminar y le pasa a Claude las últimas líneas del error.
- Si se agotan los intentos, deja terminar y lo avisa.
- No actúa si el último mensaje de Claude empieza con `PREGUNTA:` o si la Verificación dice «ninguna».
- El contador va por sesión, en la carpeta de datos del plugin (`CLAUDE_PLUGIN_DATA`).

## Qué ejecuta y qué datos toca

Todo corre en tu máquina. Parche no tiene servidor propio y no envía datos a ningún servicio fuera de Claude.

| Gancho | Cuándo corre | Qué hace |
|---|---|---|
| `scripts/inicio.py` (SessionStart) | Al abrir, limpiar o compactar una sesión | Inyecta la regla de `hooks/regla.md`. No lee ni envía nada más. |
| `scripts/refinar.py` (UserPromptExpansion) | Solo al escribir `/parche:refinar` | Lee la memoria del repo, los comandos que declara el repo (`package.json`, `Makefile`, etc.) y los últimos 6 mensajes del transcript de la sesión. Se los pasa a Claude con `claude -p`, con tu misma cuenta, sin herramientas y en una carpeta vacía, y copia el prompt que devuelve al portapapeles. |
| `scripts/verificar.py` (Stop) | Cada vez que Claude va a terminar | Solo actúa si tu último mensaje que empieza con `## Tarea` tiene una línea `Verificación:`. Corre ese comando con `bash -c` en la carpeta de la sesión: es un comando que tú escribiste o aceptaste al pegar el prompt. |

Lo que guarda:

- Las notas de memoria de cada repo, en `~/.claude/memoria-repos/`. Las escribe Claude cuando decides algo sobre un repo; cada una lleva el id de la sesión que la guardó y la fecha. Son archivos de texto que puedes leer y borrar. No guarda conversaciones ni arma perfiles.
- El contador de intentos de la verificación, por sesión, en `~/.claude/plugins/data/parche-parche/verificacion/`.

Uso de modelo: `/parche:refinar` gasta de tu propio cupo de Claude (Fable, u Opus si Fable no responde). La memoria y la verificación no llaman a ningún modelo.

## Instalar

Requisitos: Claude Code actualizado (se probó en 2.1.332), macOS o Linux con `bash`, `git` y `python3`, y acceso a Fable u Opus para `/parche:refinar`.

Desde GitHub:

```
claude plugin marketplace add wilmaribg/parche
claude plugin install parche@parche
```

Desde una carpeta local (para desarrollarlo):

```
claude plugin marketplace add /ruta/a/parche
claude plugin install parche@parche
```

Las sesiones que ya estaban abiertas no lo cargan; aplica a las nuevas. Para actualizar: `claude plugin marketplace update parche` y `claude plugin update parche@parche`.

## Contenido

| Ruta | Qué es |
|---|---|
| `plugin/hooks/hooks.json` | Declara los 3 ganchos: cada uno corre `python3` con su script |
| `plugin/hooks/regla.md` | Texto de la regla que se inyecta al iniciar |
| `plugin/scripts/inicio.py` | Gancho de inicio de sesión (SessionStart) |
| `plugin/scripts/refinar.py` | Gancho de `/parche:refinar` (UserPromptExpansion) |
| `plugin/scripts/verificar.py` | Gancho de Stop del loop de verificación |
| `plugin/scripts/comun.py` | Piezas comunes de los ganchos |
| `plugin/commands/refinar.md` | Registra el comando; su texto solo aparece si el gancho falla |
| `plugin/prompts/refinar.md` | Instrucciones y plantilla del modelo de `/parche:refinar` |
| `plugin/scripts/memoria-repo` | Convierte la ruta de un repo, o la URL de su remoto, en su carpeta de memoria |
| `plugin/skills/memoria-repos/SKILL.md` | Flujo completo: qué va en cada memoria y cómo se guarda |
| `tests/` | Pruebas: `tests/correr`. Ninguna llama al modelo de verdad: usan el `claude` falso de `tests/falso/` |
| `PROBAR.md` | Guía para probarlo en otro computador |
| `assets/parche-banner.jpg`, `plugin/.claude-plugin/icon.png` | Banner del README y vista previa del repo; ícono del plugin |

## Mantenerlo

La instalación copia el plugin a `~/.claude/plugins/cache`; editar la fuente no cambia lo instalado. Después de un cambio:

```
./actualizar
```

Sube la versión, refresca el marketplace y actualiza el plugin en esta máquina. Aplica a las sesiones nuevas. Para que les llegue a los demás, además hay que subir el cambio a GitHub.

Para que cualquier sesión sepa dónde está la fuente, quien mantiene el plugin deja su ruta en `~/.claude/memoria-repos/.fuente`. Con ese archivo, el gancho de inicio le avisa a cada sesión dónde editar y cómo publicar. Los demás no lo tienen y no reciben ese aviso.

## Ajustes

- `MEMORIA_REPOS_DIR`: cambia la carpeta base (por defecto `~/.claude/memoria-repos`).
- `REFINAR_MODELO`: modelos de `/parche:refinar`, en orden y separados por coma (por defecto `fable,opus`). Si uno falla, usa el siguiente.
- `REFINAR_TIMEOUT`: segundos máximos por llamada al modelo (por defecto 60).
- `REFINAR_PORTAPAPELES`: comando que recibe el prompt por la entrada en lugar de pbcopy, wl-copy, xclip o clip.exe; vacío, no copia.
- `VERIFICAR_TIMEOUT`: segundos máximos del comando de verificación (por defecto 570; el gancho tiene 600).
- `REFINAR_NESTED`: la pone `/refinar` en su llamada al modelo; con ella, todos los ganchos del plugin terminan sin hacer nada.

## Límites

- Los ganchos son scripts de Python y necesitan `python3` en el PATH. Se probó en macOS. En Windows el comando suele llamarse `python`, así que no funciona tal cual y aún no se ha probado.
- `scripts/memoria-repo` es un script de bash.
- Leer y guardar depende de que la sesión siga la regla; no hay nada que lo fuerce.
