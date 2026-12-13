# Modelo de datos a partir de arkhamdb-json-data

Propuesta (13-dic-2026) para replicar en nuestra base de datos SQLite todo el
contenido de ArkhamDB, siguiendo el diseño de su repositorio de datos:
<https://github.com/Kamalisk/arkhamdb-json-data> (revisado en su último commit
del 13-dic-2026).

## 1. Qué hay en ese repositorio

Es **la fuente de la que se alimenta ArkhamDB**: la API pública sirve estos
mismos ficheros. Se edita a mano por la comunidad y se valida con esquemas JSON
(`schema/*.json`).

| Fichero / carpeta | Contenido | Tamaño |
|---|---|---|
| `cycles.json` | Ciclos (code, name, position, size) | 20 ciclos |
| `packs.json` | Packs (code, cycle_code, name, position, date_release, size, chapter, replaced, reprint_packs, reprint_type, cgdb_id) | 115 packs |
| `factions.json` | Clases (code, name, is_primary) | 7 |
| `types.json` | Tipos de carta (code, name) | 13: asset, event, skill, investigator, enemy, treachery, location, act, agenda, story, scenario, key, enemy_location |
| `subtypes.json` | Subtipos (code, name) | weakness, basicweakness |
| `encounters.json` | Conjuntos de encuentros (code, name) | 391 |
| `taboos.json` | Listas de tabúes (id, code, name, active, date_start, cards[]) | 10 listas |
| `pack/<ciclo>/<pack>.json` y `<pack>_encounter.json` | Cartas en inglés, separadas en jugador y encuentro | 6.116 cartas |
| `translations/<idioma>/…` | Las mismas carpetas, sólo con los campos de texto traducidos | `es`: 5.879 cartas |
| `illustrator_aliases.json` | Nombres alternativos de ilustradores | |

Detalles importantes que se ven en los esquemas:

- **Clave de carta = `code`** (texto, "01001"). Obligatorios: `code`,
  `pack_code`, `position`, `quantity`.
- **Valores numéricos especiales**: `null` = "–", `-2` = "X", `-3` = "*"
  (coste, vida, cordura, combate/evasión del enemigo, velo, pistas, perdición,
  habilidades). Hay que conservar esta convención.
- **Relaciones entre cartas** (con número de cartas que las usan):
  - `duplicate_of` (195): reedición de otra carta (p. ej. Revised Core → Core).
  - `alternate_of` (18): versión alternativa / paralela de un investigador.
  - `back_link` (361): la otra cara cuando el reverso es otra carta
    (11068a → 11068b).
  - `bonded_to` (31): carta vinculada, **por nombre**, no por código.
  - `restrictions` (253): "investigator:11001" → carta exclusiva de un
    investigador.
- **Campos estructurados en JSON**: `deck_options`, `deck_requirements`,
  `side_deck_options`, `customization_options`. Son reglas de construcción de
  mazos; se guardan tal cual en una columna JSON.
- **Traducciones**: cada idioma sólo trae `code` + campos de texto (name,
  subname, traits, text, flavor, back_name, back_text, back_flavor,
  back_traits, slot, customization_text, customization_change…). El resto se
  toma del original en inglés.
- **Hay traducción al español de `cob`** (Vástagos de la sangre) en
  `translations/es/pack/small_campaign_expansions/cob.json`, aunque la API de
  es.arkhamdb.com todavía la sirve en inglés.
- **Campañas y escenarios no están** en este repositorio: un escenario es una
  carta de tipo `scenario`. La relación campaña → escenarios → conjuntos de
  encuentros la seguimos tomando de arkham.build (tablas `campaigns`,
  `scenarios`, `scenario_encounter_sets`, que ya existen).

## 2. Modelo propuesto (SQLite)

Mismos nombres de campo que ArkhamDB para que la carga sea directa.

```sql
-- Catálogos -------------------------------------------------------------
CREATE TABLE cycles (
    code TEXT PRIMARY KEY, name TEXT, name_es TEXT,
    position INTEGER, size INTEGER
);
CREATE TABLE packs (
    code TEXT PRIMARY KEY,
    cycle_code TEXT REFERENCES cycles(code),
    name TEXT, name_es TEXT,
    position INTEGER, size INTEGER, chapter INTEGER,
    date_release TEXT, replaced INTEGER, reprint_type TEXT, cgdb_id INTEGER
);
-- reprint_packs: qué packs reedita cada pack (relación N:M)
CREATE TABLE pack_reprints (
    pack_code TEXT REFERENCES packs(code),
    reprinted_pack_code TEXT REFERENCES packs(code),
    PRIMARY KEY (pack_code, reprinted_pack_code)
);
CREATE TABLE factions (code TEXT PRIMARY KEY, name TEXT, name_es TEXT, is_primary INTEGER);
CREATE TABLE types    (code TEXT PRIMARY KEY, name TEXT, name_es TEXT);
CREATE TABLE subtypes (code TEXT PRIMARY KEY, name TEXT, name_es TEXT);
CREATE TABLE encounter_sets (code TEXT PRIMARY KEY, name TEXT, name_es TEXT);

-- Cartas ------------------------------------------------------------------
CREATE TABLE cards (
    code TEXT PRIMARY KEY,
    pack_code TEXT NOT NULL REFERENCES packs(code),
    position INTEGER NOT NULL, quantity INTEGER NOT NULL,
    type_code TEXT REFERENCES types(code),
    subtype_code TEXT REFERENCES subtypes(code),
    faction_code TEXT REFERENCES factions(code),
    faction2_code TEXT, faction3_code TEXT,
    encounter_code TEXT REFERENCES encounter_sets(code),
    encounter_position INTEGER,
    -- textos en inglés (los traducidos van en card_translations)
    name TEXT, subname TEXT, traits TEXT, text TEXT, flavor TEXT,
    back_name TEXT, back_subname TEXT, back_traits TEXT, back_text TEXT, back_flavor TEXT,
    -- valores de juego (null = "–", -2 = "X", -3 = "*")
    cost INTEGER, xp INTEGER,
    skill_willpower INTEGER, skill_intellect INTEGER, skill_combat INTEGER,
    skill_agility INTEGER, skill_wild INTEGER,
    health INTEGER, sanity INTEGER, health_per_investigator INTEGER,
    enemy_fight INTEGER, enemy_evade INTEGER, enemy_damage INTEGER, enemy_horror INTEGER,
    shroud INTEGER, clues INTEGER, clues_fixed INTEGER, doom INTEGER,
    victory INTEGER, vengeance INTEGER, stage INTEGER,
    slot TEXT, deck_limit INTEGER, bonded_count INTEGER,
    is_unique INTEGER, exceptional INTEGER, myriad INTEGER, permanent INTEGER,
    exile INTEGER, hidden INTEGER, double_sided INTEGER,
    restrictions TEXT, tags TEXT,
    illustrator TEXT, back_illustrator TEXT, errata_date TEXT,
    -- reglas de construcción en JSON, tal cual vienen
    deck_options TEXT, deck_requirements TEXT,
    side_deck_options TEXT, side_deck_requirements TEXT,
    customization_options TEXT, customization_text TEXT, customization_change TEXT,
    raw TEXT                       -- JSON original completo de la carta
);

-- Textos traducidos: una fila por carta e idioma (de momento 'es')
CREATE TABLE card_translations (
    code TEXT REFERENCES cards(code), locale TEXT,
    name TEXT, subname TEXT, traits TEXT, text TEXT, flavor TEXT,
    back_name TEXT, back_subname TEXT, back_traits TEXT, back_text TEXT, back_flavor TEXT,
    slot TEXT, customization_text TEXT, customization_change TEXT,
    PRIMARY KEY (code, locale)
);

-- Relaciones entre cartas (la "base documental")
CREATE TABLE card_links (
    card_code TEXT REFERENCES cards(code),
    related_code TEXT REFERENCES cards(code),
    kind TEXT,      -- 'duplicate_of' | 'alternate_of' | 'back_link' | 'bonded_to' | 'restricted_to'
    PRIMARY KEY (card_code, related_code, kind)
);
CREATE TABLE card_traits (            -- ya existe: un rasgo por fila para buscar
    card_code TEXT REFERENCES cards(code), trait TEXT, locale TEXT,
    PRIMARY KEY (card_code, trait, locale)
);
CREATE TABLE card_images (            -- ficheros bajados en el paso 3
    card_code TEXT REFERENCES cards(code),
    side TEXT,                        -- 'front' | 'back'
    path TEXT,                        -- images/cards/<pack>/<fichero>
    PRIMARY KEY (card_code, side)
);

-- Tabúes ------------------------------------------------------------------
CREATE TABLE taboos (
    id INTEGER PRIMARY KEY, code TEXT, name TEXT,
    active INTEGER, date_start TEXT
);
CREATE TABLE taboo_cards (
    taboo_id INTEGER REFERENCES taboos(id),
    card_code TEXT REFERENCES cards(code),
    xp INTEGER, text TEXT, deck_limit INTEGER, exceptional INTEGER,
    replacement_text TEXT,
    changes TEXT,                     -- resto de cambios en JSON
    PRIMARY KEY (taboo_id, card_code)
);
```

Se mantienen las tablas que ya tenemos y que no vienen de este repositorio:
`campaigns`, `scenarios`, `scenario_encounter_sets` (arkham.build), `decks`,
`deck_cards` y `meta`.

### Qué consultas permite

- En qué pack salió una carta y en cuáles se reeditó:
  `cards` + `card_links (kind='duplicate_of')` + `pack_reprints`.
- Cartas de un conjunto de encuentros, en orden: `encounter_code` +
  `encounter_position`.
- Versiones paralelas de un investigador y sus cartas exclusivas:
  `alternate_of` y `restricted_to`.
- Cómo afecta cada lista de tabúes a una carta: `taboo_cards`.
- Textos en español con respaldo en inglés:
  `COALESCE(t.name, c.name)` con `card_translations t` en `locale='es'`.

### Cómo quedó implementado (13-dic-2026)

`scripts/build_db.py` ya carga este modelo en `data/ahlcg.sqlite` (esquema en
`db/schema.sql`) con dos diferencias respecto a la propuesta de arriba:

- **Traducciones en la tabla `cards`**: en vez de `card_translations`, las columnas
  `*_es` (name_es, text_es…) siguen en `cards`, porque la web, el constructor y
  `deckbuilder.py` las usan así. Si se añade otro idioma, se pasará a la tabla.
- **Imágenes en `cards.image_file` / `back_image_file`** en vez de `card_images`.

Fuentes que combina: la API en español (`data/arkhamdb/cartas/`, estructura ya
interpretada: `deck_requirements`, `restrictions`… como objetos, caras enlazadas
y rutas de imagen) y arkhamdb-json-data (textos originales en inglés, traducciones
más recientes, catálogos, relaciones y tabúes). El español se toma de json-data y,
si falta o copia el inglés, de la API.

## 3. Recomendación para la descarga

Para cargar **todo**, este repositorio es mejor fuente que la API:

1. Un `git clone` (unos 60 MB) trae de una vez todas las cartas, todas las
   traducciones, ciclos, tipos, facciones, conjuntos de encuentros y tabúes,
   sin cientos de llamadas. Para actualizar basta un `git pull`.
2. Trae la traducción al español de `cob` que la API no sirve.
3. Trae los catálogos (ciclos, tipos, facciones, subtipos, tabúes) que la API
   no da como listas.

La API sigue siendo útil para lo que el repositorio no tiene: `imagesrc` /
`backimagesrc` (rutas de imagen) y el recuento `known` de cartas ya
publicadas. Por eso los pasos 1 a 3 del script siguen valiendo.

Propuesta de siguiente paso del script (pendiente de validar):
**Paso 4: clonar o actualizar arkhamdb-json-data en `data/arkhamdb/json-data/`.**
Después, un script de carga que lea esa carpeta y rellene las tablas de arriba.
