#!/usr/bin/env python3
"""Regenerate fd2edit/data/fd2dat.json from the original Windows assets.

Inputs:
  * fd2dat.mdb  — the Access database shipped with the original fd2edit.exe (VB6)
  * FD2.EXE     — a pristine copy of the game executable

Output:
  * fd2edit/data/fd2dat.json — self-contained offsets, widths, signedness and
    default values. Every value is verified against FD2.EXE before writing, so
    a bad offset can never silently ship.

Requires only `mdbtools` (mdb-export), which is in every distro repo.

    sudo apt install mdbtools
    python3 tools/build_data.py --mdb ~/dosgames/fd/fd2edit/fd2dat.mdb \
                                --exe ~/dosgames/fd/fd2edit/FD2.EXE
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "fd2edit", "data", "fd2dat.json")

# ---------------------------------------------------------------------------
# Schema. Derived from fd2dat.mdb + the original VB6 UI, then verified
# byte-for-byte against FD2.EXE. Field names that could not be proven keep the
# original database column name on purpose.
# ---------------------------------------------------------------------------

SCHEMA = {
    "renwu": {
        "label": "人物成长修改 (character growth)",
        "desc": "Per-character stat growth ranges, and which spell tree they use.",
        "base": "id",
        "name": "names",
        "fields": [
            ("apmin", "attack_min", 0, 1, False),
            ("apmax", "attack_max", 1, 1, False),
            ("dpmin", "defense_min", 2, 1, False),
            ("dpmax", "defense_max", 3, 1, False),
            ("evmin", "evade_min", 4, 1, False),
            ("evmax", "evade_max", 5, 1, False),
            ("hpmin", "hp_min", 6, 1, False),
            ("hpmax", "hp_max", 7, 1, False),
            ("mpmin", "mp_min", 8, 1, False),
            ("mpmax", "mp_max", 9, 1, False),
            ("mofa", "spell_tree", 10, 1, True),
        ],
    },
    "itemx": {
        "label": "道具属性修改 (items)",
        "desc": "Every weapon, armour and consumable in the game.",
        "base": "addr1",
        "name": "names",
        "fields": [
            ("typ", "type", 0, 1, False),
            ("ap", "attack", 1, 2, False),
            ("hit", "hit", 3, 2, False),
            ("dp", "defense", 5, 2, False),
            ("ev", "evade", 7, 2, False),
            ("ts", "ts", 9, 1, False),
            ("jl", "jl", 10, 1, False),
            ("min", "min", 11, 1, False),
            ("max", "max", 12, 1, False),
            ("typ2", "subtype", 13, 1, False),
            ("nob", "nob", 14, 2, False),
            ("fw", "fw", 16, 1, False),
            ("dx", "dx", 17, 1, False),
            ("qy", "qy", 18, 1, False),
            ("money1", "money1", 19, 1, True),
            ("money2", "money2", 20, 1, True),
            ("unk22", "unk22", 22, 1, False),
        ],
    },
    "mofashuxing": {
        "label": "魔法属性修改 (spells)",
        "desc": "Spell power, hit rate, range, area and MP cost.",
        "base": "addr1",
        "name": "nam",
        "fields": [
            ("xiaoguo", "power", 0, 2, False),
            ("mingzhong", "hit", 2, 1, False),
            ("shecheng", "range", 3, 1, False),
            ("fanwei", "area", 4, 1, False),
            ("mp", "mp_cost", 5, 1, False),
        ],
    },
    "mofaxulie": {
        "label": "魔法序列修改 (spell progressions)",
        "desc": "Which spell a character learns at which level.",
        "base": "id",
        "name": "names",
        "fields": [
            ("lv1", "learn_level_1", 0, 1, True),
            ("sk1", "spell_1", 1, 1, True),
            ("lv2", "learn_level_2", 2, 1, True),
            ("sk2", "spell_2", 3, 1, True),
            ("lv3", "learn_level_3", 4, 1, True),
            ("sk3", "spell_3", 5, 1, True),
            ("lv4", "learn_level_4", 6, 1, True),
            ("sk4", "spell_4", 7, 1, True),
            ("lv5", "learn_level_5", 8, 1, True),
            ("sk5", "spell_5", 9, 1, True),
            ("lv6", "learn_level_6", 10, 1, True),
            ("sk6", "spell_6", 11, 1, True),
        ],
    },
    "diren": {
        "label": "敌人数据修改 (enemies)",
        "desc": "Enemy and NPC base stats.",
        "base": "addr1",
        "name": "names",
        "fields": [
            ("zz", "class", 0, 1, False),
            ("zy", "sprite", 1, 1, False),
            ("hp", "hp", 2, 2, False),
            ("mp", "mp", 4, 1, True),
            ("ap", "attack", 5, 1, False),
            ("dp", "defense", 6, 1, False),
            ("ev", "evade", 7, 1, False),
            ("mv", "move", 8, 1, False),
            ("unk9", "unk9", 9, 1, False),
        ],
    },
    "huowu": {
        "label": "商店售货修改 (shop stock)",
        "desc": "Which items each shop sells, per chapter.",
        "base": "addr1",
        "name": "nam",
        "fields": [("wuqi%d" % i, "weapon_%d" % i, i - 1, 1, True) for i in range(1, 13)]
        + [("daoju%d" % i, "item_%d" % i, 12 + i - 1, 1, True) for i in range(1, 9)]
        + [("shenmi%d" % i, "secret_%d" % i, 20 + i - 1, 1, True) for i in range(1, 9)],
    },
}

# Character appearance data: every field has its own address per game version.
# Patches that are not in the original VB6 database.
#
# "Max growth" comes from the widely circulated fd2max build. 0x4455C is
# inside a helper that rolls a stat between a min/max pair:
#
#     movzbl (%eax),%ebp        ; min
#     movzbl 0x1(%eax),%esi     ; max
#     sub    %ebp,%esi          ; span = max - min
#     je     .done              ; 1995: only skip when min == max
#     call   rand
#     idiv   %esi               ; span % ... -> result = min + rand % span
# .done:
#
# fd2max replaces the `je` (0x74) with an unconditional `jmp` (0xEB), so the
# roll is always skipped and the result is always `max`. The helper is called
# for all five stat pairs on level-up, so every character gains maximum stats.
# All ten call sites are growth paths; damage rolls use their own code.
EXTRA_PATCHES = [
    {
        "id": 19,
        "name": "全员属性成长最大化（每级成长必为最大值）。",
        "writes": [{"addr": 0x4455C, "old": 0x74, "new": 0xEB}],
    },
]

DENGCHANG_FIELDS = [
    ("lv", "level", 1, True),
    ("hp", "hp", 2, True),
    ("mp", "mp", 2, True),
    ("mv", "move", 1, True),
    ("mage1", "spell_1", 1, True),
    ("mage2", "spell_2", 1, True),
    ("mage3", "spell_3", 1, True),
    ("mage4", "spell_4", 1, True),
    ("item1", "item_1", 1, True),
    ("item2", "item_2", 1, True),
    ("item3", "item_3", 1, True),
    ("item4", "item_4", 1, True),
    ("item5", "item_5", 1, True),
    ("item6", "item_6", 1, True),
]


def as_int(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def read_int(buf, off, width, signed):
    raw = int.from_bytes(buf[off : off + width], "little")
    if signed and raw >= 1 << (width * 8 - 1):
        raw -= 1 << (width * 8)
    return raw


def wrap_signed(value: int, width: int) -> int:
    """mdb-export prints signed columns as raw unsigned bytes; undo that."""
    if value >= 1 << (width * 8 - 1):
        value -= 1 << (width * 8)
    return value


def load_tables(mdb_path: str) -> dict[str, list[dict]]:
    """Dump every table to a list of dicts using mdb-export."""
    try:
        names = subprocess.run(
            ["mdb-tables", "-1", mdb_path], capture_output=True, text=True, check=True
        ).stdout.split()
    except FileNotFoundError:
        sys.exit("mdb-tables not found — install mdbtools (apt install mdbtools)")

    tables = {}
    for name in names:
        if name.startswith("MSys"):
            continue
        csv_text = subprocess.run(
            ["mdb-export", mdb_path, name], capture_output=True, text=True, check=True
        ).stdout
        tables[name] = list(csv.DictReader(io.StringIO(csv_text)))
    return tables


def build(mdb_path: str, exe_path: str) -> int:
    db = load_tables(mdb_path)
    exe = open(exe_path, "rb").read()

    out = {
        "meta": {
            "game": "炎龙骑士团2 黄金城之谜 / Flame Dragon Knights 2",
            "source_exe_size": len(exe),
            "source_db": os.path.basename(mdb_path),
            "note": "Derived from fd2dat.mdb shipped with the original fd2edit (VB6 v2.0.02).",
        },
        "tables": {},
        "patches": [],
    }
    problems, total_fields = [], 0

    for table, spec in SCHEMA.items():
        rows_out = []
        for r in db[table]:
            base = as_int(r.get(spec["base"]))
            if not base:
                continue
            fields = []
            for col, label, off, width, signed in spec["fields"]:
                default = as_int(r.get(col))
                if default is None:
                    continue
                if signed:
                    default = wrap_signed(default, width)
                addr = base + off
                actual = read_int(exe, addr, width, signed)
                if actual != default:
                    problems.append(f"{table}/{r.get(spec['name'])}/{col}: db={default} exe={actual} @{addr}")
                fields.append(
                    {"name": label, "col": col, "addr": addr, "width": width,
                     "signed": signed, "default": default}
                )
                total_fields += 1
            if not fields:
                continue
            entry = {"name": str(r.get(spec["name"]) or "").strip(), "base": base, "fields": fields}
            for extra in ("num", "inde", "id", "typ"):
                if r.get(extra) not in (None, ""):
                    v = as_int(r[extra])
                    if v is not None:
                        entry[extra] = v
            for extra in ("names1", "names2"):
                if r.get(extra) not in (None, ""):
                    entry[extra] = str(r[extra]).strip()
            if r.get("info"):
                entry["info"] = str(r["info"]).strip()
            rows_out.append(entry)
        # Address order == the order the game reads records in, which is also
        # the numeric id order; keep it stable instead of raw database order.
        rows_out.sort(key=lambda r: r["base"])
        out["tables"][table] = {"label": spec["label"], "desc": spec["desc"], "rows": rows_out}
        print(f"  {table:12s} {len(rows_out):4d} rows")

    # --- appearance data (dengchang) ---------------------------------------
    rows_out = []
    for r in db["dengchang"]:
        fields = []
        for col, label, width, signed in DENGCHANG_FIELDS:
            addr = as_int(r.get(f"addr{col}_1"))
            default = as_int(r.get("dat" + col))
            if not addr or default is None:
                continue
            if signed:
                default = wrap_signed(default, width)
            actual = read_int(exe, addr, width, signed)
            if actual != default:
                problems.append(f"dengchang/{r.get('names')}/{col}: db={default} exe={actual} @{addr}")
            fields.append(
                {"name": label, "col": "dat" + col, "addr": addr, "width": width,
                 "signed": signed, "default": default}
            )
            total_fields += 1
        if not fields:
            continue
        entry = {"name": str(r.get("names") or "").strip(), "base": fields[0]["addr"], "fields": fields}
        for extra in ("inde", "typ"):
            v = as_int(r.get(extra))
            if v is not None:
                entry[extra] = v
        if r.get("info"):
            entry["info"] = str(r["info"]).strip()
        rows_out.append(entry)
    rows_out.sort(key=lambda r: r.get("inde", 0))
    out["tables"]["dengchang"] = {
        "label": "人物登场修改 (character appearance)",
        "desc": "The stats a character has the first time they appear in the story.",
        "rows": rows_out,
    }
    print(f"  {'dengchang':12s} {len(rows_out):4d} rows")

    # --- pre-made code patches (qita) --------------------------------------
    for r in db["qita"]:
        writes = []
        for i in range(1, 7):
            addr = as_int(r.get(f"addr1_{i}"))
            if not addr:
                continue
            old = as_int(r.get(f"dat{i}_old"))
            new = as_int(r.get(f"dat{i}_new"))
            if old is None or new is None:
                continue
            actual = exe[addr]
            if actual != (old & 0xFF):
                problems.append(f"qita/{r.get('info')}: db_old={old & 0xFF:#04x} exe={actual:#04x} @{addr}")
            writes.append({"addr": addr, "old": old & 0xFF, "new": new & 0xFF})
        if writes:
            out["patches"].append(
                {"id": as_int(r.get("xuhao")), "name": str(r.get("info") or "").strip(), "writes": writes}
            )
    out["patches"].sort(key=lambda p: p["id"] or 0)

    # --- extra patches derived from known modded builds ---------------------
    for p in EXTRA_PATCHES:
        for w in p["writes"]:
            actual = exe[w["addr"]]
            if actual != w["old"]:
                problems.append(
                    f"extra/{p['name']}: old={w['old']:#04x} exe={actual:#04x} @{w['addr']}"
                )
        out["patches"].append(p)
    out["patches"].sort(key=lambda p: p["id"] or 0)
    print(f"  {len(out['patches'])} code patches")
    print(f"  {total_fields} data fields checked against {os.path.basename(exe_path)}")

    if problems:
        print(f"\n  !! {len(problems)} MISMATCH(ES)")
        for p in problems[:20]:
            print("     ", p)
        return 1
    print("  all defaults match the executable exactly")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"\n  wrote {OUT} ({os.path.getsize(OUT)} bytes)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mdb", default=os.path.expanduser("~/dosgames/fd/fd2edit/fd2dat.mdb"))
    ap.add_argument("--exe", default=os.path.expanduser("~/dosgames/fd/fd2edit/FD2.EXE"))
    a = ap.parse_args()
    return build(a.mdb, a.exe)


if __name__ == "__main__":
    sys.exit(main())
