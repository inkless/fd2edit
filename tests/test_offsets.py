"""Regression tests: the data file must keep matching the real game binary.

The important test is `test_defaults_match_pristine_exe`. It re-reads every one
of the ~6000 field defaults out of a pristine FD2.EXE and compares them to the
bundled JSON. If an offset, width or signedness is ever wrong, it fails.
"""

from __future__ import annotations

import os
import shutil
import tempfile

import pytest

from fd2edit.image import KNOWN_CLEAN, Fd2Image, locate_exe
from fd2edit.model import DB, load_db


def pristine_exe() -> str | None:
    for candidate in (
        os.environ.get("FD2_EXE"),
        os.path.expanduser("~/dosgames/fd/fd2edit/FD2.EXE"),
        os.path.expanduser("~/dosgames/fd/fd2/FD2.EXE"),
        "./FD2.EXE",
    ):
        if candidate and os.path.isfile(candidate):
            with open(candidate, "rb") as f:
                import hashlib

                if hashlib.md5(f.read()).hexdigest() in KNOWN_CLEAN:
                    return candidate
    return None


EXE = pristine_exe()
needs_exe = pytest.mark.skipif(EXE is None, reason="no pristine FD2.EXE available")


# -- data file ---------------------------------------------------------------


def test_all_tables_present():
    assert set(DB.tables) == {
        "renwu",
        "itemx",
        "mofashuxing",
        "mofaxulie",
        "diren",
        "huowu",
        "dengchang",
    }


def test_table_sizes():
    counts = {k: len(t.rows) for k, t in DB.tables.items()}
    assert counts == {
        "renwu": 63,
        "itemx": 215,
        "mofashuxing": 36,
        "mofaxulie": 20,
        "diren": 68,
        "huowu": 23,
        "dengchang": 32,
    }


def test_patches_complete():
    assert len(DB.patches) == 20
    for p in DB.patches:
        assert p["writes"], p
        for w in p["writes"]:
            assert 0 <= w["old"] <= 255 and 0 <= w["new"] <= 255


def test_max_growth_patch_is_the_fd2max_hack():
    """JZ -> JMP in the min/max stat-roll helper: every level-up gets max stats."""
    p = DB.patch(19)
    assert p["writes"] == [{"addr": 0x4455C, "old": 0x74, "new": 0xEB}]


def test_every_field_has_sane_layout():
    for name, table in DB.tables.items():
        for row in table.rows:
            seen = set()
            for f in row.fields:
                assert f.width in (1, 2), (name, row.name, f.name)
                assert f.addr > 0
                assert (f.name) not in seen, f"duplicate field {f.name} in {name}/{row.name}"
                seen.add(f.name)
                lo, hi = f.limit
                assert lo <= f.default <= hi, (name, row.name, f.name, f.default)


def test_item_ids_are_contiguous():
    """itemx records are 23 bytes apart and ordered by id, so ids are positional."""
    rows = DB["itemx"].rows
    for prev, cur in zip(rows, rows[1:]):
        assert cur.base - prev.base == 23
    ids = [r.meta["inde"] for r in rows]
    assert ids == list(range(len(rows)))


def test_enemy_records_are_contiguous():
    rows = DB["diren"].rows
    for prev, cur in zip(rows, rows[1:]):
        assert cur.base - prev.base == 10


def test_name_lookups():
    assert DB.item_name(0) == "短剑"
    assert DB.item_name(-1) == "—"
    assert DB.item_name(255) == "—"
    # shop slots are signed bytes: -128 is item 128, not "empty"
    assert DB.item_name(-128) == DB.item_name(128)
    assert DB.item_name(-128) != "—"
    assert len(DB.item_names()) == 215
    assert DB.spell_name(0) == "火炎术"


# -- binary ------------------------------------------------------------------


@needs_exe
def test_defaults_match_pristine_exe():
    img = Fd2Image(EXE)
    checked = 0
    bad = []
    for name, table in DB.tables.items():
        for row in table.rows:
            for f in row.fields:
                checked += 1
                actual = f.get(img)
                if actual != f.default:
                    bad.append(f"{name}/{row.name}/{f.name}: exe={actual} json={f.default} @0x{f.addr:X}")
    assert checked > 6000
    assert not bad, "\n".join(bad[:20])


@needs_exe
def test_patch_old_bytes_match_pristine_exe():
    img = Fd2Image(EXE)
    for p in DB.patches:
        for w in p["writes"]:
            assert img.read(w["addr"]) == w["old"], f"patch #{p['id']} @0x{w['addr']:X}"


def test_read_write_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "FD2.EXE")
        src = EXE or locate_exe()
        shutil.copy(src, path)
        img = Fd2Image(path)
        field = DB["renwu"].rows[0].field("attack_max")
        before = field.get(img)
        field.set(img, before + 1)
        assert field.get(img) == before + 1
        img.save(path, backup=False)
        again = Fd2Image(path)
        assert field.get(again) == before + 1
        field.set(again, before)
        again.save(path, backup=False)
        assert Fd2Image(path).data == Fd2Image(src).data


@needs_exe
def test_signed_field_encoding():
    """-1 must really be stored as 0xFF."""
    img = Fd2Image(EXE)
    f = DB["renwu"].rows[0].field("spell_tree")
    assert f.default == -1
    assert img.data[f.addr] == 0xFF


def test_no_negative_unsigned_defaults():
    for name, table in DB.tables.items():
        for row in table.rows:
            for f in row.fields:
                if not f.signed:
                    assert f.default >= 0, (name, row.name, f.name)


def test_cli_parser_builds():
    from fd2edit.cli import build_parser

    p = build_parser()
    a = p.parse_args(["--exe", "/x/FD2.EXE", "list", "itemx"])
    assert a.exe == "/x/FD2.EXE" and a.cmd == "list"
