# CommitCloak

**Encuentra y quita los datos personales que revela tu historial de Git.**

[English](README.md)

Cada commit guarda tu correo, y en un repositorio público cualquiera puede verlo. CommitCloak encuentra esos datos en tu computadora y puede reemplazar el correo en el historial que ya publicaste.

Es un solo archivo de Python, sin dependencias. No sube nada, excepto el historial que tú decidas mandar a tu propio repositorio.

## Instalar

Necesitas Git y Python 3.8 o posterior.

```sh
curl -O https://raw.githubusercontent.com/Perrodevs/commitcloak/main/commitcloak.py
```

## Revisar

Revisa un repositorio o una carpeta con varios repositorios. La carpeta por defecto es la actual.

```sh
python3 commitcloak.py scan .
python3 commitcloak.py scan . --find "zone-42" --find "grid+7" --json
```

- Busca correos de autores y committers en ramas locales y etiquetas. Omite direcciones noreply y algunos dominios de ejemplo.
- Revisa los archivos del último commit (`HEAD`) en busca de rutas de usuario y fotos JPEG con GPS. Los cambios sin commit quedan fuera.
- Cada `--find` busca texto literal sin distinguir mayúsculas en los archivos de texto de `HEAD` y en los mensajes de commit de esas ramas y etiquetas. `find #1` corresponde al primer término. Muestra cuántas líneas y commits coinciden y un ejemplo de cada tipo, sin imprimir el contenido.
- Por defecto muestra hasta tres correos por repositorio y solo tu usuario. `--all` incluye los demás. `--show` revela los correos. Revisa los nombres de archivos y usuarios antes de compartir el reporte.
- `--json` conserva esos filtros. `checked` cuenta los repositorios detectados, incluidos los vacíos. `exposed` cuenta los que tienen hallazgos y `repositories` contiene sus detalles. En `matches`, `index` empieza en 1.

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

El hook `pre-commit` exige que autor y committer usen `@users.noreply.github.com`. No sobrescribe hooks ni admite `core.hooksPath` personalizado. Para quitarlo usa `python3 commitcloak.py guard . --remove`. Solo elimina una copia intacta. Es una protección local que se puede omitir con `--no-verify`. Cada clon necesita su propia instalación.

## Pruebas

```sh
python3 -m unittest discover tests
```

## Licencia

[MIT](LICENSE). Hecho con ayuda de IA (Claude).
