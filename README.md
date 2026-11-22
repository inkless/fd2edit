# fd2edit

A cross-platform (Linux / macOS / Windows) editor for **`FD2.EXE`**, the executable of
the 1995 DOS strategy-RPG **炎龙骑士团2：黄金城之谜** (Flame Dragon Knights 2).

It is a from-scratch replacement for the original Chinese Windows tool
`fd2edit.exe` (VB6 + Access database, Windows-only, needs Jet/OLEDB and about a
dozen DLLs/OCXs). This version is **pure Python, standard library only** — no
runtime to install, no Windows, no database engine.

```
$ fd2edit gui
fd2edit GUI  →  http://127.0.0.1:8765/
editing      →  /home/you/dosgames/fd/fd2/FD2.EXE
```

![fd2edit GUI](docs/screenshot.png)

---

## Why it's a faithful port

The original tool was not a special program: it was a **spreadsheet over byte
offsets**. Its Access database (`fd2dat.mdb`) listed, for every editable value,
the file offset and the default value. This project converts that database into
`fd2edit/data/fd2dat.json` and re-implements the editor on top of it.

Every one of the **6,035 field defaults** in the bundled data was verified
byte-for-byte against a pristine `FD2.EXE`, and all **19 built-in code patches**
were verified to match the original bytes exactly. `tools/build_data.py` repeats
that verification on every rebuild, so a wrong offset can never silently ship.

| Original tool | This project |
|---|---|
| `fd2edit.exe` (VB6 GUI) | `fd2edit gui` (browser UI) + `fd2edit` CLI |
| `fd2dat.mdb` (Access) | `fd2edit/data/fd2dat.json` |
| `msvbvm60.dll`, `MSCOMCTL.OCX`, `MSADO25.TLB`, … | *nothing* |
| `set.ini` with `F:\Something Interesting\…` | `--exe PATH` or `$FD2_EXE` |
| Windows only | Linux, macOS, Windows, DOSBox host — anywhere Python runs |

## Install

```bash
cd fd2edit
python3 -m venv .venv && . .venv/bin/activate   # optional
pip install -e .
```

Or run it straight from the checkout without installing:

```bash
PYTHONPATH=. python3 -m fd2edit gui
```

Python 3.9+ is the only requirement.

## Point it at your game

The tool auto-detects `FD2.EXE` in the current directory, then in a few common
locations. Otherwise:

```bash
fd2edit --exe ~/dosgames/fd/fd2/FD2.EXE gui
export FD2_EXE=~/dosgames/fd/fd2/FD2.EXE     # or set it once
```

A `.bak` copy is written next to the executable the first time you save.

## GUI

```bash
fd2edit gui                 # opens http://127.0.0.1:8765/
fd2edit gui --port 9000 --no-browser
fd2edit gui --host 0.0.0.0  # open it from a tablet on the same network
```

* sidebar with the seven data tables, live counts of modified rows
* searchable lists; click a row to edit every field of it
* each field shows its original value, valid range and file offset
* per-field and per-row **Restore default**
* **Code patches** tab with on/off toggles for all 19 cheats
* **Verify / summary** tab: everything you changed, and nothing else
* nothing is written until you press **Save to FD2.EXE**

## CLI

```bash
fd2edit tables                       # what can be edited
fd2edit list itemx -s 剑             # search rows
fd2edit show itemx 短剑              # every field, value, default, offset
fd2edit set itemx 短剑 attack=200    # edit one value
fd2edit set renwu 索尔 hp_min=20 hp_max=30
fd2edit set diren --all hp=100 --where class=1     # bulk edit
fd2edit patches                      # list the 19 code patches
fd2edit apply 16 17                  # raise the level caps
fd2edit apply all
fd2edit apply 16 --revert
fd2edit restore itemx 短剑           # this row back to the game's values
fd2edit restore renwu --all
fd2edit verify                       # what is modified right now
fd2edit export my-tweaks.json        # save your setup
fd2edit import my-tweaks.json        # apply it to another copy
fd2edit diff                         # byte diff against FD2.EXE.bak
```

`set` accepts `--dry-run`, `--out FILE` (edit a copy instead of in place) and
`--no-backup`. Values are decimal or `0x` hex, and may be negative where the
game stores signed bytes (e.g. `-1` = "none").

## What you can edit

| table | contents |
|---|---|
| `renwu` | character stat growth ranges + spell tree |
| `itemx` | all 215 weapons / armour / consumables |
| `mofashuxing` | 36 spells: power, hit, range, area, MP |
| `mofaxulie` | 20 spell progressions (which spell at which level) |
| `diren` | 68 enemy / NPC stat blocks |
| `huowu` | 23 shops, per chapter, including secret stock |
| `dengchang` | stats a character has when they first join |

Plus **19 code patches** carried over verbatim from the original tool, e.g.
faster walking and text, skip turn-transition animation, unlimited chests,
raise the level cap from 40 to 99 (200 for mecha), "罗德曼 100% joins",
"MP-free casting", and several turn-order/action-count tricks.

## Safety

* Saving always writes a `FD2.EXE.bak` first (once — it never overwrites an
  existing backup).
* `fd2edit verify` lists every changed byte, and `fd2edit diff` shows the raw
  byte diff, so you can always see exactly what was done.
* `fd2edit restore` reverts data; `fd2edit apply N --revert` reverts a patch.
* The tool refuses out-of-range values instead of writing truncated bytes.

## Game versions

Two different `FD2.EXE` builds are in circulation (1995 original, 2004 repack,
both 509,158 bytes). They share the same data layout, and this tool handles
both. The editor also checks the file size and warns before touching anything
unexpected.

## Rebuilding the data

If you ever need to regenerate `fd2edit/data/fd2dat.json` from the original
Windows assets (requires `mdbtools`, available in every distro repo):

```bash
sudo apt install mdbtools
python3 tools/build_data.py \
    --mdb /path/to/fd2dat.mdb \
    --exe /path/to/pristine/FD2.EXE
```

The build aborts if any derived offset does not reproduce the game's original
values.

## Tests

```bash
pip install pytest
pytest -q
```

The suite re-reads all field defaults and patch bytes out of a pristine
`FD2.EXE` (skipped automatically if you don't have one).

## Legal

This repository contains **no game assets**. `fd2dat.json` is metadata derived
from the original editor (offsets and default numbers only). You need your own
copy of the game to use it. Flame Dragon Knights 2 and its data files remain the
property of their respective rights holders.
