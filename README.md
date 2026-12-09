# AHLCG — Entorno local de Arkham Horror: El juego de cartas

Base de datos local de cartas (con imágenes) para construir mazos y jugar las
campañas del **Capítulo 2**. Empieza por la **Caja básica (2026)**
(código ArkhamDB `core_2026`, 195 cartas + 1 cara enlazada).

## Contenido

| Ruta | Qué es |
|---|---|
| `data/ahlcg.sqlite` | Base de datos SQLite con todas las cartas (texto en inglés y español) |
| `data/raw/` | JSON originales de ArkhamDB (`cards_en.json`, `cards_es.json`, lista de productos) |
| `images/cards/` | Imágenes de las cartas: `<código>.png/.jpg` (anverso) y `<código>b.jpg` (reverso) |
| `db/schema.sql` | Esquema de la base de datos (cartas, productos, clases, mazos) |
| `scripts/build_db.py` | Descarga datos e imágenes y reconstruye la base de datos |
| `scripts/deckbuilder.py` | Utilidades de construcción de mazos por línea de comandos |

## Uso

Requiere sólo Python 3.9+ (sin dependencias).

```bash
# Reconstruir la BD (descarga lo que falte)
python3 scripts/build_db.py
# Añadir más productos, p. ej. la expansión de campaña del Capítulo 2
python3 scripts/build_db.py --packs core_2026 cob
# Reconstruir sin red a partir de data/raw/
python3 scripts/build_db.py --offline

# Constructor de mazos
python3 scripts/deckbuilder.py investigadores
python3 scripts/deckbuilder.py elegibles 12001 --nivel 0
python3 scripts/deckbuilder.py nuevo "Daniela – Hermanos de las cenizas" 12001
python3 scripts/deckbuilder.py poner 1 12020 2
python3 scripts/deckbuilder.py ver 1
```

## Base de datos

* `cards`: una fila por carta (o cara enlazada). Columnas en inglés sin sufijo
  y traducción española en `*_es` (`name_es`, `text_es`, `traits_es`…).
  Estadísticas, coste, nivel (`xp`), iconos de habilidad, datos de enemigo y
  lugar, y en los investigadores `deck_options` / `deck_requirements` (JSON).
  `restrictions` marca las cartas características ("Sólo para el mazo de…").
  `image_file` / `back_image_file` apuntan a las imágenes locales.
* `packs`, `factions` (con color de clase), `types`, `subtypes`, `encounter_sets`.
* `card_traits`: rasgos normalizados para filtrar.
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
* Imágenes: ArkhamDB (escaneos en inglés; no hay imágenes en español públicas).

Las cartas, textos e imágenes son © Fantasy Flight Games. Uso personal.
