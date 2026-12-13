#!/usr/bin/env python3
"""Construye la base de datos SQLite de cartas de Arkham Horror LCG a partir de
lo descargado con scripts/descargar_arkhamdb.sh.

Uso:
    python3 scripts/build_db.py                         # todos los packs descargados
    python3 scripts/build_db.py --packs core_2026 cob   # sólo esos packs
    python3 scripts/build_db.py --descargar --packs cob # baja antes esos packs de la API

Fuentes (ver docs/modelo-datos.md):
  * data/arkhamdb/packs.json           lista de packs de la API (paso 1 del script)
  * data/arkhamdb/cartas/<pack>.json   cartas de la API en español (paso 2): estructura,
                                       textos en español e inglés (real_*), rutas de imagen
  * data/arkhamdb/json-data/           repositorio arkhamdb-json-data (paso 4): textos
                                       originales en inglés, traducciones (translations/es),
                                       ciclos, clases, tipos, conjuntos de encuentros,
                                       relaciones entre cartas y tabúes
  * data/raw/metadata_es_ab.json       campañas y escenarios de arkham.build
  * imágenes: $AHLCG_IMAGENES/<pack>/  (paso 3; por defecto servidor/imagenes/<pack>/
                                       si existe, y si no images/cards/<pack>/)

Ya no descarga imágenes: eso lo hace el paso 3 de descargar_arkhamdb.sh.
Sólo usa la biblioteca estándar de Python 3.9+.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"                 # descargas antiguas (admin_db.py las sigue usando)
ARKHAMDB = DATA / "arkhamdb"       # salida de scripts/descargar_arkhamdb.sh
CARTAS = ARKHAMDB / "cartas"
JSON_DATA = ARKHAMDB / "json-data"
IMAGES = ROOT / "images" / "cards"  # carpeta de imágenes por defecto (fuera de Cerberus)
DB_PATH = DATA / "ahlcg.sqlite"
SCHEMA = ROOT / "db" / "schema.sql"

EN = "https://arkhamdb.com"
ES = "https://es.arkhamdb.com"
PACKS_ES = "https://es.arkhamdb.com/api/public/packs/?_format=json"
AB_META_ES = "https://api.arkham.build/v1/cache/metadata/es"  # campañas y escenarios
# Guías de campaña ya transcritas (docs/campanas/…), por código de campaña
GUIDES = {"cob": "docs/campanas/vastagos-de-la-sangre", "core_ch2": "docs/campanas/hermanos-de-las-cenizas"}
UA = "ahlcg-local-db/1.0 (+personal deckbuilding tool)"

# Productos que exporta la web cuando la BD se construye con todos los packs
# (la web no puede llevar las ~6.000 cartas: el artefacto admite 512 ficheros).
DEFAULT_WEB_PACKS = ["core_2026", "tom", "car", "and", "mar", "mig", "cob",
                     "traces_to_nowhere_pack", "ptc", "ptcp", "ptcc", "core", "rcore"]

# Colores de clase (aprox. los usados por arkham.build) para la interfaz
FACTION_COLORS = {"guardian": "#2b80c5", "seeker": "#ec8426", "rogue": "#107116",
                  "mystic": "#4331b9", "survivor": "#cc3038", "neutral": "#606060",
                  "mythos": "#3a3a3a"}

# Campos de texto que se traducen (json-data translations/es)
TEXT_FIELDS = ["name", "subname", "traits", "text", "flavor", "back_name", "back_subname",
               "back_traits", "back_text", "back_flavor", "slot", "customization_text"]


def images_dir() -> Path:
    """Carpeta de imágenes por pack, como en descargar_arkhamdb.sh: $AHLCG_IMAGENES o,
    si no, servidor/imagenes si existe (Cerberus) y si no images/cards."""
    d = os.environ.get("AHLCG_IMAGENES")
    if not d:
        d = "servidor/imagenes" if (ROOT / "servidor" / "imagenes").is_dir() else "images/cards"
    p = Path(d)
    return p if p.is_absolute() else ROOT / p


def rel(p: Path) -> str:
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


# --------------------------------------------------------------------------- red
def fetch(url: str, binary: bool = False, retries: int = 4):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            return data if binary else json.loads(data.decode("utf-8"))
        except (urllib.error.URLError, TimeoutError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code == 404:
                raise
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)


def save_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=4), encoding="utf-8")


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def download_raw(packs: list[str]) -> None:
    """Baja de la API la lista de packs y las cartas de los packs indicados (como los
    pasos 1 y 2 de descargar_arkhamdb.sh), actualiza json-data si ya está clonado y
    baja los metadatos de campañas de arkham.build. No baja imágenes."""
    print("Descargando lista de productos…")
    save_json(ARKHAMDB / "packs.json", fetch(f"{ES}/api/public/packs/"))
    for p in packs:
        url = f"{ES}/api/public/cards/{p}"
        print(f"  {p} → {url}")
        save_json(CARTAS / f"{p}.json", fetch(url))
    if (JSON_DATA / ".git").exists():
        print("  actualizando arkhamdb-json-data (git pull)…")
        subprocess.run(["git", "-C", str(JSON_DATA), "pull", "--ff-only", "--quiet"], check=False)
    else:
        print("  (falta data/arkhamdb/json-data: lanza el paso 4 de descargar_arkhamdb.sh)")
    try:
        print(f"  campañas y escenarios → {AB_META_ES}")
        save_json(RAW / "metadata_es_ab.json", fetch(AB_META_ES)["data"])
    except Exception as e:  # noqa: BLE001
        print(f"  (sin metadatos de arkham.build: {e})")


# ----------------------------------------------------------------- utilidades
def J(v):
    """Serializa listas/dicts a JSON para guardarlos en una columna TEXT."""
    if v is None:
        return None
    return json.dumps(v, ensure_ascii=False)


def B(v):
    return None if v is None else int(bool(v))


def flatten(cards: list[dict]) -> list[dict]:
    """Devuelve las cartas más sus caras enlazadas (linked_card) como filas propias."""
    out = []
    for c in cards:
        out.append(c)
        lc = c.get("linked_card")
        if lc:
            lc = dict(lc)
            lc.setdefault("linked_to_code", c["code"])
            out.append(lc)
    return out


def by_code(rows: list[dict]) -> dict:
    return {r["code"]: r for r in rows}


# ------------------------------------------------------------ json-data (fuente)
class JsonData:
    """Lee el repositorio arkhamdb-json-data (si está) con sus traducciones al español."""

    def __init__(self, base: Path = JSON_DATA, locale: str = "es"):
        self.ok = (base / "packs.json").exists()
        self.base, self.locale = base, locale
        if not self.ok:
            self.cards, self.tr = {}, {}
            return
        self.cards = by_code([c for f in sorted(glob.glob(str(base / "pack" / "*" / "*.json")))
                              for c in load_json(f)])
        self.tr = by_code([c for f in sorted(glob.glob(str(base / "translations" / locale /
                                                           "pack" / "*" / "*.json")))
                           for c in load_json(f)])
        # Las reediciones (duplicate_of) sólo traen lo que cambia: completar con el
        # original, también su traducción
        for code, c in self.cards.items():
            orig = c.get("duplicate_of")
            o = self.cards.get(orig)
            if o:
                for k, v in o.items():
                    c.setdefault(k, v)
            if orig in self.tr:
                self.tr[code] = {**self.tr[orig], **self.tr.get(code, {}), "code": code}

    def table(self, name: str) -> list[dict]:
        """Catálogo (cycles, packs, factions…) con el nombre en español en name_es."""
        if not self.ok:
            return []
        rows = load_json(self.base / f"{name}.json")
        p = self.base / "translations" / self.locale / f"{name}.json"
        es = by_code(load_json(p)) if p.exists() else {}
        for r in rows:
            r["name_es"] = es.get(r["code"], {}).get("name")
        return rows


# ----------------------------------------------------------------- base de datos
CARD_COLS = [
    "code", "pack_code", "position", "quantity", "type_code", "subtype_code",
    "faction_code", "faction2_code", "faction3_code", "encounter_code",
    "encounter_position", "name", "subname", "traits", "text", "flavor",
    "back_name", "back_text", "back_flavor", "slot", "back_subname", "back_traits",
    "name_es", "subname_es", "traits_es", "text_es", "flavor_es", "back_name_es",
    "back_text_es", "back_flavor_es", "slot_es", "back_subname_es", "back_traits_es",
    "cost", "xp", "skill_willpower",
    "skill_intellect", "skill_combat", "skill_agility", "skill_wild", "health",
    "sanity", "health_per_investigator", "enemy_fight", "enemy_evade",
    "enemy_damage", "enemy_horror", "shroud", "clues", "clues_fixed", "doom",
    "stage", "victory", "vengeance", "deck_limit", "is_unique", "exceptional",
    "myriad", "permanent", "exile", "double_sided", "hidden", "spoiler",
    "bonded_to", "bonded_count", "linked_to_code", "duplicate_of_code",
    "alternate_of_code", "back_link_code",
    "deck_requirements", "deck_options", "restrictions", "tags",
    "customization_text", "customization_text_es", "customization_options",
    "customization_change", "side_deck_options", "side_deck_requirements",
    "illustrator", "back_illustrator", "errata_date", "url", "imagesrc", "backimagesrc",
    "image_file", "back_image_file", "raw_en", "raw_es", "raw_json_data",
]


def card_row(api: dict | None, jd: dict | None, tr: dict | None) -> dict:
    """Une una carta de la API en español (api), su registro de json-data en inglés (jd)
    y su traducción de json-data (tr). La API manda en la estructura (deck_requirements,
    restrictions… ya vienen como objetos, que es lo que usa la web); json-data en los
    textos originales y las relaciones."""
    api, jd, tr = api or {}, jd or {}, tr or {}
    base = {**jd, **api}  # valores de juego: API (resuelve reediciones), si no json-data

    def en(k):
        # inglés: json-data; si no, los real_* de la API (name, text, traits, slot)
        for v in (jd.get(k), api.get("real_" + k)):
            if v not in (None, ""):
                return v
        return None if jd else api.get(k)  # sin json-data no hay otra fuente

    def es(k):
        # español: traducción de json-data; si no, el texto de la API. Si el de la API es
        # igual al inglés sólo se toma cuando la carta está traducida (p. ej. "Amnesia"),
        # porque ArkhamDB devuelve el inglés de lo que no tiene traducción.
        # Las traducciones de json-data a veces copian el inglés: entonces vale la API.
        e = en(k)
        vals = [v for v in (tr.get(k), api.get(k)) if v not in (None, "")]
        for v in vals:
            if v != e:
                return v
        return vals[0] if vals and tr else None

    def rel(k_api, k_jd):
        return api.get(k_api) or jd.get(k_jd)

    return {
        "code": base["code"],
        "pack_code": base.get("pack_code"),
        "position": base.get("position"),
        "quantity": base.get("quantity"),
        "type_code": base.get("type_code"),
        "subtype_code": base.get("subtype_code"),
        "faction_code": base.get("faction_code"),
        "faction2_code": base.get("faction2_code"),
        "faction3_code": base.get("faction3_code"),
        "encounter_code": base.get("encounter_code"),
        "encounter_position": base.get("encounter_position"),
        **{k: en(k) for k in ("name", "subname", "traits", "text", "flavor", "back_name",
                              "back_text", "back_flavor", "slot", "back_subname", "back_traits")},
        **{f"{k}_es": es(k) for k in ("name", "subname", "traits", "text", "flavor",
                                      "back_name", "back_text", "back_flavor", "slot",
                                      "back_subname", "back_traits")},
        **{k: base.get(k) for k in (
            "cost", "xp", "skill_willpower", "skill_intellect", "skill_combat",
            "skill_agility", "skill_wild", "health", "sanity", "enemy_fight", "enemy_evade",
            "enemy_damage", "enemy_horror", "shroud", "clues", "doom", "stage", "victory",
            "vengeance", "deck_limit", "bonded_to", "bonded_count", "tags", "illustrator",
            "back_illustrator", "url", "imagesrc", "backimagesrc", "customization_change",
            "side_deck_requirements")},
        **{k: B(base.get(k)) for k in (
            "health_per_investigator", "clues_fixed", "is_unique", "exceptional", "myriad",
            "permanent", "exile", "double_sided", "hidden", "spoiler")},
        "linked_to_code": api.get("linked_to_code"),
        "duplicate_of_code": rel("duplicate_of_code", "duplicate_of"),
        "alternate_of_code": rel("alternate_of_code", "alternate_of"),
        "back_link_code": rel("back_link", "back_link"),
        "deck_requirements": J(base.get("deck_requirements")),
        "deck_options": J(base.get("deck_options")),
        "restrictions": J(base.get("restrictions")),
        "customization_text": en("customization_text"),
        "customization_text_es": es("customization_text"),
        "customization_options": J(base.get("customization_options")),
        "side_deck_options": J(base.get("side_deck_options")),
        "errata_date": J(base.get("errata_date")),
        "image_file": None,
        "back_image_file": None,
        "raw_en": J(jd) if jd else None,
        "raw_es": J({k: v for k, v in api.items() if k != "linked_card"}) if api else None,
        "raw_json_data": J({"card": jd, "es": tr}) if jd or tr else None,
    }


def find_image(pack: str, code: str, src: str | None, back: bool, img_dir: Path) -> str | None:
    """Ruta (relativa a la raíz si se puede) de la imagen de una cara en la carpeta de su
    pack (paso 3): la de ArkhamDB (src) o la de respaldo de arkham.build (<code>[b].webp)."""
    names = []
    if src:
        names.append(os.path.basename(src))
    names += [f"{code}{'b' if back else ''}.{e}" for e in ("webp", "png", "jpg")]
    for n in names:
        f = img_dir / pack / n
        if f.is_file() and f.stat().st_size:
            return rel(f)
    return None


def load_api_packs(con, packs: list[dict], fetched_at: str | None = None) -> int:
    """Guarda la respuesta de /api/public/packs/ (es) en la tabla api_packs."""
    at = fetched_at or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    con.execute("DELETE FROM api_packs")
    con.executemany(
        "INSERT INTO api_packs(code,id,name,chapter,cycle_position,position,total,known,"
        "available,replaced,reprint_type,reprint_packs,url,raw,fetched_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(p["code"], p.get("id"), p.get("name"), p.get("chapter"), p.get("cycle_position"),
          p.get("position"), p.get("total"), p.get("known"), p.get("available") or None,
          B(p.get("replaced")), p.get("reprint_type"), J(p.get("reprint_packs")), p.get("url"),
          J(p), at) for p in packs])
    return len(packs)


def available_packs() -> list[str]:
    """Packs con cartas descargadas (data/arkhamdb/cartas/<pack>.json)."""
    return sorted(p.stem for p in CARTAS.glob("*.json"))


def build_db(packs: list[str] | None = None, with_images: bool = False) -> None:
    """Reconstruye la BD. packs=None carga todos los descargados. with_images se
    conserva por compatibilidad con admin_db.py: las imágenes ya no se bajan aquí."""
    api_packs_path = ARKHAMDB / "packs.json"
    if not api_packs_path.exists():
        raise SystemExit("Falta data/arkhamdb/packs.json: lanza antes "
                         "bash scripts/descargar_arkhamdb.sh 1 2 4")
    full = packs is None
    api_packs = by_code(load_json(api_packs_path))
    jd = JsonData()
    if full:  # todos: los descargados de la API y los que sólo están en json-data
        packs = sorted(set(available_packs()) | {c.get("pack_code") for c in jd.cards.values()} - {None})
    if not jd.ok:
        print("  AVISO: falta data/arkhamdb/json-data (paso 4): sin textos originales, "
              "relaciones ni tabúes de arkhamdb-json-data.")
    img_dir = images_dir()

    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA.read_text(encoding="utf-8"))

    # --- catálogos
    cycles = jd.table("cycles")
    con.executemany("INSERT INTO cycles(code,name,name_es,position,size) VALUES (?,?,?,?,?)",
                    [(c["code"], c.get("name"), c.get("name_es"), c.get("position"),
                      c.get("size")) for c in cycles])
    cyc_pos = {c["code"]: c.get("position") for c in cycles}
    jd_packs = by_code(jd.table("packs"))
    for code in list(api_packs) + [c for c in jd_packs if c not in api_packs]:
        a, j = api_packs.get(code, {}), jd_packs.get(code, {})
        con.execute(
            "INSERT INTO packs(code,name,name_es,cycle_code,cycle_position,position,chapter,"
            "size,total,known,date_release,replaced,reprint_type,cgdb_id,url) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (code, j.get("name") or a.get("name"), j.get("name_es") or a.get("name"),
             j.get("cycle_code"), a.get("cycle_position") or cyc_pos.get(j.get("cycle_code")),
             a.get("position") or j.get("position"), a.get("chapter") or j.get("chapter"),
             j.get("size"), a.get("total"), a.get("known"),
             a.get("available") or j.get("date_release") or None,
             B(a.get("replaced", j.get("replaced"))), a.get("reprint_type") or j.get("reprint_type"),
             j.get("cgdb_id"), a.get("url")))
        for r in a.get("reprint_packs") or j.get("reprint_packs") or []:
            con.execute("INSERT OR IGNORE INTO pack_reprints VALUES (?,?)", (code, r))
    load_api_packs(con, list(api_packs.values()),
                   time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(api_packs_path.stat().st_mtime)))

    for c in jd.table("factions"):
        con.execute("INSERT INTO factions(code,name,name_es,color,is_primary) VALUES (?,?,?,?,?)",
                    (c["code"], c.get("name"), c.get("name_es"), FACTION_COLORS.get(c["code"]),
                     B(c.get("is_primary"))))
    for table, src in (("types", "types"), ("subtypes", "subtypes"),
                       ("encounter_sets", "encounters")):
        con.executemany(f"INSERT INTO {table}(code,name,name_es) VALUES (?,?,?)",
                        [(c["code"], c.get("name"), c.get("name_es")) for c in jd.table(src)])

    # --- cartas: las de la API de los packs elegidos + las de json-data que la API no da
    api_cards: dict[str, dict] = {}
    for p in packs:
        f = CARTAS / f"{p}.json"
        if not f.exists():
            continue  # sin descarga de la API: sólo json-data
        for c in flatten(load_json(f)):
            api_cards.setdefault(c["code"], c)
    # Los packs de reedición (p. ej. ptcp, ptcc) traen cartas con el código del pack
    # original (eotp, tuo…): cargarlos también, como hace la API.
    wanted = set(packs)
    for p in packs:
        wanted |= set(api_packs.get(p, {}).get("reprint_packs") or [])
    codes = list(api_cards) + [k for k, c in jd.cards.items()
                               if k not in api_cards and c.get("pack_code") in wanted]
    total = 0
    for code in codes:
        row = card_row(api_cards.get(code), jd.cards.get(code), jd.tr.get(code))
        if row["pack_code"] not in wanted:
            continue
        row["image_file"] = find_image(row["pack_code"], code, row["imagesrc"], False, img_dir)
        if row["backimagesrc"] or row["double_sided"] or row["type_code"] == "investigator":
            row["back_image_file"] = find_image(row["pack_code"], code, row["backimagesrc"],
                                                True, img_dir)
        con.execute(f"INSERT OR REPLACE INTO cards({','.join(CARD_COLS)}) "
                    f"VALUES ({','.join('?' * len(CARD_COLS))})", [row[c] for c in CARD_COLS])
        a, j = api_cards.get(code, {}), jd.cards.get(code, {})
        for t in (a.get("real_traits") or j.get("traits") or "").split("."):
            if t.strip():
                con.execute("INSERT OR IGNORE INTO card_traits(card_code,trait) VALUES (?,?)",
                            (code, t.strip()))
        total += 1

    load_links(con, jd)
    load_taboos(con, jd)
    load_campaigns(con)
    web = DEFAULT_WEB_PACKS if full else packs
    for k, v in (("built_at", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
                 ("packs", J(packs)), ("web_packs", J([p for p in web if p in wanted])),
                 ("images_dir", rel(img_dir)),
                 ("json_data", jd_version())):
        con.execute("INSERT INTO meta(key,value) VALUES (?,?)", (k, v))
    con.commit()
    sin = con.execute("SELECT count(*) FROM cards WHERE image_file IS NULL").fetchone()[0]
    con.close()
    print(f"BD creada en {DB_PATH.relative_to(ROOT)}: {total} cartas/caras de {len(packs)} "
          f"packs ({sin} sin imagen local en {rel(img_dir)}).")


def jd_version() -> str | None:
    if not (JSON_DATA / ".git").exists():
        return None
    r = subprocess.run(["git", "-C", str(JSON_DATA), "log", "-1", "--format=%h %cd",
                        "--date=short"], capture_output=True, text=True)
    return r.stdout.strip() or None


def load_links(con, jd: JsonData) -> None:
    """card_links: reediciones, alternativas, reversos, vinculadas y exclusivas."""
    have = {r[0] for r in con.execute("SELECT code FROM cards")}
    by_name: dict[str, list[str]] = {}
    for k, c in jd.cards.items():
        by_name.setdefault(c.get("name") or "", []).append(k)
    rows = set()
    for code in have:
        c = jd.cards.get(code, {})
        for kind in ("duplicate_of", "alternate_of", "back_link"):
            if c.get(kind):
                rows.add((code, c[kind], kind))
        if c.get("bonded_to"):
            for other in by_name.get(c["bonded_to"], []):
                rows.add((code, other, "bonded_to"))
        for part in (c.get("restrictions") or "").split(","):
            k, _, v = part.strip().partition(":")
            if k == "investigator" and v:
                for inv in v.split(":"):
                    rows.add((code, inv, "restricted_to"))
    con.executemany("INSERT OR IGNORE INTO card_links VALUES (?,?,?)", sorted(rows))
    print(f"  {len(rows)} relaciones entre cartas.")


def load_taboos(con, jd: JsonData) -> None:
    if not jd.ok or not (JSON_DATA / "taboos.json").exists():
        return
    taboos = load_json(JSON_DATA / "taboos.json")
    for t in taboos:
        t["id"] = t.get("id") or int(t["code"])  # las listas antiguas no traen id
        con.execute("INSERT INTO taboos VALUES (?,?,?,?,?)",
                    (t["id"], t.get("code"), t.get("name"), B(t.get("active")),
                     t.get("date_start")))
        cards = t.get("cards")
        if isinstance(cards, str):
            cards = json.loads(cards)
        for c in cards or []:
            con.execute("INSERT OR REPLACE INTO taboo_cards VALUES (?,?,?,?,?,?,?,?)",
                        (t["id"], c["code"], c.get("xp"), c.get("text"), c.get("deck_limit"),
                         B(c.get("exceptional")), c.get("replacement_text"), J(c)))
    print(f"  {len(taboos)} listas de tabúes.")


def load_campaigns(con) -> None:
    """Campañas cuyos escenarios usan conjuntos de encuentros de las cartas cargadas."""
    path = RAW / "metadata_es_ab.json"
    if not path.exists():
        return
    meta = load_json(path)
    loaded = {r[0] for r in con.execute(
        "SELECT DISTINCT encounter_code FROM cards WHERE encounter_code IS NOT NULL")}
    loaded |= {r[0] for r in con.execute("SELECT code FROM cards WHERE type_code='scenario'")}
    # nombres en español de los conjuntos que aún no tienen traducción
    for es in meta.get("card_encounter_set", []):
        con.execute("UPDATE encounter_sets SET name_es=? WHERE code=? AND "
                    "(name_es IS NULL OR name_es=name)", (es.get("name"), es["code"]))
    scen = {s["code"]: s for s in meta.get("scenario", [])}

    def add_scenarios(camp: str, own: list[dict], guide: bool) -> None:
        for i, s in enumerate(own, 1):
            con.execute("INSERT OR REPLACE INTO scenarios VALUES (?,?,?,?,?,?)",
                        (s["code"], camp, i, s.get("real_name"),
                         s.get("name") or s.get("real_name"),
                         s.get("campaign_guide_location") if guide else None))
            for j, e in enumerate(s.get("encounter_sets", []), 1):
                con.execute("INSERT OR REPLACE INTO scenario_encounter_sets VALUES (?,?,?,?)",
                            (s["code"], e["code"], J(e.get("cards")), j))

    n = 0
    for c in meta.get("campaign", []):
        own = [scen[k] for k in c.get("scenarios", []) if k in scen]
        if not any(s["code"] in loaded for s in own):
            continue
        con.execute("INSERT OR REPLACE INTO campaigns VALUES (?,?,?,?,?,?,?)",
                    (c["code"], c.get("real_name"), c.get("name"), c.get("cycle_code"),
                     c.get("campaign_guide_url"), c.get("real_campaign_guide_url"),
                     GUIDES.get(c["code"])))
        add_scenarios(c["code"], own, True)
        n += 1
    # escenarios independientes (sin campaña), p. ej. Traces to Nowhere
    alone = [s for s in meta.get("scenario", [])
             if not s.get("campaign_code") and s["code"] in loaded]
    if alone:
        con.execute("INSERT OR REPLACE INTO campaigns VALUES (?,?,?,?,?,?,?)",
                    ("standalone", "Standalone scenarios", "Escenarios independientes",
                     None, None, None, None))
        add_scenarios("standalone", alone, False)
        print(f"  {len(alone)} escenarios independientes.")
    print(f"  {n} campañas con sus escenarios.")


def current_packs() -> list[str]:
    """Productos cargados en la BD actual (los mantiene scripts/admin_db.py)."""
    if not DB_PATH.exists():
        return []
    try:
        con = sqlite3.connect(DB_PATH)
        row = con.execute("SELECT value FROM meta WHERE key='packs'").fetchone()
        con.close()
        return json.loads(row[0]) if row else []
    except sqlite3.Error:
        return []


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs", nargs="+", default=None,
                    help="códigos de producto (por defecto: todos los descargados en "
                         "data/arkhamdb/cartas/)")
    ap.add_argument("--descargar", action="store_true",
                    help="bajar antes de la API los packs indicados (y actualizar json-data)")
    ap.add_argument("--offline", action="store_true",
                    help="compatibilidad: ya es el comportamiento por defecto")
    ap.add_argument("--no-images", action="store_true",
                    help="compatibilidad: build_db.py ya no baja imágenes")
    args = ap.parse_args()
    if args.descargar:
        download_raw(args.packs or available_packs())
    build_db(args.packs)


if __name__ == "__main__":
    main()
