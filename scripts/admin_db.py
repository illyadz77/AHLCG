#!/usr/bin/env python3
"""Interfaz web local para mantener la base de datos de cartas con la API de ArkhamDB.

    python3 scripts/admin_db.py            # abre http://localhost:8800
    python3 scripts/admin_db.py --port 9000 --no-browser

Desde el navegador puedes:
  * ver qué productos hay cargados y cuántas cartas tiene cada uno;
  * leer la lista de productos de ArkhamDB (es.arkhamdb.com/api/public/packs/?_format=json),
    guardarla en la tabla api_packs y verla ordenada por capítulo, ciclo y posición;
  * cargar en la BD los productos que elijas;
  * comprobar qué ha cambiado en ArkhamDB respecto a lo descargado (cartas nuevas,
    textos corregidos, traducciones nuevas) antes de actualizar;
  * actualizar o quitar productos (la BD se reconstruye desde data/arkhamdb/, lo que
    baja scripts/descargar_arkhamdb.sh);
  * buscar una carta en la BD y compararla con su versión actual en ArkhamDB;
  * exportar a la web (web/cards.json + imágenes) para republicar el constructor.

Sólo usa la biblioteca estándar (la exportación a la web necesita Pillow).
Escucha únicamente en 127.0.0.1.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import sqlite3
import sys
import threading
import time
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_db as B  # noqa: E402

ROOT = B.ROOT
UI = ROOT / "admin" / "index.html"
LOG = B.DATA / "update_log.json"
# Campos que cambian sin que cambie la carta: no cuentan como diferencias
IGNORE = {"url", "pack_name", "faction_name", "type_name", "subtype_name",
          "encounter_name", "faction2_name", "faction3_name", "linked_card"}


# ------------------------------------------------------------------ estado local
def loaded_packs() -> list[str]:
    try:
        con = sqlite3.connect(B.DB_PATH)
        row = con.execute("SELECT value FROM meta WHERE key='packs'").fetchone()
        con.close()
        return json.loads(row[0]) if row else []
    except sqlite3.Error:
        return []


def status() -> dict:
    out = {"db": B.DB_PATH.exists(), "packs": [], "built_at": None, "cards": 0,
           "images": len(list(B.IMAGES.glob("*"))) if B.IMAGES.exists() else 0,
           "web": (ROOT / "web" / "cards.json").exists()}
    if (ROOT / "web" / "cards.json").exists():
        out["web_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                      time.gmtime((ROOT / "web" / "cards.json").stat().st_mtime))
    if not out["db"]:
        return out
    con = sqlite3.connect(B.DB_PATH)
    con.row_factory = sqlite3.Row
    meta = {r["key"]: r["value"] for r in con.execute("SELECT key,value FROM meta")}
    out["built_at"] = meta.get("built_at")
    counts = {r[0]: (r[1], r[2], r[3]) for r in con.execute(
        "SELECT pack_code,count(*),sum(image_file IS NOT NULL),"
        "sum(name_es IS NOT NULL AND name_es<>name) FROM cards GROUP BY pack_code")}
    for code in json.loads(meta.get("packs", "[]")):
        p = con.execute("SELECT * FROM packs WHERE code=?", (code,)).fetchone()
        n, img, es = counts.get(code, (0, 0, 0))
        out["packs"].append({"code": code, "name": p["name"] if p else code,
                             "name_es": p["name_es"] if p else None,
                             "total": p["total"] if p else None,
                             "date": p["date_release"] if p else None,
                             "cards": n, "images": img or 0, "es": es or 0})
    out["cards"] = sum(p["cards"] for p in out["packs"])
    con.close()
    return out


def history() -> list:
    return B.load_json(LOG) if LOG.exists() else []


def add_history(action: str, packs: list[str], detail: str = "") -> None:
    h = history()
    h.insert(0, {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "action": action, "packs": packs, "detail": detail})
    B.save_json(LOG, h[:200])


# ------------------------------------------------------------------ ArkhamDB
API_PACKS_SQL = """CREATE TABLE IF NOT EXISTS api_packs (
    code TEXT PRIMARY KEY, id INTEGER, name TEXT, chapter INTEGER, cycle_position INTEGER,
    position INTEGER, total INTEGER, known INTEGER, available TEXT, replaced INTEGER,
    reprint_type TEXT, reprint_packs TEXT, url TEXT, raw TEXT, fetched_at TEXT)"""


def refresh_api_packs() -> dict:
    """Llama a /api/public/packs/ de es.arkhamdb y guarda el JSON en la tabla api_packs."""
    data = B.fetch(B.PACKS_ES)
    B.save_json(B.ARKHAMDB / "packs.json", data)
    con = sqlite3.connect(B.DB_PATH)
    con.execute(API_PACKS_SQL)
    n = B.load_api_packs(con, data)
    con.commit()
    con.close()
    add_history("lista", [], f"{n} productos leídos de {B.PACKS_ES}")
    return api_packs()


def api_packs() -> dict:
    """Contenido de la tabla api_packs ordenado por chapter, cycle_position, position."""
    con = sqlite3.connect(B.DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute(API_PACKS_SQL)
    rows = [dict(r) for r in con.execute(
        "SELECT code,id,name,chapter,cycle_position,position,total,known,available,fetched_at "
        "FROM api_packs ORDER BY chapter IS NULL, chapter, cycle_position, position")]
    con.close()
    have = set(loaded_packs())
    raw = set(B.available_packs())  # con cartas descargadas en data/arkhamdb/cartas/
    for r in rows:
        r["loaded"] = r["code"] in have
        r["raw"] = r["code"] in raw
    return {"source": B.PACKS_ES, "fetched_at": rows[0]["fetched_at"] if rows else None,
            "packs": rows}


def _clean(c: dict) -> dict:
    return {k: v for k, v in c.items() if k not in IGNORE and v not in (None, "", [], {})}


# Campos con texto en español en la API de es.arkhamdb (el inglés va en real_*)
ES_TEXT = {"name", "subname", "traits", "text", "flavor", "back_name", "back_text",
           "back_flavor", "slot", "customization_text"}


def diff_pack(pack: str) -> dict:
    """Compara lo que hay ahora en la API de es.arkhamdb con lo descargado en
    data/arkhamdb/cartas/<pack>.json (paso 2 de descargar_arkhamdb.sh). Cada carta de
    esa API trae el texto en español y el inglés en real_*: los cambios del inglés y de
    los valores de juego van en "changed"; los del español, en es_new / es_changed."""
    res = {"pack": pack, "new": [], "removed": [], "changed": [], "es_new": [], "es_changed": []}
    now = {c["code"]: c for c in B.flatten(B.fetch(f"{B.ES}/api/public/cards/{pack}"))}
    path = B.CARTAS / f"{pack}.json"
    old = {c["code"]: c for c in B.flatten(B.load_json(path))} if path.exists() else {}
    res["remote"], res["local"] = len(now), len(old)
    for k in sorted(set(now) - set(old)):
        res["new"].append({"code": k, "name": now[k].get("name")})
    for k in sorted(set(old) - set(now)):
        res["removed"].append({"code": k, "name": old[k].get("name")})
    for k in sorted(set(now) & set(old)):
        a, b = _clean(old[k]), _clean(now[k])
        for es in (False, True):
            keys = sorted(f for f in set(a) | set(b)
                          if (f in ES_TEXT) == es and a.get(f) != b.get(f))
            if not keys:
                continue
            item = {"code": k, "name": b.get("name"), "fields": keys,
                    "before": {f: a.get(f) for f in keys}, "after": {f: b.get(f) for f in keys}}
            if not es:
                res["changed"].append(item)
            else:
                # traducción nueva: antes el texto español era igual al inglés
                was_untranslated = (a.get("name") == a.get("real_name")
                                    and a.get("text") == a.get("real_text"))
                (res["es_new"] if was_untranslated else res["es_changed"]).append(item)
    return res


def compare_card(code: str) -> dict:
    con = sqlite3.connect(B.DB_PATH)
    con.row_factory = sqlite3.Row
    r = con.execute("SELECT * FROM cards WHERE code=?", (code,)).fetchone()
    con.close()
    out = {"code": code, "local": None, "remote_en": None, "remote_es": None}
    if r:
        d = dict(r)
        out["local"] = {k: v for k, v in d.items() if k not in ("raw_en", "raw_es") and v is not None}
        out["changed"] = []
    for lang, base in (("en", B.EN), ("es", B.ES)):
        try:
            out[f"remote_{lang}"] = B.fetch(f"{base}/api/public/card/{code}.json")
        except Exception as e:  # noqa: BLE001
            out[f"remote_{lang}"] = {"error": str(e)}
    if r:
        for lang in ("en", "es"):
            old = json.loads(r[f"raw_{lang}"]) if r[f"raw_{lang}"] else {}
            new = out[f"remote_{lang}"] or {}
            if "error" in new:
                continue
            a, b = _clean(old), _clean(new)
            out["changed"] += [{"lang": lang, "field": f, "before": a.get(f), "after": b.get(f)}
                               for f in sorted(set(a) | set(b)) if a.get(f) != b.get(f)]
    return out


def search(q: str) -> list:
    if not B.DB_PATH.exists():
        return []
    con = sqlite3.connect(B.DB_PATH)
    con.row_factory = sqlite3.Row
    like = f"%{q}%"
    rows = con.execute(
        "SELECT code,pack_code,name,name_es,type_code,faction_code,xp,encounter_code,image_file "
        "FROM cards WHERE code LIKE ? OR name LIKE ? OR name_es LIKE ? OR traits_es LIKE ? "
        "ORDER BY code LIMIT 60", (like, like, like, like)).fetchall()
    con.close()
    return [dict(r) for r in rows]


# ------------------------------------------------------------------ trabajos
class Job:
    lock = threading.Lock()
    current: dict | None = None

    @classmethod
    def start(cls, name: str, fn, *args) -> dict:
        with cls.lock:
            if cls.current and cls.current["running"]:
                return {"error": "Ya hay una tarea en marcha: " + cls.current["name"]}
            cls.current = {"name": name, "running": True, "log": "", "ok": None,
                           "started": time.time(), "result": None}
            job = cls.current

        class W(io.TextIOBase):
            def write(self, s):
                job["log"] += s
                return len(s)

        def run():
            w = W()
            try:
                with contextlib.redirect_stdout(w), contextlib.redirect_stderr(w):
                    job["result"] = fn(*args)
                job["ok"] = True
            except Exception:  # noqa: BLE001
                job["log"] += "\n" + traceback.format_exc()
                job["ok"] = False
            finally:
                job["running"] = False
        threading.Thread(target=run, daemon=True).start()
        return {"started": name}


def do_update(packs: list[str], images: bool, add: bool) -> dict:
    have = loaded_packs()
    allp = have + [p for p in packs if p not in have] if add else have
    B.download_raw(packs)
    B.build_db(allp, with_images=images)
    add_history("cargar" if add and set(packs) - set(have) else "actualizar", packs,
                f"{len(allp)} productos en la BD")
    print("\nHecho. Exporta a la web para ver los cambios en el constructor.")
    return status()


def do_check(packs: list[str]) -> list:
    out = []
    for p in packs:
        print(f"Comprobando {p}…")
        d = diff_pack(p)
        print(f"  {len(d['new'])} nuevas, {len(d['changed'])} cambiadas, "
              f"{len(d['removed'])} retiradas, {len(d['es_new'])} traducciones nuevas, "
              f"{len(d['es_changed'])} traducciones cambiadas")
        out.append(d)
    add_history("comprobar", packs, "; ".join(
        f"{d['pack']}: {len(d['new'])} nuevas, {len(d['changed'])} cambios, "
        f"{len(d['es_new']) + len(d['es_changed'])} trad." for d in out))
    return out


def do_remove(pack: str) -> dict:
    keep = [p for p in loaded_packs() if p != pack]
    B.build_db(keep, with_images=False)
    add_history("quitar", [pack], "Los datos descargados se conservan en data/arkhamdb/")
    return status()


def do_export() -> dict:
    try:
        import export_web  # necesita Pillow
    except ModuleNotFoundError as e:
        if e.name != "PIL":
            raise
        print("Falta Pillow, la librería de imágenes que usa la exportación.\n"
              "Instálala en el mismo Python con el que abres esta interfaz:\n"
              f"  {sys.executable} -m pip install pillow\n"
              "Si macOS responde «externally-managed-environment», usa un entorno virtual:\n"
              "  python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt\n"
              "  python scripts/admin_db.py")
        raise RuntimeError("Pillow no está instalado") from None
    export_web.main()
    add_history("exportar", [], "web/cards.json regenerado")
    return status()


# ------------------------------------------------------------------ servidor
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):  # silencio en la consola
        pass

    def send(self, obj, code=200, ctype="application/json"):
        body = obj if isinstance(obj, bytes) else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if "json" in ctype or "html" in ctype else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path in ("/", "/index.html"):
                return self.send(UI.read_bytes(), ctype="text/html")
            if u.path == "/api/status":
                return self.send(status())
            if u.path == "/api/history":
                return self.send(history())
            if u.path == "/api/packs":
                return self.send(api_packs())
            if u.path == "/api/job":
                return self.send(Job.current or {})
            if u.path == "/api/search":
                return self.send(search(q.get("q", [""])[0]))
            if u.path == "/api/card":
                return self.send(compare_card(q.get("code", [""])[0]))
            if u.path.startswith("/images/cards/") or u.path.startswith("/servidor/imagenes/"):
                # image_file: images/cards/<fichero> (antiguas), images/cards/<pack>/<fichero>
                # o la carpeta de AHLCG_IMAGENES; nunca fuera de esas carpetas
                f = (B.ROOT / urllib.parse.unquote(u.path).lstrip("/")).resolve()
                allowed = (B.IMAGES.resolve(), B.images_dir().resolve())
                if not any(f == d or d in f.parents for d in allowed):
                    f = Path("/nonexistent")
                if f.is_file():
                    ext = f.suffix.lower()
                    return self.send(f.read_bytes(), ctype={".png": "image/png", ".webp": "image/webp"}
                                     .get(ext, "image/jpeg"))
            self.send({"error": "no encontrado"}, 404)
        except Exception as e:  # noqa: BLE001
            self.send({"error": str(e)}, 502)

    def do_POST(self):
        # sólo peticiones de la propia página (evita que otra web lance tareas)
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if origin and urllib.parse.urlparse(origin).netloc != host:
            return self.send({"error": "origen no permitido"}, 403)
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        packs = [p for p in body.get("packs", []) if isinstance(p, str) and p.replace("_", "").isalnum()]
        p = self.path
        if p == "/api/packs/refresh":
            try:
                return self.send(refresh_api_packs())
            except Exception as e:  # noqa: BLE001
                return self.send({"error": f"No se pudo consultar ArkhamDB: {e}"}, 502)
        if p == "/api/check":
            return self.send(Job.start("Comprobar cambios", do_check, packs))
        if p == "/api/update":
            return self.send(Job.start("Actualizar", do_update, packs,
                                       bool(body.get("images", True)), bool(body.get("add"))))
        if p == "/api/remove" and packs:
            return self.send(Job.start("Quitar " + packs[0], do_remove, packs[0]))
        if p == "/api/export":
            return self.send(Job.start("Exportar a la web", do_export))
        self.send({"error": "no encontrado"}, 404)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8800)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    url = f"http://localhost:{a.port}/"
    print(f"Mantenimiento de la BD en {url}  (Ctrl+C para salir)")
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
