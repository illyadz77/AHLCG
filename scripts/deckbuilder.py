#!/usr/bin/env python3
"""Utilidades básicas de construcción de mazos sobre data/ahlcg.sqlite.

    python3 scripts/deckbuilder.py investigadores
    python3 scripts/deckbuilder.py elegibles 12001 [--nivel 0] [--tipo asset]
    python3 scripts/deckbuilder.py nuevo "Mi mazo" 12001
    python3 scripts/deckbuilder.py poner <deck_id> <codigo> <cantidad>
    python3 scripts/deckbuilder.py ver <deck_id>

Reglas aplicadas (Reglamento Cap. 2, p. 30): tamaño de mazo del investigador,
opciones de creación (clase + nivel), máx. 2 copias por nombre (o el
deck_limit de la carta), cartas características obligatorias que no cuentan
para el tamaño, y Debilidades fuera del recuento.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "ahlcg.sqlite"

CLASES = {"guardian": "Guardián", "seeker": "Buscador", "rogue": "Rebelde",
          "mystic": "Místico", "survivor": "Superviviente", "neutral": "Neutral"}


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def card(con, code):
    return con.execute("SELECT * FROM cards WHERE code=?", (code,)).fetchone()


def signature_codes(inv) -> list[str]:
    req = json.loads(inv["deck_requirements"] or "{}")
    return list(req.get("card", {}).keys())


def option_allows(opt: dict, c) -> bool:
    lvl = opt.get("level")
    xp = c["xp"] or 0
    if lvl and not (lvl["min"] <= xp <= lvl["max"]):
        return False
    if "faction" in opt:
        facs = {c["faction_code"], c["faction2_code"], c["faction3_code"]}
        if not facs & set(opt["faction"]):
            return False
    if "trait" in opt:
        traits = {t.strip().lower() for t in (c["traits"] or "").split(".") if t.strip()}
        if not traits & {t.lower() for t in opt["trait"]}:
            return False
    if "type" in opt and c["type_code"] not in opt["type"]:
        return False
    return bool({"faction", "trait", "type"} & opt.keys())


def is_eligible(inv, c) -> bool:
    """¿Puede la carta formar parte de los 'Opciones de creación' del investigador?"""
    if c["encounter_code"] or c["type_code"] == "investigator":
        return False
    if c["subtype_code"] in ("weakness", "basicweakness"):
        return False
    restr = json.loads(c["restrictions"] or "{}")
    if restr.get("investigator") and inv["code"] not in restr["investigator"]:
        return False
    if restr.get("investigator"):
        return False  # característica: se añade por requisitos, no por opciones
    opts = json.loads(inv["deck_options"] or "[]")
    return any(option_allows(o, c) for o in opts if not o.get("not"))


def eligible_cards(con, inv_code, nivel=None, tipo=None):
    inv = card(con, inv_code)
    rows = con.execute("SELECT * FROM player_cards ORDER BY faction_code, type_code, name_es")
    out = [c for c in rows if is_eligible(inv, c)]
    if nivel is not None:
        out = [c for c in out if (c["xp"] or 0) == nivel]
    if tipo:
        out = [c for c in out if c["type_code"] == tipo]
    return out


def new_deck(con, name, inv_code) -> int:
    inv = card(con, inv_code)
    cur = con.execute("INSERT INTO decks(name, investigator_code) VALUES (?,?)",
                      (name, inv_code))
    deck_id = cur.lastrowid
    req = json.loads(inv["deck_requirements"] or "{}")
    for code in req.get("card", {}):
        con.execute("INSERT INTO deck_cards(deck_id,card_code,quantity) VALUES (?,?,1)",
                    (deck_id, code))
    con.commit()
    return deck_id


def set_card(con, deck_id, code, qty):
    if qty <= 0:
        con.execute("DELETE FROM deck_cards WHERE deck_id=? AND card_code=? AND slot='main'",
                    (deck_id, code))
    else:
        con.execute("INSERT INTO deck_cards(deck_id,card_code,quantity) VALUES (?,?,?) "
                    "ON CONFLICT(deck_id,card_code,slot) DO UPDATE SET quantity=excluded.quantity",
                    (deck_id, code, qty))
    con.execute("UPDATE decks SET updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                (deck_id,))
    con.commit()


def validate(con, deck_id) -> tuple[int, int, list[str]]:
    deck = con.execute("SELECT * FROM decks WHERE id=?", (deck_id,)).fetchone()
    inv = card(con, deck["investigator_code"])
    req = json.loads(inv["deck_requirements"] or "{}")
    size = req.get("size", 30)
    sig = set(signature_codes(inv))
    rows = con.execute("SELECT c.*, d.quantity AS qty FROM deck_cards d JOIN cards c "
                       "ON c.code=d.card_code WHERE d.deck_id=? AND d.slot='main'",
                       (deck_id,)).fetchall()
    errores, count, xp, by_name = [], 0, 0, {}
    for c in rows:
        weak = c["subtype_code"] in ("weakness", "basicweakness")
        if c["code"] in sig or weak:
            continue
        if not is_eligible(inv, c):
            errores.append(f"{c['name_es']} no está permitida para {inv['name_es']}")
        count += c["qty"]
        xp += (c["xp"] or 0) * c["qty"]
        by_name.setdefault(c["name"], [0, c["deck_limit"] or 2])[0] += c["qty"]
    for n, (q, lim) in by_name.items():
        if q > lim:
            errores.append(f"{n}: {q} copias (máximo {lim})")
    for code in sig:
        if code not in {c["code"] for c in rows}:
            errores.append(f"Falta la carta característica {card(con, code)['name_es']}")
    if count != size:
        errores.append(f"El mazo tiene {count} cartas; debe tener {size}")
    return count, xp, errores


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("investigadores")
    e = sp.add_parser("elegibles"); e.add_argument("inv"); e.add_argument("--nivel", type=int)
    e.add_argument("--tipo")
    n = sp.add_parser("nuevo"); n.add_argument("nombre"); n.add_argument("inv")
    p = sp.add_parser("poner"); p.add_argument("deck", type=int); p.add_argument("code")
    p.add_argument("qty", type=int)
    v = sp.add_parser("ver"); v.add_argument("deck", type=int)
    a = ap.parse_args()
    con = connect()

    if a.cmd == "investigadores":
        for i in con.execute("SELECT * FROM investigators ORDER BY code"):
            sig = ", ".join(card(con, c)["name_es"] for c in signature_codes(i))
            print(f"{i['code']}  {i['name_es']} — {i['subname_es']} [{CLASES[i['faction_code']]}]"
                  f"  mazo {i['deck_size']}  ·  {sig}, 1 Debilidad básica aleatoria")
    elif a.cmd == "elegibles":
        for c in eligible_cards(con, a.inv, a.nivel, a.tipo):
            print(f"{c['code']}  {c['name_es']:<32} niv {c['xp'] or 0}  coste "
                  f"{'' if c['cost'] is None else c['cost']:<2} {c['type_code']:<6} "
                  f"{CLASES.get(c['faction_code'], c['faction_code'])}")
    elif a.cmd == "nuevo":
        print("Mazo creado con id", new_deck(con, a.nombre, a.inv))
    elif a.cmd == "poner":
        set_card(con, a.deck, a.code, a.qty)
        a.cmd = "ver"
    if a.cmd == "ver":
        deck = con.execute("SELECT * FROM decks WHERE id=?", (a.deck,)).fetchone()
        print(f"{deck['name']} — {card(con, deck['investigator_code'])['name_es']}")
        for r in con.execute("SELECT d.quantity, c.name_es, c.type_code, c.xp FROM deck_cards d "
                             "JOIN cards c ON c.code=d.card_code WHERE deck_id=? "
                             "ORDER BY c.type_code, c.name_es", (a.deck,)):
            print(f"  {r['quantity']}x {r['name_es']} ({r['type_code']}, niv {r['xp'] or 0})")
        count, xp, errs = validate(con, a.deck)
        print(f"{count} cartas, {xp} PX." + ("" if errs else " Mazo válido."))
        for e in errs:
            print("  ⚠", e)


if __name__ == "__main__":
    main()
