"""Reading and writing the FD2.EXE image byte-by-byte."""

from __future__ import annotations

import hashlib
import os
import shutil
from typing import Iterable, Optional

# MD5 of the two known-clean, unmodified game executables. Only used to warn,
# never to refuse: the point of this tool is that the file *will* change.
KNOWN_CLEAN = {
    "33464c81e6a364fd0660141139aa8e6e": "v1.0 (1995-07-07, original release)",
    "a6e341a8decc6ebf7f4872076d9cf161": "v? (2004-10-23 repack)",
}

EXPECTED_SIZE = 509158

SEARCH_NAMES = ("FD2.EXE", "fd2.exe", "FD2_BACKUP.EXE", "FD2_bak.EXE")


class ExeNotFound(LookupError):
    pass


def locate_exe(explicit: Optional[str] = None) -> str:
    """Find FD2.EXE: explicit path, $FD2_EXE, cwd, or a few usual spots."""
    candidates = []
    if explicit:
        candidates.append(explicit)
    env = os.environ.get("FD2_EXE")
    if env:
        candidates.append(env)
    here = os.getcwd()
    for name in ("FD2.EXE", "fd2.exe"):
        candidates.append(os.path.join(here, name))
    for base in (
        os.path.expanduser("~/dosgames/fd/fd2"),
        os.path.expanduser("~/dosgames/fd/fd2edit"),
    ):
        candidates.append(os.path.join(base, "FD2.EXE"))

    for c in candidates:
        c = os.path.abspath(os.path.expanduser(c))
        if os.path.isfile(c):
            return c

    raise ExeNotFound(
        "could not find FD2.EXE — pass --exe /path/to/FD2.EXE "
        "(tried: " + ", ".join(dict.fromkeys(candidates)) + ")"
    )


class Fd2Image:
    """A mutable in-memory copy of FD2.EXE with typed field access."""

    def __init__(self, path: str):
        self.path = os.path.abspath(os.path.expanduser(path))
        with open(self.path, "rb") as f:
            self.data = bytearray(f.read())
        self._orig = bytes(self.data)
        self.dirty = False

    # -- basics ------------------------------------------------------------
    def __len__(self) -> int:
        return len(self.data)

    @property
    def md5(self) -> str:
        return hashlib.md5(self.data).hexdigest()

    @property
    def original_md5(self) -> str:
        return hashlib.md5(self._orig).hexdigest()

    def version_hint(self) -> str:
        return KNOWN_CLEAN.get(self.original_md5, "unknown / already modified")

    def is_known_clean(self) -> bool:
        return self.original_md5 in KNOWN_CLEAN

    def size_warning(self) -> Optional[str]:
        if len(self.data) != EXPECTED_SIZE:
            return (
                f"FD2.EXE is {len(self.data)} bytes, expected {EXPECTED_SIZE}. "
                "Offsets were derived from the 509158-byte release; edits may be wrong."
            )
        return None

    # -- typed access ------------------------------------------------------
    def read(self, addr: int, width: int = 1, signed: bool = False) -> int:
        chunk = self.data[addr : addr + width]
        if len(chunk) != width:
            raise IndexError(f"read past end of file at {addr}")
        value = int.from_bytes(chunk, "little")
        if signed and value >= 1 << (width * 8 - 1):
            value -= 1 << (width * 8)
        return value

    def write(self, addr: int, value: int, width: int = 1, signed: bool = False) -> None:
        limit = (1 << (width * 8)) - 1
        masked = value & limit
        if signed:
            if not -(1 << (width * 8 - 1)) <= value < 1 << (width * 8 - 1):
                raise ValueError(f"{value} does not fit in a {'signed' if signed else 'unsigned'} {width}-byte field")
        elif not 0 <= value <= limit:
            raise ValueError(f"{value} does not fit in an unsigned {width}-byte field")
        start, end = addr, addr + width
        if end > len(self.data):
            raise IndexError(f"write past end of file at {addr}")
        self.data[start:end] = masked.to_bytes(width, "little")
        self.dirty = True

    def patch(self, addr: int, old: int, new: int, width: int = 1) -> bool:
        """Write ``new`` only if the current bytes equal ``old``. Returns success."""
        current = int.from_bytes(self.data[addr : addr + width], "little")
        if current != old:
            return False
        self.write(addr, new, width)
        return True

    # -- whole-file helpers ------------------------------------------------
    def diffs(self, other: Optional["Fd2Image"] = None) -> list[tuple[int, int, int]]:
        """Return [(addr, this_byte, other_byte)] relative to ``other``/original."""
        ref = other.data if other is not None else self._orig
        out = []
        for i in range(min(len(ref), len(self.data))):
            if ref[i] != self.data[i]:
                out.append((i, self.data[i], ref[i]))
        return out

    def is_pristine(self) -> bool:
        return self.data == self._orig

    def save(self, path: Optional[str] = None, backup: bool = True) -> str:
        target = os.path.abspath(os.path.expanduser(path)) if path else self.path
        if backup and os.path.abspath(target) == self.path:
            bak = self.path + ".bak"
            if not os.path.exists(bak):
                shutil.copy2(self.path, bak)
        os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
        with open(target, "wb") as f:
            f.write(self.data)
        self.dirty = False
        return target

    def restore_bytes(self, addrs: Iterable[int]) -> None:
        for a in addrs:
            self.data[a] = self._orig[a]

    def reset(self) -> None:
        self.data = bytearray(self._orig)
        self.dirty = False
