# AHLCG — Entorno local de Arkham Horror: El juego de cartas

**Versión 0.6.0** · consulta [CHANGELOG.md](CHANGELOG.md) para ver los cambios de cada versión.

Base de datos local de cartas (con imágenes) para construir mazos y jugar las
campañas del **Capítulo 2**. Empieza por la **Caja básica (2026)**
(código ArkhamDB `core_2026`) y los 5 mazos de investigador del Capítulo 2 (`tom`, `car`, `and`, `mar`, `mig`). Las imágenes que faltan en ArkhamDB se toman de arkham.build.

## Contenido

| Ruta | Qué es |
|---|---|
| `data/ahlcg.sqlite` | Base de datos SQLite con todas las cartas (texto en inglés y español) |
| `data/raw/` | JSON originales de ArkhamDB (`cards_en.json`, `cards_es.json`, lista de productos) |
| `images/cards/` | Imágenes de las cartas: `<código>.png/.jpg` (anverso) y `<código>b.jpg` (reverso) |
| `db/schema.sql` | Esquema de la base de datos (cartas, productos, clases, mazos) |
| `scripts/build_db.py` | Descarga datos e imágenes y reconstruye la base de datos |
| `scripts/deckbuilder.py` | Utilidades de construcción de mazos por línea de comandos |
| `scripts/export_web.py` | Exporta la BD a `web/cards.json` y miniaturas WebP en `web/img/` |
| `scripts/descargar_arkhamdb.sh` | Descarga el contenido de ArkhamDB en español a `data/arkhamdb/` (JSON con sangría), por pasos |
| `web/` | Constructor de mazos visual (HTML, sin dependencias) |
| `docs/campanas/` | Texto íntegro de las guías de campaña (OCR de los PDF), p. ej. Vástagos de la sangre |

## Uso

Requiere sólo Python 3.9+ (sin dependencias).

```bash
# 1) Descargar ArkhamDB (pasos 1, 2 y 4; las imágenes, paso 3, aparte)
bash scripts/descargar_arkhamdb.sh 1 2 4
# 2) Construir la BD con todo lo descargado (sin red)
python3 scripts/build_db.py
#    o sólo algunos productos (los que lleva la web)
python3 scripts/build_db.py --packs core_2026 cob
# 3) Exportar a la web (por defecto, los productos de la web; necesita Pillow)
python3 scripts/export_web.py

# Constructor de mazos
python3 scripts/deckbuilder.py investigadores
python3 scripts/deckbuilder.py elegibles 12001 --nivel 0
python3 scripts/deckbuilder.py nuevo "Daniela – Hermanos de las cenizas" 12001
python3 scripts/deckbuilder.py poner 1 12020 2
python3 scripts/deckbuilder.py ver 1
```

## Mantenimiento de la base de datos (API de ArkhamDB)

```bash
python3 scripts/admin_db.py      # abre http://localhost:8800 en el navegador
```

«Exportar a la web» necesita Pillow (`requirements.txt`). En macOS, si `pip` da el error
*externally-managed-environment*, usa un entorno virtual:

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
python scripts/admin_db.py
```

Interfaz local (sólo escucha en 127.0.0.1) para mantener `data/ahlcg.sqlite`:

- **Productos de ArkhamDB:** «Cargar lista de ArkhamDB» llama a
  `https://es.arkhamdb.com/api/public/packs/?_format=json`, guarda el resultado en la tabla
  `api_packs` y lo muestra ordenado por `chapter`, `cycle_position` y `position`
  (columnas `code`, `id`, `name`, `total`). Puedes marcar productos y cargarlos en la BD.
- **Estado:** productos cargados, cartas, imágenes y traducciones por producto.
- **Comprobar cambios:** compara ArkhamDB con lo descargado en `data/raw/` (cartas nuevas,
  retiradas, textos y traducciones cambiadas) sin tocar nada; luego «Actualizar» lo aplica.
- **Quitar** un producto, **buscar** una carta y compararla con ArkhamDB, **exportar a la web**
  y un **historial** de operaciones (`data/update_log.json`).

## Constructor de mazos visual

```bash
python3 scripts/export_web.py          # tras reconstruir la BD (requiere Pillow)
python3 -m http.server -d web 8000     # abre http://localhost:8000
```

Elige investigador (franjas por clase), añade cartas con los botones 0-1-2,
filtra por clase, tipo, nivel o texto, elige la Debilidad básica y el mazo se
valida al momento. En local los mazos se guardan en el navegador; publicado como
artefacto de Claude se guardan en tu cuenta.

Funciones principales:

- **Portada**: investigadores ordenables por expansión o clase, con botón de
  selección y dos formas de crear mazo: manual (mazo inicial del reglamento,
  mazo propuesto en su expansión o vacío) o **por IA** (Claude propone las 30
  cartas, un plan de mejoras con PX y unas notas con formato de guía).
- **Editor**: tabla ordenable (copias, nombre, nivel, coste, tipo, clase), ficha
  grande al pasar el ratón, resumen por tipo con nivel y coste, «Añadir a
  extras (mejoras)» y compra con PX (cartas nuevas y mejoras), historial y
  deshacer, Debilidad básica, fecha de creación.
- **Pestañas**: Cartas, Gráficas, Mano de prueba (con mulligan) y «Por qué este
  mazo» (notas editables: Introducción, Resumen con estrellas, Estrategia
  principal, Ruta de mejoras).
- **Aspecto de carpeta de expediente** con pestañas: portada (Cthulhu), Biblioteca,
  Mazos y Campañas.
- **Biblioteca**: solapas Capítulo 1 / Capítulo 2, cartas de jugador o de encuentro,
  menú de sets por ciclo y tabla ordenable (N.º, Nombre, Clase, Coste, Tipo,
  Iconos, Rasgos, Set).
- **Mis campañas**: asistente para empezar una campaña (campaña, dificultad,
  mazos) y gestor por sesión: bolsa de caos, conjuntos de encuentros, pasos de
  preparación según la guía y el registro, resultado de cada escenario (PX al
  mazo, traumas, notas). Guías cargadas: Hermanos de las cenizas y Vástagos de
  la sangre (texto íntegro en `docs/campanas/`).

## Base de datos

* `cards`: una fila por carta (o cara enlazada). Columnas en inglés sin sufijo
  y traducción española en `*_es` (`name_es`, `text_es`, `traits_es`…).
  Estadísticas, coste, nivel (`xp`), iconos de habilidad, datos de enemigo y
  lugar, y en los investigadores `deck_options` / `deck_requirements` (JSON).
  `restrictions` marca las cartas características ("Sólo para el mazo de…").
  `image_file` / `back_image_file` apuntan a las imágenes locales.
* `packs`, `factions` (con color de clase), `types`, `subtypes`, `encounter_sets`.
* `card_traits`: rasgos normalizados para filtrar.
* `campaigns`, `scenarios`, `scenario_encounter_sets`: campañas de los productos
  cargados (Hermanos de las cenizas, Vástagos de la sangre), sus escenarios, la
  página de la guía y los conjuntos de encuentros que usa cada uno.
* `decks` y `deck_cards`: mazos del usuario.
* Vistas: `player_cards`, `investigators`, `cards_es`.

Ejemplo:

```sql
SELECT nombre, texto FROM cards_es WHERE faction_code='guardian' AND xp=0;
SELECT name_es, json_extract(deck_options,'$') FROM cards WHERE type_code='investigator';
```

## Reglas de mazo que aplica `deckbuilder.py`

Según el Reglamento del Capítulo 2 (p. 30): tamaño de mazo (30), opciones de
creación por clase y nivel, máximo 2 copias por nombre, cartas características
obligatorias que no cuentan para el tamaño, y Debilidades fuera del recuento.

## Fuentes

* Datos: [ArkhamDB](https://arkhamdb.com/api/doc) (inglés) y
  [es.arkhamdb.com](https://es.arkhamdb.com) (español).
* Respaldo: [arkham.build](https://arkham.build) para el texto en español que
  ArkhamDB aún no tiene (Vástagos de la sangre), las imágenes que faltan y los
  datos de campañas y escenarios.
* Imágenes: ArkhamDB (escaneos en inglés; no hay imágenes en español públicas).

Las cartas, textos e imágenes son © Fantasy Flight Games. Uso personal.

## Docker

Para instalarlo en un servidor propio (por ejemplo Cerberus, en `/opt/docker/stacks/apps/AHLCG`) con `docker compose up -d --build`, ver [docs/docker.md](docs/docker.md).
