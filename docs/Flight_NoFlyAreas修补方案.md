# Flight_NoFlyAreas 修补方案

> 版本：1.6.0.1　整理时间：2026-10-24
>
> 状态：设计稿，**未实施**。本文只固定方案，不改代码。
>
> **最终决策（2026-10-24）：不做全局移动模式，采用局部修补。**
> 只改 `KillTarget` 的拉外进洞路径；P1–P3 是地面路点，使用
> `Path.MoveTo([P1,P2,P3], fly=false)` 一次性跟随，不引入全局
> `MovementController`/`TravelDecision`；出问题优先增加路径点/绕行。

## 1. 背景

`KillTarget` 在“无目标”时会导航到目标书的生成点。部分目标生成点在洞内/分层区域，vnav 从洞外直接规划到洞内点会失败：

```
Queueing move-to <141.250, 27.750, -699.500> within 3y
Failed to find a path ... failed to find polygon on a mesh
```

玩家手工进入洞穴后恢复正常，说明问题是**洞内外 navmesh 不连通/未激活**，不是线程死锁，也不是坐骑 `MoveTo` 配置错误。

## 2. 现状

### 2.1 NoFlyAreas

`Relicable/Steps/Flight.cs` 已有：

```csharp
(180, 22.5f, 7.5f, 220f) // U'Ghamaro Mines, Outer La Noscea
```

- territory 180，地图中心 (22.5, 7.5)，世界半径约 220y；
- 语义：**禁飞区**，只用于 `ZoneAllowsFlight` / `Flight.Allowed`；
- 注释明确是“generous approximation”，为了覆盖矿洞同时尽量不影响外面；
- 它**不代表洞内形状**，也不提供入口坐标。

### 2.2 KillTarget 无目标分支

```
step.Position
  → LandableFloorForMapPoint
  → EnsureMounted
  → MoveCloseTo
  → 到达后 SearchOutward
```

它不知道“必须先走洞口”，所以洞内外跨 mesh 时无限重试。

## 3. 决策

采用**方案 A（局部修补版）**：

- 新增独立的 `ApproachArea`，不直接复用 `NoFlyAreas` 的判断函数；
- 初始中心/半径可以复用 U'Ghamaro 的值，但以后可以单独调整；
- 不按怪物行 ID 写死；`MonsterNoteTarget 423` 只是当前测试目标；
- 生成 `KillTarget` 时，如果目标位置落在某个 `ApproachArea` 内，就填入
  **ApproachPath（有序地面路点列表）**；
- 只在 `KillTarget` 的“无目标、前往生成点”分支使用；
- **不引入全局 MovementController/TravelDecision**；
- 出问题优先增加路径点/绕行，不扩大改动面；
- `NoFlyAreas` 保持原样。

用户已确认：少量洞外目标被区域判定带入入口、产生一点步行/摇摆，可以接受；优先保证洞内目标可达。

## 4. 数据模型

```csharp
record ApproachArea(
    uint Territory,
    Vector3 CenterWorld,
    float Radius,
    IReadOnlyList<Vector3> ApproachPath);
```

- `CenterWorld` 用世界坐标；
- `ApproachPath` 是验证过的地面路线点，按顺序；
- 一个区域一条路径；不同分支可配置多个 `ApproachArea`；
- 当前只给 U'Ghamaro / 423 这类目标使用，其他目标不填。

### 与 423 的关系

`MonsterNoteTarget 423` 是当前 `精英巡逻员` 的行：

- `RelicNote` 第 7 本 → `MonsterNoteTargetCommon` 包含 423；
- `MonsterNoteTarget 423` → `BNpcName 2518` = 精英巡逻员；
- `BraveBookPositions.Monsters[423]` 当前是 `(180, 30, 23.9, 7.7)` → 世界 `141.25, 27.75, -699.50`。

**这个 58y 差异不是坐标错误**：服务器在玩家接近前不下发怪，怪也会移动/随机分布。  
P1–P3 的作用是把玩家带进下发/可探测范围；到了附近再正常锁定目标，不要求 authored 坐标等于活怪位置。

## 5. 生成器

在 `RelicNoteDataGenerator` 生成 `KillTarget` 时：

1. 先算 `monsterPos = BraveBookPositions.MonsterWorld(targetRef.RowId)`；
2. 用 `monsterPos` 的 XZ + territory 查 `ApproachArea`；
3. 命中则：

```csharp
monsterSteps.Add(new StepData
{
    Type = StepType.KillTarget,
    Count = 3,
    TargetName = monsterName,
    Position = monsterPos,
    ApproachPath = area.ApproachPath,
});
```

未命中时 `ApproachPath` 保持 `null`，行为与现在完全一致。

## 6. KillTarget 执行顺序

同一 `KillTarget` 步骤（`Count=3`）内：

```text
Start
  → 确保无 pending SimpleMove
  → Path.Stop
  → Path.MoveTo(P1,P2,P3, fly=false) 一次跟随
  → 等 IsRunning=false
  → 等 Mounted && !InFlight
  → 地面 MoveCloseTo(step.Position) / SearchOutward
  → 目标 A → 目标 B → 目标 C
  → Complete
```

规则：

1. `_approachDone` 每步只置 true 一次；
2. 目标已加载（`haveTarget=true`）时直接走目标分支，**跳过 Approach**；
3. 目标 A 死后、B 未加载、`ResetSearch`、`_travelLockId` 重置、战斗结束，都**不清** `_approachDone`；
4. 只有 `Start`/`Stop`、目标步骤变化、territory 变化才重置；
5. P1–P3 是地面路点，**不走 fly=true**；
6. `Path.MoveTo` 不做 pathfinding；P1–P3 必须是安全折线，需要更多点就加点；
7. 如果目标在 Approach 途中加载，进入正常 target 分支，并视为已过入口。

### 防止 A→入口→B 摇摆

关键是**入口不进入目标循环**：

- 入口只在“本步尚未过入口且无目标”时执行；
- 目标切换、搜索、黑名单都不触发入口；
- 所以正常洞内连杀不会回入口。

## 7. 出口/离开处理

### 7.1 传送离开/换区

- `Start` 重置；
- 增加 territory 变化检测：territory 变了就重置 `_approachDone`；
- 回到区域后重新走一次入口。

### 7.2 同地图从洞内走到洞外

- 如果 `haveTarget=true`：直接走目标，不回入口；
- 如果无目标且去 `step.Position` 持续没有进展/路径失败：
  - 允许**重新走一次入口**（`_reapproachCount` 上限 1，或冷却 30s）；
  - 再失败则 `Failed`/replan，不无限循环；
- 洞外少量绕行/摇摆可接受（已确认）。

### 7.3 下一步在洞外

- 当前 KillTarget 完成 3 次击杀后 step 结束，`Stop` 停导航；
- 下一步通常由控制器重新规划（多数是传送）；
- 如果下一步确实同图走出洞，且 vnav 不连通，需要单独的“出口锚点”或传送，不属于本方案的入口逻辑。

## 8. 影响范围

- 只有 `ApproachPosition != null` 的 `KillTarget` 步骤；
- 只影响“无目标、前往生成点”的分支；
- 普通目标、FATE、理符、战斗/救援逻辑不变；
- `NoFlyAreas` 不变，U'Ghamaro 内继续禁飞；
- 区域判定可能让少量洞外目标也走入口，接受少量步行/摇摆。

## 9. 待确认

1. U'Ghamaro 的 `ApproachPosition` 精确世界坐标；
2. 一个入口是否覆盖该区域所有书内怪；还是需要多个入口；
3. 单点是否足够，还是需要“洞口 → 洞内第一段 → 目标”两个点；
4. 之后是否推广到其他洞内/分层区域（例如其他矿洞、洞穴）；
5. 失败重试上限/冷却的最终值（建议重新接近 1 次/30s）。

## 10. 验证

1. 从 aetheryte 出发，确认第一段能到 ApproachPosition；
2. 进入后确认到 `step.Position` 的 path 成功；
3. 连续击杀 3 只，确认不会回入口；
4. 手动出洞再回来，确认最多重新接近一次；
5. 日志确认不再出现每秒重复的 `failed to find polygon`。

## 11. vnav 过渡机制补充（2026-10-24）

源码：`D:\Workspace\AI\github\ffxiv_navmesh\vnavmesh`

### 11.1 move → fly

`FollowPath.Update` 已有显式过渡：

```csharp
if (DesiredPosition.Y > player.Position.Y
    && !InFlight && !Diving && !IgnoreDeltaY)
{
    if (Mounted)
        ExecuteJump();      // 连续跳跃触发起飞
    else
        Movement.Enabled = false;
}
```

- 请求 `MoveTo(dest, fly=true)` 时，vnav 先做 `PathfindVolume`；
- `FollowPath.Move(..., ignoreDeltaY: false)`；
- 玩家在地面、已骑乘时，vnav 会先 `ExecuteJump` 抬升，再通过 Fly hook 的 `Up` 输入起飞；
- 这部分**可以直接复用**：`EnsureMounted` + `MoveCloseTo(..., fly=true, ...)`，不需要插件自己写起飞。

### 11.2 fly → move

vnav **没有显式的“降落/下坐骑”分支**：

- 请求 `fly=false` 时，路径来自 `PathfindMesh`；
- `FollowPath.Move(..., ignoreDeltaY: true)`；
- `OverrideMovement` 的 Walk hook 和 Fly hook 仍同时启用；
- Fly hook 的 `DirectionToDestination(true)` 会继续计算垂直输入：目标在下方就向下压，玩家会下降；
- 触地后 `InFlight` 变为 false，Walk hook 接管水平移动；
- 全程**不调用 Dismount**，vnav 也不保证选择安全落点。

所以：

- vnav 的 fly→move 是**隐式下降**，不是正式 landing；
- 插件层的 `Mount.EnsureGrounded` 才是“落地 + 下坐骑”，不要拿它做移动过渡；
- 要“保持坐骑落地”，需要插件自己等待 `Mounted && !InFlight`，不能依赖 `IsGrounded()`（它要求 `!Mounted`）。

### 11.3 Stop 与 pending 路径

`Path.Stop`/`FollowPath.Stop` 只清 `Waypoints`，**不取消** `AsyncMoveRequest._pendingTask`。  
pending 完成后仍会 `FollowPath.Move(...)`，旧路径会复活。  
因此“Stop → 立刻发新路径”可能被旧路径覆盖；需要：

- 等 pending 完成/取消；
- 再 Stop 一次；
- 确认 `PathfindInProgress == false && IsRunning == false`；
- 才发下一段。

### 11.4 对本方案的影响

最终过渡序列（局部修补）：

```text
等 pending 结束/取消
→ Stop
→ 确认 IsRunning/PathfindInProgress 清零
→ Path.MoveTo([P1,P2,P3], fly=false)   // 地面折线，一次跟随
→ 等 IsRunning=false
→ 等 Mounted && !InFlight（LandedMounted）
→ 地面 MoveCloseTo(洞内目标)
```

本方案仍然：
- 不修改 `NoFlyAreas` 语义；
- 只对 ApproachArea 命中目标启用；
- 入口每步一次，离开后最多重新接近一次；
- 不引入全局 MovementController。

## 12. 诊断日志补充

参考 `AutoPersistentPot/Src/Diagnostics.cs` 与现有 `Relicable/Diagnostics/DiagnosticsPack.cs`。

### 12.1 写入插件配置目录，不写设置 JSON

确认目标目录：

```text
ConfigDirectory = %APPDATA%\XIVLauncherCN\pluginConfigs\Relicable\
TraceFile       = Path.Combine(ConfigDirectory, "logs", "relicable-trace.log")
                = %APPDATA%\XIVLauncherCN\pluginConfigs\Relicable\logs\relicable-trace.log
```

`ConfigDirectory` 本身是 `...\Relicable\` 目录，不是文件；`logs\relicable-trace.log` 是它下面的新建子路径。  
也就是说我们说的是同一个最终文件，不是两个不同的位置。

做法：

- 主线程把 `PluginInterface.ConfigDirectory` 注入给诊断模块（参考 AutoPersistentPot 的 `ProvideConfigDir`）；
- 内存 ring buffer，容量 **20000** 条；
- 后台每 **10s** 把“自上次写入后的新条目”追加到 `logs\relicable-trace.log`；
- 每条带单调 `Sequence`，写入游标 `_lastWrittenSequence`，只写新条目，不重复；
- 每次插件启动写一行 session header（时间、版本、territory），跨重启也能区分；
- 打包按钮先 flush 剩余条目，再把该文件放进 zip；
- `dalamud.log` / `dalamud.old.log` 沿用现有做法：**只读 + FileShare.ReadWrite 流式复制**，作为独立文件放进包内，不合并、不去重；
- 设置 JSON（`Relicable.json`）继续只放设置，打包时照常收录，但日志不进入设置文件。

### 12.2 Trace 字段

同 `Vnav移动时序与Stop分析.md`：时间、调用点、from/dest、距离、请求 fly、Mounted/InFlight、区域标记、pending/IsRunning、Stop 后是否复活、最终 mode。

### 12.3 原则

- 先加诊断，不改移动行为；
- 局部修复 U'Ghamaro；
- 对比非 U'Ghamaro 的 trace，确认没有行为漂移；
- **暂不**抽象成公共 `TravelDecision`/`MovementController`；
- 出问题优先增加路径点/绕行，而不是扩大全局改动面。

## 13. 验收与调试入口（U'Ghamaro）

### 13.1 采集到的进洞路径

玩家进入洞内时的三段移动坐标（世界坐标，按顺序）：

```
P1  (70.767356872559, 55.549869537354, -515.07763671875)
P2  (75.306083679199, 53.005912780762, -540.21246337891)
P3  (81.28052520752,  39.90518951416,  -573.54010009766)
```

建议：

- 不要只用一个 `ApproachPosition`；它是 **ApproachPath（有序地面路点列表）**；
- 用一次 `Path.MoveTo([P1,P2,P3], fly=false)`，不要逐点 `MoveCloseTo`；
- P1–P3 是玩家步行路线，必须保证每段直线安全；不够就加点；
- 每个点记录“实际 Mounted/InFlight、是否等待 pending、是否回头”；
- P1 可能在 NoFly 圆内，但这不矛盾：它是地面路点，不是飞行目标；
- 模式切换只允许发生在安全点。

### 13.2 调试场景

“拉外” = **拉诺西亚外地（Outer La Noscea）**，不是“拉到外面”。

现有调试页新增一个“拉外进洞 / 目标”区，至少包含：

| 场景 | 行为 | 目的 |
|---|---|---|
| A. 拉外特定 enemy | P1→P2→P3→423「精英巡逻员」，到达后锁定并战斗 | 验证拉外进洞 + 完整正式流程 |
| B. 非拉外特定 enemy 对照 | 选一个其他地图的特定 enemy，不应触发 ApproachArea/NoFly | 验证不影响普通地图目标 |
| C. 拉外只导航 | 同一路径到目标点，但不主动战斗 | 隔离移动/模式切换问题 |
| D. 拉外 / 非拉外 路径对比 | A 与 B 各跑一次，用 trace 对比 | 验证只有拉外触发入口逻辑 |

调试驱动必须调用**正式** `ApproachPath`/`KillTarget` 逻辑；不能在 debug runner 里复制一套私有路径实现。

### 13.3 调试页要展示的内容

- 当前场景、目标 row/name（拉外: 423 / 精英巡逻员；非拉外对照: 所选目标）；
- P1/P2/P3 当前索引、距离、是否到达；
- 每段请求的 fly/ground 与 `LandedMounted` 状态；
- `PathfindInProgress` / `IsRunning` / Stop 后是否复活；
- 是否触发 `ApproachArea`、`NoFlyArea`（玩家/目标）；
- 用时、结果、失败原因；
- 可一键“导出本次 trace”。

### 13.4 验收标准

1. 从 aetheryte/入口开始，P1、P2、P3 逐点到达；
2. 不出现每秒重复的 `failed to find polygon`；
3. 不出现“先飞进洞、再回头飞、然后步行”的回头段；
4. 进洞过程中保持 Mounted，不因过渡而下坐骑；
5. 洞内目标能正常加载/锁定，完成 3 次击杀；
6. A（拉外拉怪）与 C（拉外只导航）的移动轨迹一致，差别只在最后是否战斗；
7. B（非拉外目标）完全不触发入口/NoFly 分支，移动行为与改动前一致；
8. trace 中不出现重复的 MoveTo/Stop 记录（同一 seq 不重复写入）；
9. 失败时能明确停在哪个 leg、哪一种模式、哪个 pending 状态。

### 13.5 对照方法

- A 与 C 对比：路径是否一致、是否有额外战斗导致的位移；
- B（非拉外）与 A/C（拉外）对比：是否只有拉外场景触发 Approach/NoFly；
- 修改前后对比：用同一套 trace 字段，重点看 `RequestedFly`、`Mounted`、`InFlight`、`Pending`、`StopResurrected`；
- 任何“改 A 坏 B”的迹象，先在 trace 对比中定位，再回到对应调用点。

