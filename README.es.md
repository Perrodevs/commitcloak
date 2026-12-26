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

Revisa un repositorio o una carpeta que tenga varios:

```sh
python3 commitcloak.py scan ~/Proyectos
```

Busca correos en los commits, tu nombre de usuario en rutas como `/Users/ana` y fotos JPEG que guardan el lugar donde se tomaron. Los correos salen tapados para que puedas compartir el reporte. Agrega `--show` para verlos completos.

El reporte muestra hasta tres correos por repositorio, que pueden ser de otros colaboradores, y solo tu propio nombre de usuario. Agrega `--all` para ver todo.

## Limpiar

Reemplaza tu correo en un repositorio tuyo:

```sh
python3 commitcloak.py clean https://github.com/tu-usuario/mi-app \
  --email tu-correo@gmail.com \
  --to 123456+tu-usuario@users.noreply.github.com
```

Tu correo privado de GitHub está en [los ajustes de correo](https://github.com/settings/emails). Agrega `--dry-run` para ver el resultado sin subir nada.

Antes de subir los cambios, guarda un respaldo en `~/commitcloak-backups`, comprueba que los archivos sean idénticos y te pide escribir el nombre del repositorio.

### Antes de limpiar

- **Se reescribe el historial.** Los commits afectados cambian de identificador y pierden su firma. Todos tienen que volver a clonar el repositorio.
- **Las copias viejas regresan el correo** si subes cambios desde ellas.
- **GitHub guarda algunas copias.** Los commits viejos pueden seguir abriendo con su enlace directo, en forks y en pull requests. Pide al [soporte de GitHub](https://support.github.com/contact) que los quite.
- **No busca contraseñas ni claves de API.** Para eso usa [Gitleaks](https://github.com/gitleaks/gitleaks) y revoca cualquier clave que hayas publicado.

## Licencia

[MIT](LICENSE). Hecho con ayuda de IA (Claude).
