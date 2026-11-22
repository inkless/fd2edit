"""Command line interface: fd2edit <command> ..."""

from __future__ import annotations

import argparse
import json
import os
import sys
import unicodedata

from .image import Fd2Image, locate_exe
from .model import DB, Database, Field, Row, Table

# ---------------------------------------------------------------------------
# pretty printing (CJK-aware)
# ---------------------------------------------------------------------------


def dwidth(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def pad(s: str, width: int) -> str:
    return s + " " * max(0, width - dwidth(s))


def table_print(headers: list[str], rows: list[list[str]], right: set[int] | None = None):
    right = right or set()
    widths = [dwidth(h) for h in headers]
    for r in rows:
        for i, cell in enumerate(r):
            widths[i] = max(widths[i], dwidth(cell))
    line = "  ".join(
        pad(h, widths[i]) if i not in right else " " * max(0, widths[i] - dwidth(h)) + h
        for i, h in enumerate(headers)
    )
    print(line)
    print("  ".join("─" * w for w in widths))
    for r in rows:
        print(
            "  ".join(
                pad(c, widths[i]) if i not in right else " " * max(0, widths[i] - dwidth(c)) + c
                for i, c in enumerate(r)
            )
        )


def fmt(field: Field, value: int, table: str, db: Database = DB) -> str:
    """Human-readable value, annotating id-style fields with their names."""
    n = field.name
    if table == "huowu" and (n.startswith("weapon_") or n.startswith("item_") or n.startswith("secret_")):
        return f"{value:>4} {db.item_name(value)}" if value >= 0 else f"{value:>4} —"
    if table == "mofaxulie" and n.startswith("spell_"):
        return f"{value:>2} {db.spell_name(value)}" if value >= 0 else f"{value:>2} —"
    if table == "dengchang":
        if n.startswith("spell_"):
            return f"{value:>2} {db.spell_name(value)}" if value >= 0 else f"{value:>2} —"
        if n.startswith("item_"):
            return f"{value:>4} {db.item_name(value)}" if value >= 0 else f"{value:>4} —"
    if table == "renwu" and n == "spell_tree":
        if value < 0:
            return f"{value:>2} —"
        for r in db["mofaxulie"].rows:
            if r.meta.get("num") == value:
                return f"{value:>2} {r.name}"
        return str(value)
    return str(value)


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------


def cmd_tables(args, image: Fd2Image):
    rows = []
    for name, t in DB.tables.items():
        drifted = sum(1 for r in t.rows if r.changed(image))
        rows.append([name, t.label, str(len(t.rows)), str(drifted) if drifted else ""])
    table_print(["key", "table", "rows", "modified"], rows, right={2, 3})
    print(f"\n{len(DB.patches)} built-in code patches — see: fd2edit patches")


def cmd_list(args, image: Fd2Image):
    t = DB[args.table]
    rows = t.search(args.search) if args.search else t.rows
    if args.changed:
        rows = [r for r in rows if r.changed(image)]
    if not rows:
        print("no matching rows")
        return

    if t.name == "itemx":
        out = [
            [
                f"#{t.rows.index(r)}",
                r.name,
                str(r.meta.get("names1", "")),
                str(r.meta.get("names2", "")),
                str(r.field("attack").get(image)),
                str(r.field("hit").get(image)),
                str(r.field("defense").get(image)),
                str(r.field("money1").get(image)),
            ]
            for r in rows
        ]
        table_print(["idx", "item", "category", "kind", "atk", "hit", "def", "money1"], out, right={0, 4, 5, 6, 7})
    elif t.name == "renwu":
        out = [
            [
                str(r.meta.get("num", "")),
                r.name,
                f"{r.field('attack_min').get(image)}-{r.field('attack_max').get(image)}",
                f"{r.field('defense_min').get(image)}-{r.field('defense_max').get(image)}",
                f"{r.field('hp_min').get(image)}-{r.field('hp_max').get(image)}",
                f"{r.field('mp_min').get(image)}-{r.field('mp_max').get(image)}",
                fmt(r.field("spell_tree"), r.field("spell_tree").get(image), t.name),
            ]
            for r in rows
        ]
        table_print(["num", "name", "atk", "def", "hp", "mp", "spell tree"], out, right={0})
    elif t.name == "huowu":
        out = []
        for r in rows:
            def slots(prefix):
                vals = [f.get(image) for f in r.fields if f.name.startswith(prefix)]
                return ", ".join(DB.item_name(v) for v in vals if v >= 0) or "—"
            out.append([str(r.meta.get("id", "")), r.name, slots("weapon_"), slots("item_"), slots("secret_")])
        table_print(["id", "shop", "weapons", "items", "secret"], out, right={0})
    elif t.name == "dengchang":
        out = [
            [
                str(r.meta.get("inde", "")),
                r.name,
                str(r.field("level").get(image)),
                str(r.field("hp").get(image)),
                str(r.field("mp").get(image)),
                str(r.field("move").get(image)),
            ]
            for r in rows
        ]
        table_print(["char#", "name", "lv", "hp", "mp", "mv"], out, right={0, 2, 3, 4, 5})
    elif t.name == "mofashuxing":
        out = [
            [
                str(r.meta.get("inde", "")),
                r.name,
                str(r.field("power").get(image)),
                str(r.field("hit").get(image)),
                str(r.field("range").get(image)),
                str(r.field("area").get(image)),
                str(r.field("mp_cost").get(image)),
            ]
            for r in rows
        ]
        table_print(["#", "spell", "power", "hit", "range", "area", "mp"], out, right={0, 2, 3, 4, 5, 6})
    elif t.name == "mofaxulie":
        out = []
        for r in rows:
            seq = []
            for i in range(1, 7):
                lv = r.field(f"learn_level_{i}").get(image)
                sk = r.field(f"spell_{i}").get(image)
                if lv >= 0 and sk >= 0:
                    seq.append(f"{DB.spell_name(sk)}@{lv}")
            out.append([str(r.meta.get("num", "")), r.name, ", ".join(seq) or "—"])
        table_print(["seq#", "name", "learns"], out, right={0})
    elif t.name == "diren":
        out = [
            [
                str(r.meta.get("inde", "")),
                r.name,
                str(r.field("hp").get(image)),
                str(r.field("mp").get(image)),
                str(r.field("attack").get(image)),
                str(r.field("defense").get(image)),
                str(r.field("evade").get(image)),
                str(r.field("move").get(image)),
            ]
            for r in rows
        ]
        table_print(["#", "enemy", "hp", "mp", "atk", "def", "ev", "mv"], out, right={0, 2, 3, 4, 5, 6, 7})
    else:
        table_print(["name"], [[r.name] for r in rows])

    changed = [r for r in rows if r.changed(image)]
    if changed and not args.changed:
        print(f"\n({len(changed)} of {len(rows)} shown rows differ from the game's defaults)")


def cmd_show(args, image: Fd2Image):
    t = DB[args.table]
    r = t.find(args.selector)
    print(f"{t.label}")
    print(f"  {r.label}" + (f"   {r.meta.get('info', '')}" if r.meta.get("info") else ""))
    print()
    rows = []
    for f in r.fields:
        v = f.get(image)
        mark = "" if v == f.default else " *"
        lo, hi = f.limit
        rows.append([f.name, fmt(f, v, t.name), str(f.default), f"{lo}..{hi}", f"0x{f.addr:X}"])
    table_print(["field", "value", "default", "range", "offset"], rows, right={1, 2, 3, 4})
    if any(f.get(image) != f.default for f in r.fields):
        print("\n  * differs from the original value")


def parse_assignments(items: list[str]) -> list[tuple[str, int]]:
    out = []
    for item in items:
        if "=" not in item:
            raise SystemExit(f"expected FIELD=VALUE, got {item!r}")
        k, v = item.split("=", 1)
        try:
            out.append((k.strip(), int(v.strip(), 0)))
        except ValueError:
            raise SystemExit(f"bad number {v!r} in {item!r}") from None
    return out


def cmd_set(args, image: Fd2Image):
    t = DB[args.table]
    assigns = parse_assignments(args.assignments)
    if args.all:
        targets = t.rows
        if args.where:
            conds = parse_assignments(args.where)
            targets = [r for r in t.rows if all(r.field(k).get(image) == v for k, v in conds)]
        if not targets:
            print("no rows matched --where")
            return
    else:
        if not args.selector:
            raise SystemExit("set: give a row name/selector, or --all")
        targets = [t.find(args.selector)]

    for r in targets:
        for k, v in assigns:
            f = r.field(k)
            lo, hi = f.limit
            if not lo <= v <= hi:
                raise SystemExit(f"{r.name}/{f.name}: {v} out of range ({lo}..{hi})")
            old = f.get(image)
            f.set(image, v)
            print(f"  {r.name:<16} {f.name:<16} {old:>5} -> {v:<5} (offset 0x{f.addr:X})")

    if args.dry_run:
        image.data[:] = image._orig
        print("\n(dry run — nothing written)")
        return
    _finish(image, args)


def cmd_restore(args, image: Fd2Image):
    t = DB[args.table]
    targets = t.rows if args.all else [t.find(s) for s in args.selectors]
    if not targets:
        raise SystemExit("restore: give row name(s) or --all")
    n = 0
    for r in targets:
        for f in r.fields:
            if f.get(image) != f.default:
                f.set(image, f.default)
                n += 1
    if not n:
        print("already at default values — nothing to restore")
        image.data[:] = image._orig
        return
    print(f"restored {n} field(s) to the game's defaults")
    _finish(image, args)


def cmd_patches(args, image: Fd2Image):
    rows = []
    for p in DB.patches:
        applied = all(image.read(w["addr"]) == w["new"] for w in p["writes"])
        pristine = all(image.read(w["addr"]) == w["old"] for w in p["writes"])
        state = "applied" if applied else ("available" if pristine else "mixed")
        rows.append([str(p["id"]), p["name"], f"{len(p['writes'])} byte(s)", state])
    table_print(["#", "patch", "size", "state"], rows, right={0, 2})
    print("\napply with: fd2edit apply <#>      revert with: fd2edit apply <#> --revert")
    print("           fd2edit apply all")


def cmd_apply(args, image: Fd2Image):
    ids = args.ids
    if not ids:
        raise SystemExit("apply: give patch number(s) or 'all'")
    patches = DB.patches if ids == ["all"] or "all" in ids else [DB.patch(i) for i in ids]
    failures = []
    for p in patches:
        ok = True
        for w in p["writes"]:
            if args.revert:
                ok &= image.patch(w["addr"], w["new"], w["old"])
            else:
                ok &= image.patch(w["addr"], w["old"], w["new"])
            if not ok:
                failures.append((p, w))
                break
        state = "reverted" if args.revert else "applied"
        print(f"  [{p['id']:>2}] {p['name']:<40} {'OK' if ok else 'SKIPPED (bytes not as expected)'} {state if ok else ''}")
    if failures:
        print("\nSome patches did not match the current file — that usually means the patch")
        print("is already in the other state, or the executable is a different version.")
    _finish(image, args)


def cmd_verify(args, image: Fd2Image):
    print(f"file    {image.path}")
    print(f"size    {len(image)} bytes" + ("  ⚠ unexpected size" if image.size_warning() else "  ✓"))
    print(f"md5     {image.md5}  ({image.version_hint()})")
    print()
    applied = [p for p in DB.patches if all(image.read(w["addr"]) == w["new"] for w in p["writes"])]
    if applied:
        print("code patches applied:")
        for p in applied:
            print(f"  [{p['id']:>2}] {p['name']}")
    else:
        print("code patches applied: none")

    print()
    total = 0
    for name, t in DB.tables.items():
        drift = [(r, r.changed(image)) for r in t.rows if r.changed(image)]
        if not drift:
            continue
        print(f"{t.label}:")
        for r, ch in drift:
            print(f"  {r.name}: " + ", ".join(f"{f.name}={v} (was {f.default})" for f, v in ch))
            total += len(ch)
    if not total:
        print("data values: all still at the game's defaults")

    warn = image.size_warning()
    if warn:
        print(f"\n⚠ {warn}")


def cmd_export(args, image: Fd2Image):
    out = {}
    for name, t in DB.tables.items():
        rows = {}
        for r in t.rows:
            vals = {f.name: f.get(image) for f in r.fields}
            if vals != {f.name: f.default for f in r.fields}:
                rows[r.name] = vals
        if rows:
            out[name] = rows
    patches = [p["id"] for p in DB.patches if all(image.read(w["addr"]) == w["new"] for w in p["writes"])]
    doc = {"exe_md5": image.md5, "tables": out, "patches": patches}
    with open(args.path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print(f"exported {sum(len(v) for v in out.values())} modified row(s) + {len(patches)} patch(es) -> {args.path}")


def cmd_import(args, image: Fd2Image):
    with open(args.path, encoding="utf-8") as f:
        doc = json.load(f)
    n = 0
    for tname, rows in doc.get("tables", {}).items():
        t = DB[tname]
        for rname, vals in rows.items():
            r = t.find(rname)
            for fname, v in vals.items():
                r.field(fname).set(image, int(v))
                n += 1
    for pid in doc.get("patches", []):
        p = DB.patch(pid)
        for w in p["writes"]:
            image.patch(w["addr"], w["old"], w["new"])
    print(f"imported {n} field value(s) and {len(doc.get('patches', []))} patch(es)")
    _finish(image, args)


def cmd_diff(args, image: Fd2Image):
    if not args.against:
        baks = [p for p in (image.path + ".bak",) if os.path.exists(p)]
        if not baks:
            raise SystemExit("no reference file; pass --against PATH")
        ref = Fd2Image(baks[0])
    else:
        ref = Fd2Image(args.against)
    diffs = image.diffs(ref)
    if not diffs:
        print("files are byte-identical")
        return
    print(f"{len(diffs)} byte(s) differ from {ref.path}\n")
    for a, new, old in diffs[: args.limit]:
        print(f"  0x{a:06X}  {old:02x} -> {new:02x}")

    known = 0
    for p in DB.patches:
        for w in p["writes"]:
            if image.read(w["addr"]) == w["new"] and ref.read(w["addr"]) == w["old"]:
                known += 1
    if known:
        print(f"\n({known} of these bytes are explained by built-in code patches)")


def cmd_gui(args, image: Fd2Image):
    from .web import serve

    serve(image, host=args.host, port=args.port, open_browser=not args.no_browser)


def _finish(image: Fd2Image, args):
    if image.is_pristine():
        print("\nnothing changed")
        return
    out = getattr(args, "out", None)
    if out:
        target = image.save(out, backup=False)
        print(f"\nwrote {target}")
    else:
        target = image.save(image.path, backup=not getattr(args, "no_backup", False))
        print(f"\nsaved {target}  (backup: {target}.bak)" if not getattr(args, "no_backup", False) else f"\nsaved {target}")


# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="fd2edit",
        description="Edit FD2.EXE (炎龙骑士团2 / Flame Dragon Knights 2) on Linux or macOS.",
        epilog="Every command reads and writes the DOS executable directly. "
        "A .bak copy is made before the first in-place save.",
    )
    p.add_argument("--exe", help="path to FD2.EXE (default: auto-detect)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("tables", help="list the editable data tables").set_defaults(fn=cmd_tables)

    s = sub.add_parser("list", help="list rows of a table")
    s.add_argument("table")
    s.add_argument("-s", "--search", help="only rows whose name contains this")
    s.add_argument("--changed", action="store_true", help="only rows that differ from defaults")
    s.set_defaults(fn=cmd_list)

    s = sub.add_parser("show", help="show every field of one row")
    s.add_argument("table")
    s.add_argument("selector", help="row name, #index, or numeric id")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("set", help="change field values")
    s.add_argument("table")
    s.add_argument("selector", nargs="?", help="row name, #index or numeric id")
    s.add_argument("assignments", nargs="+", metavar="FIELD=VALUE")
    s.add_argument("--all", action="store_true", help="apply to every row")
    s.add_argument("--where", nargs="+", metavar="FIELD=VALUE", help="with --all, only matching rows")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--out", help="write the result to a new file")
    s.add_argument("--no-backup", action="store_true")
    s.set_defaults(fn=cmd_set)

    s = sub.add_parser("restore", help="restore original values from the game")
    s.add_argument("table")
    s.add_argument("selectors", nargs="*")
    s.add_argument("--all", action="store_true")
    s.add_argument("--out")
    s.add_argument("--no-backup", action="store_true")
    s.set_defaults(fn=cmd_restore)

    s = sub.add_parser("patches", help="list built-in code patches (cheats)")
    s.set_defaults(fn=cmd_patches)

    s = sub.add_parser("apply", help="apply or revert built-in code patches")
    s.add_argument("ids", nargs="*", help="patch number(s), or 'all'")
    s.add_argument("--revert", action="store_true")
    s.add_argument("--out")
    s.add_argument("--no-backup", action="store_true")
    s.set_defaults(fn=cmd_apply)

    s = sub.add_parser("verify", help="report what is modified in the executable")
    s.set_defaults(fn=cmd_verify)

    s = sub.add_parser("export", help="dump your modifications to a small JSON file")
    s.add_argument("path")
    s.set_defaults(fn=cmd_export)

    s = sub.add_parser("import", help="apply modifications from a JSON file")
    s.add_argument("path")
    s.add_argument("--out")
    s.add_argument("--no-backup", action="store_true")
    s.set_defaults(fn=cmd_import)

    s = sub.add_parser("diff", help="show byte changes vs a reference executable")
    s.add_argument("--against", help="reference FD2.EXE (default: FD2.EXE.bak)")
    s.add_argument("--limit", type=int, default=60)
    s.set_defaults(fn=cmd_diff)

    s = sub.add_parser("gui", aliases=["serve"], help="open the local web editor")
    s.add_argument("--host", default="127.0.0.1", help="bind address (0.0.0.0 to allow other devices)")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true", help="do not auto-open a browser")
    s.set_defaults(fn=cmd_gui)

    # allow --exe both before and after the subcommand
    seen = set()
    for sp in sub.choices.values():
        if id(sp) in seen:
            continue
        seen.add(id(sp))
        sp.add_argument("--exe", default=argparse.SUPPRESS, help="path to FD2.EXE (default: auto-detect)")

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        image = Fd2Image(locate_exe(args.exe))
    except (FileNotFoundError, LookupError) as e:
        raise SystemExit(str(e)) from None
    if image.size_warning() and args.cmd not in ("diff",):
        print(f"warning: {image.size_warning()}", file=sys.stderr)
    args.fn(args, image)


if __name__ == "__main__":
    main()
