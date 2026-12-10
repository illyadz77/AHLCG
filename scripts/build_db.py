#!/usr/bin/env python3
"""Descarga datos e imágenes de cartas de Arkham Horror LCG desde ArkhamDB
y los carga en una base de datos SQLite local.

Uso:
    python3 scripts/build_db.py                       # vuelve a descargar los productos cargados
    python3 scripts/build_db.py --packs core_2026 cob # varios productos
    python3 scripts/build_db.py --no-images           # sólo datos
    python3 scripts/build_db.py --offline             # reconstruye la BD desde data/raw/

Sólo usa la biblioteca estándar de Python 3.9+.

Fuentes:
  * https://arkhamdb.com/api/public/...      (texto en inglés, imágenes)
  * https://es.arkhamdb.com/api/public/...   (texto en español)
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
IMAGES = ROOT / "images" / "cards"
DB_PATH = DATA / "ahlcg.sqlite"
SCHEMA = ROOT / "db" / "schema.sql"

EN = "https://arkhamdb.com"
PACKS_ES = "https://es.arkhamdb.com/api/public/packs/?_format=json"
ES = "https://es.arkhamdb.com"
AB = "https://cdn.arkham.build/optimized"  # imágenes de respaldo
AB_API_ES = "https://api.arkham.build/v1/cache/cards/es"  # traducciones de respaldo
AB_META_ES = "https://api.arkham.build/v1/cache/metadata/es"  # campañas y escenarios
# Guías de campaña ya transcritas (docs/campanas/…), por código de campaña
GUIDES = {"cob": "docs/campanas/vastagos-de-la-sangre", "core_ch2": "docs/campanas/hermanos-de-las-cenizas"}
UA = "ahlcg-local-db/1.0 (+personal deckbuilding tool)"

DEFAULT_PACKS = ["core_2026", "tom", "car", "and", "mar", "mig", "cob", "traces_to_nowhere_pack"]

# Colores de clase (aprox. los usados por arkham.build) para la interfaz
FACTION_COLORS = {"guardian": "#2b80c5", "seeker": "#ec8426", "rogue": "#107116",
                  "mystic": "#4331b9", "survivor": "#cc3038", "neutral": "#606060",
                  "mythos": "#3a3a3a"}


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
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def download_raw(packs: list[str]) -> None:
    print("Descargando lista de productos…")
    save_json(RAW / "packs_en.json", fetch(f"{EN}/api/public/packs/"))
    save_json(RAW / "packs_es.json", fetch(PACKS_ES))
    for p in packs:
        for lang, base in (("en", EN), ("es", ES)):
            url = f"{base}/api/public/cards/{p}.json?encounter=1"
            print(f"  {p} [{lang}] → {url}")
            save_json(RAW / p / f"cards_{lang}.json", fetch(url))
    # es.arkhamdb aún no tiene traducidos algunos productos recientes (p. ej. cob):
    # guardar también el texto en español de arkham.build como respaldo
    try:
        print(f"  traducciones de respaldo → {AB_API_ES}")
        ab = fetch(AB_API_ES)["data"]["all_card"]
        for p in packs:
            save_json(RAW / p / "cards_es_ab.json", [c for c in ab if c.get("pack_code") == p])
    except Exception as e:  # noqa: BLE001
        print(f"  (sin traducciones de arkham.build: {e})")
    try:
        print(f"  campañas y escenarios → {AB_META_ES}")
        save_json(RAW / "metadata_es_ab.json", fetch(AB_META_ES)["data"])
    except Exception as e:  # noqa: BLE001
        print(f"  (sin metadatos de arkham.build: {e})")


# ----------------------------------------------------------------- base de datos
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


CARD_COLS = [
    "code", "pack_code", "position", "quantity", "type_code", "subtype_code",
    "faction_code", "faction2_code", "faction3_code", "encounter_code",
    "encounter_position", "name", "subname", "traits", "text", "flavor",
    "back_name", "back_text", "back_flavor", "slot", "name_es", "subname_es",
    "traits_es", "text_es", "flavor_es", "back_name_es", "back_text_es",
    "back_flavor_es", "slot_es", "cost", "xp", "skill_willpower",
    "skill_intellect", "skill_combat", "skill_agility", "skill_wild", "health",
    "sanity", "health_per_investigator", "enemy_fight", "enemy_evade",
    "enemy_damage", "enemy_horror", "shroud", "clues", "clues_fixed", "doom",
    "stage", "victory", "vengeance", "deck_limit", "is_unique", "exceptional",
    "myriad", "permanent", "exile", "double_sided", "hidden", "spoiler",
    "bonded_to", "bonded_count", "linked_to_code", "duplicate_of_code",
    "deck_requirements", "deck_options", "restrictions", "tags",
    "customization_text", "customization_text_es", "customization_options",
    "illustrator", "errata_date", "url", "imagesrc", "backimagesrc",
    "image_file", "back_image_file", "raw_en", "raw_es",
]


def card_row(en: dict, es: dict | None) -> dict:
    es = es or {}

    def tr(k):
        v = es.get(k)
        # es.arkhamdb devuelve el inglés cuando no hay traducción
        return v if v not in (None, "") else None

    return {
        "code": en["code"],
        "pack_code": en.get("pack_code"),
        "position": en.get("position"),
        "quantity": en.get("quantity"),
        "type_code": en.get("type_code"),
        "subtype_code": en.get("subtype_code"),
        "faction_code": en.get("faction_code"),
        "faction2_code": en.get("faction2_code"),
        "faction3_code": en.get("faction3_code"),
        "encounter_code": en.get("encounter_code"),
        "encounter_position": en.get("encounter_position"),
        "name": en.get("name"),
        "subname": en.get("subname"),
        "traits": en.get("traits"),
        "text": en.get("text"),
        "flavor": en.get("flavor"),
        "back_name": en.get("back_name"),
        "back_text": en.get("back_text"),
        "back_flavor": en.get("back_flavor"),
        "slot": en.get("slot"),
        "name_es": tr("name"),
        "subname_es": tr("subname"),
        "traits_es": tr("traits"),
        "text_es": tr("text"),
        "flavor_es": tr("flavor"),
        "back_name_es": tr("back_name"),
        "back_text_es": tr("back_text"),
        "back_flavor_es": tr("back_flavor"),
        "slot_es": tr("slot"),
        "cost": en.get("cost"),
        "xp": en.get("xp"),
        "skill_willpower": en.get("skill_willpower"),
        "skill_intellect": en.get("skill_intellect"),
        "skill_combat": en.get("skill_combat"),
        "skill_agility": en.get("skill_agility"),
        "skill_wild": en.get("skill_wild"),
        "health": en.get("health"),
        "sanity": en.get("sanity"),
        "health_per_investigator": B(en.get("health_per_investigator")),
        "enemy_fight": en.get("enemy_fight"),
        "enemy_evade": en.get("enemy_evade"),
        "enemy_damage": en.get("enemy_damage"),
        "enemy_horror": en.get("enemy_horror"),
        "shroud": en.get("shroud"),
        "clues": en.get("clues"),
        "clues_fixed": B(en.get("clues_fixed")),
        "doom": en.get("doom"),
        "stage": en.get("stage"),
        "victory": en.get("victory"),
        "vengeance": en.get("vengeance"),
        "deck_limit": en.get("deck_limit"),
        "is_unique": B(en.get("is_unique")),
        "exceptional": B(en.get("exceptional")),
        "myriad": B(en.get("myriad")),
        "permanent": B(en.get("permanent")),
        "exile": B(en.get("exile")),
        "double_sided": B(en.get("double_sided")),
        "hidden": B(en.get("hidden")),
        "spoiler": B(en.get("spoiler")),
        "bonded_to": en.get("bonded_to"),
        "bonded_count": en.get("bonded_count"),
        "linked_to_code": en.get("linked_to_code"),
        "duplicate_of_code": en.get("duplicate_of_code"),
        "deck_requirements": J(en.get("deck_requirements")),
        "deck_options": J(en.get("deck_options")),
        "restrictions": J(en.get("restrictions")),
        "tags": en.get("tags"),
        "customization_text": en.get("customization_text"),
        "customization_text_es": tr("customization_text"),
        "customization_options": J(en.get("customization_options")),
        "illustrator": en.get("illustrator"),
        "errata_date": J(en.get("errata_date")),
        "url": en.get("url"),
        "imagesrc": en.get("imagesrc"),
        "backimagesrc": en.get("backimagesrc"),
        "image_file": None,
        "back_image_file": None,
        "raw_en": J({k: v for k, v in en.items() if k != "linked_card"}),
        "raw_es": J({k: v for k, v in es.items() if k != "linked_card"}) if es else None,
    }


def image_name(src: str | None, code: str, back: bool) -> str | None:
    if not src:
        return None
    ext = src.rsplit(".", 1)[-1]
    return f"{code}{'b' if back else ''}.{ext}"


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


def build_db(packs: list[str], with_images: bool) -> None:
    packs_en = {p["code"]: p for p in load_json(RAW / "packs_en.json")}
    packs_es = {p["code"]: p for p in load_json(RAW / "packs_es.json")}

    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA.read_text(encoding="utf-8"))

    for code, p in packs_en.items():
        con.execute(
            "INSERT INTO packs(code,name,name_es,cycle_position,position,total,"
            "date_release,url) VALUES (?,?,?,?,?,?,?,?)",
            (code, p.get("name"), packs_es.get(code, {}).get("name"),
             p.get("cycle_position"), p.get("position"), p.get("total"),
             p.get("available") or None, p.get("url")),
        )

    pf = RAW / "packs_es.json"
    load_api_packs(con, list(packs_es.values()),
                   time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(pf.stat().st_mtime)))

    factions, types, subtypes, encounters = {}, {}, {}, {}
    total = 0
    for pack in packs:
        en_cards = flatten(load_json(RAW / pack / "cards_en.json"))
        es_cards = {c["code"]: c for c in flatten(load_json(RAW / pack / "cards_es.json"))}
        ab_path = RAW / pack / "cards_es_ab.json"
        ab_cards = {c["code"]: c for c in load_json(ab_path)} if ab_path.exists() else {}
        for en in en_cards:
            es = es_cards.get(en["code"])
            ab = ab_cards.get(en["code"])
            untranslated = not es or (es.get("name") == en.get("name")
                                      and es.get("text") == en.get("text"))
            if ab and untranslated:
                es = {**(es or {}), **{k: v for k, v in ab.items()
                                       if k in ("name", "subname", "traits", "text", "flavor",
                                                "back_name", "back_text", "back_flavor",
                                                "slot", "customization_text")}}
            row = card_row(en, es)
            for key, store in (("faction", factions), ("type", types),
                               ("subtype", subtypes), ("encounter", encounters)):
                c = en.get(f"{key}_code")
                if c:
                    store.setdefault(c, (en.get(f"{key}_name"),
                                         (es or {}).get(f"{key}_name")))
            if with_images:
                row["image_file"] = get_image(row["imagesrc"], row["code"], False)
                row["back_image_file"] = get_image(row["backimagesrc"], row["code"], True)
                # ArkhamDB no tiene todas las imágenes: probar arkham.build
                if not row["image_file"]:
                    row["image_file"] = get_image(f"{AB}/{row['code']}.webp", row["code"], False)
                if not row["back_image_file"] and (en.get("double_sided") or
                                                   en.get("type_code") == "investigator"):
                    row["back_image_file"] = get_image(f"{AB}/{row['code']}b.webp", row["code"], True)
            else:
                for col, src, back in (("image_file", "imagesrc", False),
                                       ("back_image_file", "backimagesrc", True)):
                    for name in (image_name(row[src], row["code"], back),
                                 f"{row['code']}{'b' if back else ''}.webp"):
                        if name and (IMAGES / name).exists():
                            row[col] = f"images/cards/{name}"
                            break
            con.execute(
                f"INSERT OR REPLACE INTO cards({','.join(CARD_COLS)}) "
                f"VALUES ({','.join('?' * len(CARD_COLS))})",
                [row[c] for c in CARD_COLS],
            )
            for t in (en.get("real_traits") or "").split("."):
                t = t.strip()
                if t:
                    con.execute("INSERT OR IGNORE INTO card_traits(card_code,trait) "
                                "VALUES (?,?)", (en["code"], t))
            total += 1

    con.executemany("INSERT INTO factions(code,name,name_es,color) VALUES (?,?,?,?)",
                    [(k, v[0], v[1], FACTION_COLORS.get(k)) for k, v in factions.items()])
    for table, store in (("types", types),
                         ("subtypes", subtypes), ("encounter_sets", encounters)):
        con.executemany(f"INSERT INTO {table}(code,name,name_es) VALUES (?,?,?)",
                        [(k, v[0], v[1]) for k, v in store.items()])

    load_campaigns(con, packs)
    con.execute("INSERT INTO meta(key,value) VALUES ('built_at',?)",
                (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),))
    con.execute("INSERT INTO meta(key,value) VALUES ('packs',?)", (J(packs),))
    con.commit()
    con.close()
    print(f"BD creada en {DB_PATH.relative_to(ROOT)} con {total} cartas/caras.")


def load_campaigns(con, packs: list[str]) -> None:
    """Campañas cuyos escenarios usan conjuntos de encuentros de los productos cargados."""
    path = RAW / "metadata_es_ab.json"
    if not path.exists():
        return
    meta = load_json(path)
    loaded = {r[0] for r in con.execute("SELECT code FROM encounter_sets")}
    # nombres en español de los conjuntos que es.arkhamdb aún no traduce
    for es in meta.get("card_encounter_set", []):
        con.execute("UPDATE encounter_sets SET name_es=? WHERE code=? AND "
                    "(name_es IS NULL OR name_es=name)", (es.get("name"), es["code"]))
    scen = {s["code"]: s for s in meta.get("scenario", [])}
    n = 0
    for c in meta.get("campaign", []):
        own = [scen[k] for k in c.get("scenarios", []) if k in scen]
        if not any(s["code"] in loaded for s in own):
            continue
        con.execute("INSERT OR REPLACE INTO campaigns VALUES (?,?,?,?,?,?,?)",
                    (c["code"], c.get("real_name"), c.get("name"), c.get("cycle_code"),
                     c.get("campaign_guide_url"), c.get("real_campaign_guide_url"),
                     GUIDES.get(c["code"])))
        for i, s in enumerate(own, 1):
            con.execute("INSERT OR REPLACE INTO scenarios VALUES (?,?,?,?,?,?)",
                        (s["code"], c["code"], i, s.get("real_name"), s.get("name"),
                         s.get("campaign_guide_location")))
            for j, e in enumerate(s.get("encounter_sets", []), 1):
                con.execute("INSERT OR REPLACE INTO scenario_encounter_sets VALUES (?,?,?,?)",
                            (s["code"], e["code"], J(e.get("cards")), j))
        n += 1
    # escenarios independientes (sin campaña), p. ej. Traces to Nowhere
    alone = [s for s in meta.get("scenario", [])
             if not s.get("campaign_code") and s["code"] in loaded]
    if alone:
        con.execute("INSERT OR REPLACE INTO campaigns VALUES (?,?,?,?,?,?,?)",
                    ("standalone", "Standalone scenarios", "Escenarios independientes",
                     None, None, None, None))
        for i, s in enumerate(alone, 1):
            con.execute("INSERT OR REPLACE INTO scenarios VALUES (?,?,?,?,?,?)",
                        (s["code"], "standalone", i, s.get("real_name"),
                         s.get("name") or s.get("real_name"), None))
            for j, e in enumerate(s.get("encounter_sets", []), 1):
                con.execute("INSERT OR REPLACE INTO scenario_encounter_sets VALUES (?,?,?,?)",
                            (s["code"], e["code"], J(e.get("cards")), j))
        print(f"  {len(alone)} escenarios independientes.")
    print(f"  {n} campañas con sus escenarios.")


def get_image(src: str | None, code: str, back: bool) -> str | None:
    name = image_name(src, code, back)
    if not name:
        return None
    dest = IMAGES / name
    if not dest.exists():
        IMAGES.mkdir(parents=True, exist_ok=True)
        try:
            dest.write_bytes(fetch(src if src.startswith("http") else EN + src, binary=True))
            print(f"  imagen {name}")
            time.sleep(0.1)
        except urllib.error.HTTPError as e:
            print(f"  ! sin imagen {name}: {e}", file=sys.stderr)
            return None
    return f"images/cards/{name}"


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
                    help="códigos de producto de ArkhamDB (por defecto: los ya cargados "
                         "en la BD o, si no hay BD, DEFAULT_PACKS)")
    ap.add_argument("--no-images", action="store_true", help="no descargar imágenes")
    ap.add_argument("--offline", action="store_true",
                    help="no descargar nada; usa data/raw/")
    args = ap.parse_args()
    if not args.packs:
        args.packs = current_packs() or DEFAULT_PACKS
    if not args.offline:
        download_raw(args.packs)
    build_db(args.packs, with_images=not (args.no_images or args.offline))


if __name__ == "__main__":
    main()
