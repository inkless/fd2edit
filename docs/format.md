# FD2.EXE data format

Notes from reverse engineering the file with `fd2dat.mdb` as the legend.
All values are little-endian. `0x…` offsets are **file offsets** into
`FD2.EXE` (509,158 bytes, DOS4GW/LE executable, MD5 `33464c81…` or `a6e341a8…`).

The executable is a DOS4GW-bound PMODE program: a small DOS stub/extender
followed by the 32-bit LE image. All game data lives in the file at fixed
offsets, so it can be patched in place without touching the extender.

## Record layouts

### `renwu` — character growth (63 records × 11 bytes, base `0x7B0B5`)

| off | type | field |
|----:|------|-------|
| 0 | u8 | attack min |
| 1 | u8 | attack max |
| 2 | u8 | defense min |
| 3 | u8 | defense max |
| 4 | u8 | evade min |
| 5 | u8 | evade max |
| 6 | u8 | hp min |
| 7 | u8 | hp max |
| 8 | u8 | mp min |
| 9 | u8 | mp max |
| 10 | s8 | spell tree index (`-1` = none) |

Growth is rolled between `min` and `max` on level-up.

### `itemx` — items (215 records × 23 bytes, base `0x792C1`)

| off | type | field |
|----:|------|-------|
| 0 | u8 | type |
| 1 | u16 | attack (AP) |
| 3 | u16 | hit |
| 5 | u16 | defense (DP) |
| 7 | u16 | evade |
| 9 | u8 | `ts` |
| 10 | u8 | `jl` |
| 11 | u8 | `min` |
| 12 | u8 | `max` |
| 13 | u8 | subtype |
| 14 | u16 | `nob` |
| 16 | u8 | `fw` |
| 17 | u8 | `dx` |
| 18 | u8 | `qy` |
| 19 | s8 | `money1` |
| 20 | s8 | `money2` |
| 21 | u8 | (unused) |
| 22 | u8 | `unk22` |

Fields named after the original database column are ones whose exact meaning
could not be proven from the data alone; they are exposed rather than guessed.

Item **ids are positional**: record *i* is item *i*. Inventory and shop slots
store that id, with `0xFF` (`-1`) meaning "empty".

### `mofashuxing` — spells (36 records × 7 bytes, base `0x7AA11`)

| off | type | field |
|----:|------|-------|
| 0 | u16 | power |
| 2 | u8 | hit |
| 3 | u8 | range |
| 4 | u8 | area |
| 5 | u8 | mp cost |
| 6 | u8 | (unused) |

Spell id 31 exists in the table but is unused by the game (the original editor
skips it).

### `mofaxulie` — spell progressions (20 records × 12 bytes, base `0x7B6C7`)

Six `(level, spell)` pairs: `level` at offsets 0,2,4,6,8,10 and `spell` at
1,3,5,7,9,11. Both are `s8`; `-1` terminates the list.

### `diren` — enemies (68 records × 10 bytes, base `0x7AB0D`)

| off | type | field |
|----:|------|-------|
| 0 | u8 | class |
| 1 | u8 | sprite |
| 2 | u16 | hp |
| 4 | s8 | mp |
| 5 | u8 | attack |
| 6 | u8 | defense |
| 7 | u8 | evade |
| 8 | u8 | move |
| 9 | u8 | `unk9` |

The first entries are friendly NPC soldiers, not enemies.

### `huowu` — shops (23 records, base `0x7B474` for chapter 2)

Each shop is 28 consecutive `s8` bytes: 12 weapon slots, 8 item slots, 8
"secret" slots. `-1` = empty. The table is per chapter, so each record has its
own address rather than a fixed stride.

### `dengchang` — first appearance (32 records)

Unlike the others this table has **no fixed stride**: every field of every
character has its own recorded address, because the join-time stat blocks are
scattered through the code/data. Each field is a single byte except `hp` and
`mp`, which are 16-bit.

The original database also carries a second and third address set
(`addr*_2`, `addr*_3`) for other game revisions. Only the first set matches the
two widely distributed executables, so only that set is used here.

## Code patches

The 19 entries in `qita` are literal byte edits of machine code: each is a list
of `(offset, original byte, patched byte)`. Examples: replacing a conditional
jump with `0x90` (NOP) or `0xEB` (short jump), or widening a level-cap
comparison (`0x28` = 40 → `0x63` = 99).

Applying a patch is only done when the current byte still equals the original,
so patches can never be applied twice or to a file edited by something else.

## The `addr2` column

Every record in the original database also has an `addr2`, always exactly
152,084 bytes lower than `addr1` (one diren row differs by 36). That is the
**linear address of the same byte in the loaded program image** — the LE object
table permutes segments, so memory order is not file order. Because this tool
patches the file, it uses `addr1` only.
