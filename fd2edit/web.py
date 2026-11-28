"""Local web GUI: `fd2edit gui` opens it in your browser.

Zero dependencies — only the Python standard library. The whole app is one
HTML file talking to a small JSON API, so it works identically on Linux and
macOS, and can be opened from a tablet with --host 0.0.0.0.
"""

from __future__ import annotations

import json
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional
from urllib.parse import parse_qs, unquote, urlparse

from .image import Fd2Image
from .model import DB, Database

UI_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webui", "index.html")


class EditorState:
    """Server-side model shared by all requests (single-user tool)."""

    def __init__(self, image: Fd2Image, db: Database = DB):
        self.image = image
        self.db = db
        self.saved = bytes(image.data)
        self.lock = threading.Lock()

    # -- helpers -----------------------------------------------------------
    @property
    def dirty(self) -> bool:
        return self.image.data != self.saved

    def ref_name(self, table: str, field: str, value: int) -> Optional[str]:
        n = field
        if table == "huowu" and (n.startswith("weapon_") or n.startswith("item_") or n.startswith("secret_")):
            return self.db.item_name(value)
        if table == "mofaxulie" and n.startswith("spell_"):
            return self.db.spell_name(value)
        if table == "dengchang" and n.startswith("spell_"):
            return self.db.spell_name(value)
        if table == "dengchang" and n.startswith("item_"):
            return self.db.item_name(value)
        if table == "renwu" and n == "spell_tree":
            if value < 0:
                return None
            for r in self.db["mofaxulie"].rows:
                if r.meta.get("num") == value:
                    return r.name
        return None

    # -- pickers for id-like fields ----------------------------------------
    @staticmethod
    def _with_current(opts: list[dict], value: int, kind: str) -> list[dict]:
        if value is not None and not any(o["value"] == value for o in opts):
            label = "—" if value < 0 else f"?{kind} {value}"
            opts.insert(0, {"value": value, "label": label})
        return opts

    def _spell_options(self, value: int) -> list[dict]:
        opts = [{"value": -1, "label": "— (none)"}]
        for r in self.db["mofashuxing"].rows:
            idx = r.meta.get("inde")
            if idx is None:
                continue
            bits = []
            for name, short in (("power", "power"), ("range", "range"), ("mp_cost", "MP")):
                try:
                    bits.append(f"{short} {r.field(name).get(self.image)}")
                except KeyError:
                    pass
            label = r.name + (f" — {', '.join(bits)}" if bits else "")
            opts.append({"value": int(idx), "label": label})
        return self._with_current(opts, value, "spell")

    def _item_options(self, value: int, signed: bool) -> list[dict]:
        opts = [{"value": -1, "label": "— (empty)"}]
        for iid, name in sorted(self.db.item_names().items()):
            opts.append({"value": iid if (iid < 128 or not signed) else iid - 256, "label": name})
        return self._with_current(opts, value, "item")

    def _tree_options(self, value: int) -> list[dict]:
        opts = [{"value": -1, "label": "— (none)"}]
        for r in self.db["mofaxulie"].rows:
            num = r.meta.get("num")
            if num is not None:
                opts.append({"value": int(num), "label": r.name})
        return self._with_current(opts, value, "tree")

    def field_options(self, table: str, f, value: int) -> Optional[list[dict]]:
        n = f.name
        if table in ("mofaxulie", "dengchang") and n.startswith("spell_"):
            return self._spell_options(value)
        if table == "dengchang" and n.startswith("item_"):
            return self._item_options(value, f.signed)
        if table == "huowu" and n.startswith(("weapon_", "item_", "secret_")):
            return self._item_options(value, f.signed)
        if table == "renwu" and n == "spell_tree":
            return self._tree_options(value)
        return None

    def state(self) -> dict:
        tables = []
        for key, t in self.db.tables.items():
            tables.append(
                {
                    "key": key,
                    "label": t.label,
                    "desc": t.desc,
                    "count": len(t.rows),
                    "modified": sum(1 for r in t.rows if r.changed(self.image)),
                }
            )
        patches = []
        for p in self.db.patches:
            applied = all(self.image.read(w["addr"]) == w["new"] for w in p["writes"])
            pristine = all(self.image.read(w["addr"]) == w["old"] for w in p["writes"])
            patches.append(
                {
                    "id": p["id"],
                    "name": p["name"],
                    "bytes": len(p["writes"]),
                    "applied": applied,
                    "available": pristine,
                }
            )
        return {
            "exe": self.image.path,
            "md5": self.image.md5,
            "size": len(self.image),
            "version": self.image.version_hint(),
            "clean": self.image.is_known_clean(),
            "warning": self.image.size_warning(),
            "dirty": self.dirty,
            "tables": tables,
            "patches": patches,
        }

    def rows(self, table: str, search: str = "") -> dict:
        t = self.db[table]
        out = []
        for i, r in enumerate(t.rows):
            if search and search.lower() not in (r.name + " " + r.label).lower():
                continue
            changed = r.changed(self.image)
            out.append(
                {
                    "index": i,
                    "id": r.meta.get("num", r.meta.get("inde", r.meta.get("id"))),
                    "name": r.name,
                    "label": r.label,
                    "category": r.meta.get("names1", ""),
                    "kind": r.meta.get("names2", ""),
                    "changed": len(changed),
                    "summary": self.summary(table, r),
                }
            )
        return {"table": table, "label": t.label, "desc": t.desc, "rows": out}

    def summary(self, table: str, r) -> dict:
        def v(name, default=None):
            try:
                return r.field(name).get(self.image)
            except KeyError:
                return default

        if table == "itemx":
            return {"attack": v("attack"), "hit": v("hit"), "defense": v("defense"), "money1": v("money1"), "range": v("jl")}
        if table == "renwu":
            return {
                "attack": f'{v("attack_min")}-{v("attack_max")}',
                "defense": f'{v("defense_min")}-{v("defense_max")}',
                "hp": f'{v("hp_min")}-{v("hp_max")}',
                "mp": f'{v("mp_min")}-{v("mp_max")}',
            }
        if table == "diren":
            return {"hp": v("hp"), "mp": v("mp"), "attack": v("attack"), "defense": v("defense"), "move": v("move")}
        if table == "mofashuxing":
            return {"power": v("power"), "hit": v("hit"), "range": v("range"), "mp_cost": v("mp_cost")}
        if table == "mofaxulie":
            seq = []
            for i in range(1, 7):
                lv, sk = v(f"learn_level_{i}"), v(f"spell_{i}")
                if lv is not None and lv >= 0 and sk is not None and sk >= 0:
                    seq.append(f'{self.db.spell_name(sk)}@{lv}')
            return {"learns": ", ".join(seq) or "—"}
        if table == "huowu":
            def slots(prefix):
                vals = [f.get(self.image) for f in r.fields if f.name.startswith(prefix)]
                return ", ".join(self.db.item_name(x) for x in vals if (x & 0xFF) != 0xFF) or "—"
            return {"weapons": slots("weapon_"), "items": slots("item_"), "secret": slots("secret_")}
        if table == "dengchang":
            return {"level": v("level"), "hp": v("hp"), "mp": v("mp"), "move": v("move")}
        return {}

    def row(self, table: str, index: int) -> dict:
        t = self.db[table]
        r = t.rows[index]
        fields = []
        for f in r.fields:
            val = f.get(self.image)
            lo, hi = f.limit
            entry = {
                "name": f.name,
                "value": val,
                "default": f.default,
                "lo": lo,
                "hi": hi,
                "addr": f"0x{f.addr:X}",
                "width": f.width,
                "changed": val != f.default,
                "ref": self.ref_name(table, f.name, val),
            }
            opts = self.field_options(table, f, val)
            if opts:
                entry["options"] = opts
                entry["default_label"] = next(
                    (o["label"].split(" — ")[0] for o in opts if o["value"] == f.default), None
                )
            fields.append(entry)
        return {"table": table, "index": index, "name": r.name, "label": r.label,
                "info": r.meta.get("info", ""), "fields": fields}

    def set_field(self, table: str, index: int, field: str, value: int) -> dict:
        t = self.db[table]
        r = t.rows[index]
        f = r.field(field)
        lo, hi = f.limit
        if not lo <= value <= hi:
            raise ValueError(f"{value} is outside {lo}..{hi}")
        f.set(self.image, value)
        return self.row(table, index)

    def restore(self, table: str, index: Optional[int], field: Optional[str]) -> dict:
        t = self.db[table]
        rows = t.rows if index is None else [t.rows[index]]
        for r in rows:
            targets = r.fields if field is None else [r.field(field)]
            for f in targets:
                if f.get(self.image) != f.default:
                    f.set(self.image, f.default)
        return self.row(table, index) if index is not None else {"ok": True}

    def set_patch(self, pid: int, applied: bool) -> dict:
        p = self.db.patch(pid)
        for w in p["writes"]:
            if applied:
                self.image.patch(w["addr"], w["old"], w["new"])
            else:
                self.image.patch(w["addr"], w["new"], w["old"])
        return self.state()

    def save(self, path: Optional[str] = None) -> dict:
        target = self.image.save(path, backup=True)
        self.saved = bytes(self.image.data)
        return {"ok": True, "path": target, "dirty": False}

    def revert(self) -> dict:
        self.image.data = bytearray(self.saved)
        self.image.dirty = False
        return self.state()

    def verify(self) -> dict:
        out = []
        for key, t in self.db.tables.items():
            rows = []
            for r in t.rows:
                ch = r.changed(self.image)
                if ch:
                    rows.append(
                        {
                            "name": r.name,
                            "changes": [{"field": f.name, "value": v, "default": f.default} for f, v in ch],
                        }
                    )
            if rows:
                out.append({"table": key, "label": t.label, "rows": rows})
        applied = [p["id"] for p in self.state()["patches"] if p["applied"]]
        return {"tables": out, "patches": applied}


def make_handler(state: EditorState):
    class Handler(BaseHTTPRequestHandler):
        server_version = "fd2edit"

        def log_message(self, fmt, *args):  # quiet
            pass

        # -- plumbing ------------------------------------------------------
        def _send(self, code: int, body: bytes, ctype: str = "application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if not n:
                return {}
            return json.loads(self.rfile.read(n).decode("utf-8"))

        # -- routes --------------------------------------------------------
        def do_GET(self):
            path = urlparse(self.path).path
            try:
                if path in ("/", "/index.html"):
                    with open(UI_PATH, "rb") as f:
                        self._send(200, f.read(), "text/html; charset=utf-8")
                elif path == "/api/state":
                    self._json(state.state())
                elif path == "/api/verify":
                    self._json(state.verify())
                elif path.startswith("/api/table/"):
                    q = parse_qs(urlparse(self.path).query)
                    self._json(state.rows(unquote(path.split("/")[3]), (q.get("q") or [""])[0]))
                elif path.startswith("/api/row/"):
                    _, _, _, table, idx = path.split("/")
                    self._json(state.row(unquote(table), int(idx)))
                else:
                    self._json({"error": "not found"}, 404)
            except Exception as e:  # noqa: BLE001 - surface errors to the UI
                self._json({"error": str(e)}, 400)

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                with state.lock:
                    body = self._body()
                    if path == "/api/set":
                        self._json(
                            state.set_field(body["table"], int(body["index"]), body["field"], int(body["value"]))
                        )
                    elif path == "/api/restore":
                        self._json(
                            state.restore(
                                body["table"],
                                None if body.get("index") is None else int(body["index"]),
                                body.get("field"),
                            )
                        )
                    elif path == "/api/patch":
                        self._json(state.set_patch(int(body["id"]), bool(body["applied"])))
                    elif path == "/api/save":
                        self._json(state.save(body.get("path")))
                    elif path == "/api/revert":
                        self._json(state.revert())
                    else:
                        self._json({"error": "not found"}, 404)
            except Exception as e:  # noqa: BLE001
                self._json({"error": str(e)}, 400)

    return Handler


def serve(image: Fd2Image, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    state = EditorState(image)
    httpd = ThreadingHTTPServer((host, port), make_handler(state))
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{port}/"
    print(f"fd2edit GUI  →  {url}")
    print(f"editing      →  {image.path}")
    print("Ctrl-C to stop (unsaved changes are lost).")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        httpd.server_close()
