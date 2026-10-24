# FATE 适配指南

> 版本：1.6.0.1　整理时间：2026-10-24
>
> 适用：国服客户端；代码事实源是 `BraveBookPositions`、`ParticipateFateExecutor`、
> `RelicNoteDataGenerator`。本文只记录适配方法，不复制全量 FATE 表。

## 1. 先定位 FATE 行

1. 在游戏内确认 FATE 名称，或从文档/攻略拿到中文名。
2. 用 MCP 查 `Fate` 表（`search_game_data`，sheet=`Fate`）：
   - `RowId`：代码里的 FATE id（如 632、633）；
   - `Name`：国服名称；
   - `Location`：`Level` 行，含区域；
   - `ClassJobLevel`：等级范围，用于确认是否为目标 FATE。
3. 不要用“地图上看起来差不多”的相邻 FATE 代替；黑衣森林北部的 632/633 只差约 3 个地图单位，曾出现站错 FATE 的问题。

## 2. 地图坐标 vs 世界坐标

| 类型 | 存放位置 | 用途 |
|---|---|---|
| 地图坐标（游戏内地图 X/Y，0–40 左右） | `BraveBookPositions.Fates[<id>]` | 解析区域（`FateTerritory`）和兜底换算 |
| 精确世界坐标（vnav 的 X/Y/Z） | `BraveBookPositions.FatesWorld[<id>]` | 导航目标，优先于地图坐标 |

- `FateWorld(id)` 的选择顺序：**先 `FatesWorld`，没有才用 `Fates` 做 `MapLinkPayload` 换算**。
- 即使 `FatesWorld` 有值，`Fates` 条目也要保留：`FateTerritory` 只读 `Fates`。
- 世界坐标的 Y 是真实高度，但普通落点仍会经过 `LandableFloorForMapPoint` 从 XZ 重新探测；不要把 Y 当成唯一落点。

## 3. 普通 FATE 的坐标修正

适用于“地图坐标不准、但地面可正常降落”的点，例如 543、589。

1. 在游戏内站到目标点，读取 vnav 的玩家世界坐标（或 FATE 实时中心）。
2. 在 `FatesWorld` 增加/修正该 id 的 `Vector3`。
3. 保留 `Fates` 的地图条目。
4. 不加入 `DirectStagingFates`；仍走落点探测/降落流程。

```csharp
[589] = new(190.514f, 64.611f, -249.383f),
```

## 4. 原值直飞（DirectStaging）

适用于以下情况：

- 坐标必须逐字使用，不能被落点探测/落点 pad 改写；
- 点位在特殊地形、边缘、非标准落点；
- 用户提供了精确的 X/Y/Z；
- FATE 中心本身在不可降落区域，但仍需要在该点等待/开怪。

### 4.1 代码位置

`BraveBookPositions.DirectStagingFates`：

```csharp
public static readonly HashSet<uint> DirectStagingFates = new() { 632, 633 };
```

`ParticipateFateExecutor` 的直接传送分支：

- 使用 `FateWorld(id)` 的当前值；
- `MoveCloseTo(point, Flight.ZoneAllowsFlight(ctx), 2f)`；
- 到达 3y 内直接 `EnsureDismounted()`；
- **不调用** `LandableFloorForMapPoint`，不找 landing pad。

### 4.2 必须同时做到

1. `FatesWorld[id]` 写入精确世界坐标；
2. `DirectStagingFates` 加入该 id；
3. 运行时直接读取 `FateWorld(id)`，不要只依赖生成时的 `Step.Position`；
4. 修改后重载插件（目标在插件加载时生成，旧 DLL 会继续用旧坐标）。

### 4.3 632 实例

- FATE：`遗迹的亡灵骑士——代达罗斯`；
- 旧路径：地图坐标 `(22.0, 20.0)` → 世界 `<42.000, 12.500, -101.250>`；
- 新路径：用户指定 `<25.227815628052, -0.27169281244278, -82.245361328125>`；
- 处理：
  - `FatesWorld[632] = 新坐标`；
  - `DirectStagingFates` 加入 632；
  - 直接传送分支按 `FateWorld(632)` 飞，跳过落点吸附，原地下坐骑。

### 4.4 633 实例

- FATE：`鸟人军采伐所强攻战`；
- 点位：FATE 实时中心 `(-98.26, -13.17, -114.44)`，半径约 90.3y；
- 旧点位在环外约 139y，导致“到了却没进 FATE”；
- 处理：`FatesWorld[633]` + `DirectStagingFates`；
- 另外 `FatePriorityTarget[633] = "起风珠"`：该 FATE 的完成关键不是就近小怪，而是优先拆掉起风珠。

## 5. 常见坑

1. **只加 `FatesWorld` 但没重载**：`Step.Position` 是插件加载时生成的，旧 DLL 仍飞旧点。
2. **只改 `Fates` 地图坐标**：会经过取整和地图换算，通常只能到 0.1 地图单位（约 5y）精度。
3. **DirectStaging 仍用 `step.Position`**：生成时快照可能过期；直接分支应读取 `FateWorld(step.FateId)`。
4. **把相邻 FATE 当成目标**：632/633 很近，必须按 `Fate.RowId` 与名称确认。
5. **把 `FatesWorld` 的 Y 当绝对高度**：普通点仍会探测地面；只有 DirectStaging 才完全不吸附。
6. **忘记 `Fates` 条目**：`FateTerritory` 会读不到区域，传送/区域判断会失效。
7. **坐标精度**：`Vector3` 是 float；输入长小数会被截断到 float 精度，这是代码层面的正常行为。

## 6. 验证流程

1. 构建：`.\build.ps1`（0 warning / 0 error）。
2. 重载插件。
3. 在调试页或 FATE 目标里选中该 FATE，确认：
   - 地图标记落在新点；
   - vnav 日志是 `Queueing fly-to <新坐标>`；
   - DirectStaging 时不会出现 `LandableFloorForMapPoint` 的落点改写；
   - 到达 3y 内下坐骑，等待 FATE 刷出；
   - FATE 激活后能正常进入/同步/战斗。
4. 若仍看到旧坐标：先确认插件 DLL 已重载，再检查是否走了普通分支而不是 DirectStaging。

## 7. 相关文件

- `Relicable/Data/BraveBookPositions.cs`：`Fates`、`FatesWorld`、`DirectStagingFates`、`FatePriorityTarget`
- `Relicable/Steps/ParticipateFateExecutor.cs`：普通落点/直飞分支、FATE 激活与战斗
- `Relicable/Data/RelicNoteDataGenerator.cs`：由 `RelicNote.Fate` 生成目标时读取 `FateWorld`
- `Relicable/Braves/BraveBookNavigator.cs`：书内 FATE 的传送/标记
- `Relicable/Steps/FatePadTestRunner.cs`：调试页 FATE 逐条测试（同样优先 `FateWorld`）
