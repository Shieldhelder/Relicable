"""Derive the Zodiac base-relic quest data that XIVAPI v2 *can* produce.

Scope: the ten ARR per-job "A Relic Reborn (<weapon>)" forge quests. For each,
the game sheets give the bookend NPC (Gerolt), his verified world position (via
the Level sheet), and the quest metadata (level, journal genre, prerequisite
chain, turn-in NPC). They do NOT give the per-sequence trial gauntlet: Quest's
`TodoParams` is empty for these quests, so the Chimera -> class weapon ->
Amdapor Keep -> 24 beastmen -> Hydra -> 3 primals -> forge flow is authored in
`BaseRelicData.GlobalParts` (calibrated from `/relic questwork`), not derivable.

This module fetches the derivable half and emits three artifacts under
`tools/generated/` (NOT the plugin's shipped `Relicable/Data/questpaths`, so
loading it never runs a half-authored path):

  * `zodiac_relic_quests.json`  -- the full "everything the API gave us" dump,
    deterministic so `validate_quest_tables.py --check` can gate drift.
  * `questpaths/<masked>_A Relic Reborn (<weapon>).json` -- a bookend quest-path
    skeleton per job (accept @ Gerolt seq 0, complete @ Gerolt seq 255), in the
    qstxiv schema the plugin's QuestPathLoader consumes. The trial-gauntlet
    sequences in between are left as annotated TODOs.
  * `quest_gap_checklist.md` -- exactly what still needs an in-game capture,
    separating the ONE-TIME shared calibration (GlobalParts) from the per-job
    hand-authored facts, so you fill the minimum, once.

Reference: https://v2.xivapi.com/docs/welcome/
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Optional

from xivapi_client import XIVAPIClient
import cn_sheets

# ------------------------------------------------------------------ #
# Constants
# ------------------------------------------------------------------ #

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

# Everything this tool writes lives here, OUTSIDE the plugin's compiled tree, so
# a generated skeleton never loads at runtime until you deliberately promote it.
GENERATED_DIR_REL = os.path.join("tools", "generated")
DATA_JSON_REL = os.path.join(GENERATED_DIR_REL, "zodiac_relic_quests.json")
SKELETON_DIR_REL = os.path.join(GENERATED_DIR_REL, "questpaths")
CHECKLIST_REL = os.path.join(GENERATED_DIR_REL, "quest_gap_checklist.md")

# Stage-intro (Atma..Zeta) artifacts -- see derive_stage_quests.
STAGE_DATA_JSON_REL = os.path.join(GENERATED_DIR_REL, "zodiac_stage_quests.json")
STAGE_SKELETON_DIR_REL = os.path.join(GENERATED_DIR_REL, "questpaths_stages")
STAGE_CHECKLIST_REL = os.path.join(GENERATED_DIR_REL, "stage_gap_checklist.md")

# The live plugin quest-path directory -- read-only here, only to flag jobs that
# already have a hand-authored file so the checklist can say "don't double-promote".
LIVE_QUESTPATH_DIR_REL = os.path.join("Relicable", "Data", "questpaths")

# The base-relic NPC for every job (accept + every turn-in). Used to sanity-check
# that each quest really is issued by Gerolt; a mismatch is surfaced, not assumed.
GEROLT_DATA_ID = 1003075

# Every "A Relic Reborn (<weapon>)" forge quest. `~` is XIVAPI's partial match.
RELIC_QUEST_QUERY = 'Name~"A Relic Reborn"'

# The C# the validator/checklist reads back, so this tooling stays in step with
# the hand-authored source of truth instead of hard-coding a second copy.
REGISTRY_CS_REL = os.path.join("Relicable", "Data", "ZodiacQuestRegistry.cs")
BASE_RELIC_DATA_CS_REL = os.path.join("Relicable", "BaseRelic", "BaseRelicData.cs")


# ------------------------------------------------------------------ #
# Model
# ------------------------------------------------------------------ #

@dataclass
class Npc:
    data_id: int
    name: Optional[str] = None
    # World position from the Level sheet (None when the NPC has no Level row).
    x: Optional[float] = None
    y: Optional[float] = None
    z: Optional[float] = None
    territory: Optional[int] = None


@dataclass
class RelicQuest:
    full_id: int
    masked_id: int
    name: str
    weapon: str
    issuer: Npc
    target: Npc
    level: int
    journal_genre_id: Optional[int]
    journal_genre_name: Optional[str]
    previous_quests: list  # list[[id, name]]
    instance_content: list  # list[[id, name]] -- non-zero only
    has_live_questpath: bool = False


@dataclass
class QuestPull:
    """The fields both the per-job and the stage-intro derivations read from a
    Quest row -- pulled once by `_pull_quest`."""
    name: str
    weapon: str
    issuer: Npc
    target: Npc
    level: int
    journal_genre_id: Optional[int]
    journal_genre_name: Optional[str]
    previous_quests: list
    instance_content: list


@dataclass
class StageQuest:
    full_id: int
    masked_id: int
    name: str
    stage: str
    role: str
    issuer: Npc
    target: Npc
    level: int
    journal_genre_id: Optional[int]
    journal_genre_name: Optional[str]
    previous_quests: list
    instance_content: list


@dataclass
class GlobalPart:
    part: int
    name: str
    completed_at_sequence: int
    active_from_sequence: int
    has_completion_flags: bool


@dataclass
class Derived:
    quests: list = field(default_factory=list)
    global_parts: list = field(default_factory=list)  # list[GlobalPart]
    warnings: list = field(default_factory=list)


# ------------------------------------------------------------------ #
# XIVAPI helpers
# ------------------------------------------------------------------ #

def _rel(value):
    """Split a relation field into (id, name). Accepts the {value, fields}
    shape XIVAPI returns for a relation column, a bare int, or None."""
    if isinstance(value, dict):
        rid = value.get("value")
        sub = value.get("fields") or {}
        name = sub.get("Singular") or sub.get("Name") or None
        return rid, (name.strip() if isinstance(name, str) and name.strip() else None)
    if isinstance(value, int):
        return value, None
    return None, None


def _npc_position(client: XIVAPIClient, npc_id: int, cache: dict) -> Npc:
    """Resolve an ENpcResident's name and its Level-sheet spawn position. The
    Level row is how Questionable (and the existing 1125 Bard path) get the
    accept/turn-in coordinate; many NPCs have exactly one, some have none."""
    if npc_id in cache:
        return cache[npc_id]

    npc = Npc(data_id=npc_id)
    try:
        row = client.row("ENpcResident", npc_id, fields=["Singular"])
        singular = (row.get("fields") or {}).get("Singular")
        if isinstance(singular, str) and singular.strip():
            npc.name = singular.strip()
    except Exception:
        pass

    cn_name = cn_sheets.npc_name(npc_id)
    if cn_name:
        npc.name = cn_name

    try:
        res = client.search(f"Object={npc_id}", "Level",
                            fields=["X", "Y", "Z", "Territory"], limit=1)
        rows = res.get("results") or []
        if rows:
            f = rows[0].get("fields") or {}
            npc.x, npc.y, npc.z = f.get("X"), f.get("Y"), f.get("Z")
            terr, _ = _rel(f.get("Territory"))
            npc.territory = terr
    except Exception:
        pass

    cache[npc_id] = npc
    return npc


_WEAPON_RE = re.compile(r"[\(（]([^\)）]+)[\)）]\s*$")


def _weapon_of(name: str) -> str:
    m = _WEAPON_RE.search(name or "")
    return m.group(1).strip() if m else ""


# ------------------------------------------------------------------ #
# Derivation
# ------------------------------------------------------------------ #

def _live_questpath_masked_ids() -> set:
    """Masked ids that already have a hand-authored file in the shipped plugin
    dir, so the checklist can warn against promoting a generated duplicate."""
    ids = set()
    live = os.path.join(REPO, LIVE_QUESTPATH_DIR_REL)
    if not os.path.isdir(live):
        return ids
    for fn in os.listdir(live):
        if fn.lower().endswith(".json"):
            m = re.match(r"(\d+)_", fn)
            if m:
                ids.add(int(m.group(1)))
    return ids


def _parse_global_parts() -> list:
    """Best-effort read of BaseRelicData.GlobalParts so the gap checklist can
    list precisely which trial parts still need a live sequence capture. Regex,
    not a C# parser -- if the shape ever changes this quietly yields [] and the
    checklist falls back to its generic guidance."""
    path = os.path.join(REPO, BASE_RELIC_DATA_CS_REL)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return []

    # Isolate the GlobalParts array so we don't match QuestPart-shaped text elsewhere.
    start = text.find("GlobalParts")
    if start < 0:
        return []
    region = text[start:text.find("SharedConsumables", start) if "SharedConsumables" in text[start:] else len(text)]

    parts = []
    for block in re.split(r"new QuestPart", region)[1:]:
        pm = re.search(r"Part\s*=\s*(\d+)", block)
        nm = re.search(r'Name\s*=\s*"([^"]*)"', block)
        if not pm or not nm:
            continue
        cm = re.search(r"CompletedAtSequence\s*=\s*(\d+)", block)
        am = re.search(r"ActiveFromSequence\s*=\s*(\d+)", block)
        parts.append(GlobalPart(
            part=int(pm.group(1)),
            name=nm.group(1),
            completed_at_sequence=int(cm.group(1)) if cm else 0,
            active_from_sequence=int(am.group(1)) if am else 0,
            has_completion_flags="CompletionQuestVariablesFlags" in block,
        ))
    parts.sort(key=lambda p: p.part)
    return parts


def _pull_quest(client: XIVAPIClient, qid: int, npc_cache: dict) -> QuestPull:
    """Read the derivable fields of one Quest row (used by both derivations)."""
    row = client.row("Quest", qid, fields=[
        "Name", "IssuerStart", "TargetEnd", "ClassJobLevel",
        "JournalGenre", "PreviousQuest", "InstanceContent",
    ])
    f = row.get("fields") or {}
    cn_quests = cn_sheets.quest_names()
    name = cn_quests.get(qid) or f.get("Name") or ""

    issuer_id, issuer_name = _rel(f.get("IssuerStart"))
    target_id, target_name = _rel(f.get("TargetEnd"))
    issuer = _npc_position(client, issuer_id, npc_cache) if issuer_id else Npc(0)
    target = _npc_position(client, target_id, npc_cache) if target_id else Npc(0)
    # Prefer the auto-resolved relation name if the row lookup missed it.
    issuer.name = issuer.name or issuer_name
    target.name = target.name or target_name

    cj = f.get("ClassJobLevel") or []
    level = next((v for v in cj if isinstance(v, int) and v > 0), 0)
    jg_id, jg_name = _rel(f.get("JournalGenre"))
    jg_cn = cn_sheets.sheet_name("JournalGenre", jg_id) if jg_id else None
    jg_name = jg_cn or jg_name

    prev = []
    for p in f.get("PreviousQuest") or []:
        pid, pname = _rel(p)
        if pid:
            prev.append([pid, cn_quests.get(pid) or pname])
    inst = []
    for ic in f.get("InstanceContent") or []:
        iid, iname = _rel(ic)
        if iid:
            inst.append([iid, cn_sheets.sheet_name("InstanceContent", iid) or iname])

    return QuestPull(name=name, weapon=_weapon_of(name), issuer=issuer, target=target,
                     level=level, journal_genre_id=jg_id, journal_genre_name=jg_name,
                     previous_quests=prev, instance_content=inst)


def derive(client: XIVAPIClient) -> Derived:
    out = Derived()
    npc_cache: dict = {}
    live_ids = _live_questpath_masked_ids()

    res = client.search(RELIC_QUEST_QUERY, "Quest", fields=["Name"], limit=100)
    rows = res.get("results") or []
    ids = sorted(r["row_id"] for r in rows)
    if not ids:
        out.warnings.append("no 'A Relic Reborn (<weapon>)' quests matched -- API schema or name changed?")
        return out

    for qid in ids:
        p = _pull_quest(client, qid, npc_cache)
        if not p.weapon:
            # A bare "A Relic Reborn" with no weapon is the shared story quest,
            # not a per-job forge quest -- skip it (the ten forge quests all
            # carry a "(<weapon>)" suffix).
            continue

        masked = qid & 0xFFFF
        if p.issuer.data_id and p.issuer.data_id != GEROLT_DATA_ID:
            out.warnings.append(f"{p.name} (id {qid}) issuer is {p.issuer.name or p.issuer.data_id}, "
                                f"not Gerolt ({GEROLT_DATA_ID}) -- accept step needs review")
        if p.issuer.x is None:
            out.warnings.append(f"{p.name}: no Level position for issuer {p.issuer.name or p.issuer.data_id} "
                                f"-- accept-step Position left null (fill in-game)")

        out.quests.append(RelicQuest(
            full_id=qid, masked_id=masked, name=p.name, weapon=p.weapon,
            issuer=p.issuer, target=p.target, level=p.level,
            journal_genre_id=p.journal_genre_id, journal_genre_name=p.journal_genre_name,
            previous_quests=p.previous_quests, instance_content=p.instance_content,
            has_live_questpath=masked in live_ids,
        ))

    out.quests.sort(key=lambda q: q.masked_id)
    out.global_parts = _parse_global_parts()
    return out


# The Zodiac stage order, so the stage checklist reads top-to-bottom in play order.
_STAGE_ORDER = ["Relic", "Atma", "Animus", "Novus", "Nexus", "Braves", "Zeta", "Zenith"]


def _parse_registry(text: str):
    """(id, name, stage, role) for every ZodiacQuest(...) plus the LineUnlock const."""
    out = []
    m = re.search(r"WeaponsmithOfLegendId\s*=\s*(\d+)", text)
    if m:
        nm = re.search(
            r'new ZodiacQuest\(\s*RelicStage\.\w+\s*,\s*"([^"]+)"\s*,\s*WeaponsmithOfLegendId',
            text)
        out.append((int(m.group(1)), nm.group(1) if nm else "", "Relic", "LineUnlock"))
    for qm in re.finditer(
            r'new ZodiacQuest\(\s*RelicStage\.(\w+)\s*,\s*"([^"]+)"\s*,\s*(\d+)\s*,\s*ZodiacQuestRole\.(\w+)',
            text):
        out.append((int(qm.group(3)), qm.group(2), qm.group(1), qm.group(4)))
    return out


def derive_stage_quests(client: XIVAPIClient) -> Derived:
    """Derive the one-time stage-opening quests (Atma..Zeta and the line unlock)
    from ZodiacQuestRegistry. Unlike the per-job forge quests these are not
    job-specific and each stage's grind (12 Atma, 9 books, Light, ...) is already
    plugin-driven, so the only derivable path data is the accept/turn-in bookends."""
    out = Derived()
    npc_cache: dict = {}
    entries = _parse_registry(_read_cs(REGISTRY_CS_REL))
    if not entries:
        out.warnings.append("could not parse ZodiacQuestRegistry.cs -- stage quests skipped")
        return out

    for qid, name, stage, role in entries:
        p = _pull_quest(client, qid, npc_cache)
        if p.issuer.x is None:
            out.warnings.append(f"{name} ({stage}): no Level position for issuer "
                                f"{p.issuer.name or p.issuer.data_id} -- accept Position left null")
        out.quests.append(StageQuest(
            full_id=qid, masked_id=qid & 0xFFFF, name=name, stage=stage, role=role,
            issuer=p.issuer, target=p.target, level=p.level,
            journal_genre_id=p.journal_genre_id, journal_genre_name=p.journal_genre_name,
            previous_quests=p.previous_quests, instance_content=p.instance_content,
        ))

    out.quests.sort(key=lambda q: (_STAGE_ORDER.index(q.stage) if q.stage in _STAGE_ORDER else 99,
                                   q.masked_id))
    return out


def _read_cs(path_rel: str) -> str:
    try:
        with open(os.path.join(REPO, path_rel), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


# ------------------------------------------------------------------ #
# Rendering
# ------------------------------------------------------------------ #

def _npc_json(npc: Npc) -> dict:
    d = {"DataId": npc.data_id, "Name": npc.name}
    if npc.x is not None:
        d["Position"] = {"X": npc.x, "Y": npc.y, "Z": npc.z}
        d["TerritoryId"] = npc.territory
    return d


def render_data_json(derived: Derived) -> str:
    """The deterministic 'everything the API gave us' dump (no timestamps)."""
    quests = []
    for q in derived.quests:
        quests.append({
            "MaskedId": q.masked_id,
            "FullId": q.full_id,
            "Name": q.name,
            "Weapon": q.weapon,
            "Level": q.level,
            "JournalGenre": {"Id": q.journal_genre_id, "Name": q.journal_genre_name},
            "Issuer": _npc_json(q.issuer),
            "TurnIn": _npc_json(q.target),
            "PreviousQuests": q.previous_quests,
            "InstanceContent": q.instance_content,
            "HasLiveQuestPath": q.has_live_questpath,
        })
    doc = {
        "_note": "由 tools/gen_quest_tables.py 生成：结构来自 XIVAPI v2，名称取自国服 "
                 "ffxiv-datamining-cn。逐序列试炼流程不在 Quest.TodoParams 中，"
                 "它位于 BaseRelicData.GlobalParts。",
        "Source": "结构：https://v2.xivapi.com/api/sheet/Quest；名称：ffxiv-datamining-cn",
        "Quests": quests,
    }
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def render_skeleton(q: RelicQuest) -> str:
    """A bookend quest-path skeleton (qstxiv schema) with the trial-gauntlet
    middle left as an annotated TODO. Emitted with `//` comments, which the
    plugin's QuestPathLoader tolerates (ReadCommentHandling = Skip)."""
    def step(interaction: str) -> str:
        npc = q.issuer if interaction == "AcceptQuest" else q.target
        lines = [
            "        {",
            f'          "DataId": {npc.data_id},',
        ]
        if npc.x is not None:
            lines += [
                '          "Position": {',
                f'            "X": {npc.x},',
                f'            "Y": {npc.y},',
                f'            "Z": {npc.z}',
                "          },",
                f'          "TerritoryId": {npc.territory},',
            ]
        else:
            lines.append('          // TODO: 游戏表中没有 Level 坐标——请在游戏内捕获。')
        lines += [
            f'          "InteractionType": "{interaction}",',
            '          "Fly": true',
            "        }",
        ]
        return "\n".join(lines)

    return f"""{{
  "$schema": "https://qstxiv.github.io/schema/quest-v1.json",
  "Author": "Relicable gen_quest_tables（仅国服可推导的端点）",
  // 生成的骨架：{q.name}（掩码 id {q.masked_id}）。
  // 游戏表只提供接取与交付端点：在 {q.issuer.name or '发布者'}（id {q.issuer.data_id}）处接取。
  // 中间的试炼流程（奇美拉、职业武器、无限城古堡、24 只蛮族、海德拉、三蛮神、淬火油）
  // 不在 Quest.TodoParams 中；它由 BaseRelicData.GlobalParts 驱动，并用
  // /relic questwork 校准。用游戏内捕获填写下面的序列 1..N，然后把此文件移入
  // Relicable/Data/questpaths/ 启用（并递增 csproj 版本）。见 quest_gap_checklist.md。
  "QuestSequence": [
    {{
      "Sequence": 0,
      "Steps": [
{step("AcceptQuest")}
      ]
    }},
    // TODO: 序列 1..N —— 中间的试炼流程。用 /relic questwork 捕获每个实时序列
    // （发布者/目标 DataId、Position、TerritoryId、InteractionType；
    // 战斗/副本步骤还要记录敌人名 + 数量 / 副本 territory）。
    {{
      "Sequence": 255,
      "Steps": [
{step("CompleteQuest")}
      ]
    }}
  ]
}}
"""


def render_checklist(derived: Derived) -> str:
    lines = [
        "<!-- 自动生成，请勿手改；重新生成：python tools/gen_quest_tables.py -->",
        "# 黄道上古武器任务缺口清单",
        "",
        "由 `tools/gen_quest_tables.py` 生成。这里列出 XIVAPI v2 无法提供的、关于十把",
        "`复苏的上古武器（<武器>）` 锻造任务的内容，因此仍需游戏内 `/relic questwork`",
        "捕获或手工编写。",
        "",
        "API 已完整覆盖：任务 id、名称、武器/职业、等级、任务分类、前置任务链，",
        "以及接取/交付 NPC（盖罗尔特）及其经验证的世界坐标。这些都在",
        "`zodiac_relic_quests.json` 和骨架文件中。",
        "",
        "## 1. 共享试炼流程——只需捕获一次，适用于全部 10 个职业",
        "",
        "这些任务的 `Quest.TodoParams` 为空，因此逐序列流程无法推导。它编写在",
        "`Relicable/BaseRelic/BaseRelicData.cs` → `GlobalParts`，对所有职业相同",
        "（只有蛮族/据点不同，见 §2）。任务激活时运行 `/relic questwork`，读取",
        "实时序列并填写：",
        "",
    ]
    if derived.global_parts:
        lines.append("| 部分 | 名称 | CompletedAtSequence | ActiveFromSequence | 工作字节标志 | 仍需捕获？ |")
        lines.append("|---|---|---|---|---|---|")
        for p in derived.global_parts:
            need = []
            if p.completed_at_sequence == 0:
                need.append("序列")
            if not p.has_completion_flags:
                need.append("标志（可选）")
            lines.append(
                f"| {p.part} | {p.name} | {p.completed_at_sequence or '—'} | "
                f"{p.active_from_sequence or '—'} | {'是' if p.has_completion_flags else '否'} | "
                f"{'、'.join(need) if need else '已校准'} |")
        uncal = [p.part for p in derived.global_parts if p.completed_at_sequence == 0]
        lines += [
            "",
            f"**仍未校准的序列：** {uncal or '无——所有部分都有 CompletedAtSequence'}。",
            "工作字节标志（`CompletionQuestVariablesFlags`）是可选的——序列门禁已经",
            "驱动完成判定；标志只增加子序列精度。",
        ]
    else:
        lines.append("_（无法从 BaseRelicData.cs 解析 GlobalParts——请在每个试炼处读取 "
                     "`/relic questwork` 并填写序列值。）_")

    lines += [
        "",
        "## 2. API 只能部分验证的逐职业事实",
        "",
        "这些位于 `BaseRelicData.ByJob`，来自 wiki 而非游戏表：破损武器据点 + 坐标、",
        "三个蛮族目标的**精确名称**（任务文本按名称判定——例如龙骑士需要 *疾风喙*，",
        "而不是 *风爪*）及其坐标、职业武器和制作材料。",
        "`validate_quest_tables.py` 会检查武器名能解析到实时任务；坐标和蛮族名称",
        "仍需人工核对。",
        "",
        "## 3. 可选：为每个职业完整编写任务路径",
        "",
        "`questpaths/` 中的骨架只覆盖序列 0（接取）和 255（交付）。编写中间序列是",
        "可选的——试炼流程已由 GlobalParts 驱动。只有当你希望用序列精确的任务路径",
        "模型端到端驱动该职业时，才需要补全骨架。",
        "",
        "## 逐职业状态",
        "",
        "| 掩码 id | 武器 | 发布者 | 交付对象 | 发布者坐标 | 实时路径存在 |",
        "|---|---|---|---|---|---|",
    ]
    for q in derived.quests:
        pos = "是" if q.issuer.x is not None else "**缺失**"
        lines.append(
            f"| {q.masked_id} | {q.weapon} | {q.issuer.name or q.issuer.data_id} | "
            f"{q.target.name or q.target.data_id} | {pos} | "
            f"{'是（不要重复提升）' if q.has_live_questpath else '否'} |")

    if derived.warnings:
        lines += ["", "## 生成警告", ""]
        lines += [f"- {w}" for w in derived.warnings]
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------ #
# Stage-intro rendering (Atma..Zeta)
# ------------------------------------------------------------------ #

def render_stage_data_json(derived: Derived) -> str:
    quests = []
    for q in derived.quests:
        quests.append({
            "MaskedId": q.masked_id,
            "FullId": q.full_id,
            "Name": q.name,
            "Stage": q.stage,
            "Role": q.role,
            "Level": q.level,
            "JournalGenre": {"Id": q.journal_genre_id, "Name": q.journal_genre_name},
            "Issuer": _npc_json(q.issuer),
            "TurnIn": _npc_json(q.target),
            "PreviousQuests": q.previous_quests,
            "InstanceContent": q.instance_content,
        })
    doc = {
        "_note": "由 tools/gen_quest_tables.py 生成：一次性的阶段开启任务。每个阶段的刷取"
                 "由插件驱动，因此这里只推导接取/交付两个端点。结构来自 XIVAPI v2，"
                 "名称取自国服 ffxiv-datamining-cn。",
        "Source": "结构：https://v2.xivapi.com/api/sheet/Quest；名称：ffxiv-datamining-cn",
        "Quests": quests,
    }
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def render_stage_skeleton(q: StageQuest) -> str:
    """Bookend skeleton for a stage-opening quest: accept @ issuer seq 0, turn-in
    @ target seq 255. NOTE: the current QuestPathLoader only consumes per-job
    Relic-stage paths (it resolves a job from a weapon in the filename), so these
    are authoring/reference artifacts until the loader is extended for other stages."""
    def step(interaction: str) -> str:
        npc = q.issuer if interaction == "AcceptQuest" else q.target
        out = ["        {", f'          "DataId": {npc.data_id},']
        if npc.x is not None:
            out += ['          "Position": {', f'            "X": {npc.x},',
                    f'            "Y": {npc.y},', f'            "Z": {npc.z}', "          },",
                    f'          "TerritoryId": {npc.territory},']
        else:
            out.append('          // TODO: 游戏表中没有 Level 坐标——请在游戏内捕获。')
        out += [f'          "InteractionType": "{interaction}",', '          "Fly": true', "        }"]
        return "\n".join(out)

    return f"""{{
  "$schema": "https://qstxiv.github.io/schema/quest-v1.json",
  "Author": "Relicable gen_quest_tables（仅国服可推导的端点）",
  // 生成的骨架：{q.name}（{q.stage} 阶段，掩码 id {q.masked_id}）。
  // 在 {q.issuer.name or q.issuer.data_id} 处接取，在 {q.target.name or q.target.data_id} 处交付。
  // 中间的 {q.stage} 刷取已由插件驱动（不是任务路径）。
  // 尚不能直接加载：QuestPathLoader 目前只读取每个职业的 Relic 阶段路径。
  // 这是参考/编写产物——见 stage_gap_checklist.md。
  "QuestSequence": [
    {{
      "Sequence": 0,
      "Steps": [
{step("AcceptQuest")}
      ]
    }},
    // TODO: {q.stage} 刷取会把任务停在最终序列（通常是 255），
    // 直到阶段目标完成——这部分已由插件驱动。
    {{
      "Sequence": 255,
      "Steps": [
{step("CompleteQuest")}
      ]
    }}
  ]
}}
"""


def render_stage_checklist(derived: Derived) -> str:
    lines = [
        "<!-- 自动生成，请勿手改；重新生成：python tools/gen_quest_tables.py -->",
        "# 黄道阶段开启任务缺口清单",
        "",
        "由 `tools/gen_quest_tables.py` 生成。一次性的阶段开启任务",
        "（`ZodiacQuestRegistry`）。XIVAPI 完整覆盖可推导的路径数据——接取/交付 NPC",
        "及其坐标——因为每个阶段的刷取（12 魂晶、9 本文书、75 魔晶石、光之力、",
        "12 圣魂……）已由插件驱动，而不是任务路径。因此除在游戏内核对端点坐标外，",
        "这里几乎没有需要填写的内容。",
        "",
        "**加载器说明：** 当前 `QuestPathLoader` 只读取每个职业的 Relic 阶段路径",
        "（从文件名中的武器解析职业）。在扩展加载器以支持其它阶段之前，这些阶段骨架",
        "是参考/编写产物。",
        "",
        "| 阶段 | 角色 | 任务 | 发布者 | 交付对象 | 发布者坐标 | 交付坐标 |",
        "|---|---|---|---|---|---|---|",
    ]
    stage_cn = {"Relic": "上古", "Atma": "魂晶", "Animus": "魂灵", "Novus": "新星",
                "Nexus": "镇魂", "Braves": "黄道", "Zeta": "究极", "Zenith": "天极"}
    role_cn = {"LineUnlock": "解锁", "StageMain": "阶段主线", "StageSecondary": "阶段支线",
               "Subquest": "子任务", "Finisher": "终结"}
    for q in derived.quests:
        ip = "是" if q.issuer.x is not None else "**缺失**"
        tp = "是" if q.target.x is not None else "**缺失**"
        lines.append(
            f"| {stage_cn.get(q.stage, q.stage)} | {role_cn.get(q.role, q.role)} | {q.name} | "
            f"{q.issuer.name or q.issuer.data_id} | {q.target.name or q.target.data_id} | {ip} | {tp} |")
    if derived.warnings:
        lines += ["", "## 生成警告", ""]
        lines += [f"- {w}" for w in derived.warnings]
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------ #
# Per-job live capture worksheet (for the quest you are ON right now)
# ------------------------------------------------------------------ #

def _parse_job_block(weapon: str) -> Optional[dict]:
    """Pull the per-job specifics (stronghold, exact beastman names, class weapon,
    meld materia) for a weapon from BaseRelicData.ByJob, so the worksheet embeds
    the right targets. Regex over the C#; None if the shape drifts."""
    text = _read_cs(BASE_RELIC_DATA_CS_REL)
    if not text:
        return None
    for chunk in text.split("Job = RelicJob.")[1:]:
        wm = re.search(r'RelicWeaponName\s*=\s*"([^"]+)"', chunk)
        if not wm or wm.group(1).lower() != weapon.lower():
            continue

        def g(pat):
            m = re.search(pat, chunk)
            return m.group(1) if m else None

        jm = re.match(r"(\w+)", chunk)
        return {
            "job": jm.group(1) if jm else "?",
            "weapon": wm.group(1),
            "class_weapon": g(r'ClassWeaponName\s*=\s*"([^"]+)"'),
            "broken_weapon": g(r'BrokenWeapon\s*=\s*new MapStop\("([^"]+)"'),
            "materia": g(r'Meld\("([^"]+)"\)'),
            "beastmen": re.findall(r'new BeastmanTarget\("([^"]+)"', chunk),
        }
    return None


def render_capture_worksheet(weapon: str, masked_id: Optional[int],
                             global_parts: list, job: Optional[dict]) -> str:
    job_cn = {"Paladin": "骑士", "Warrior": "战士", "Dragoon": "龙骑士", "Monk": "武僧",
              "Ninja": "忍者", "Bard": "吟游诗人", "BlackMage": "黑魔法师",
              "WhiteMage": "白魔法师", "Summoner": "召唤师", "Scholar": "学者"}
    jobname = job_cn.get(job["job"], job["job"]) if job else "?"
    lines = [
        "<!-- 自动生成，请勿手改；重新生成：python tools/gen_quest_tables.py --worksheet ... -->",
        f"# 复苏的上古武器（{weapon}）—— 实时捕获表（{jobname}）",
        "",
        "你现在正在做这个任务。逐序列试炼流程是 XIVAPI 唯一无法提供的内容",
        "（`Quest.TodoParams` 为空），所以**这次游玩就是捕获它的地方**。",
        "每一步运行 `/relic questwork`，读取实时任务序列（也可以记录它打印的",
        "六个工作字节）。",
        "",
        "## 优先级——仍未校准的 GlobalParts 序列",
        "",
        "这些序列**由全部 10 个职业共享**，因此在本次 "
        f"{weapon} 流程中捕获一次，即可为之后所有武器补齐：",
        "",
    ]
    uncal = [p for p in global_parts if p.completed_at_sequence == 0]
    if uncal:
        for p in uncal:
            lines.append(f"- **第 {p.part} 部分——{p.name}** → 记录 `CompletedAtSequence`："
                         f"`____`（该步骤报告完成时立刻运行 `/relic questwork`）")
    else:
        lines.append("- _无——每个 GlobalPart 都已有 CompletedAtSequence。_")

    lines += [
        "",
        "## 按游玩顺序排列的序列图（预期值来自 GlobalParts——逐项核对）",
        "",
        "| 部分 | 步骤 | 预期序列 | 你的捕获 |",
        "|---|---|---|---|",
    ]
    for p in global_parts:
        exp = []
        if p.active_from_sequence:
            exp.append(f"激活 {p.active_from_sequence}")
        exp.append(f"完成 {p.completed_at_sequence}" if p.completed_at_sequence else "完成 ?")
        cap = "**记录序列 ___**" if p.completed_at_sequence == 0 else f"核对序列 {p.completed_at_sequence}"
        lines.append(f"| {p.part} | {p.name} | {', '.join(exp)} | {cap} |")

    if job:
        lines += [
            "",
            f"## {jobname} / {weapon} 的具体目标",
            "",
            f"- **据点**（破损武器 + 24 只蛮族讨伐，第 5 部分）：{job['broken_weapon']}",
            "- **蛮族——任务文本按精确名称判定**（杀错相似怪不会计数）：" +
            "、".join(f"`{b}`" for b in job["beastmen"]),
            f"- **职业武器**（第 2 部分）：{job['class_weapon']}  ·  **镶嵌 ×2：** {job['materia']}",
        ]

    skel = f"`tools/generated/questpaths/{masked_id}_复苏的上古武器（{weapon}）.json`" if masked_id \
        else "`tools/generated/questpaths/` 中对应的骨架"
    lines += [
        "",
        "## 把捕获结果写回去",
        "",
        "1. 把每个记录的 `CompletedAtSequence`（以及带门禁试炼的 `ActiveFromSequence`）",
        "   写入 `Relicable/BaseRelic/BaseRelicData.cs` → `GlobalParts[part]`。",
        "   这些值共享，因此只需做一次。",
        "2. *（可选，用于完整序列路径）* 用捕获结果补全",
        f"   {skel} 的中间序列，然后移入 `Relicable/Data/questpaths/`。",
        "3. 递增 csproj 版本（3 个字段），然后重新运行",
        "   `python tools/validate_quest_tables.py --check`。",
        "",
        "_提示：`/relic questwork` 还会打印当前任务的六个工作字节。若想编写",
        "`CompletionQuestVariablesFlags` 以获得子序列精度，可在每一步记录",
        "`high`/`low` 半字节值（可选）。_",
        "",
    ]
    return "\n".join(lines)
