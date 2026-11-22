"""Portable editor core for the DOS game FD2.EXE (炎龙骑士团2 / Flame Dragon Knights 2).

The original Windows-only tool (fd2edit.exe, VB6) kept its knowledge in an
Access database. This module replaces it: the same knowledge lives in
``data/fd2dat.json`` as explicit (offset, width, signedness) field records.
"""

from .image import Fd2Image, locate_exe
from .model import DB, Table, Field, Row, load_db

__all__ = ["Fd2Image", "locate_exe", "DB", "Table", "Field", "Row", "load_db"]
__version__ = "1.0.0"
