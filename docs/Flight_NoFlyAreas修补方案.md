# Flight_NoFlyAreas 修补方案（Relicable / ArankSweep 经验版）

> 版本：Relicable `1.6.0.5`，ArankSweep `0.3.0.0`
>
> 状态：经验总结 + 后续修补方案。Relicable 的 U'Ghamaro 基础古武与 Atma FATE 已接入；
> 本文同时记录已验证的做法、边界案例和暂不处理项。
>
> 总原则：**先局部修补，不引入全局 MovementController；没有充分理由，不改动全局移动、
> 传送、落地和 floor-snap 行为。**

---

## 1. 问题定义

洞内目标的问题不是单一的“禁止飞行”，而是三个独立问题：

1. **Flight gate**：什么时候不能给 vnavmesh 下发飞行路径。
2. **Cave destination**：目标点到底是在洞外还是洞内，是否需要走洞口。
3. **Cave approach**：从洞外进入洞内时，如何飞到 P1，再从 P1 走地面路线到 P3，最后步行接近目标。

历史问题表现为：

```text
Queueing move-to <141.250, 27.750, -699.500> within 3y
Failed to find a path ... failed to find polygon on a mesh
```

玩家手工进洞后恢复正常，说明问题是**洞内外 navmesh 不连通/未激活**，不是线程死锁，
也不是坐骑配置错误。

单纯增加“禁飞区”不能解决这个问题：禁飞区只能阻止飞行路径，不能提供洞口和 P1-P3
地面路线。反过来，只加 P1-P3 路线也不能阻止其他飞行路径重新进入洞内。

---

## 2. 设计原则

### 2.1 拆分概念，不共用一个圆

- `NoFlyArea`：禁止/降级飞行路径的区域。
- `CaveArea` / `ApproachArea`：需要走洞口中继路线的区域。
- 两者可以共享中心/半径，但**语义必须分开**。以后调整其中一个时，不应无意改变另一个。

### 2.2 目的地判定优先，当前位置判定只做起始保护

- 判断“是否要进洞”应优先看**目的地/目标点**是否在洞内。
- 当前位置判定只用于两种事：
  - 玩家已经在洞内时，跳过 P1-P3，直接洞内地面寻路；
  - 玩家在洞外时，允许先飞到 P1。
- 不建议在飞行过程中因为“当前坐标刚跨过圆边”就强制切成地面路径，否则一条本来要飞到洞外
  目标的航线会被中断，产生半空切地面、掉头或抖动。

### 2.3 进洞路线是两段式

```text
洞外
  -> 正常飞行/寻路到 P1
  -> Path.MoveTo(P1, P2, P3, fly=false) 一次跟随
  -> 等待进入 P3 且退出 InFlight / 落到地面
  -> 地面 MoveCloseTo(目标点)
```

P1-P3 是**地面折线**，不是 pathfind 结果。路线必须是玩家验证过的安全步行路线；
不够就增加路径点，不要让 vnav 自己重新规划整段洞内路线。

### 2.4 进入 P3 后强制地面

进入洞内后，后续移动不能再次调用普通 `Flight.ShouldFly` 直接起飞。调用方需要：

- 明确知道当前目标属于“洞内目标”；
- 后续 `MoveCloseTo` 传 `fly=false`；
- 或者使用统一的 `FlyForCave` / `FlyForFate` / `FlyForObject` 判定。

否则会出现：P1-P3 已经走完，目标接近时又飞起来。

### 2.5 不扩大改动面

- 不引入全局 MovementController；
- 不修改所有 `EnsureGrounded` / `LandableFloorForMapPoint` / 传送行为；
- 先在具体流程里加 `ApproachPath`，验证后再考虑抽象；
- 有失败优先增加路径点、入口或明确失败，不要用“自动重试飞行”掩盖问题。

---

## 3. 数据模型

Relicable 现有模型：

```csharp
public sealed record Area(
    uint Territory,
    Vector3 CenterWorld,
    float Radius,
    IReadOnlyList<Vector3> Path);
```

建议保持最小字段，不要把“禁飞”和“入口路径”硬绑成一个概念：

```text
NoFlyArea:
  Territory
  CenterWorld / 或 MapCoord
  Radius

CaveArea / ApproachArea:
  Territory
  CenterWorld / 或 MapCoord
  Radius
  Path: P1, P2, P3 ...
```

当前 U'Ghamaro 的 P1-P3：

```text
P1  (70.767356872559, 55.549869537354, -515.07763671875)
P2  (75.306083679199, 53.005912780762, -540.21246337891)
P3  (81.28052520752,  39.90518951416,  -573.54010009766)
```

中心：

```text
CenterWorld = (51, 0, -699)
```

注意：

- 只做水平 XZ 距离判定，Y 不参与；洞穴跨多个高度。
- 圆形区域只是近似，不代表完整洞穴形状。
- 2D 圆无法区分“洞内地面”和“从洞上方飞过”，所以需要目的地判定配合路线和玩家状态。

---

## 4. U'Ghamaro 区域校准

### 4.1 已确认的坐标与距离

以中心 `(51, 0, -699)` 计算水平距离：

| 点位 | 世界坐标 | 距离 | Relicable 220y | ArankSweep 280y |
|---|---|---:|---|---|
| P1 | `(70.77, 55.55, -515.08)` | 约 185y | 内 | 内 |
| P2 | `(75.31, 53.01, -540.21)` | 约 161y | 内 | 内 |
| P3 | `(81.28, 39.91, -573.54)` | 约 129y | 内 | 内 |
| 覆盖点 3 / 洞内刷新点 | `(276.00, 21.61, -814.00)` | 约 253y | 外 | 内 |
| 洞内东侧刷新点 | `(296.00, 21.50, -714.00)` | 约 246y | 外 | 内 |
| 洞外高点 | `(76.00, 48.49, -414.00)` | 约 286y | 外 | 外 |
| Animus `374` | `(296, ?, -714)` 附近 | 约 246y | 外 | 内 |
| FATE 587 | 约 `(116, ?, -254)` | 约 450y | 外 | 外 |
| FATE 589 | `(190.51, 64.61, -249.38)` | 约 471y | 外 | 外 |

### 4.2 Relicable 的 220y 与 ArankSweep 的 280y

- Relicable 的 `220y` 来自黄道文书 U'Ghamaro 目标区域，主要覆盖中央矿区、宝箱、蛮族和
  `423` 等书内怪。
- ArankSweep 的红圈/禁飞区域需要覆盖覆盖点 3，因此使用 `280y`：
  - 253y 的覆盖点 3 进入洞内；
  - 286y 的洞外高点被排除。
- 两个仓库使用不同半径不是“谁错了”，而是**覆盖对象不同**：
  - Relicable 当前只处理书内怪、Atma FATE、基础古武的 U'Ghamaro 点位；
  - ArankSweep 还要处理巡逻覆盖点。
- 如果 Relicable 以后要把 `374` 或更多东侧洞内点纳入，必须单独评审是否把
  `ApproachArea` 半径从 220 调整到约 260-280，不能直接照搬 ArankSweep 而影响书内目标。

### 4.3 红圈与 FATE 587/589

地图红圈对应中央武伽玛罗武装矿山洞内区域。已确认：

- FATE 587「试掘地强攻」在洞外；
- FATE 589「雷雨呼唤者——布朗格」在洞外，落在 ledge/外围，不在 P1-P3 范围。

因此 587/589 不需要接 U'Ghamaro 的 P1-P3，继续按普通洞外 FATE 飞行接近即可。

### 4.4 洞口的 FATE：599「土神的召唤者」

FATE 599 的 live center 是 `(71.75, 55.52, -512.37)`，几乎就在 P1
`(70.77, 55.55, -515.08)` 上，距洞中心约 `188y`，因此在旧的 220y 圆内，会被错误
判成“洞内”。但它实际上在洞外／洞口平台。

处理方式：不是 P1/P2 小圆，而是按洞口横线切掉红圆的下半部分。
`Data/ApproachAreas.IsInsideCaveFateArea` 的规则是：

```text
在 220y 圆内
且 world Z <= -529（地图 Y≈10.9，横线以北）
```

即红圆内、横线以南全部排除。FATE 599 的 Z=`-512.37` 在横线南侧，因此排除；
FATE 597/700 的 Z 分别是 `-753.87` / `-776.26`，在横线北侧，仍算洞内。

- FATE 路线：不在 `IsInsideCaveFateArea` 时丢弃 `PathFor` 结果，不启动 P1-P3；
- `IsCaveFatePoint` 使用同一判定，后续 `FlyForFate` 按普通洞外 FATE 飞行；
- 该排除只用于 FATE 检测，不影响书内怪/宝箱的完整 `PathFor`。

对照：FATE 700 的 center `(23.94, 28.16, -776.26)` 仍在洞内，继续使用 P1-P3。

---

## 5. Relicable 当前实现

### 5.1 飞行门

`Steps/Flight.cs`：

- `NoFlyAreas`：当前 U'Ghamaro `(180, 22.5, 7.5, 220)`；
- `InNoFlyArea()`：按当前玩家位置做水平圆判定；
- `ZoneAllowsFlight` / `Allowed` / `ShouldFly`：飞行门。

注意：`Flight.ShouldFly` 是**当前玩家位置驱动**的。它适合“已经进入禁飞区后不许再飞”，
但不适合单独决定“目的地是否在洞内”。洞内目标必须额外有 `ApproachPath`。

### 5.2 山洞入口路线

`Data/ApproachAreas.cs`：

- 当前只有一个 U'Ghamaro 区域；
- 路径 P1/P2/P3；
- `PathFor(territory, position)` 返回路线副本，位置在圆内才返回。

`Steps/ApproachPathDriver.cs`：

- 正常寻路/飞行到 P1；
- `Path.MoveTo(P1..P3, fly=false)`；
- 等待路径结束；
- 等待 `Mounted && !InFlight` 或落地；
- 不支持“失败即成功”。

### 5.3 已接入的生产流程

#### A. Animus 黄道文书怪物

`Data/RelicNoteDataGenerator.cs` 在生成 `KillTarget` 时：

```csharp
ApproachPath = ApproachAreas.PathFor(monsterTerritory, monsterPos)
```

U'Ghamaro 书内怪：

```text
361, 374, 381, 391, 401, 411, 423, 435, 442
```

其中大部分位于 `(23.9, 7.7)` 附近，在 220y 内；`374` 约 246y，在 220y 外，
当前不会触发 P1-P3，是已知边界项。

`KillTargetExecutor` 在“无目标、前往生成点”和“已获得目标但仍在 approach area”
两个分支都会使用 `ApproachPathDriver`。

#### B. Atma / 书 FATE

`Steps/ParticipateFateExecutor.cs`：

- 解析当前 FATE；
- 用 live `fate.Position` 查询 `ApproachAreas.PathFor`；
- 玩家在洞外时启动 `ApproachPathDriver`；
- 玩家已经在洞内时跳过 P1-P3；
- 洞内 FATE 后续移动用 `FlyForFate` 强制地面，不再重新起飞；
- 587/589 等洞外 FATE 不触发。

适用范围：

- Atma `FateId = 0` 的“任意活跃 FATE”；
- 书内 FATE 同样走 `ParticipateFateExecutor`，如果 live center 在洞内也会触发；
- FATE 起始 NPC / ring center / mob 接近都使用地面判定。

#### C. 基础古武 U'Ghamaro 宝箱与蛮族

`BaseRelic/BaseRelicHuntGenerator.cs`：

- 战士/黑魔/白魔的 U'Ghamaro 破损武器宝箱：
  - `InteractObject` 步骤增加 `ApproachPath`；
  - 宝箱世界坐标都在 220y 内。
- 同三个职业的蛮族讨伐：
  - `KillTarget` 步骤增加 `ApproachPath`；
  - 营地锚点在 220y 内。

`Steps/InteractObjectExecutor.cs`：

- 新增 `ApproachPathDriver` 支持；
- 路线完成/失败后，宝箱后续接近强制地面（`FlyForObject` / `FlyForObjectFinal`）；
- 玩家已经在洞内时跳过 P1-P3；
- 不改变普通洞外 `InteractObject` 行为。

#### D. Sapsa

忍者/学者的 Sapsa 基础古武属于另一个洞穴/地下区域：

- 当前没有 `ApproachAreas` 路线；
- 按本次决定**暂不处理**；
- 不能直接复用 U'Ghamaro 的 P1-P3（入口不同）。

### 5.4 Relicable 的边界与风险

- `KillTargetExecutor` 的 approach 失败会显式失败，不会自动改回飞行；
- `InteractObjectExecutor`/`ParticipateFateExecutor` 的 approach 失败会记录并地面继续，
  但不会回 P1；
- `Flight.ShouldFly` 仍然是当前位置判定：P1-P3 进入洞内后，普通 FATE/物体路径必须
  通过 `FlyForFate` / `FlyForObject` 强制地面，不能只依赖 `Flight`；
- `ApproachPathDriver` 结束条件已经包含 `Mounted && !InFlight` / 落地等待；
- `InFlight` 进入洞内的历史路径仍可能绕过 P1-P3，属于需要继续观察的边界。

---

## 6. ArankSweep 当前实现

### 6.1 FlightPolicy

`Core/FlightPolicy.cs`：

- U'Ghamaro：territory `180`，中心 `(51, 0, -699)`，半径 `280`；
- 目的地在禁飞区、或玩家在禁飞区内且不在飞行中时，拒绝飞行；
- P1 作为 staging 例外，允许从洞外飞到 P1；
- `NoFlyBlocked` 记录“本次请求因为禁飞被降级为地面”。

### 6.2 Navigator

`Core/Navigator.cs`：

- `CreateMove` 统一应用 `FlightPolicy`；
- `NoFlyBlocked` 记录“本次请求因禁飞被降级为地面”；`AllowsFlightTo` 还会检查玩家
  当前是否在禁飞区，玩家离开禁飞区后该会话可以恢复飞行；
- 状态文字显示“禁飞区：已下发地面导航”。

关键经验：

- 不要每帧按玩家位置判定并切换 `Fly`，否则巡逻航线跨过圆边时会半空切地面；
- 目标点在圆外时，正常飞行；目标点在圆内时，地面；
- 玩家在圆内、目标在圆外时，先地面走出，再恢复飞行。

### 6.3 CaveApproachDriver

`Core/CaveApproachDriver.cs`：

- 先到 P1；
- `vnavmesh.Path.MoveTo(P1..P3, fly=false)`；
- 等待 P3 且退出 `InFlight`；
- 失败/超时明确处理；
- 之后普通地面移动。

### 6.4 SweepController 触发点

`Core/SweepController.cs` 三个入口：

- 普通点位/覆盖点：`TickNavigating`；
- 上报/已知目标：`BeginKnownTravel`；
- 扫描到的 A 怪：`BeginApproach`。

触发条件：

- 目标点在 `ApproachAreas` 内；
- 玩家不在洞内；
- 目标距离超过近身范围；
- 已经完成过路线的目标不重复执行。

`Data/CoverPoints.cs`：

- 180 保留原来的 3 个覆盖点，不额外添加 P3 覆盖点；
- 覆盖点 3 `(276, 21.61, -814)` 是洞内点，但用 ArankSweep 的 `280y` 判定；
- 洞外点 `(76, 48.49, -414)` 约 286y，保持在范围外。

### 6.5 ArankSweep 与 Relicable 的差异

| 点 | Relicable | ArankSweep |
|---|---|---|
| 禁飞判定 | 主要看当前玩家位置 | 看目的地 + 当前起始位置 |
| 目的地在洞内 | `ApproachPath` 显式挂在步骤上 | `TryStartCaveApproach` 动态判断 |
| 半径 | 220（书内） | 280（覆盖点 3） |
| 添加覆盖点 | 不适用 | 已撤销额外 P3，保留原 3 个 |
| 已经进洞 | 跳过入口/地面 | 跳过入口/地面 |
| 后续强制地面 | `FlyForFate` / `FlyForObject` / `Allowed` | `NoFlyBlocked` / 地面 Move |
| 适用范围 | 书怪、FATE、基础古武 | 覆盖点、A 怪、上报目标 |

共同结论：

- 不要把“禁飞区”和“入口路线”当成一个概念；
- 不要用一个固定半径覆盖所有仓库和所有目标类型；
- 不要在飞行途中因当前位置跨界而强制切地面；
- 进洞后必须强制地面，否则 P1-P3 完成后还会重新起飞；
- 覆盖点/固定刷新点要按实际坐标校准，不要为了触发路线硬加一个覆盖点。

---

## 7. 触发矩阵

| 目的地类型 | 代表流程 | 是否应走 P1-P3 | 判定 |
|---|---|---|---|
| 洞外覆盖点 | ArankSweep 覆盖点 1/2 | 否 | 目的地不在 cave area -> 飞 |
| 洞内覆盖点 | ArankSweep 覆盖点 3 | 是 | 253y，在 280y 内 |
| 洞外 A 怪 | 角祖 `(15.3,14.8)` | 否 | 约 513y，洞外 |
| 洞内 A 怪/刷新点 | `(296,21.5,-714)` 等 | 是 | 246y，在 280y 内 |
| 书内怪 | Animus 361/423 等 | 是（区域内） | `ApproachPath` |
| Animus 374 | 约 246y | 当前否（Relicable 220） | 边界项，待评审 |
| 基础古武 U'Ghamaro 宝箱 | WAR/BLM/WHM | 是 | 220y 内，已接入 |
| 基础古武 U'Ghamaro 蛮族 | WAR/BLM/WHM | 是 | 220y 内，已接入 |
| FATE 587/589 | 洞外 | 否 | 已确认洞外 |
| FATE 587/589 如果 live center 进入 220 | 动态 | 是 | 只在 live center 命中时 |
| Sapsa 宝箱/蛮族 | NIN/SCH | 不适用 | 另一个洞，暂不处理 |
| NPC 洞内交互 | 未建模 | 否 | 目前仅 floor snap/落点，不改 |

---

## 8. 推荐流程（统一伪代码）

```text
OnStepStart:
    caveApproach.Reset()
    caveApproachFate = 0

OnTick:
    if destination is inside cave area:
        if player is inside cave:
            skip approach
            move ground to destination
        else:
            if approach not started for this destination:
                approach.Start(P1..P3)
            if approach.Tick(...) is not finished:
                return InProgress
            if approach.Failed:
                log and continue ground / or fail per flow
            move ground to destination
    else:
        fly normally
```

路线内部：

```text
1. 正常寻路/飞行到 P1
2. Path.MoveTo([P1, P2, P3], fly=false)
3. 等 Path.IsRunning == false
4. 等 Mounted && !InFlight（或落地稳定）
5. 进入普通地面接近
```

要点：

- 入口步骤每步最多一次；
- 目标切换、搜索、黑名单不重置入口；
- 只有新步骤、新区域、明确重新开始才 Reset；
- 路线失败不要自动“重新飞进去”；
- 已经进入洞内时不要回 P1。

---

## 9. 边界案例与反模式

### 9.1 反模式：只按当前位置判定

巡逻路线从洞外飞到洞外，但直线距离跨过禁飞圆时，每帧当前位置判定会把飞行切成地面，
造成半空切路径、掉头或抖动。

正确做法：

- 目的地在洞外：保持飞行；
- 目的地在洞内：地面/入口；
- 当前位置只用于“是否已经在洞内”的起始判断。

### 9.2 反模式：硬加一个覆盖点来触发路线

为了触发 P1-P3 而把 P3 加进 `CoverPoints` 会改变巡逻行为，增加额外进洞/出洞。
正确做法是：

- 保留原覆盖点；
- 如果覆盖点本身在洞内，调整 cave area 半径或显式点位；
- 不要把路线终点当成新的扫描点。

### 9.3 反模式：P1-P3 完成后仍使用普通飞行门

P3 之后目标可能仍离得较远，普通 `Flight.ShouldFly` 可能重新起飞。
必须对洞内目标使用地面移动，或使用统一的 `FlyForCave` 判定。

### 9.4 反模式：路线失败后自动飞进去

路线失败通常意味着入口/路径不安全或目标不可达；自动改回飞行会再次进入洞内并可能卡住。
应明确失败，或在地面模式下继续，不要回到飞行。

### 9.5 已经在洞内

- 玩家已经在 cave area 内：跳过 P1-P3，直接洞内地面寻路；
- 不要为了“保持流程一致”强行回 P1；
- 但在 P3 路线进行中进入洞内时，不要中途取消路线；应允许它走完当前路线。

### 9.6 已经在飞行

- 已经 `InFlight` 时不建议半空切地面；
- 如果目标在洞内且路线尚未开始，先允许飞到 P1/staging，再走地面；
- 如果已经意外飞进洞内，优先让当前飞行结束/落地，再按洞内地面处理；
- 不要用“半空强制地面”解决所有状态。

### 9.7 FATE 在路线中结束

- 路线进行中 FATE 结束：停止路线，重置 `ApproachPathDriver`；
- 不要继续走到 P3 后再无事可做；
- 下一次 FATE 重新按 live center 判定。

### 9.8 目标移动

- 书内怪/刷新点坐标是代表点，实际怪会移动；
- 路线负责进入探测/加载范围，最后一段应重新读取 live mob 位置；
- 不要要求 authored 坐标等于活怪坐标。

---

## 10. 当前未覆盖 / 待评审

1. **Relicable Animus 374**
   - 距中心约 246y，Relicable `220y` 判定外；
   - 如果它确实在洞内，需要单独确认并考虑调整 cave area；
   - 暂不直接改动。

2. **Sapsa（忍者/学者）**
   - 另一个洞穴/地下区域，当前没有 P1-P3；
   - 按决定暂不处理，不能复用 U'Ghamaro 入口。

3. **FATE 587/589**
   - 已确认洞外；
   - 不接 U'Ghamaro P1-P3；
   - 仅在 live center 实际进入 cave area 时才由 FATE 动态逻辑触发。

4. **NPC 洞内交互**
   - `NpcInteractor` 只做 floor snap/落点；
   - 没有 cave approach；
   - 如果未来出现洞内 NPC，需要单独设计入口。

5. **Relicable 220 与 ArankSweep 280 的不一致**
   - 当前是两个仓库的覆盖目标不同；
   - 不要在一个仓库中盲目复制另一个的半径；
   - 需要按各自的目标点列表重新校准。

6. **已经 `InFlight` 时进入洞内目标**
   - 仍需实机观察；
   - 目前的策略是尽量先到 P1/落地，再地面；
   - 不应在飞行中直接切地面。

---

## 11. 非目标（明确不处理）

以下机制会影响“地下/洞内落点”，但本次**不修改**：

- `AetheryteTeleportExecutor` 的“不做传送前落地/下坐骑”行为；
- `Combat/Mount.EnsureGrounded` 的落点搜索、空中下坐骑；
- `InteractObjectExecutor` / `NpcInteractor` / `ZenithTradeExecutor` 的 floor snap；
- `LeveStartOverrides` / `LeveRunner.EnsureAnchorSnapped` 的地下锚点修复；
- `NavmeshIpc.FloorForMapPoint` / `LandableFloorForMapPoint` 的高 Y 探测；
- `Flight.GroundOnly` 调试开关；
- 其他地图/其他洞穴的全局自动识别。

这些改动面大、可能影响整体流程，除非有充分实机证据，否则只记录、不改动。

---

## 12. 验证方案

### 12.1 静态检查

- 确认 `ApproachAreas.PathFor` 对目标坐标返回预期：
  - 覆盖点 3 在 ArankSweep 280 内；
  - 洞外高点 `(76,48.49,-414)` 在外；
  - FATE 587/589 在外；
  - Relicable 书内怪 361/423 等在内；
  - 基础古武 U'Ghamaro 宝箱/蛮族在内。
- 确认 `ApproachPath` 只挂在 U'Ghamaro 命中步骤上；
- 确认 `Sapsa` 没有误挂 U'Ghamaro 路线。

### 12.2 实机检查

- 从洞外 aetheryte 出发，日志应出现：
  - `ApproachPath` / `cave FATE` / `洞内路线` 相关状态；
  - `Path.MoveTo` P1-P3；
  - P3 后 `Mounted && !InFlight`；
  - 后续 `MoveCloseTo(fly=false)`。
- 目标在洞外：
  - 不应出现 P1-P3；
  - 应正常飞行；
- 目标在洞内：
  - 应飞/走到 P1；
  - P1-P3 必须走完；
  - P3 后不能重新起飞；
- 已经进入洞内：
  - 不应回头去 P1；
- FATE 587/589：
  - 不触发 P1-P3；
- 基础古武宝箱：
  - 路线完成后能加载并打开宝箱；
- 蛮族讨伐：
  - 路线完成后能加载并锁定怪物；
- 失败：
  - 日志明确停在某一段，不出现无限重试/反复飞行。

### 12.3 回归检查

- 非 U'Ghamaro 地图不触发任何 cave approach；
- 普通 NPC/宝箱/理符/藏宝图行为不因本次改动漂移；
- 传送、落地、floor snap 行为保持原样；
- 不在洞内目标上出现“先飞进去再回头”。

---

## 13. 版本记录

- `1.6.0.3`：初版设计，仅 U'Ghamaro 423/KillTarget，220y。
- `1.6.0.4`：前置手动门等其它流程；本文档尚未覆盖。
- `1.6.0.5`：
  - Relicable Atma FATE 接入 P1-P3；
  - 基础古武 U'Ghamaro（战士/黑魔/白魔）宝箱与蛮族接入；
  - `InteractObjectExecutor` 支持 `ApproachPath`；
  - 587/589 确认为洞外；
  - Sapsa、Teleport/landing/floor-snap 明确不在本次范围。
- `ArankSweep 0.3.0.0`：
  - `FlightPolicy` 目的地判定 + 280y；
  - `CaveApproachDriver` + `Path.MoveTo`；
  - 覆盖点 3 接入，撤销额外 P3 覆盖点；
  - 洞内 A 怪/覆盖点/上报目标共用入口逻辑。

---

## 14. 结论

U'Ghamaro 的正确模型是：

1. **洞外目标**：正常飞行；
2. **洞内目标**：洞外先到 P1，P1-P3 地面，P3 后地面接近；
3. **已经进入洞内**：不再回 P1，直接地面；
4. **禁飞区**只负责“不飞”，**ApproachPath**负责“怎么进去”，两者不能互相替代；
5. 任何扩大半径、增加覆盖点、修改全局落点/传送的行为，都需要单独实机证据，默认不改。
