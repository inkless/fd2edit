# fd2edit

A cross-platform (Linux / macOS / Windows) editor for **`FD2.EXE`**, the
executable of the 1995 DOS strategy-RPG **炎龙骑士团2：黄金城之谜** (Flame Dragon
Knights 2).

It is a from-scratch replacement for the original Chinese Windows tool
`fd2edit.exe` (VB6 + Access, Windows-only, needs Jet/OLEDB and about a dozen
DLLs/OCXs). This version is **pure Python, standard library only** — no runtime
dependencies, no Windows, no database engine.

![fd2edit GUI](docs/screenshot.png)

## Quick start

You need Python 3.9+, [uv](https://docs.astral.sh/uv/), and your own copy of
`FD2.EXE` (none is bundled).

```bash
cd fd2edit
uv sync        # create .venv and install fd2edit + pytest
uv run fd2edit --exe ~/dosgames/fd/fd2/FD2.EXE gui
```

The GUI prints its URL and opens `http://127.0.0.1:8765/`. Nothing is written
to `FD2.EXE` until you press **Save to FD2.EXE** in the browser.

The command examples use `uv run fd2edit …`, which runs the checkout's
environment without activating it. If you'd rather type just `fd2edit`:

```bash
source .venv/bin/activate   # then plain `fd2edit …` works
uv tool install .           # …or install a global `fd2edit` command
```

Prefer pip? It is a standard PEP 621 package:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
fd2edit --exe /path/to/FD2.EXE gui
```

To run without installing at all: `PYTHONPATH=. python3 -m fd2edit gui`.

## Point it at your game

Pass `--exe` (before or after the subcommand):

```bash
uv run fd2edit --exe ~/dosgames/fd/fd2/FD2.EXE gui
uv run fd2edit gui --exe ~/dosgames/fd/fd2/FD2.EXE
```

Or set it once per shell (on Windows: `set FD2_EXE=C:\path\to\FD2.EXE`):

```bash
export FD2_EXE=~/dosgames/fd/fd2/FD2.EXE
uv run fd2edit gui
```

Without either, it looks in the current directory and a couple of common
install locations. A `.bak` copy is written next to the executable before the
first in-place save.

## GUI

```bash
uv run fd2edit gui                 # http://127.0.0.1:8765/
uv run fd2edit gui --port 9000 --no-browser
uv run fd2edit gui --host 0.0.0.0  # reachable from a tablet on the same network
```

* sidebar with the seven data tables and live counts of modified rows
* searchable lists; click a row to edit all of its fields
* each field shows its default, valid range, file offset, and current meaning
* spell, item and spell-tree fields are name pickers — no ID lookups in another tab
* per-field and per-row **Restore default**
* **Code patches** tab with on/off toggles for all 20 patches
* **Verify / summary** tab: exactly what you changed, and nothing else

## CLI

```bash
uv run fd2edit tables                       # what can be edited
uv run fd2edit list itemx -s 剑             # search rows
uv run fd2edit show itemx 短剑              # every field, value, default, offset
uv run fd2edit set itemx 短剑 attack=200    # edit one value
uv run fd2edit set renwu 索尔 hp_min=20 hp_max=30
uv run fd2edit set diren --all hp=100 --where class=1   # bulk edit
uv run fd2edit patches                      # list the 20 code patches
uv run fd2edit apply 16 17                  # raise the level caps
uv run fd2edit apply all
uv run fd2edit apply 19 --revert            # normal (non-max) stat growth
uv run fd2edit restore itemx 短剑           # this row back to the game's values
uv run fd2edit restore renwu --all
uv run fd2edit verify                       # what is modified right now
uv run fd2edit export my-tweaks.json        # save your setup
uv run fd2edit import my-tweaks.json        # apply it to another copy
uv run fd2edit diff                         # byte diff against FD2.EXE.bak
```

`set` accepts `--dry-run`, `--out FILE` (edit a copy instead of in place) and
`--no-backup`. Values are decimal or `0x` hex, and may be negative where the
game stores signed bytes (e.g. `-1` = "none"). Use `uv run fd2edit --help`, or
`uv run fd2edit <command> --help`, for details.

## What you can edit

| table | contents |
|---|---|
| `renwu` | 63 characters: stat growth ranges + spell tree |
| `itemx` | all 215 weapons / armour / consumables |
| `mofashuxing` | 36 spells: power, hit, range, area, MP |
| `mofaxulie` | 20 spell progressions (which spell at which level) |
| `diren` | 68 enemy / NPC stat blocks |
| `huowu` | 23 shops, per chapter, including secret stock |
| `dengchang` | stats a character has when they first join |

Plus **20 code patches** — the original tool's 19, plus a toggle for the
fd2max "max growth" hack — e.g. faster walking and text, skip the
turn-transition animation, unlimited chests, raise the level cap from 40 to 99
(200 for mecha), "罗德曼 100% joins", "MP-free casting", and several
turn-order/action-count tricks.

## Safety

* The first in-place save writes `FD2.EXE.bak` (and never overwrites an
  existing backup).
* `verify` lists every changed value and applied patch; `diff` shows the raw
  byte diff against the backup.
* `restore` reverts data; `apply N --revert` reverts a patch.
* Out-of-range values are refused instead of being silently truncated.
* Unexpected executable sizes are flagged before anything is written.

## Game versions

Two 509,158-byte `FD2.EXE` builds are in circulation: the 1995 original and a
2004 repack. They share the same data layout and this tool handles both.

The repack is not vanilla: it ships the fd2max "max growth" hack (every
level-up rolls the maximum) and a slightly different 罗德曼 join value. Patch
**#19** toggles that growth hack off and on, so a repack-based executable can
be returned to normal random growth.

## Development

Regenerate `fd2edit/data/fd2dat.json` from the original Windows assets (needs
`mdbtools`, available in every distro repo):

```bash
sudo apt install mdbtools
uv run python tools/build_data.py \
    --mdb /path/to/fd2dat.mdb \
    --exe /path/to/pristine/FD2.EXE
```

The build aborts if any derived offset does not reproduce the game's original
values. Every one of the **6,035 field defaults** and all **20 patches** is
verified byte-for-byte against a pristine executable on each rebuild, so a bad
offset cannot silently ship.

Run the tests:

```bash
uv run pytest -q
```

The suite re-reads all field defaults and patch bytes from a pristine
`FD2.EXE`; those tests skip automatically if you don't have one.

## Legal

This repository contains **no game assets**. `fd2dat.json` is metadata derived
from the original editor (offsets and default numbers only). You need your own
copy of the game to use it. Flame Dragon Knights 2 and its data files remain the
property of their respective rights holders.
