# Memoria por repo (plugin parche)

Además de la memoria de la carpeta donde se abrió la sesión, cada repo git tiene una memoria propia en esta máquina. Su llave es la URL del remoto, así que la comparten todas las sesiones que tocan ese repo, se hayan abierto donde sea.

- **Al iniciar no se carga ninguna memoria de repo**, tampoco si la sesión se abrió dentro de uno. Tú decides cuándo vas a interactuar con un repo (leer o editar su código, publicarlo o responder algo sobre él). La primera vez en la sesión, ejecutar `"{{SCRIPT}}" <ruta-del-repo>` y leer el `MEMORY.md` de la carpeta que imprime, si existe.
- **Antes de preguntarle algo al usuario**, buscar en este orden: memoria de la carpeta, memoria del repo, y otra sesión abierta que pueda saberlo (por mensajería, si la sesión la tiene). Solo se le pregunta al usuario lo que sea una decisión nueva.
- **Cuando el usuario decide algo o se diseña un flujo**, guardarlo en ese momento, sin esperar a que lo pida.
- **Todo dato que se guarde, en cualquiera de las dos memorias, lleva su origen** en `metadata`: `sesion` (el id de esta sesión), `nombre-sesion` (su nombre de mensajería, si lo tiene) y `fecha`. Va en el archivo del dato, nunca en el índice.

Antes de leer o guardar en la memoria de un repo, cargar el skill `parche:memoria-repos`: trae qué va en cada memoria y el formato.
