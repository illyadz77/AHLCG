#!/usr/bin/env python3
"""Exporta la base de datos a la interfaz web (web/cards.json + web/img/*.webp).

    python3 scripts/export_web.py                       # los productos de la web (ver abajo)
    python3 scripts/export_web.py --packs core_2026 cob # sólo esos productos
    python3 -m http.server -d web 8000   # y abre http://localhost:8000

La BD puede tener todos los productos de ArkhamDB, pero la web sólo lleva una parte
(el artefacto admite 512 ficheros). Por defecto exporta los de meta.web_packs, que
guarda build_db.py: los productos pedidos con --packs o, si se cargó todo,
build_db.DEFAULT_WEB_PACKS.

Necesita Pillow para generar las miniaturas WebP (pip install pillow).
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import sqlite3
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "ahlcg.sqlite"
WEB = ROOT / "web"
IMG = WEB / "img"
MAX_SIDE = 560  # px del lado mayor
QUALITY = 78
# El artefacto admite como mucho 512 ficheros: las cartas de encuentro de las
# expansiones van empaquetadas en un JSON por producto (web/enc/<pack>.json,
# código → imagen en data URI) en lugar de un .webp por cara.
# Las cartas de jugador del resto de productos (p. ej. el Capítulo 1) van igual,
# en web/enc/<pack>-p.json, que la web carga en segundo plano al arrancar.
INDIVIDUAL_ENCOUNTER_PACKS = {"core_2026"}
INDIVIDUAL_PLAYER_PACKS = {"core_2026", "tom", "car", "and", "mar", "mig"}
ENC = WEB / "enc"

FIELDS = [
    "code", "pack_code", "position", "quantity", "type_code", "subtype_code",
    "faction_code", "faction2_code", "encounter_code", "name", "name_es", "subname_es",
    "traits_es", "text_es", "flavor_es", "back_text_es", "slot", "cost", "xp",
    "skill_willpower", "skill_intellect", "skill_combat", "skill_agility", "skill_wild",
    "health", "sanity", "deck_limit", "is_unique", "exceptional", "myriad", "permanent",
    "linked_to_code", "enemy_fight", "enemy_evade", "enemy_damage", "enemy_horror",
    "encounter_position", "back_name_es", "back_flavor_es", "health_per_investigator",
    "shroud", "clues", "clues_fixed", "doom", "stage", "victory", "vengeance", "double_sided",
]
JSON_FIELDS = ["deck_options", "deck_requirements", "restrictions"]
# Si una carta no tiene traducción, la web muestra el texto en inglés
ES_FALLBACK = ["name", "subname", "traits", "text", "flavor", "back_name", "back_text",
               "back_flavor"]



def starter_decks(codes):
    """Mazos propuestos (Starter Deck) de arkham.build para los investigadores cargados.
    El código 01000 es «Debilidad básica aleatoria»."""
    meta = ROOT / "data" / "raw" / "metadata_es_ab.json"
    if not meta.exists():
        return {}
    m = json.loads(meta.read_text(encoding="utf-8"))
    res = {}
    for s in m.get("data", m).get("starter_decks", []):
        inv = s.get("investigator_code")
        if inv not in codes:
            continue
        slots = {k: v for k, v in s["slots"].items() if k != "01000" and k in codes}
        miss = sum(v for k, v in s["slots"].items() if k != "01000" and k not in codes)
        res[inv] = {"name": s.get("name"), "slots": slots, "random_weakness": "01000" in s["slots"]}
        if miss:  # cartas de productos que no están cargados en la BD
            res[inv]["missing"] = miss
    return res

def thumb(src: str | None, name: str) -> str | None:
    if not src:
        return None
    dest = IMG / f"{name}.webp"
    if not dest.exists():
        im = Image.open(ROOT / src)
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        im.convert("RGB").save(dest, "WEBP", quality=QUALITY, method=6)
    return f"img/{name}.webp"


def thumb_uri(src: str | None) -> str | None:
    if not src:
        return None
    im = Image.open(ROOT / src)
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "WEBP", quality=QUALITY, method=6)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def web_packs(con, wanted: list[str] | None) -> list[str]:
    """Productos que se exportan: los pedidos o, si no, meta.web_packs."""
    if not wanted:
        row = con.execute("SELECT value FROM meta WHERE key IN ('web_packs','packs') "
                          "ORDER BY key DESC LIMIT 1").fetchone()
        wanted = json.loads(row[0]) if row else []
    # Las reediciones (ptcp, ptcc…) usan las cartas de los packs originales (eotp, tuo…)
    extra = [r[0] for r in con.execute(
        f"SELECT reprinted_pack_code FROM pack_reprints WHERE pack_code IN "
        f"({','.join('?' * len(wanted))})", wanted)] if wanted else []
    return list(dict.fromkeys(wanted + extra))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs", nargs="+", help="productos que se exportan a la web")
    args = ap.parse_args()
    IMG.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    packs_sel = web_packs(con, args.packs)
    con.execute("CREATE TEMP TABLE sel(code TEXT PRIMARY KEY)")
    con.executemany("INSERT OR IGNORE INTO sel VALUES (?)", [(p,) for p in packs_sel])
    print(f"Exportando {len(packs_sel)} productos: {' '.join(packs_sel)}")
    out, bundles = [], {}
    # Fuera las cartas ocultas que sólo están en arkhamdb-json-data (p. ej. 01000,
    # «Debilidad básica aleatoria», que es un comodín y no una carta)
    for r in con.execute("SELECT * FROM cards WHERE pack_code IN (SELECT code FROM sel) "
                         "AND NOT (raw_es IS NULL AND hidden = 1) "
                         "ORDER BY pack_code, position, code"):
        c = {k: r[k] for k in FIELDS if r[k] not in (None, "")}
        for k in ES_FALLBACK:
            if not r[k + "_es"] and r[k]:
                c[k + "_es"] = r[k]
        for k in JSON_FIELDS:
            if r[k]:
                c[k] = json.loads(r[k])
        enc = bool(r["encounter_code"])
        if (enc and r["pack_code"] not in INDIVIDUAL_ENCOUNTER_PACKS) or (
                not enc and r["pack_code"] not in INDIVIDUAL_PLAYER_PACKS):
            key = r["pack_code"] if enc else r["pack_code"] + "-p"
            b = bundles.setdefault(key, {})
            b[r["code"]] = thumb_uri(r["image_file"])
            if r["back_image_file"]:
                b[r["code"] + "b"] = thumb_uri(r["back_image_file"])
                c["back"] = True
            c["imgPack"] = key
        else:
            c["img"] = thumb(r["image_file"], r["code"])
            if r["back_image_file"]:
                c["back"] = thumb(r["back_image_file"], r["code"] + "b")
        out.append(c)
    ENC.mkdir(exist_ok=True)
    for pack, b in bundles.items():
        (ENC / f"{pack}.json").write_text(json.dumps(b, separators=(",", ":")), encoding="utf-8")
        print(f"  web/enc/{pack}.json: {len(b)} imágenes")
    factions = [dict(r) for r in con.execute("SELECT code,name_es,color FROM factions ORDER BY rowid")]
    packs = [dict(r) for r in con.execute(
        "SELECT code,name,name_es FROM packs WHERE code IN "
        "(SELECT DISTINCT pack_code FROM cards WHERE pack_code IN (SELECT code FROM sel))")]
    sets = [dict(r) for r in con.execute(
        "SELECT code,name,name_es FROM encounter_sets WHERE code IN "
        "(SELECT DISTINCT encounter_code FROM cards WHERE encounter_code IS NOT NULL "
        "AND pack_code IN (SELECT code FROM sel))")]
    # iconos de los conjuntos de encuentros (extraídos de la fuente de arkham.build)
    icons_path = ROOT / "assets" / "arkhambuild" / "encounter-icons.json"
    icons = json.loads(icons_path.read_text(encoding="utf-8")) if icons_path.exists() else {}
    for st in sets:
        if st["code"] in icons:
            st["icon"] = icons[st["code"]]
    camps = []
    sel_sets = {s["code"] for s in sets}
    for c in con.execute("SELECT * FROM campaigns"):
        sc = []
        for s in con.execute("SELECT * FROM scenarios WHERE campaign_code=? ORDER BY position",
                             (c["code"],)):
            es = [dict(code=e["encounter_code"], cards=json.loads(e["cards"]) if e["cards"] else None)
                  for e in con.execute("SELECT * FROM scenario_encounter_sets WHERE scenario_code=? "
                                       "ORDER BY position", (s["code"],))]
            sc.append(dict(code=s["code"], name_es=s["name_es"], page=s["guide_page"], sets=es))
        if c["code"] == "standalone":  # escenarios independientes: sólo los exportados
            sc = [s for s in sc if s["code"] in sel_sets]
        # sólo campañas con algún escenario cuyo conjunto propio se exporta
        if any(s["code"] in sel_sets for s in sc):
            camps.append(dict(code=c["code"], name_es=c["name_es"], scenarios=sc))
    data = {"packs": packs, "allpacks": all_packs(con, icons), "factions": factions, "sets": sets, "campaigns": camps,
            "starters": starter_decks({c["code"] for c in out}), "cards": out}
    (WEB / "cards.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                                    encoding="utf-8")
    size = sum(f.stat().st_size for f in IMG.glob("*.webp"))
    print(f"{len(out)} cartas → web/cards.json; {len(list(IMG.glob('*.webp')))} imágenes "
          f"({size/1e6:.1f} MB) en web/img/")


def all_packs(con, icons: dict) -> list[dict]:
    """Todos los productos de ArkhamDB (tabla api_packs) con su ciclo (metadatos de
    arkham.build) para el menú de sets de la Biblioteca."""
    try:
        rows = [dict(r) for r in con.execute(
            "SELECT code,id,name,chapter,cycle_position,position,total,reprint_type,reprint_packs "
            "FROM api_packs ORDER BY id")]
    except sqlite3.OperationalError:
        return []
    meta_path = ROOT / "data" / "raw" / "metadata_es_ab.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    abp = {p["code"]: p for p in meta.get("pack", [])}
    cyc = {c["code"]: c for c in meta.get("cycle", [])}
    # sólo cuentan las cartas exportadas (las de los productos de la web)
    counts = dict(con.execute("SELECT pack_code,count(*) FROM cards WHERE linked_to_code IS NULL "
                              "AND pack_code IN (SELECT code FROM sel) "
                              "AND NOT (raw_es IS NULL AND hidden = 1) "
                              "GROUP BY pack_code").fetchall())
    enc_counts = dict(con.execute("SELECT pack_code,count(*) FROM cards WHERE linked_to_code IS NULL "
                                  "AND encounter_code IS NOT NULL AND pack_code IN (SELECT code FROM sel) "
                                  "GROUP BY pack_code").fetchall())
    for r in rows:
        cc = abp.get(r["code"], {}).get("cycle_code")
        r["cycle"] = cc or "otros"
        r["cycle_name"] = (cyc.get(cc, {}).get("name") or cyc.get(cc, {}).get("real_name")) if cc else "Otros"
        r["cards"] = counts.get(r["code"], 0)
        # Reediciones (p. ej. ptcp = cartas de jugador, ptcc = de encuentro de El camino a
        # Carcosa): ArkhamDB deja las cartas con el código del producto original.
        rp = json.loads(r.pop("reprint_packs") or "[]")
        rt = r.pop("reprint_type")
        if rt in ("player", "campaign") and rp:
            r["reprint"] = {"type": rt, "packs": rp}
            e = sum(enc_counts.get(x, 0) for x in rp)
            r["cards"] = e if rt == "campaign" else sum(counts.get(x, 0) for x in rp) - e
        ic = r["code"] if r["code"] in icons else CYCLE_ICON.get(r["cycle"])
        if ic in icons:
            r["icon"] = icons[ic]
    return rows


# Icono de cada ciclo (para los productos que no tienen uno propio)
CYCLE_ICON = {"core": "core", "dwl": "dunwich", "ptc": "carcosa", "tfa": "the_forgotten_age",
              "tcu": "the_circle_undone", "tde": "dream", "tic": "tic", "eoe": "eoe", "tsk": "tsk",
              "fhv": "fhvc", "tdc": "tdcc", "core_ch2": "core_2026", "return": "return_cult",
              "parallel": "parallel"}


if __name__ == "__main__":
    main()
