# RSR / ACR 适配说明（Relicable 国服）

> 状态：当前实现说明。Relicable `1.6.0.5`。
>
> 最后核实：`2026-10-26`。
>
> 适用场景：伊弗利特歼殛战（Bowl of Embers Extreme，Territory `295`）的古武刷光。
>
> 相关代码：`External/RsrRotationOverride.cs`、`External/IfritBurstRotationSwap.cs`、
> `External/RsrTargetingOverride.cs`、`Windows/ConfigWindow.cs`、`Configuration.cs`。

---

## 1. 结论

Relicable 对 RSR 的适配分成两个**互相独立**的功能：

| 功能 | 作用 | 官方 RSR | 默认 |
|---|---|---|---|
| 火狱之楔目标覆盖 | 在 295 内把 RSR 的敌对目标排序临时改为 `LowMaxHP`，优先打火狱之楔 | 可用 | 开启 |
| Ifrit EX 爆发循环切换 | 进入 295 时切换到当前职业的 `Ifrit EX Burst` ACR，离开时恢复 | **不可用** | 关闭 |

核心结论：

- **目标覆盖**只使用 RSR 已暴露的内存属性，不需要自定义构建。
- **循环切换**依赖编入自定义 RSR 的 ACR。官方 RSR 不支持从文件夹或外部 DLL 加载
  自定义循环，因此该功能只适用于**自定义 RSR 分发**。
- Relicable 只负责选择/恢复循环，不实现武僧或其他职业的输出逻辑；输出由 ACR 自己完成。
- Relicable 不注入进程、不加载外部程序集，只通过反射调用 RSR 已加载的程序集。

---

## 2. 概念与边界

### 2.1 RSR

RSR 指 Rotation Solver Reborn。它按当前职业和战斗类型（PvE/PvP）维护一个循环列表，
并通过 `RotationChoice` 选择当前循环。

Relicable 适配的是当前加载的 RSR 实例，不假定机器上只有一份 RSR：

- `RotationSolver.Basic` 提供 `Service`、`DataCenter` 等内部类型；
- `RotationSolver` 提供 `RotationUpdater`；
- 如果 AppDomain 中存在多份 `RotationSolver`，通过 `IDalamudPluginInterface.GetPlugin`
  找到当前实际加载的那一份，找不到时才退回第一份。

### 2.2 ACR

ACR 是自定义循环（custom rotation），不是 RSR 官方支持的“外部插件”或“外部 DLL”。

RSR 的 `RotationUpdater.LoadBuiltInRotations` 只扫描 **RSR 自身程序集**，不会扫描插件目录。
因此：

```text
RelicBurstRotations 必须编译进自定义 RotationSolver 构建
        ↓
自定义 RSR 构建与 ACR 一起分发
        ↓
ACR 的可用性与 RSR 构建/版本绑定
```

这也是为什么：

- 官方 RSR 即使开启了 AutoSwap，也找不到 `Ifrit EX Burst`；
- RSR 更新会安装到新的版本目录，把自定义构建替换成官方构建；
- Relicable 必须在 RSR 更新后重新提示“当前构建没有该 ACR”。

### 2.3 Relicable 的职责

Relicable 只做三件事：

1. 判断当前是否在 Territory `295`；
2. 调用 RSR 的循环选择/恢复接口；
3. 在设置窗口中显示实际状态，失败时给出可读原因。

它不负责：

- 修改 RSR 源码；
- 自动安装或下载 ACR；
- 把外部 DLL 注入 RSR；
- 在官方 RSR 上强行加载自定义循环；
- 取代 ACR 的战斗逻辑。

---

## 3. 功能一：火狱之楔目标覆盖

### 3.1 为什么需要

伊弗利特在全部火狱之楔被击破前处于无敌状态。RSR 默认的敌对目标排序不是按最大生命，
因此容易一直选择伊弗利特本体，导致刷光流程卡在火狱之楔阶段。

火狱之楔的最大生命远低于伊弗利特本体，所以把 RSR 的敌对排序临时改为 `LowMaxHP`
即可让火狱之楔优先。火狱之楔尚未出现时，伊弗利特是唯一敌对目标，这个覆盖是 no-op。

### 3.2 实现

`RsrTargetingOverride`：

- 读取 `RotationSolver.Basic.DataCenter` 的 `TargetingTypeOverride` 属性；
- 只在 `295` 内、且设置 `PrioritiseIfritNailTargeting` 开启时写入 `LowMaxHP`；
- 离开副本、关闭功能或插件卸载时清除；
- 如果该属性已经被其他插件/RSR 自己设置成别的值，Relicable **不抢占**，只记录警告；
- 只清理由 Relicable 自己写入的值。

`TargetingTypeOverride` 是 RSR 的内存属性，RSR 不会把它持久化，所以即使崩溃也不会留下
永久的配置污染。

### 3.3 适用范围

- 官方 RSR 可用；
- 不要求自定义 RSR；
- 不需要 `AutoSwapIfritBurstRotation` 开启；
- 默认开启，因为它在火狱之楔出现前没有副作用。

---

## 4. 功能二：Ifrit EX 爆发循环切换

### 4.1 行为

进入 Territory `295` 且满足以下条件时：

- `AutoSwapIfritBurstRotation` 开启；
- 当前职业在映射表中；
- 当前自定义 RSR 确实包含对应的 `Ifrit EX Burst` ACR；

Relicable 会：

1. 记住玩家在 RSR 中原本选择的循环；
2. 把当前职业的循环切换到对应的 `Ifrit EX Burst (...)`；
3. 离开 `295` 时恢复原选择；
4. 如果玩家在副本内自己改了循环，Relicable 本次放弃接管，不覆盖玩家的选择。

### 4.2 映射表

只支持有 ARR 古武的十个战斗职业。基础职业（如剑术师、斧术师）不在表内。

| ClassJob ID | 职业 | 已知 Type.FullName | 稳定显示名 |
|---:|---|---|---|
| 19 | PLD | `RelicBurstRotations.Rotations.PLD_IfritEX` | `Ifrit EX Burst (PLD)` |
| 21 | WAR | `RelicBurstRotations.Rotations.WAR_IfritEX` | `Ifrit EX Burst (WAR)` |
| 20 | MNK | `RelicBurstRotations.Rotations.MNK_IfritEX` | `Ifrit EX Burst (MNK)` |
| 22 | DRG | `RelicBurstRotations.Rotations.DRG_IfritEX` | `Ifrit EX Burst (DRG)` |
| 30 | NIN | `RelicBurstRotations.Rotations.NIN_IfritEX` | `Ifrit EX Burst (NIN)` |
| 23 | BRD | `RelicBurstRotations.Rotations.BRD_IfritEX` | `Ifrit EX Burst (BRD)` |
| 24 | WHM | `RelicBurstRotations.Rotations.WHM_IfritEX` | `Ifrit EX Burst (WHM)` |
| 25 | BLM | `RelicBurstRotations.Rotations.BLM_IfritEX` | `Ifrit EX Burst (BLM)` |
| 27 | SMN | `RelicBurstRotations.Rotations.SMN_IfritEX` | `Ifrit EX Burst (SMN)` |
| 28 | SCH | `RelicBurstRotations.Rotations.SCH_IfritEX` | `Ifrit EX Burst (SCH)` |

匹配规则：

1. 优先匹配 `Type.FullName`；
2. 失败后匹配 `RotationAttribute.Name` 的稳定显示名；
3. 两者都失败，视为当前 RSR 构建没有该 ACR，不做任何修改。

显示名是跨重命名空间的稳定契约；`Type.FullName` 是已知构建的精确匹配。自定义 RSR
如果改了命名空间但保留显示名，仍然可以匹配。

### 4.3 写入方式

`RsrRotationOverride` 不通过公开的 `RotationChoice` 属性写入，因为该属性会根据调用时的
`DataCenter.Job` 解析字典键。恢复时如果职业已经变化，公开属性可能把旧值写进新职业的槽位。

实际做法：

- 直接写入 RSR 的私有 `_rotationChoiceDict`，键是**捕获时的 ClassJob**；
- `Apply` 调用 `RotationUpdater.ChangeRotation` 让循环立即生效；
- **Apply 不调用 RSR 的 `Save()`**，避免覆盖 RSR 自己的配置文件；
- `Restore` 写回内存后调用 RSR 的 `Save()`，确保恢复值真正落盘；
- 如果 `Restore` 的写入或保存失败，保留 Relicable 的恢复记录，下个 Tick/下次启动重试。

### 4.4 所有权与“玩家接管”

Relicable 用 `Configuration` 中的恢复记录判断自己是否仍拥有覆盖：

```text
RsrRotationOverrideActive
RsrRotationOverrideJobId
RsrRotationOverridePrevious
RsrRotationOverrideRsrVersion
```

行为细节：

- 如果玩家原本就选中了目标爆发循环，Relicable 只做一次 live apply，**不声明所有权**，
  离开副本时不会写回任何配置；
- 如果玩家在副本内手动选择了别的循环，Relicable 调用 `AbandonOwnership`，放弃覆盖，
  不把旧值写回去；
- 如果 RSR 在覆盖期间被重载，内存中的字典被重建，Relicable 会重新 apply；
- 如果恢复时 RSR 不可用、循环列表尚未加载或保存失败，保留记录并重试。

### 4.5 崩溃/异常退出恢复

RSR 在自身销毁时会无条件保存配置。如果 Relicable 的覆盖仍在生效时游戏退出，覆盖值可能
被 RSR 写进配置文件。

因此 Relicable 在 Apply 的同一时刻写入上面的恢复记录。下一次插件启动时：

- 如果玩家不在 `295`，自动恢复上次记住的循环；
- 如果玩家仍在 `295`，保留覆盖并按当前职业重新确认；
- 如果记录的 RSR 版本与当前版本不同，记录警告：RSR 更新可能已经替换掉自定义构建，
  爆发循环会消失。

### 4.6 重试与能力检查

- `RetryDelayMs = 5000`：Apply 或 Restore 失败后至少等待 5 秒再试，避免每帧扫描程序集；
- 启动/首次 Tick 按“职业 + RSR 版本”做一次能力检查；
- 找到 ACR：`LastStatus` 显示“已检测到 ACR：Ifrit EX Burst (...)，进入 295 时自动切换”；
- 找不到：`LastStatus` 显示错误，提示当前 RSR 构建没有该 ACR、需要自定义分发；
- RSR 尚未加载完循环时，能力检查返回“未知”，按同一退避重试。

---

## 5. 运行时状态

### 5.1 设置窗口

设置中的相关项：

- `在「伊弗利特歼殛战」中优先攻击伊弗利特的火狱之楔`
  - 默认开启；
  - 对应 `PrioritiseIfritNailTargeting`；
  - 官方 RSR 可用。
- `在「伊弗利特歼殛战」中使用 Ifrit EX 爆发循环`
  - 默认关闭；
  - 对应 `AutoSwapIfritBurstRotation`；
  - 只在包含对应 ACR 的自定义 RSR 上生效；
  - 下方直接显示 `LastStatus`，错误状态用红色。

### 5.2 LastStatus

`IfritBurstRotationSwap.LastStatus` 是给用户看的状态，不是日志替代品。

典型状态：

```text
已检测到 ACR：Ifrit EX Burst (MNK)（RSR 7.5.7.6）。进入 295 时自动切换。
已切换到 Ifrit EX Burst (MNK)（RSR 7.5.7.6）
AutoSwap 已开启，但当前 RSR 构建没有 Ifrit EX Burst (MNK)。ACR 需要自定义分发。
你在副本内把循环改成了 '...'，Relicable 本次不再管理它。
你的 Rotation Solver 循环选择仍待恢复（Rotation Solver 当前不可用）。Relicable 会继续重试。
```

`LastStatusIsError` 只影响 UI 颜色，不改变实际状态。

---

## 6. 调试检测（只读）

设置窗口的“调试”页提供：

```text
RSR 循环检测
[检测当前职业的 RSR 循环]
```

行为：

- 读取当前角色职业；
- 读取当前 RSR 版本、当前选择；
- 列出 `RotationUpdater.GetRotations(job, PvE)` 返回的循环；
- 标记目标 ACR 是否找到；
- **不切换循环，不写入 RotationChoice，不调用 ChangeRotation，不保存 RSR 配置**。

已验证样例（当前自定义分发）：

```text
RSR 版本：7.5.7.6
当前 ClassJob：20
当前 RSR 选择：Reborn
Ifrit EX Burst 目标：Ifrit EX Burst (MNK)  [RelicBurstRotations.Rotations.MNK_IfritEX]
...
Ifrit EX Burst：已找到
```

上面这段仅代表当前验证环境，不代表所有 RSR 版本都应出现相同程序集名。

---

## 7. 已验证内容与未验证内容

### 已验证

- Relicable `1.6.0.5` Debug / Release 构建通过；
- 当前自定义 RSR `7.5.7.6` 能加载 `RelicBurstRotations.Rotations.MNK_IfritEX`；
- 调试探针能读取 RSR 版本、当前职业、当前选择和循环列表；
- 能通过显示名匹配到 `Ifrit EX Burst (MNK)`；
- Territory `180` 等非 `295` 区域不会触发循环切换。

### 未完全验证

- 尚未做完整的“进入 295 → 自动切换 → 打完 → 离开 295 → 恢复”无人值守实机回归；
- 尚未覆盖全部十个职业的实际循环输出；
- RSR 不同版本的内部类型/字段变化仍需重新验证；
- 官方 RSR 的 AutoSwap 预期行为是“找不到并报错”，不是“自动下载/加载 ACR”。

---

## 8. 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| AutoSwap 开启但提示“当前 RSR 构建没有 Ifrit EX Burst” | 使用了官方 RSR，或自定义构建未包含该 ACR | 换回包含 ACR 的自定义 RSR 构建 |
| 以前能用，RSR 更新后失效 | RSR 更新替换了自定义构建 | 重新安装/构建带 ACR 的 RSR |
| 调试探针显示“未加载” | RSR 未安装、未启用，或内部结构无法解析 | 确认 RSR 已加载；查看 `/xllog` |
| 进入 295 没有切换 | AutoSwap 关闭、职业不在映射表、或 ACR 缺失 | 检查设置、职业和调试探针 |
| 离开 295 没有恢复 | RSR 不可用/循环尚未加载/保存失败 | 保持游戏运行，等待 5 秒重试；或重载后让 Relicable 恢复 |
| 副本内自己改了循环，Relicable 不再管 | 设计行为：玩家选择优先 | 离开副本后自行确认 RSR 选择 |
| 火狱之楔仍不被优先攻击 | 目标覆盖被其他插件占用，或 RSR 内部属性变化 | 查看日志中的“left it alone”/兼容性警告 |

日志位置：`%APPDATA%\XIVLauncherCN\dalamud.log`。需要更多细节时在 `/relic config`
开启调试日志后复现。

---

## 9. 安全性与限制

### 安全

- Apply **不**保存 RSR 配置；
- Restore 才保存，并且只写回玩家自己原先的选择；
- 只清理由 Relicable 写入的目标覆盖；
- 恢复记录在成功前不会清除，避免崩溃后丢失玩家选择；
- 所有 RSR 反射失败都按 no-op 处理，不修改用户配置；
- 不加载外部程序集，不做进程注入。

### 限制

- 官方 RSR 不支持外部 ACR，因此循环切换功能在官方构建上不可用；
- ACR 与 RSR 版本绑定，RSR 更新后必须重新使用带 ACR 的构建；
- 依赖 RSR 内部成员（`Service.Config`、`_rotationChoiceDict`、
  `RotationUpdater.GetRotations`、`RotationUpdater.ChangeRotation`、
  `DataCenter.TargetingTypeOverride`），RSR 大版本更新可能需要重新适配；
- 只覆盖 Territory `295`，不改变其他副本或野外的循环；
- 只映射十个古武职业；
- 不负责 ACR 的输出质量，只负责选择与恢复。

---

## 10. 维护清单

RSR 或 ACR 更新后按顺序检查：

1. `RsrRotationOverride.Resolve()` 是否仍能解析 `Service.Config`、
   `_rotationChoiceDict`、`RotationUpdater.GetRotations`、`RotationUpdater.ChangeRotation`；
2. `RotationUpdater.GetRotations` 的 PvE 参数是否仍可解析；
3. 十个职业的 `Type.FullName` 或显示名是否仍匹配；
4. 调试页的只读探针是否还能列出目标 ACR；
5. 进入/离开 295 的 Apply/Restore 是否成功，`LastStatus` 是否正确；
6. RSR 更新后是否出现版本变化警告；
7. 构建 Debug/Release，确认 0 警告、0 错误。

如果 RSR 把内部成员改为公开 IPC，应优先改用官方 IPC；当前反射方案是官方没有提供
“选择循环”IPC 时的兼容实现。

---

## 11. 关键文件

| 文件 | 职责 |
|---|---|
| `Relicable/External/RsrRotationOverride.cs` | RSR 程序集解析、循环匹配、Apply/Restore、恢复记录、只读探针 |
| `Relicable/External/IfritBurstRotationSwap.cs` | 295 触发、职业映射、能力检查、玩家接管、状态显示、崩溃恢复 |
| `Relicable/External/RsrTargetingOverride.cs` | 火狱之楔 `LowMaxHP` 目标覆盖 |
| `Relicable/Windows/ConfigWindow.cs` | 设置项、`LastStatus`、调试页只读探针 |
| `Relicable/Configuration.cs` | `AutoSwapIfritBurstRotation`、`PrioritiseIfritNailTargeting`、恢复记录 |
| `Relicable/Plugin.cs` | 构造 `RsrRotationOverride` 并传入当前 `PluginInterface` |
| `rotationsolvereborn` | 自定义 RSR / `RelicBurstRotations` ACR 的来源 |
