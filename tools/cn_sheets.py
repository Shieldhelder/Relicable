#!/usr/bin/env python3
"""Read the CN game sheets from the ffxiv-datamining-cn CSV mirror.

The CN client's Excel sheets are not on v2.xivapi.com, so the CN validation
path uses the community-maintained CSV dump instead.  Only the few sheets the
relic tooling needs are read, and downloads are cached for a day so `--check`
does not hit GitHub on every build.

Sheets are addressed by their familiar names (Quest, Leve, ENpcResident,
Level); the CSV's numeric headers are mapped by position, matching the
datamining export.
"""

from __future__ import annotations

import csv
import io
import os
import tempfile
import time
import urllib.request

BASE_URL = "https://raw.githubusercontent.com/thewakingsands/ffxiv-datamining-cn/master"
CACHE_DIR = os.path.join(tempfile.gettempdir(), "relicable-cn-sheets")
CACHE_SECONDS = 24 * 60 * 60

_rows_cache: dict[str, list[list[str]]] = {}


def _fetch(sheet: str) -> list[list[str]]:
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, f"{sheet}.csv")
    if not (os.path.exists(path) and time.time() - os.path.getmtime(path) < CACHE_SECONDS):
        req = urllib.request.Request(
            f"{BASE_URL}/{sheet}.csv",
            headers={"User-Agent": "Relicable-CN-validator/1.0"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        with open(path, "wb") as f:
            f.write(data)
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def rows(sheet: str) -> list[list[str]]:
    if sheet not in _rows_cache:
        _rows_cache[sheet] = _fetch(sheet)
    return _rows_cache[sheet]


def _index(sheet: str, column: int = 1) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for row in rows(sheet)[1:]:
        if len(row) > column:
            try:
                out[int(row[0])] = row
            except ValueError:
                continue
    return out


def quest_names() -> dict[int, str]:
    return {rid: row[1] for rid, row in _index("Quest").items() if len(row) > 1}


def leve_names() -> dict[int, str]:
    return {rid: row[1] for rid, row in _index("Leve").items() if len(row) > 1}


def npc_name(npc_id: int) -> str | None:
    row = _index("ENpcResident").get(npc_id)
    return row[1] if row and len(row) > 1 else None


def sheet_name(sheet: str, row_id: int) -> str | None:
    """Display name from the first text column (Quest/Leve/JournalGenre/...)."""
    row = _index(sheet).get(row_id)
    return row[1] if row and len(row) > 1 else None


def level_for_object(object_id: int) -> tuple[float, float, float, int] | None:
    """(X, Y, Z, Territory) for the first Level row placing this object."""
    if object_id == 0:
        return None
    for row in rows("Level")[1:]:
        if len(row) > 8 and row[7] == str(object_id):
            return float(row[1]), float(row[2]), float(row[3]), int(row[10] if len(row) > 10 else row[8])
    return None
