---
name: memoria-repos
description: Usar al tocar por primera vez un repositorio git en la sesión, antes de hacerle al usuario una pregunta que pudo quedar resuelta en otra sesión, y cuando el usuario decide algo o se diseña un flujo que otras sesiones van a necesitar.
---

# Memoria por repo

Hay dos memorias. La de la **carpeta** es la propia de la sesión y se carga sola. La del **repo** vive en `~/.claude/memoria-repos/<llave>/`, donde la llave sale de la URL del remoto: la comparten todas las sesiones de esta máquina que tocan ese repo, aunque se hayan abierto en otra carpeta o el repo esté clonado en otra ruta.

## Ubicar la memoria de un repo

Ejecutar el script `memoria-repo` (su ruta completa viene en la regla que se inyecta al iniciar la sesión) con la ruta del repo:

```bash
memoria-repo /ruta/al/repo
# → /Users/ana/.claude/memoria-repos/github.com-acme-tienda-front
```

- Si imprime una carpeta y tiene `MEMORY.md`: leer ese índice y abrir solo los archivos que tengan que ver con la tarea.
- Si la carpeta no existe: el repo aún no tiene memoria. Se crea al guardar el primer dato.
- Si falla: no es un repo o no tiene remoto. Solo aplica la memoria de la carpeta.
- Si el repo no está en esta máquina (por ejemplo, se trabaja por ssh en un servidor), pasar la URL de su remoto en vez de la ruta: `memoria-repo "$(ssh servidor 'git -C /ruta/al/repo remote get-url origin')"`. El script deja fuera de la llave el usuario o token que traiga la URL; la URL no se imprime.

Se hace una vez por repo y por sesión. La llave nunca se arma a mano: siempre con el script, para que todas las sesiones lleguen a la misma carpeta.

## Antes de preguntarle al usuario

Buscar en este orden y parar en el primero que responda:

1. Memoria de la carpeta.
2. Memoria del repo que se está tocando.
3. Otra sesión abierta que pueda saberlo, por mensajería entre sesiones, si la sesión la tiene. Si un dato guardado toca el tema pero se queda corto, escribirle a la sesión de su `nombre-sesion`; si ya no está abierta, su `sesion` sirve para retomarla o leer su historial.
4. El usuario, solo si es una decisión nueva.

## Qué va en cada memoria

| El dato… | Va en |
|---|---|
| Vale para cualquiera que toque el repo: ramas, cómo se arma y se publica, convenciones, un flujo diseñado sobre ese código, una decisión del usuario sobre ese código | Memoria del repo |
| Es del trabajo de esta carpeta: reglas del encargo, pendientes, criterios del usuario para esta tarea | Memoria de la carpeta |
| Es sobre el usuario o sobre cómo quiere que se trabaje | Memoria de la carpeta |

Si un dato del trabajo afecta a dos repos, va en la carpeta. No se guarda lo que el repo ya dice en su código, su historial o sus archivos de instrucciones.

## Guardar en la memoria del repo

Se guarda en el momento en que el usuario decide o el flujo queda diseñado. Un archivo por dato, con este formato:

```markdown
---
name: publicar-desde-rama-release
description: El front se publica solo desde la rama release, nunca desde main
metadata:
  type: project
  sesion: 3f2a9c1e-7b44-4d0a-9e61-5c8d2a7b1f30
  nombre-sesion: tienda-front-4a
  fecha: 2026-12-16
---

El front se publica desde `release`.

**Por qué:** main recibe trabajo sin revisar.
**Cómo aplicar:** antes de publicar, pasar los cambios a `release`.
```

`type` es `project` (decisiones y flujos), `reference` (dónde está algo) o `feedback` (cómo trabajar en este repo).

Los tres campos de origen van en todo dato, también en los de la memoria de la carpeta:

| Campo | De dónde sale | Para qué |
|---|---|---|
| `sesion` | El id que se inyecta al iniciar la sesión | Retomar esa sesión o leer su historial |
| `nombre-sesion` | El nombre con que otras sesiones le escriben a esta (lo da la lista de sesiones de la mensajería). Se omite si la sesión no tiene mensajería | Escribirle para pedir contexto |
| `fecha` | La fecha de hoy | Saber qué tan viejo es el dato |

Al corregir un dato que guardó otra sesión, los tres campos se cambian por los de la sesión que corrige. El origen es una pista que puede dejar de servir: el dato tiene que entenderse sin él.

Después, una línea en el `MEMORY.md` de esa carpeta: `- [Título](archivo.md) — gancho corto`. El índice no lleva contenido.

Antes de crear un archivo, mirar si ya hay uno del mismo tema: se corrige ese en vez de sumar otro. Un dato que resultó falso se borra, con su línea del índice.

## Errores comunes

| Error | Corrección |
|---|---|
| Armar la carpeta a mano a partir de la URL | Usar siempre el script |
| Guardar lo mismo en las dos memorias | Elegir una con la tabla |
| Escribir el contenido en el índice | El índice lleva una línea; el contenido va en el archivo |
| Preguntar al usuario sin haber mirado la memoria del repo | Seguir el orden de búsqueda |
| Leer todos los archivos de la memoria del repo | Leer el índice y abrir solo lo que viene al caso |
| Poner el id de la sesión en el índice | Va solo en el `metadata` del archivo |
| Guardar un dato corto «porque la sesión de origen lo explica» | El dato se escribe completo; la sesión puede cerrarse |
