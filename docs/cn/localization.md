# 国服本地化与功能性名称

> 适用于当前 `1.6.0.1` 国服分支。代码是事实源；此表记录运行时依赖的名称映射。
> 不写行号，引用代码时使用 `文件:符号`。

## 官方术语

| 英文 | 中文 | 依据 |
|---|---|---|
| Relic（+0，初始古武） | 上古武器 | 任务「复苏的上古武器」、物品名 |
| Zenith（+1） | 天极 | 物品后缀「·天极」 |
| Atma（+1.5） | 魂晶 | 物品「室女之魂晶」等 |
| Animus（+2） | 魂灵 | 物品后缀「·魂灵」 |
| Novus（+3） | 新星 | 物品后缀「·新星」 |
| Nexus（+4） | 镇魂 | 物品后缀「·镇魂」 |
| Braves（+5） | 黄道 | 任务「踏上黄道的征途」 |
| Zeta（+6） | 究极 | 物品后缀「·究极」 |
| Mahatma | 圣魂 | NGA 攻略与任务用语 |
| Trials of the Braves | 黄道文书 | 任务名 |
| Sphere Scroll | 天球书卷 | 物品「圣剑天球书卷」等 |
| Thavnairian Mist | 萨维奈灵药 | 物品表 |
| Alexandrite | 星光变石 | 物品表 |
| Furnace | 冶炼炉 | EObjName / NGA 攻略 |

旧版 NGA 攻略写作「魂武」「本我」等，属于 4.x 译名或俗称；代码统一使用当前表名。

## 功能性名称

| 位置 | 国服规则 |
|---|---|
| `BaseRelicCatalog` | 任务前缀「复苏的上古武器」；`Key()` 折叠全角括号/冒号，与 ASCII 拼接对齐 |
| `RelicWeaponStages` | 阶段后缀「·天极 / ·魂晶 / ·魂灵 / ·新星 / ·镇魂」；半成品「<武器>半成品」 |
| `MateriaCatalog` | 魔晶石基础名与「壹型…伍型」等级 |
| `AnimusBookData` | NPC「古·茱萨娜」；地点「摩杜纳」 |
| `NovusData` | 「神秘地图」「星光变石地图」「挖掘」「解读」「奥里亚娜」 |
| `BaseRelicData` | 任务/物品/副本名；关键物品（无限城的石板、伊弗利特之火、迦楼罗之风、泰坦之土） |
| `BravesData` | 材料、奖励与副本 `ContentFinderCondition` 名 |
| `Leve*` 表 | 理符名、目标怪、诱饵物件、护送 NPC；巡逻标记「巡视地点」 |
| `QuestPathLoader` | 上游路径文件名仍是英文武器名，通过别名表映射职业 |

注意：

- 副本名必须使用 `ContentFinderCondition` 的中文名，不能用 `PlaceName` 的地点名。
- 十个古武宝箱的 `EObjName` 全部是「宝箱」；`QuestCoffer.ObjectName` 也统一为「宝箱」，
  匹配以 `DataId` 为主。
- 同名关键物品可能对应多行 `EventItem`；`BaseRelicCatalog` 保留全部候选并逐行检查。
- 天球书卷识别使用包含「天球书卷」，不依赖固定前缀。

## 菜单与原生指令

Addon 内部名不翻译，只匹配显示文本。本分支已加入中文关键词并保留英文兜底：

- 加尔赞强化：`强化“上古武器·天极”`、`强化“上古武器·魂晶”`、`强化“上古武器·魂灵”`、
  `将“上古武器·新星”绝灵化`、`强化“上古武器·新星”`、`调整…`、`再铸“黄道武器”`
- G'Jusana 换书：兑换、黄道、火天/水天/风天/土天、剑/盾
- 奥里亚娜兑换：特殊武器；跳过神秘地图/放弃/取消/离开
- 雇员：委托或取出物品 / 退出
- 理符板：大国防联军 / 理符 / 领取报酬
- 寻宝：神秘地图

原生文本指令：

| 代码命令 | 国服可用 | 说明 |
|---|---|---|
| `/marking attack1 <t>` | 是 | 别名 `/标记`、`/mk` |
| `/enemysign attack1 <t>` | 否 | 仅国际服；`GameActions` 按语言选择 |
| `/levelsync on/off` | 是 | 别名 `/等级同步`、`/lsync` |
| `/beckon motion` | 是 | 别名 `/招手` |
| `/gearset change` | 是 | 套装同步走 `RaptureGearsetModule`，不发指令 |

## 对象名与 FATE 特例

- FATE 610「百灵啼遭遇战」由「千里眼 米安娜」生成；`FateSpawnerNpc[610]` 必须使用该名称。
- FATE 633「鸟人军采伐所强攻战」优先破坏「起风珠」；普通风爪剑士/守卫黑狼不计完成。
- Necrologos 理符触发物是「奇怪的羊皮纸」。
- 理符板领奖菜单是「领取报酬」。
- Animus 静态目标 JSON 的怪物名必须是国服 `BNpcName`。

## 传送与导航

- 跨图传送统一走 Lifestream IPC；旧传送券配置仅兼容保存配置，不再读取。
- `AetheryteForTerritory(territory, queuePosition)` 在目标坐标已知时选择最近水晶；
  西拉诺西亚等双水晶区域不能只取最低行 ID。
- `Mount.IsSummoning` 期间暂停导航；`Flight.Allowed` 要求已上坐骑或已在飞行。
- 理符完成/返回提示/收奖励交接期间，`LeveReturn.NavigationHold` 与 `NpcInteractor`
  阻止在过场加载中重新下发路径。

## AutoDuty

国服版本把配置放在嵌套路径：

- `Meta.DutyModeEnum`
- `Meta.Unsynced`
- `DutyConfig.AutoExitDuty`

顶层字段会报 `Unable to find config`，导致解限不生效。


