# CommitCloak

Encuentra datos personales en el historial de Git y reemplaza correos expuestos en ramas y etiquetas.

![Reporte con correo oculto, usuario, ubicación de una foto y coincidencia de texto](docs/demo.svg)

[English](README.md) · [Guía completa](docs/guide.es.md)

## Instalar

Descarga [commitcloak.py](commitcloak.py). Necesitas Git y Python 3.8 o posterior. No requiere paquetes adicionales.

## Scan

```sh
python3 commitcloak.py scan .
python3 commitcloak.py scan . --find zone-42 --history --json
```

Los correos quedan ocultos salvo que uses `--show`. Agrega `--history` a `--find` para buscar en versiones anteriores de los archivos. Puede tardar.

## Clean

Define las variables con la URL del remoto, el correo anterior y tu [dirección privada](https://github.com/settings/emails). Simula el cambio primero.

```sh
python3 commitcloak.py clean "$REMOTE_URL" --email "$OLD_EMAIL" --to "$NOREPLY_EMAIL" --dry-run
```

Quita `--dry-run` para continuar. CommitCloak guarda un respaldo, verifica archivos e historial, pide el nombre del repositorio y usa `--force-with-lease`. Los commits reescritos pierden su firma. Vuelve a clonar después del envío.

## Guard

```sh
python3 commitcloak.py guard .
python3 commitcloak.py guard . --remove
```

El hook local exige correos noreply de GitHub por defecto. Repite `--allow DOMINIO` al instalarlo para admitir otros dominios.

## Límites

Los archivos, notas, refs de pull requests y forks quedan intactos. Revisa las advertencias y contacta al [soporte de GitHub](https://support.github.com/contact) si hay pull requests afectados.

[MIT](LICENSE). Hecho con ayuda de IA (Claude).
