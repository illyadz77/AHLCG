#!/usr/bin/env python3
"""Exporta la base de datos a la interfaz web (web/cards.json + web/img/*.webp).

    python3 scripts/export_web.py
    python3 -m http.server -d web 8000   # y abre http://localhost:8000

Necesita Pillow para generar las miniaturas WebP (pip install pillow).
"""
from __future__ import annotations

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


def thumb(src: str | None, name: str) -> str | None:
    if not src:
        return None
    dest = IMG / f"{name}.webp"
    if not dest.exists():
        im = Image.open(ROOT / src)
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        im.convert("RGB").save(dest, "WEBP", quality=QUALITY, method=6)
    return f"img/{name}.webp"


def main() -> None:
    IMG.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    out = []
    for r in con.execute("SELECT * FROM cards ORDER BY pack_code, position, code"):
        c = {k: r[k] for k in FIELDS if r[k] not in (None, "")}
        for k in JSON_FIELDS:
            if r[k]:
                c[k] = json.loads(r[k])
        c["img"] = thumb(r["image_file"], r["code"])
        if r["back_image_file"]:
            c["back"] = thumb(r["back_image_file"], r["code"] + "b")
        out.append(c)
    factions = [dict(r) for r in con.execute("SELECT code,name_es,color FROM factions")]
    packs = [dict(r) for r in con.execute(
        "SELECT code,name,name_es FROM packs WHERE code IN (SELECT DISTINCT pack_code FROM cards)")]
    sets = [dict(r) for r in con.execute(
        "SELECT code,name,name_es FROM encounter_sets WHERE code IN "
        "(SELECT DISTINCT encounter_code FROM cards WHERE encounter_code IS NOT NULL)")]
    camps = []
    for c in con.execute("SELECT * FROM campaigns"):
        sc = []
        for s in con.execute("SELECT * FROM scenarios WHERE campaign_code=? ORDER BY position",
                             (c["code"],)):
            es = [dict(code=e["encounter_code"], cards=json.loads(e["cards"]) if e["cards"] else None)
                  for e in con.execute("SELECT * FROM scenario_encounter_sets WHERE scenario_code=? "
                                       "ORDER BY position", (s["code"],))]
            sc.append(dict(code=s["code"], name_es=s["name_es"], page=s["guide_page"], sets=es))
        camps.append(dict(code=c["code"], name_es=c["name_es"], scenarios=sc))
    data = {"packs": packs, "factions": factions, "sets": sets, "campaigns": camps, "cards": out}
    (WEB / "cards.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                                    encoding="utf-8")
    size = sum(f.stat().st_size for f in IMG.glob("*.webp"))
    print(f"{len(out)} cartas → web/cards.json; {len(list(IMG.glob('*.webp')))} imágenes "
          f"({size/1e6:.1f} MB) en web/img/")


if __name__ == "__main__":
    main()
