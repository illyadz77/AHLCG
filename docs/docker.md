# AHLCG en Docker (Cerberus)

El contenedor **AHLCG** sirve la aplicación web *Arkham Horror Support* y guarda los mazos y campañas en el propio servidor, así que se ven igual desde cualquier navegador.

## Qué lleva

- `Dockerfile`: imagen `python:3.12-alpine` con la carpeta `web/` y `docker/server.py` (sin dependencias).
- `docker-compose.yml`: proyecto `ahlcg`, contenedor `AHLCG`, puerto 8800 (dentro del contenedor escucha en el 8080).
- `.env.example`: puerto, usuarios y claves, PUID/PGID.

## Instalación en `/opt/docker/stacks/apps/AHLCG`

```bash
cd /opt/docker/stacks/apps
git clone https://github.com/illyadz77/AHLCG.git AHLCG
cd AHLCG
cp .env.example .env        # y cambia la clave
mkdir -p servidor/datos servidor/guias
# copia los PDF de las guías de campaña en servidor/guias (ver abajo)
docker compose up -d --build
```

Se abre en `http://<ip-de-cerberus>:8800`.

## Actualizar

```bash
cd /opt/docker/stacks/apps/AHLCG
git pull
docker compose up -d --build
```

Los mazos y campañas están en `servidor/datos/users/<usuario>/` y no se pierden al actualizar. Para una copia de seguridad, basta con copiar `servidor/datos`.

## Ajustes (.env)

| Variable | Para qué sirve |
|---|---|
| `AHLCG_PUERTO` | Puerto de Cerberus donde se publica (por defecto 8800). |
| `AHLCG_USERS` | `usuario:clave,otro:clave`. Pide usuario y clave al entrar y cada usuario tiene sus mazos. Si se deja vacío no pide nada: úsalo así solo dentro de casa. |
| `PUID` / `PGID` | Dueño de los ficheros de `servidor/datos` en Cerberus (`id -u` / `id -g` de tu usuario). |

## Guías de campaña (PDF)

Los PDF no están en Git. Ponlos en `servidor/guias/` con estos nombres:

- `hermanos-de-las-cenizas.pdf`
- `vastagos-de-la-sangre.pdf`
- `noche-revisada.pdf`, `noche-original.pdf`
- `carcosa-revisada.pdf`, `carcosa-original.pdf`

## Acceso desde internet

El contenedor habla HTTP en el 8800 de Cerberus. Para entrar desde fuera de casa, ponlo detrás del proxy inverso de Cerberus (Nginx Proxy Manager, Traefik, Caddy…) con HTTPS, y define siempre `AHLCG_USERS`. Sin HTTPS, la clave viaja sin cifrar.

## Diferencias con el artefacto de Claude

- Los mazos se guardan en el servidor (en el artefacto, en tu cuenta de Claude).
- Las funciones que piden ayuda a Claude dentro del artefacto (por ejemplo, rellenar notas del mazo con IA) no están disponibles fuera de Claude.
