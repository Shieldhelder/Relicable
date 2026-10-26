# Relicable 当前局限性与可协作点

> 适用版本：`1.6.0.5` CN 分支  
> 用途：给协作者排查/接手用，不是完整 bug 列表。  
> 标记：**[确认]** 代码/日志已证实；**[推测]** 需要日志复现；**[缺数据]** 需要游戏数据/名单；**[待实测]** 代码路径存在但未完整跑过。

## 先说结论

当前最影响“无人值守闭环”的问题：

1. 阶段之间可能接不上，完成后不自动进入下一把（第 1、7、8 节）。
2. 诗学不足时直接失败，不会去补诗学（第 1.4 节）。
3. 下坐骑/落地在 2.0 大地图上不稳定，洞内和蜥蜴人领地尤其明显（第 4 节）。
4. FATE 的状态机/引导刷新过快会卡顿，vnav 异常时缺少恢复兜底（第 3.2、3.4 节）。
5. FATE 只看当前服/当前区域，没有接入 Sonar 之类的跨区域 FATE 数据（第 3.6 节）。
6. 雇员取回必须到雇员铃；Novus 自动镶嵌仍是 experimental（第 5、6 节）。
7. 基础古武的 class weapon（职业武器 + 两颗叁型魔晶石）仍是玩家准备（第 9 节）。

---

## 1. 阶段接续、自动购买、星光变石

### 1.1 不同阶段之间可能中断 **[确认/推测]**

古武每个阶段结束通常会把武器交回，而且经常是**未装备**状态。阶段判定主要依赖：

- `GameState.EquippedRelicStage()`：看**装备中**的武器；
- `GameState.HighestHeldRelicStage()`：看手、兵装库、背包中的最高阶段；
- `RelicStageMemo`：换装窗口内临时记住阶段，避免读成 `None`。

可能出现的现象：

- 阶段完成瞬间读成 `None`，控制器选到别的阶段/别的职业；
- 基础古武 → Zenith → Atma → Animus → Novus → Nexus → Braves → Zeta 之间某一步不自动接续；
- 完成后不自动开始下一阶段/下一把；
- 重新 `Start` 后重复已完成阶段，或停在没有 active objective 的状态。

相关代码：

- `Relicable/Model/RelicStage.cs`
- `Relicable/Steps/GameState.cs`
- `Relicable/BaseRelic/RelicStageMemo.cs`
- `Relicable/Controllers/RelicController.cs`
- `Relicable/BaseRelic/ZodiacQuestState.cs`

需要复现信息：完成的是哪个阶段、武器在哪个容器（手/兵装库/背包/雇员）、是否装备、下一阶段实际选中了什么。

**1.6.0.4 起：新星 → 镇魂的绝灵化是刻意的手动门 [确认]**

- 75 镶嵌完成并在北森交付新星后，`nexus-soulglaze` 会主动 `ManualStop`，
  不会直接进入光之力刷取；主窗口会提示去加尔赞完成「注入武器的灵魂」和
  「将“上古武器·新星”绝灵化」。
- 骑士必须剑、盾都绝灵化；提示文本会明确写出。
- 玩家完成后再次 `/relic start`，才会进入 `nexus-light-farm`。
- 该确认按“职业 + 当前新星物品”记录在本次会话；插件重载后会重新提示一次，
  这是为了避免重复武器误跳过。

### 1.2 自动购买不完整 **[确认]**

- **市场板自动购买没有做**：基础古武的职业武器/魔晶石只给市场板搜索链接和 Artisan 清单，不会自动扫板、比价、购买。见 `README.md:40`。
- 已有的是“指定 NPC 固定购买”：
  - `BuyRelicBookExecutor`：G'Jusana 买书；
  - `BuyRadzOilExecutor`：Auriana 买油；
  - `AurianaPoeticsShop`：Auriana 的诗学兑换（地图、灵药等）。
- 这不等于市场板/雇员/多渠道自动采购；后者仍是空缺。

### 1.3 星光变石/自动挖宝未完整验证 **[待实测]**

- 星光变石 = Alexandrite，属于 **Novus（新星）** 阶段，主要用于填 Sphere Scroll。
- 代码路径已存在：
  - `Relicable/Steps/TreasureMapExecutor.cs`（`StepType.RunTreasureMaps`）
  - `Relicable/Data/relics/novus_alexandrite_farm.json`（目标 75 个，`AlexandriteCount`）
  - `Configuration.AlexandriteTarget`、`Configuration.EndlessTreasureMapFarm`
- 流程：买神秘地图 → 解读 → 传送 → 到点 → `Dig` → 开宝箱 → 清怪 → 下一张。
- 目前未由测试者完整跑过（星光变石已提前挖完）。
- 2026-10-24 已在 1.6.0.3 修复：`EventItem 2001223` 改用 `Singular`/稳定 ID 解析；已解读与未解读地图分开计数；持有已解读地图时禁止再次 `Decipher`；仍待完整 75 个循环实测。
- 可复用/参考：`AutoTreasureHunt`。注意 `TreasureMapExecutor` 把 Decipher/Dig/开箱视为 live-client seams（`TreasureMapExecutor.cs:29-32`），地图 flag、Globetrotter、`Dig` 动作和宝箱 `ObjectKind.Treasure` 都是版本敏感点。

### 1.4 诗学不足会直接失败，不会去补诗学 **[确认]**

当前所有诗学购买都是“有就买，没有就失败”，没有诗学农场：

- `AurianaPoeticsShop` 负责 Auriana 的诗学兑换；购买失败/诗学不足时会记录“Either you are short on Poetics...”并返回 `Failed`（`AurianaPoeticsShop.cs:149-175`）。
- `AcquireZenithMistExecutor` 的注释写着 “Poetics are farmed”，但实际只做：背包 → 雇员缓存 → Auriana 购买；不足就失败，不会去刷。
- `BuyRelicBookExecutor`：买书需要诗学；不足直接失败。
- `AttachMahatmaExecutor`：Remon 每个圣魂 50 诗学；不足时失败（`AttachMahatmaExecutor.cs:148-170`）。
- Braves 的灵峰泉水每个 200 诗学；`BravesPlanner` 只统计/展示诗学成本，不负责农场。
- 没有“诗学不足 → 去打日随/狩猎/副本/等刷新 → 回来继续”的闭环。

可帮忙方向：

- 定义诗学来源优先级（日随、狩猎、副本、雇员/市场？）；
- 或者在诗学不足时明确停下并给出可执行的补诗学建议，而不是只报错。

---

## 2. 理符

理符 filler 已按优先级优化，但仍有“不拟人”的问题 **[确认/推测]**：

- filler 选择顺序、巡逻/引导/诱饵/怀柔等边界；
- 移动/交互节奏；
- 护送、看门犬、焚书等非纯战斗理符的异常处理。

相关：

- `Relicable/Steps/Interaction/LeveRunner.cs`
- `Relicable/Controllers/RelicController.cs`
- `docs/黄道文书-理符任务优化.md`

需要：具体理符名/ID + 当时目标 + 日志片段，才能判断是路径、交互还是状态机问题。

---

## 3. FATE

### 3.1 需要交纳物品的 FATE 无法完成 **[缺数据/确认]**

- `ParticipateFateExecutor` 主要处理：找 FATE → 进场 → 打怪 → 等 FATE 结束/credit；没有通用的“向 FATE NPC 交纳物品”步骤。
- 需要：
  - 这类 FATE 的 ID/名称/区域；
  - 交纳对象、物品、对话/菜单链；
  - 或者从 DailyRoutines（DR）模块提取对应实现/数据。

相关：`Relicable/Steps/ParticipateFateExecutor.cs`、`Relicable/Steps/Interaction/NpcInteractor.cs`。

### 3.2 引导任务/状态机刷新过快导致卡顿 **[推测/需日志]**

FATE 引导 NPC、状态切换、对话/菜单、Mount/Landing 状态在逐帧 tick 中反复变化时，可能出现：

- 同一帧内多次 `MoveCloseTo` / `Stop` / 上下坐骑；
- Rotation/CombatAssist 反复开关；
- 人物“疯狂卡顿”。

相关：`ParticipateFateExecutor`、`FateSyncGuard`、`NpcInteractor`、`Mount`、`NavmeshIpc`。

需要：卡顿时段的 trace，重点看 1 秒内重复的 `MoveCloseTo`/`Stop`/`Mount`，以及具体 FATE/引导任务名。

### 3.3 缺少 2.0 高血量成就 FATE 排除名单 **[缺数据]**

机制已有：

- `Configuration.FateExclusionList`（PIPE 分隔、按 FATE 名称大小写不敏感子串匹配）
- `/relic config` 中的 FATE 排除输入

缺的是名单：2.0 成就 FATE 中血量过高、solo 打不动的需要逐条列出。你提到的“北萨的魔界花/右上角”需要确认 FATE 名称和 ID；当前只按名称，不按 ID/等级/血量。

可帮忙：整理 `名称|ID|区域|备注` 排除表，最好能扩展为按 ID 排除。

### 3.4 vnav 寻路异常且无法恢复 **[确认/推测]**

FATE 场景存在：

- 目标在不可达 mesh/水边/崖上；
- 路径计算完成但角色不动；
- `Stop` 后 vnav 仍自行重发（`docs/Vnav移动时序与Stop分析.md`）。

现有 `ApproachStuckMs` / `_stuckMob` / `_stuckFate` 只覆盖部分情况；书内指定 FATE 通常不能随便跳过。没有全局“vnav 无进展 → 重载 mesh / 重置路径 / 换目标”的兜底。

需要：出问题时的坐标、FATE、`MoveCloseTo`/`Path.MoveTo`/`Stop` trace。

### 3.5 障碍物导致卡顿 **[确认/推测]**

2.0 地图障碍物多，vnav 反复重新寻路、贴墙、绕障失败时表现为顿挫。与 3.4 是同一类问题的不同表现；需要区分“路径算不出”“路径算出但走不动”“走到一半被障碍卡住”。

### 3.6 FATE 只看本服/当前区域，没有接入 Sonar **[确认]**

- 当前 FATE 数据来自游戏内的 FATE 表（`ParticipateFateExecutor` / `Fates`），只能看到**当前区域、当前服务器**的活动 FATE。
- 代码里没有 Sonar / 跨区域 FATE 通知的 IPC 或订阅；搜索不到 `Sonar` 相关实现。
- 影响：
  - 目标 FATE 不在当前区域/当前服时，只能传送过去等，或按 `FateRotateSeconds` 轮换；
  - 无法提前知道其他区域/其他服有哪些 FATE，无法做跨区域最优安排；
  - 对 Atma 这种“任意 FATE”模式，缺少外部 FATE 数据会降低效率。

可帮忙方向：

- 接入 Sonar 的 FATE 通知/IPC（如果可用）；
- 或从 DR 模块/其他插件抄 FATE 数据源；
- 明确“只本服”是否符合预期，还是需要跨服规划。

---

## 4. 下坐骑的全局问题

当前下坐骑/落地主要靠：

- `Mount.EnsureGrounded` / `LandingSession`（候选 pad、空中下坐骑、走到 pad）
- `Flight.NoFlyAreas` / `ApproachAreas`

问题 **[确认]**：

- 2.0 地图非常大、障碍物多，vnav 在落点附近经常出现意外；
- 拉诺西亚外地洞内、南萨纳兰蜥蜴人领地有大量奇怪障碍物/层级；
- 找不到通用、稳定的落点策略，现在的实现更像针对具体点的补丁集合。

“走 DR 发包下坐骑”是一个可能方向，但即使能下坐骑，也未必解决落点/后续寻路，所以不能根治。

可帮忙方向：

- 提供失败点的最小复现（坐标/区域/坐骑状态/落点候选/日志）；
- 对比 DR 的下坐骑实现；
- 设计“落地 pad 评分 + 失败后全局重载 mesh”的兜底。

---

## 5. 魔晶石/星光变石镶嵌没有完全自动化

已有：

- `MeldNovusRouteExecutor` / `NovusActionRunner`
- `MateriaPlanner` / `MateriaRouteOptimizer`
- `Configuration.EnableAutoMeld`，但代码和 UI 都标为 **experimental**。

未完全自动化的原因 **[确认]**：

- 需要背包里有路线所需的魔晶石；
- 需要 Sphere Scroll 在背包里；
- 需要驱动 `RelicSphereScroll` 的镶嵌窗口/回调布局；
- 星光变石农场本身尚未完整验证；
- 失败时只能停下并提示“查看日志/打开窗口”。

相关：`Relicable/Steps/NovusExecutors.cs`、`Relicable/Novus/NovusActionRunner.cs`、`Relicable/Windows/NovusWindow.cs`、`Configuration.EnableAutoMeld`。

需要：一次完整的“有材料 + 有书 + 开窗口”实测日志。

---

## 6. 雇员取回必须手动去雇员铃

- `RetainerFetchRunner` / `FetchBravesMaterialsExecutor` 可以驱动“走到雇员铃 → 交互 → 取物”，但前提是能到铃、能打开雇员。
- 如果 `AutoWithdrawFromRetainers` 关闭，或当前环境无法召唤/打开雇员，就只会**列出要拖的物品**，需要玩家手动去铃。
- 相关：`Relicable/Steps/FetchBravesMaterialsExecutor.cs`、`Relicable/Novus/RetainerFetchRunner.cs`、`AutoRetainerIpc`。

可帮忙：确认 AutoRetainer 是否能远程召唤/打开雇员，或补一个“铃交互失败”的明确状态。

---

## 7. 古武完成时不能自动完成黄道武器并放入背包、进入下一把

当前完成一把后，主要靠配置的 `RelicTargetCount` / `RepeatCompletedStages` / 已完成 objective 记录决定是否继续。

没有做到 **[确认/缺行为定义]**：

- 自动完成最终黄道武器；
- 自动放入背包/装备；
- 自动开始下一把；
- 在“数量 > 1”时无缝切换职业/武器。

相关：`RelicController` 的阶段选择、`GameState` 的持有数量判断、`Configuration.RelicTargetCount`。

需要先定义期望行为：完成后是放背包、装备、还是直接下一把？下一把是否自动切换职业？

---

## 8. 开始时古武不在装备状态，无法检测归属阶段

- 阶段读取主路径是 `GameState.EquippedRelicStage()`；未装备时可能读 `None`。
- `HighestHeldRelicStage()` 会扫手、兵装库、背包，但不是所有选择路径都以它为主；`RelicStageMemo` 只在特定换装窗口内兜底。
- 结果：开始前如果古武在背包/兵装库/雇员处，可能无法判断“这是哪把、哪个阶段”，从而选错阶段或停下。

可帮忙：设计启动扫描（手/兵装库/背包/雇员快照）→ 推断 job+stage，并明确“未装备但持有”时的选择规则。

---

## 9. 基础古武的 class weapon 步骤

属于 **A Relic Reborn / 基础古武（`RelicStage.Relic`）**。

具体是任务序列 **3** 的 class weapon 交付：

1. 拿到当前职业对应的基础/破损武器；
2. 玩家自行**购买或制作职业武器**；
3. **镶嵌两颗指定的叁型魔晶石**；
4. 交给盖罗尔特（Gerolt）。

任务日志只检查交付的武器，不单独追踪“购买/制作/镶嵌”，所以插件只提供市场板链接 + Artisan 清单，不能自动完成（`README.md:40`；git `21d5101`）。

这是当前**唯一明确保留的“玩家准备”步骤**。

---

## 10. 建议的协作优先级

**P0：影响整条线的**

1. 阶段边界中断/错阶段（1.1、8）
2. 诗学不足闭环（1.4）
3. 下坐骑/落地全局稳定性（4）
4. FATE 状态机卡顿与 vnav 无法恢复（3.2、3.4）

**P1：有代码路径但缺数据/验证的**

5. FATE 交纳物品任务（3.1）
6. 2.0 高血量成就 FATE 排除名单（3.3）
7. 星光变石自动挖宝实测（1.3）
8. Novus 自动镶嵌实测（5）
9. 雇员铃取回（6）
10. Sonar/跨区域 FATE 数据（3.6）

**P2：产品行为定义**

11. 完成后自动下一把（7）
12. 市场板自动购买（1.2）
13. 基础古武 class weapon 自动化（9）

---

## 11. 给帮忙的人最少需要的信息

- 阶段/职业/当前装备武器/武器实际所在容器；
- 目标 FATE 或理符的名称 + ID；
- 出问题时的 `dalamud.log` 时间段和 `relicable-trace.log`；
- 是否使用 AutoRetainer / AutoTreasureHunt / DR / Sonar；
- 期望行为（例如“完成后应该自动放背包还是装备”）。

日志位置：

```text
%APPDATA%\XIVLauncherCN\dalamud.log
%APPDATA%\XIVLauncherCN\pluginConfigs\Relicable\logs\relicable-trace.log
```

调试入口：`/relic config` → 调试。诊断在调试页顶部。

