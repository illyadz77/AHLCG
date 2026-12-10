#!/usr/bin/env python3
"""Servidor web de Arkham Horror Support para Docker.

Sirve la carpeta web/ y guarda los mazos y campañas en ficheros JSON:
  GET    /api/store        -> lista de documentos del usuario
  PUT    /api/store/<id>   -> guarda un documento
  DELETE /api/store/<id>   -> lo borra

Variables de entorno:
  AHLCG_WEB    carpeta con la web (por defecto /app/web)
  AHLCG_DATA   carpeta de datos (por defecto /data)
  AHLCG_PORT   puerto (por defecto 8080)
  AHLCG_USERS  "usuario:clave,otro:clave" activa la autenticación básica; cada
               usuario tiene sus propios mazos. Sin ella, todo es del usuario «local».
"""
import base64, hmac, json, os, re, tempfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = os.environ.get("AHLCG_WEB", "/app/web")
DATA = Path(os.environ.get("AHLCG_DATA", "/data"))
PORT = int(os.environ.get("AHLCG_PORT", "8080"))
USERS = dict(u.split(":", 1) for u in os.environ.get("AHLCG_USERS", "").split(",") if ":" in u)
ID = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
MAX_BODY = 5 * 1024 * 1024


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".webp": "image/webp", ".json": "application/json", ".mjs": "text/javascript"}

    def log_message(self, fmt, *args):
        if os.environ.get("AHLCG_LOG"):
            super().log_message(fmt, *args)

    def user(self):
        if not USERS:
            return "local"
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                name, pw = base64.b64decode(h[6:]).decode().split(":", 1)
            except Exception:
                return None
            if name in USERS and hmac.compare_digest(USERS[name], pw) and ID.match(name):
                return name
        return None

    def deny(self):
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Arkham Horror Support", charset="UTF-8"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    def reply(self, code, obj=None):
        body = b"" if obj is None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache" if self.path.split("?")[0] in ("/", "/index.html", "/cards.json") else "public, max-age=86400")
        super().end_headers()

    def api(self, method):
        try:
            return self._api(method)
        except Exception as e:
            print("Error en", method, self.path, repr(e), flush=True)
            return self.reply(500, {"error": "no se pudo guardar en el servidor"})

    def _api(self, method):
        u = self.user()
        if u is None:
            return self.deny()
        folder = DATA / "users" / u
        parts = self.path.split("?")[0].rstrip("/").split("/")[2:]  # ['store', id?]
        if not parts or parts[0] != "store" or len(parts) > 2:
            return self.reply(404, {"error": "no existe"})
        if len(parts) == 1:
            if method != "GET":
                return self.reply(405, {"error": "método no permitido"})
            docs = []
            if folder.is_dir():
                for f in sorted(folder.glob("*.json")):
                    try:
                        docs.append(json.loads(f.read_text("utf-8")))
                    except Exception:
                        pass
            return self.reply(200, docs)
        doc_id = parts[1]
        if not ID.match(doc_id):
            return self.reply(400, {"error": "id no válido"})
        path = folder / f"{doc_id}.json"
        if method == "DELETE":
            path.unlink(missing_ok=True)
            return self.reply(204)
        if method == "PUT":
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self.reply(413, {"error": "tamaño no válido"})
            try:
                obj = json.loads(self.rfile.read(n))
            except Exception:
                return self.reply(400, {"error": "JSON no válido"})
            if not isinstance(obj, dict) or obj.get("id") != doc_id:
                return self.reply(400, {"error": "el id no coincide"})
            folder.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(obj, fh, ensure_ascii=False)
            os.replace(tmp, path)
            return self.reply(200, {"ok": True})
        return self.reply(405, {"error": "método no permitido"})

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self.api("GET")
        if self.path.split("?")[0] == "/healthz":
            return self.reply(200, {"ok": True})
        if self.user() is None:
            return self.deny()
        return super().do_GET()

    def do_HEAD(self):
        if self.user() is None:
            return self.deny()
        return super().do_HEAD()

    def do_PUT(self):
        return self.api("PUT") if self.path.startswith("/api/") else self.reply(405)

    def do_DELETE(self):
        return self.api("DELETE") if self.path.startswith("/api/") else self.reply(405)


def drop_root():
    """Si arranca como root: deja la carpeta de datos al usuario PUID:PGID y sigue como él."""
    if os.getuid() != 0:
        return
    uid, gid = int(os.environ.get("PUID", "1000")), int(os.environ.get("PGID", "1000"))
    for root, dirs, files in os.walk(DATA):
        for n in [root, *(os.path.join(root, x) for x in dirs + files)]:
            try:
                os.chown(n, uid, gid)
            except OSError:
                pass
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)


if __name__ == "__main__":
    DATA.mkdir(parents=True, exist_ok=True)
    drop_root()
    print(f"Arkham Horror Support en http://0.0.0.0:{PORT} (web: {WEB}, datos: {DATA}, usuarios: {', '.join(USERS) or 'sin autenticación'})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), partial(Handler, directory=WEB)).serve_forever()
