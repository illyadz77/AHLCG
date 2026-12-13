# Descarga completa de ArkhamDB en Cerberus

Guía para lanzar `scripts/descargar_arkhamdb.sh` en el servidor Cerberus, dejarlo
bajando en segundo plano y comprobar después que están todas las imágenes.

- Servidor: Cerberus, usuario `secops`.
- Repositorio: `/opt/docker/stacks/apps/AHLCG` (el mismo clon que usa Docker).
- Imágenes: `servidor/imagenes/<pack>/` (fuera de Git, como las guías PDF).
- Datos JSON: `data/arkhamdb/` (también fuera de Git).
- Volumen esperado (13-dic-2026): unas 10.000 imágenes, unos 2,5 GB.
  Tiempo: entre 1,5 y 2 horas (hay una pausa de 0,2 s entre imágenes).

## 0. Antes de empezar

La rama `main` del repositorio tiene que incluir el script (PR de la rama
`constructor` fusionado).

## 1. Entrar en Cerberus y actualizar el repositorio

```bash
ssh secops@cerberus
cd /opt/docker/stacks/apps/AHLCG
git status            # no debería haber cambios pendientes
git checkout main
git pull
ls -l scripts/descargar_arkhamdb.sh    # el script tiene que estar
```

## 2. Comprobar requisitos y espacio

```bash
bash --version | head -1     # bash
git --version                # git
curl --version | head -1     # curl
python3 --version            # Python 3.9 o superior
df -h .                      # hacen falta al menos 3 GB libres
```

Si falta `python3` o es anterior a 3.9, no sigas: avisa y lo adaptamos.

## 3. Lanzar la descarga en segundo plano

```bash
cd /opt/docker/stacks/apps/AHLCG
mkdir -p servidor/imagenes

nohup env AHLCG_IMAGENES=servidor/imagenes AHLCG_TODOS_LOS_PACKS=1 \
    bash scripts/descargar_arkhamdb.sh > servidor/descarga.log 2>&1 &
echo $! > servidor/descarga.pid
```

Qué hace cada parte:

- `nohup … &` lo deja corriendo aunque cierres la sesión SSH.
- `AHLCG_IMAGENES=servidor/imagenes` guarda las imágenes en el volumen del
  servidor y no en `images/cards`.
- `AHLCG_TODOS_LOS_PACKS=1` baja las imágenes de todos los packs (no sólo
  `core`).
- Sin números de paso, el script hace los pasos 1 a 5: packs, cartas,
  imágenes, repositorio arkhamdb-json-data y comprobación final.
- `servidor/descarga.log` guarda todo lo que va escribiendo.
- `servidor/descarga.pid` guarda el número de proceso para poder
  consultarlo o pararlo.

Ya puedes salir de Cerberus (`exit`).

Alternativa con `tmux`, si prefieres ver la salida en directo:

```bash
tmux new -s arkhamdb
cd /opt/docker/stacks/apps/AHLCG
AHLCG_IMAGENES=servidor/imagenes AHLCG_TODOS_LOS_PACKS=1 \
    bash scripts/descargar_arkhamdb.sh 2>&1 | tee servidor/descarga.log
# Ctrl+B y después D para salir dejándolo en marcha.
# Para volver más tarde: tmux attach -t arkhamdb
```

## 4. Seguir el progreso (cuando quieras)

```bash
cd /opt/docker/stacks/apps/AHLCG
tail -f servidor/descarga.log                 # Ctrl+C sale del tail, no para la descarga
ps -p "$(cat servidor/descarga.pid)" >/dev/null && echo "sigue bajando" || echo "terminado"
find servidor/imagenes -type f | wc -l        # imágenes bajadas hasta ahora
du -sh servidor/imagenes                      # espacio ocupado
```

Cada pack escribe una línea así en el log:

```
  core: 230 nuevas, 0 ya estaban, 0 fallos, 0 cartas sin imagen
```

## 5. Pasadas 2-3 horas: comprobar que está todo

1. Ver que ha terminado:

   ```bash
   ps -p "$(cat servidor/descarga.pid)" >/dev/null && echo "sigue bajando" || echo "terminado"
   tail -n 5 servidor/descarga.log
   ```

   El log tiene que acabar con el resumen del paso 5 y la palabra `Hecho.`.

2. Ver si hubo errores:

   ```bash
   grep -c "ERROR" servidor/descarga.log        # 0 = ninguno
   grep "ERROR\|AVISO" servidor/descarga.log | head
   ```

3. Lanzar otra vez sólo la comprobación (paso 5, no descarga nada):

   ```bash
   AHLCG_IMAGENES=servidor/imagenes AHLCG_TODOS_LOS_PACKS=1 \
       bash scripts/descargar_arkhamdb.sh 5
   ```

   Resultado bueno: `Resumen: … X de X imágenes -> COMPLETO`.
   Si dice `faltan N`, aparece antes una línea por cada pack incompleto.

4. Si faltan imágenes, relanzar sólo los pasos 3 y 5 (sólo baja lo que
   falta) y volver a comprobar al terminar:

   ```bash
   nohup env AHLCG_IMAGENES=servidor/imagenes AHLCG_TODOS_LOS_PACKS=1 \
       bash scripts/descargar_arkhamdb.sh 3 5 > servidor/descarga-2.log 2>&1 &
   echo $! > servidor/descarga.pid
   ```

   Si las mismas imágenes fallan siempre, es que ArkhamDB no las tiene:
   pásame el log y vemos de dónde sacarlas.

5. Comprobar los otros datos:

   ```bash
   ls data/arkhamdb/cartas | wc -l                        # un JSON por pack
   git -C data/arkhamdb/json-data log -1 --format=%cd     # fecha de arkhamdb-json-data
   ```

## 6. Construir la base de datos y exportar la web en Cerberus

Las imágenes sólo están en Cerberus (`servidor/imagenes/`), así que la base de
datos y la web se generan allí. Desde la versión 0.7.0 los scripts usan
`servidor/imagenes` automáticamente si existe.

1. Actualizar el repositorio y completar las imágenes que ArkhamDB no tiene
   (la versión 0.7.0 las baja de arkham.build; sólo baja lo que falta):

   ```bash
   cd /opt/docker/stacks/apps/AHLCG
   git pull
   nohup env AHLCG_TODOS_LOS_PACKS=1 \
       bash scripts/descargar_arkhamdb.sh 3 5 > servidor/descarga-3.log 2>&1 &
   echo $! > servidor/descarga.pid
   ```

   Al terminar, `tail -n 5 servidor/descarga-3.log` tiene que dar
   `-> COMPLETO` o sólo faltas de arkham.build que salen como "no
   disponibles" en el paso 3.

2. Pillow (lo necesita la exportación para hacer las miniaturas). Una sola vez:

   ```bash
   python3 -c "import PIL" 2>/dev/null && echo "Pillow ya está" || {
       python3 -m venv .venv && .venv/bin/pip install pillow; }
   ```

   Si se creó `.venv`, usa `.venv/bin/python` en vez de `python3` en el paso 4
   (`.venv` está en `.gitignore`).

3. Construir la base de datos con todos los productos (unos segundos):

   ```bash
   python3 scripts/build_db.py
   ```

   Debe acabar con `BD creada en data/ahlcg.sqlite: … cartas/caras de 116
   packs (N sin imagen local en servidor/imagenes)`; N tiene que ser pequeño.

4. Exportar la web (los productos de la web; tarda un minuto):

   ```bash
   python3 scripts/export_web.py          # o .venv/bin/python scripts/export_web.py
   ```

5. Reconstruir el contenedor para que sirva la web nueva:

   ```bash
   docker compose up -d --build
   ```

Los ficheros de `web/` cambiados quedan en el clon de Cerberus. Para que
lleguen también al repositorio (y al artefacto), haz `git status`, y o bien
`git add web data/ahlcg.sqlite && git commit -m "Exportación web" && git push`,
o avísame y lo preparo yo.

## Parar la descarga

```bash
kill "$(cat servidor/descarga.pid)"
```

Se puede volver a lanzar cuando quieras con el paso 3: sigue donde lo dejó.

## Notas

- Los permisos: Cerberus usa umask 027; el script hace `chmod -R a+rX` sobre
  las imágenes al terminar el paso 3 para que el contenedor pueda leerlas.
- `servidor/` está en `.gitignore` y en `.dockerignore`: las imágenes no van al
  repositorio ni se envían a Docker al construir la imagen.
- Que la aplicación muestre estas imágenes (volumen en `docker-compose.yml`)
  es un paso posterior.
