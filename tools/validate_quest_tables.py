#!/usr/bin/env python3
"""Validate the hand-authored Zodiac quest data against the CN game sheets.

This fork targets the CN client, so the reference data is the
ffxiv-datamining-cn CSV mirror rather than v2.xivapi.com (which only carries the
international sheets). The checks catch the recurring silent-bug class in this
project: a hard-coded quest id, NPC constant or weapon name that no longer
matches the CN sheets, so detection quietly points at the wrong quest.

Checks:
  1. ZodiacQuestRegistry.cs -- every quest id resolves and its CN Name matches.
  2. BaseRelicData.cs       -- GeroltDataId resolves to 盖罗尔特, his position /
                                territory match the Level sheet, and every
                                per-job RelicWeaponName has a live
                                "复苏的上古武器（<weapon>）" forge quest.
  3. --check                -- tools/generated/zodiac_relic_quests.json and
                                zodiac_stage_quests.json are not stale.

Usage:
    python tools/validate_quest_tables.py           # exit 1 on any mismatch
    python tools/validate_quest_tables.py --check   # also fail if the JSON dumps are stale

Needs internet (the CN CSV mirror) and Python 3.9+. No pip dependencies.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import cn_sheets  # noqa: E402

POS_TOL = 0.01  # world-coordinate float tolerance
GEROLT_NAME = "盖罗尔特"

REGISTRY_CS_REL = os.path.join("Relicable", "Data", "ZodiacQuestRegistry.cs")
BASE_RELIC_DATA_CS_REL = os.path.join("Relicable", "BaseRelic", "BaseRelicData.cs")
RELIC_JSON_REL = os.path.join("tools", "generated", "zodiac_relic_quests.json")
STAGE_JSON_REL = os.path.join("tools", "generated", "zodiac_stage_quests.json")


def _read(path_rel: str) -> str:
    with open(os.path.join(REPO, path_rel), encoding="utf-8") as f:
        return f.read()


def _norm(s: str) -> str:
    return (s or "").replace("（", "(").replace("）", ")").strip().casefold()


def _registry_quests(text: str):
    """(id, name) for every ZodiacQuest(...) plus the WeaponsmithOfLegend const."""
    out = []
    cm = re.search(r"WeaponsmithOfLegendId\s*=\s*(\d+)", text)
    if cm:
        nm = re.search(
            r'new ZodiacQuest\(\s*RelicStage\.\w+\s*,\s*"([^"]+)"\s*,\s*WeaponsmithOfLegendId',
            text)
        out.append((int(cm.group(1)), nm.group(1) if nm else ""))
    for qm in re.finditer(r'new ZodiacQuest\(\s*RelicStage\.\w+\s*,\s*"([^"]+)"\s*,\s*(\d+)', text):
        out.append((int(qm.group(2)), qm.group(1)))
    return out


def _base_relic_constants(text: str):
    gerolt_id = int(re.search(r"GeroltDataId\s*=\s*(\d+)", text).group(1))
    gerolt_terr = int(re.search(r"GeroltTerritory\s*=\s*(\d+)", text).group(1))
    pm = re.search(r"GeroltPosition\s*=\s*new\(\s*([\-0-9.]+)f\s*,\s*([\-0-9.]+)f\s*,\s*([\-0-9.]+)f", text)
    gerolt_pos = tuple(float(pm.group(i)) for i in (1, 2, 3))
    weapons = re.findall(r'RelicWeaponName\s*=\s*"([^"]+)"', text)
    prefix = re.search(r'public const string RelicQuestName\s*=\s*"([^"]+)"', text)
    return gerolt_id, gerolt_terr, gerolt_pos, weapons, prefix.group(1) if prefix else ""


def _check_quest_json(path_rel: str, errors: list, notes: list) -> None:
    path = os.path.join(REPO, path_rel)
    if not os.path.exists(path):
        errors.append(f"{path_rel} is missing -- run: python tools/gen_quest_tables.py")
        return
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    live = cn_sheets.quest_names()
    for q in data.get("Quests", []):
        qid = int(q.get("FullId") or 0)
        name = q.get("Name") or ""
        actual = live.get(qid)
        if actual is None:
            errors.append(f"{path_rel}: quest id {qid} ('{name}') does not resolve on the CN sheet")
        elif _norm(actual) != _norm(name):
            errors.append(f"{path_rel}: id {qid} is '{actual}' on the CN sheet but says '{name}'")
        else:
            notes.append(f"ok  {os.path.basename(path_rel)} {qid} = '{actual}'")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true",
                    help="also fail if the tools/generated JSON dumps are stale")
    args = ap.parse_args()

    errors: list = []
    notes: list = []

    try:
        live_quests = cn_sheets.quest_names()

        # ---- 1. Registry ids resolve + names match --------------------------
        for qid, name in _registry_quests(_read(REGISTRY_CS_REL)):
            live = live_quests.get(qid, "")
            if not live:
                errors.append(f"registry: quest id {qid} ('{name}') does not resolve on the CN sheet")
            elif _norm(live) != _norm(name):
                errors.append(f"registry: id {qid} is '{live}' live but registry says '{name}'")
            else:
                notes.append(f"ok  registry {qid} = '{live}'")

        # ---- 2. BaseRelicData Gerolt + per-job weapons ----------------------
        gid, gterr, gpos, weapons, quest_prefix = _base_relic_constants(
            _read(BASE_RELIC_DATA_CS_REL))

        singular = cn_sheets.npc_name(gid)
        if singular != GEROLT_NAME:
            errors.append(f"BaseRelicData: GeroltDataId {gid} resolves to '{singular}', not '{GEROLT_NAME}'")
        else:
            notes.append(f"ok  GeroltDataId {gid} = '{singular}'")

        lvl = cn_sheets.level_for_object(gid)
        if lvl is None:
            errors.append(f"BaseRelicData: no Level row for Gerolt ({gid}) -- cannot verify GeroltPosition")
        else:
            live_pos, live_terr = lvl[:3], lvl[3]
            if any(abs(a - b) > POS_TOL for a, b in zip(live_pos, gpos)):
                errors.append(f"BaseRelicData: GeroltPosition {gpos} != live Level {live_pos}")
            else:
                notes.append(f"ok  GeroltPosition matches live Level {live_pos}")
            if live_terr != gterr:
                errors.append(f"BaseRelicData: GeroltTerritory {gterr} != live {live_terr}")

        by_name = {_norm(n): qid for qid, n in live_quests.items()}
        for w in weapons:
            expected = f"{quest_prefix}({w})"
            qid = by_name.get(_norm(expected))
            if qid is None:
                errors.append(f"BaseRelicData: RelicWeaponName '{w}' has no live "
                              f"'{expected}' quest on the CN sheet")
            else:
                notes.append(f"ok  weapon '{w}' -> quest {qid}")

        # ---- 3. Generated JSON drift ---------------------------------------
        if args.check:
            for rel in (RELIC_JSON_REL, STAGE_JSON_REL):
                _check_quest_json(rel, errors, notes)

    except OSError as e:
        print(f"error: could not read the CN sheets: {e}", file=sys.stderr)
        return 2

    for n in notes:
        print(n, file=sys.stderr)
    if errors:
        print(f"\nFAILED with {len(errors)} problem(s):", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print(f"\nOK: {len(notes)} checks passed against the CN sheets.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
