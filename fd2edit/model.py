"""The data model: tables, rows, fields, and id -> name lookups."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field as dc_field
from typing import Optional

DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "fd2dat.json")


@dataclass
class Field:
    name: str
    col: str
    addr: int
    width: int
    signed: bool
    default: int

    def get(self, image) -> int:
        return image.read(self.addr, self.width, self.signed)

    def set(self, image, value: int) -> None:
        image.write(self.addr, value, self.width, self.signed)

    @property
    def limit(self) -> tuple[int, int]:
        if self.signed:
            half = 1 << (self.width * 8 - 1)
            return -half, half - 1
        return 0, (1 << (self.width * 8)) - 1

    def is_default(self, image) -> bool:
        return self.get(image) == self.default


@dataclass
class Row:
    name: str
    base: int
    fields: list[Field]
    meta: dict = dc_field(default_factory=dict)

    def field(self, name: str) -> Field:
        key = name.strip().lower()
        for f in self.fields:
            if f.name.lower() == key or f.col.lower() == key:
                return f
        raise KeyError(
            f"{self.name!r} has no field {name!r} (try: {', '.join(f.name for f in self.fields)})"
        )

    @property
    def label(self) -> str:
        bits = []
        for k in ("names1", "names2"):
            if self.meta.get(k):
                bits.append(str(self.meta[k]))
        suffix = f"  [{' / '.join(bits)}]" if bits else ""
        return f"{self.name}{suffix}"

    def values(self, image) -> dict[str, int]:
        return {f.name: f.get(image) for f in self.fields}

    def changed(self, image) -> list[tuple[Field, int]]:
        out = []
        for f in self.fields:
            v = f.get(image)
            if v != f.default:
                out.append((f, v))
        return out


class Table:
    def __init__(self, name: str, spec: dict):
        self.name = name
        self.label = spec.get("label", name)
        self.desc = spec.get("desc", "")
        self.rows = [
            Row(
                name=str(r.get("name") or f"#{i}"),
                base=int(r.get("base") or 0),
                fields=[Field(**f) for f in r.get("fields", [])],
                meta={k: v for k, v in r.items() if k not in ("name", "base", "fields")},
            )
            for i, r in enumerate(spec.get("rows", []))
        ]

    def __len__(self) -> int:
        return len(self.rows)

    def __repr__(self) -> str:
        return f"<Table {self.name} rows={len(self.rows)}>"

    def find(self, selector: str) -> Row:
        """Resolve a row by exact name, unique substring, or ``#index``."""
        sel = str(selector).strip()
        if sel.startswith("#"):
            idx = int(sel[1:])
            return self.rows[idx]

        lowered = sel.lower()
        exact = [r for r in self.rows if r.name.lower() == lowered]
        if len(exact) == 1:
            return exact[0]

        # numeric key (renwu.num, itemx.inde, mofashuxing.inde, dengchang.inde)
        if sel.lstrip("-").isdigit():
            want = int(sel)
            for key in ("num", "inde", "id"):
                hits = [r for r in self.rows if r.meta.get(key) == want]
                if len(hits) == 1:
                    return hits[0]

        partial = [r for r in self.rows if lowered in r.name.lower()]
        if len(partial) == 1:
            return partial[0]
        if not partial:
            raise KeyError(f"no row matches {selector!r} in {self.name}")
        names = ", ".join(r.name for r in partial[:12])
        raise KeyError(f"{selector!r} is ambiguous in {self.name}: {names} …")

    def search(self, text: str) -> list[Row]:
        t = text.lower()
        return [r for r in self.rows if t in r.name.lower() or t in r.label.lower()]


class Database:
    def __init__(self, data: dict):
        self.meta = data.get("meta", {})
        self.tables = {k: Table(k, v) for k, v in data["tables"].items()}
        self.patches = data.get("patches", [])

    def __getitem__(self, name: str) -> Table:
        try:
            return self.tables[name]
        except KeyError:
            raise KeyError(f"no such table {name!r} (have: {', '.join(self.tables)})") from None

    # -- id -> name helpers -------------------------------------------------
    def item_names(self) -> dict[int, str]:
        """item id (0-255) -> item name, as referenced by shop/inventory slots."""
        out = {}
        for r in self.tables["itemx"].rows:
            idx = r.meta.get("inde")
            if idx is None:
                continue
            out[int(idx) & 0xFF] = r.name
        return out

    def item_name(self, item_id: int) -> str:
        """Slot values are signed bytes: -128..-2 are items 128..254, -1 is empty."""
        if item_id is None:
            return "—"
        iid = int(item_id) & 0xFF
        if iid == 0xFF:
            return "—"
        return self.item_names().get(iid, f"?item {iid}")

    def spell_names(self) -> dict[int, str]:
        out = {}
        for r in self.tables["mofashuxing"].rows:
            idx = r.meta.get("inde")
            if idx is None:
                continue
            out[int(idx)] = r.name
        return out

    def spell_name(self, spell_id: int) -> str:
        if spell_id < 0:
            return "—"
        return self.spell_names().get(int(spell_id), f"?spell {spell_id}")

    def character_names(self) -> dict[int, str]:
        out = {}
        for r in self.tables["renwu"].rows:
            num = r.meta.get("num")
            if num is not None:
                out[int(num)] = r.name
        return out

    def patch(self, ident) -> dict:
        if str(ident).lower() in ("all", "*"):
            return None
        for p in self.patches:
            if str(p["id"]) == str(ident):
                return p
        raise KeyError(f"no patch #{ident} (0-{len(self.patches) - 1})")


_DB: Optional[Database] = None


def load_db(path: Optional[str] = None) -> Database:
    global _DB
    if path:
        with open(path, encoding="utf-8") as f:
            return Database(json.load(f))
    if _DB is None:
        with open(DATA_PATH, encoding="utf-8") as f:
            _DB = Database(json.load(f))
    return _DB


DB = load_db()
