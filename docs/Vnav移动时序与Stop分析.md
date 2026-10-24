# Vnav 移动时序与 Stop 分析

> 版本：1.6.0.1　整理时间：2026-10-24
>
> 状态：分析稿，**未修改代码**。
> 目的：解释 U'Ghamaro 入口“先飞进去、再回头飞、然后步行”的时序问题，并固定后续诊断/最小修补方向。
>
> **最终决策（2026-10-24）：局部修补，不做全局 MovementController/TravelDecision。**
> P1–P3 是玩家步行出来的地面路线点；使用一次
> `Path.MoveTo([P1,P2,P3], fly=false)` 跟随，不 pathfind、不走 fly=true。
> 出问题优先增加路径点/绕行。

## 1. 涉及的 vnav 源码

本机源码：`D:\Workspace\AI\github\ffxiv_navmesh\vnavmesh`

关键文件：

- `AsyncMoveRequest.cs`：SimpleMove 的异步寻路与 `Path.Stop` 的关系；
- `Movement/FollowPath.cs`：路径执行、waypoint 裁剪、Stop、stuck 重试；
- `Movement/OverrideMovement.cs`：Walk/Fly 输入 hook；
- `NavmeshManager.cs`：`QueryPath(from, to, flying)`；
- `NavmeshQuery.cs`：`PathfindMesh` / `PathfindVolume`；
- `IPCProvider.cs`：`SimpleMove.*`、`Path.Stop`、`Nav.PathfindCancelable`。

## 2. 关键结论

### 2.1 `MoveTo` 在请求时捕获起点

`AsyncMoveRequest.MoveTo`：

```csharp
_pendingTask = _manager.QueryPath(
    Service.ObjectTable.LocalPlayer?.Position ?? default,
    dest, fly, range: range);
```

- 起点是**发出请求那一刻**的玩家位置；
- 如果玩家在寻路计算期间继续移动，路径起点仍是旧位置；
- 计算完成后 `FollowPath.Move(path, ...)` 开始执行这条“从旧位置出发”的路径。

这解释了：

- 玩家在空中/飞行中请求路径；
- 路径算完时玩家已经向前飞了一段；
- 新路径的起点在身后，角色需要回头到旧起点附近，再沿路径前进。

### 2.2 `Path.Stop` 只清 waypoints，不取消 pending 寻路

`FollowPath.Stop()`：

```csharp
public void Stop()
{
    UpdateSharedState(false);
    _millisecondsWithNoSignificantMovement = 0;
    Waypoints.Clear();
}
```

- 它只清空当前 waypoint 列表；
- **不会取消 `AsyncMoveRequest._pendingTask`**；
- pending 任务完成时，`AsyncMoveRequest.Update` 仍会调用 `_follow.Move(...)`，重新开始移动。

因此：

```
Stop 旧路径
→ 立刻发新路径
→ 旧 pending 路径完成
→ 旧路径又被套上
→ 新请求被 PathfindInProgress 丢弃
```

这就是“Stop 了但还会回头/继续走”的一个根因。

### 2.3 新请求在 pending 期间会被拒绝

`AsyncMoveRequest.MoveTo`：

```csharp
if (_pendingTask != null)
{
    Service.Log.Error($"Pathfinding task is in progress...");
    return false;
}
```

`SimpleMove` 没有“取消并替换”的语义。  
插件侧的 `NavmeshIpc.MoveCloseTo` 虽然先检查 `PathfindInProgress`，但这只避免报错，**没有解决旧路径完成后的覆盖**。

### 2.4 `FollowPath` 的 waypoint 裁剪可能导致回头

`FollowPath.Update` 会从路径头部删除“已经走过”的 waypoint，依据是当前位置到上一帧位置/线段的距离。  
如果路径起点在玩家身后，而玩家没有落在该线段附近，起点 waypoint 可能不会被裁掉，角色就会先回头。

### 2.5 ground path 不负责下坐骑，但也不保证“安全落地”

- `FollowPath.Move(..., !fly, ...)` 对 ground path 设置 `IgnoreDeltaY = true`；
- `OverrideMovement` 同时启用 Walk hook 和 Fly hook；
- Fly hook 的 `DirectionToDestination(true)` 仍会计算垂直方向。

所以 ground path 可能让飞行中的坐骑下降，但它不是正式的“降落”流程，也没有着陆点选择/验证。  
`Mount.EnsureGrounded` 是**插件层**的落地+下坐骑流程，不是 vnav 的行为。

### 2.6 `EnsureGrounded` 会下坐骑

`Mount.IsGrounded()` 的定义要求 `!Mounted`：

```csharp
public static bool IsGrounded()
    => !Plugin.Condition[ConditionFlag.Mounted]
    && !Plugin.Condition[ConditionFlag.InFlight]
    && ...
```

因此：

- `EnsureGrounded` / `LandAndDismount` 最终会按 Dismount；
- 不适合“飞行 → 地面移动但保持坐骑”。

需要的是：

```text
LandedMounted = Mounted && !InFlight && !Jumping && !Diving && ...
```

当前代码没有这个状态。

### 2.7 stuck 重试可能绕过插件的 Stop

`FollowPath.OnStuck` 在 `RetryOnStuck` 开启时会再次 `MoveTo(dest, fly, range)`。  
如果插件已经 Stop，vnav 仍可能在 stuck 后自行重发路径，表现为“停了又走”。

## 3. 推荐的过渡序列（局部修补）

```text
1. 等当前 SimpleMove pending 结束/取消
2. Path.Stop
3. 确认 IsRunning / PathfindInProgress 清零
4. Path.MoveTo([P1,P2,P3], fly=false)  // 地面折线，一次跟随
5. 等 IsRunning == false
6. 等 Mounted && !InFlight（LandedMounted）
7. ground MoveCloseTo(洞内目标)
```

关键点：

- `Stop` 不能单独解决 pending 路径；需要“等 pending 结束/取消”；
- `Path.MoveTo` 不做 pathfinding，P1–P3 必须是安全折线；
- 不把 fly=true 用于洞内 P1–P3；
- 不需要 `EnsureGrounded`，除非游戏/地形要求下坐骑；
- 入口锚点让路径从固定点开始，避免起点在旧位置。

## 4. 全局公共决策 helper（已暂缓）

**最终不采用**全局 `MovementController` / `TravelDecision`。  
原因：调用点多、古武流程单向、回归成本高；先用局部修补验证 U'Ghamaro。

保留这段仅作为将来“如果问题扩散”的参考。

## 5. 诊断日志方案

### 5.1 写入插件配置目录，不写设置 JSON

确认路径：

```text
ConfigDirectory = %APPDATA%\XIVLauncherCN\pluginConfigs\Relicable\
TraceFile       = ConfigDirectory\logs\relicable-trace.log
```

- 不写进 `Relicable.json`；
- 20k 内存 ring，后台每 10s 追加新条目；
- `Sequence` + 游标防重复；
- 打包时 flush 并放入 zip；
- `dalamud.log` / `dalamud.old.log` 作为独立文件复制，不合并。

### 5.2 MoveTrace

```csharp
record MoveTraceEntry(
    long Timestamp,
    string Caller,
    Vector3 From,
    Vector3 Destination,
    float Distance,
    bool RequestedFly,
    bool Mounted,
    bool InFlight,
    bool PathfindInProgress,
    string AreaFlags,
    string Decision,
    string Note);
```

- ring 20000 条；
- 记录 `Stop`、`Path.MoveTo`、`MoveCloseTo`、路径完成、LandedMounted、pending 状态；
- 由后台 writer 每 10s 落盘到 `logs\relicable-trace.log`；
- `DiagnosticsPack` 收录该文件；
- 只在 Debug 开启时记录，避免常态开销。

### 5.3 日志字段至少包含

- 调用点（KillTarget travel/search、FATE、NPC...）；
- 请求前玩家位置 + 目的地；
- 请求的 fly flag；
- 玩家 Mounted/InFlight/Grounded；
- 是否在 NoFly/Approach 区域（玩家/目标分别标记）；
- pending/IsRunning；
- Stop 后是否又出现 `IsRunning=true`（旧路径复活）；
- 最终实际执行的 mode。

## 6. 风险与推进方式

固定“全局不变量”风险高，因为当前调用点语义不统一；最终决定：

1. **先文档 + 诊断**：不改行为，收集 U'Ghamaro 的实际时序；
2. **局部修补**：只对配置了 ApproachArea 的目标做 `Stop → Path.MoveTo(P1-P3, fly=false) → LandedMounted → ground`；
3. **对比**：修 A 后对比非 U'Ghamaro 的移动日志，确认没有行为漂移；
4. **不抽象**：暂不引入全局 helper；其他问题优先加点/绕行；
5. 不在第一阶段改 `Flight.NoFlyAreas` 的全局语义。

## 7. 待验证

1. `Path.MoveTo([P1,P2,P3], fly=false)` 能否稳定跟随地面折线；
2. P1–P3 每段直线是否安全，是否需要加点；
3. 到 P3 后是否 `Mounted && !InFlight`；若仍空中，如何下降但不下坐骑；
4. `Path.Stop` 后 SimpleMove pending 路径是否复活；
5. 局部 `Path.MoveTo` 与 `OnStuck`/其他移动的所有权冲突；
6. 现有 `EnsureGrounded` 调用点中，哪些确实需要下坐骑，哪些只是移动过渡。

## 8. Path.MoveTo（直接地面折线）

`IPCProvider.cs`：

```csharp
RegisterAction("Path.MoveTo", (List<Vector3> waypoints, bool fly) =>
    followPath.Move(waypoints, !fly));
```

- 不做 pathfinding；
- 按列表顺序直接跟随；
- `fly=false` → `IgnoreDeltaY=true`，Walk hook 负责地面移动；
- 不处理 `SimpleMove` 的 pending；
- 与 SimpleMove 共享同一个 `FollowPath`，所以要和 pending/OnStuck 隔离。

局部用法：

```text
确认 SimpleMove.PathfindInProgress == false
→ Path.Stop
→ Path.MoveTo([P1,P2,P3], fly=false)
→ 只监控 IsRunning/ListWaypoints，不重复发
→ 抢占/战斗时 Path.Stop，从当前位置恢复
```

不把 `Path.MoveTo` 暴露成全局移动 API；只在拉外 ApproachPath 局部使用。
