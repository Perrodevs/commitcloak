# Guía de CommitCloak

[README](../README.es.md)

## Revisar

Revisa un repositorio o una carpeta con varios repositorios. La carpeta por defecto es la actual.

```sh
python3 commitcloak.py scan .
python3 commitcloak.py scan . --find "zone-42" --find "grid+7" --json
```

- Busca correos de autores, committers, coautores (`Co-authored-by`) y creadores de etiquetas anotadas (`tagger`), incluidas las incrustadas en `mergetag`. Revisa ramas locales y etiquetas. Omite direcciones noreply y algunos dominios de ejemplo.
- Revisa los archivos del último commit (`HEAD`) en busca de rutas de usuario y fotos JPEG con GPS. Los cambios sin commit quedan fuera.
- Cada `--find` busca texto literal sin distinguir mayúsculas en los archivos de texto de `HEAD` y en los mensajes de commit de esas ramas y etiquetas. `find #1` corresponde al primer término. Muestra cuántas líneas y commits coinciden y un ejemplo de cada tipo, sin imprimir el contenido.
- Por defecto muestra hasta tres correos por repositorio y solo tu usuario. `--all` incluye los demás. `--show` revela los correos. Revisa los nombres de archivos y usuarios antes de compartir el reporte.
- `--json` conserva esos filtros. `checked` cuenta los repositorios detectados, incluidos los vacíos. `exposed` cuenta los que tienen hallazgos y `repositories` contiene sus detalles. En `matches`, `index` empieza en 1.

- Usa `scan . --find "zone-42" --history` para revisar también versiones anteriores y otras ramas locales o etiquetas. Puede tardar y viene desactivado. Cada línea cuenta una vez por versión del archivo en cada commit. El resumen muestra un ejemplo con commit, archivo y línea. JSON incluye `history_lines` y `first_history`.
- Cada correo cuenta una vez por commit o etiqueta anotada. JSON añade `tags` cuando corresponde.

El código de salida de `scan` es 0 sin hallazgos, 1 con hallazgos y 2 para errores de uso o errores gestionados. Los errores se escriben en stderr.

## Limpiar

Define las variables con la URL de tu repositorio, tu correo anterior y tu dirección privada de GitHub. Simula el cambio primero.

```sh
python3 commitcloak.py clean "$REMOTE_URL" \
  --email "$OLD_EMAIL" \
  --to "$NOREPLY_EMAIL" --dry-run
```

Tu correo privado de GitHub está en [los ajustes de correo](https://github.com/settings/emails). Quita `--dry-run` cuando quieras confirmar el envío.

Antes de subir los cambios, guarda un respaldo en `~/commitcloak-backups`, comprueba que los archivos sean idénticos y te pide escribir el nombre del repositorio. Actualiza las ramas y etiquetas afectadas en un envío atómico con `--force-with-lease`. Si cambiaron en el remoto, el envío se cancela.

Al reescribir un commit, `clean` elimina las firmas y las cabeceras `mergetag` completas. Antes de confirmar, vuelve a revisar los objetos de commit y etiqueta alcanzables desde ramas y etiquetas. Si aún encuentra un correo solicitado, cancela el envío.

Repite `--email` para reemplazar varias direcciones. Usa `--backup` para elegir la carpeta de respaldo. La ruta se imprime al completar la descarga. Si cancelas, falla la verificación o usas `--dry-run`, conserva esa copia cuando hay cambios. Si no hay nada que reescribir, elimina la copia sin usar.

### Antes de limpiar

- **Se reescribe el historial.** Los commits afectados cambian de identificador y pierden su firma. Todos tienen que volver a clonar el repositorio.
- **Las copias viejas regresan el correo** si subes cambios desde ellas.
- **GitHub guarda algunas copias.** Los commits viejos pueden seguir abriendo con su enlace directo, en forks y en pull requests. Pide al [soporte de GitHub](https://support.github.com/contact) que los quite.
- **No busca contraseñas ni claves de API.** Para eso usa [Gitleaks](https://github.com/gitleaks/gitleaks) y revoca cualquier clave que hayas publicado.

## Prevenir nuevos commits con correo personal

Desde el repositorio, configura tu dirección privada de GitHub e instala el hook local.

```sh
git config user.email "$NOREPLY_EMAIL"
python3 commitcloak.py guard .
```

Por defecto, el hook `pre-commit` exige que autor y committer usen `@users.noreply.github.com`. No sobrescribe hooks ni admite `core.hooksPath` personalizado. Para quitarlo usa `python3 commitcloak.py guard . --remove`. Solo elimina una copia intacta. Es una protección local que se puede omitir con `--no-verify`. Cada clon necesita su propia instalación.

Para admitir otros dominios privados al instalar, usa `python3 commitcloak.py guard . --allow users.noreply.gitlab.com`. Repite `--allow` para añadir dominios exactos. GitHub sigue permitido. Si ya instalaste el hook, quítalo antes de cambiar la lista.

## Límites conocidos

- `clean` conserva el contenido de los archivos. Los correos dentro de esos archivos y los respaldos originales requieren revisión aparte.
- Solo se ven las refs que anuncia el remoto. En `refs/pull` se revisan únicamente los objetos de commit y etiqueta. Para las demás refs externas, incluidas las notas, también se revisan los blobs. Las coincidencias se indican antes de confirmar y al terminar. Esas refs quedan intactas. Para las de pull requests, contacta al [soporte de GitHub](https://support.github.com/contact). Si solo hay coincidencias en refs externas, no se intenta ningún envío.
- `--history` solo amplía `--find`. Omite archivos binarios según Git. El análisis de texto presupone UTF-8 y puede omitir otras codificaciones.

## Pruebas

```sh
python3 -m unittest discover tests
```

La prueba de firmas SSH se omite si falta `ssh-keygen`. Ejecuta `python3 tests/benchmark.py` por separado para medir 5,000 commits temporales.

Regenera la demo con `python3 tests/test_demo.py`. En Linux, mide la memoria con `python3 tests/memory.py`.
