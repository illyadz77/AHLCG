-- Esquema de la base de datos local de Arkham Horror LCG
-- Texto en inglés en las columnas sin sufijo; traducción española en *_es.
-- Las columnas JSON (deck_options, deck_requirements, restrictions,
-- customization_options, raw_en, raw_es) se consultan con json_extract().

PRAGMA foreign_keys = ON;

CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE packs (
    code           TEXT PRIMARY KEY,   -- p.ej. core_2026
    name           TEXT,
    name_es        TEXT,
    cycle_position INTEGER,            -- 12 = Capítulo 2
    position       INTEGER,
    total          INTEGER,
    date_release   TEXT,
    url            TEXT
);

-- Lista completa de productos tal como la da la API de ArkhamDB en español
-- (https://es.arkhamdb.com/api/public/packs/?_format=json). Se rellena con
-- scripts/admin_db.py («Cargar lista de ArkhamDB») y en cada reconstrucción.
CREATE TABLE api_packs (
    code           TEXT PRIMARY KEY,
    id             INTEGER,
    name           TEXT,
    chapter        INTEGER,
    cycle_position INTEGER,
    position       INTEGER,
    total          INTEGER,
    known          INTEGER,
    available      TEXT,
    replaced       INTEGER,
    reprint_type   TEXT,
    reprint_packs  TEXT,               -- JSON
    url            TEXT,
    raw            TEXT,               -- registro JSON completo
    fetched_at     TEXT
);

CREATE TABLE factions       (code TEXT PRIMARY KEY, name TEXT, name_es TEXT, color TEXT);
CREATE TABLE types          (code TEXT PRIMARY KEY, name TEXT, name_es TEXT);
CREATE TABLE subtypes       (code TEXT PRIMARY KEY, name TEXT, name_es TEXT);
CREATE TABLE encounter_sets (code TEXT PRIMARY KEY, name TEXT, name_es TEXT);

-- Campañas y escenarios (metadatos de arkham.build) para el generador de campañas
CREATE TABLE campaigns (
    code TEXT PRIMARY KEY, name TEXT, name_es TEXT, cycle_code TEXT,
    guide_url_es TEXT, guide_url_en TEXT,
    guide_file TEXT              -- texto de la guía en docs/campanas/… si lo tenemos
);
CREATE TABLE scenarios (
    code TEXT PRIMARY KEY, campaign_code TEXT REFERENCES campaigns(code),
    position INTEGER, name TEXT, name_es TEXT, guide_page INTEGER
);
CREATE TABLE scenario_encounter_sets (
    scenario_code TEXT REFERENCES scenarios(code), encounter_code TEXT,
    cards TEXT,                  -- JSON: sólo algunas cartas del conjunto, si aplica
    position INTEGER,
    PRIMARY KEY (scenario_code, encounter_code)
);

CREATE TABLE cards (
    code                    TEXT PRIMARY KEY,  -- 12001, 12179b…
    pack_code               TEXT REFERENCES packs(code),
    position                INTEGER,           -- número de colección
    quantity                INTEGER,           -- copias en el producto
    type_code               TEXT,              -- investigator, asset, event, skill, enemy…
    subtype_code            TEXT,              -- weakness, basicweakness
    faction_code            TEXT,              -- guardian, seeker, rogue, mystic, survivor, neutral, mythos
    faction2_code           TEXT,
    faction3_code           TEXT,
    encounter_code          TEXT,              -- NULL = carta de jugador
    encounter_position      INTEGER,
    -- inglés
    name TEXT, subname TEXT, traits TEXT, text TEXT, flavor TEXT,
    back_name TEXT, back_text TEXT, back_flavor TEXT, slot TEXT,
    -- español
    name_es TEXT, subname_es TEXT, traits_es TEXT, text_es TEXT, flavor_es TEXT,
    back_name_es TEXT, back_text_es TEXT, back_flavor_es TEXT, slot_es TEXT,
    -- estadísticas
    cost INTEGER, xp INTEGER,
    skill_willpower INTEGER, skill_intellect INTEGER, skill_combat INTEGER,
    skill_agility INTEGER, skill_wild INTEGER,
    health INTEGER, sanity INTEGER, health_per_investigator INTEGER,
    enemy_fight INTEGER, enemy_evade INTEGER, enemy_damage INTEGER, enemy_horror INTEGER,
    shroud INTEGER, clues INTEGER, clues_fixed INTEGER, doom INTEGER,
    stage INTEGER, victory INTEGER, vengeance INTEGER,
    -- reglas de mazo
    deck_limit INTEGER,
    is_unique INTEGER, exceptional INTEGER, myriad INTEGER, permanent INTEGER,
    exile INTEGER, double_sided INTEGER, hidden INTEGER, spoiler INTEGER,
    bonded_to TEXT, bonded_count INTEGER,
    linked_to_code TEXT,         -- cara enlazada (p.ej. 12179b → 12179)
    duplicate_of_code TEXT,      -- reimpresión de una carta anterior
    deck_requirements TEXT,      -- JSON (investigadores)
    deck_options TEXT,           -- JSON (investigadores)
    restrictions TEXT,           -- JSON ("Sólo para el mazo de …")
    tags TEXT,
    customization_text TEXT, customization_text_es TEXT, customization_options TEXT,
    illustrator TEXT,
    errata_date TEXT,
    url TEXT,
    imagesrc TEXT, backimagesrc TEXT,           -- ruta remota en arkhamdb.com
    image_file TEXT, back_image_file TEXT,      -- ruta local relativa al repo
    raw_en TEXT, raw_es TEXT                    -- JSON original completo
);

CREATE INDEX idx_cards_pack     ON cards(pack_code, position);
CREATE INDEX idx_cards_type     ON cards(type_code);
CREATE INDEX idx_cards_faction  ON cards(faction_code);
CREATE INDEX idx_cards_name     ON cards(name);
CREATE INDEX idx_cards_name_es  ON cards(name_es);

-- Rasgos (en inglés, normalizados) para filtrar: "Weapon", "Ally", "Spell"…
CREATE TABLE card_traits (
    card_code TEXT REFERENCES cards(code),
    trait     TEXT,
    PRIMARY KEY (card_code, trait)
);

-- Mazos del usuario (base para el constructor de mazos)
CREATE TABLE decks (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    name               TEXT NOT NULL,
    investigator_code  TEXT NOT NULL REFERENCES cards(code),
    campaign           TEXT,
    xp_total           INTEGER DEFAULT 0,
    xp_spent           INTEGER DEFAULT 0,
    notes              TEXT,
    arkhamdb_id        INTEGER,        -- si se exporta/importa desde ArkhamDB
    created_at         TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
    updated_at         TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);

CREATE TABLE deck_cards (
    deck_id   INTEGER REFERENCES decks(id) ON DELETE CASCADE,
    card_code TEXT REFERENCES cards(code),
    quantity  INTEGER NOT NULL CHECK (quantity > 0),
    slot      TEXT NOT NULL DEFAULT 'main',  -- main | side | ignore
    PRIMARY KEY (deck_id, card_code, slot)
);

-- Vistas de ayuda
CREATE VIEW player_cards AS
SELECT * FROM cards
WHERE encounter_code IS NULL
  AND type_code IN ('investigator','asset','event','skill','treachery','enemy','story');

CREATE VIEW investigators AS
SELECT code, name, name_es, subname, subname_es, faction_code,
       skill_willpower, skill_intellect, skill_combat, skill_agility,
       health, sanity, text_es, back_text_es,
       json_extract(deck_requirements, '$.size') AS deck_size,
       deck_options, deck_requirements, image_file, back_image_file
FROM cards WHERE type_code = 'investigator';

CREATE VIEW cards_es AS
SELECT code, pack_code, position,
       COALESCE(name_es, name) AS nombre, COALESCE(subname_es, subname) AS subtitulo,
       type_code, faction_code, cost, xp,
       COALESCE(traits_es, traits) AS rasgos, COALESCE(text_es, text) AS texto,
       COALESCE(slot_es, slot) AS ranura,
       skill_willpower, skill_intellect, skill_combat, skill_agility, skill_wild,
       encounter_code, image_file
FROM cards;
