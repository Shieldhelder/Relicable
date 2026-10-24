using System;
using System.Collections.Generic;
using System.Numerics;
using Relicable.Diagnostics;
using Relicable.Model;

namespace Relicable.Steps;

// Debug-only driver for the U'Ghamaro approach. It uses the SAME ApproachPathDriver and the same
// authored ApproachAreas path as KillTargetExecutor, so testing does not depend on still having
// book 7/423 active. Two modes:
//   pull    - teleport to Outer La Noscea, walk P1-P3, then locate/engage 精英巡逻员;
//   navigate- only walk P1-P3 and report the distance to the target search area.
public static class ApproachPathTestRunner
{
    private enum Phase { Teleport, Approach, Target, Done }

    private const uint OuterLaNoscea = 180;
    private const string TargetName = "精英巡逻员";
    private const long TargetWaitMs = 30_000;

    private static bool _running;
    private static bool _engage;
    private static bool _control;
    private static string _targetName = TargetName;
    private static Phase _phase;
    private static AetheryteTeleportExecutor? _teleport;
    private static StepData? _teleportStep;
    private static List<Vector3>? _path;
    private static Vector3 _targetPos;
    private static bool _hasMob;
    private static Vector3 _mobPos;
    private static readonly ApproachPathDriver Driver = new();
    private static long _phaseAt;
    private static string _status = string.Empty;

    public static bool IsRunning => _running;
    public static string Status => _status;

    public static void Start(bool engage)
    {
        if (_running)
            return;
        if (Plugin.AutomationRunning)
        {
            _status = "自动化正在运行，先停止再测试。";
            return;
        }
        if (Plugin.ObjectTable.LocalPlayer is null)
        {
            _status = "未登录。";
            return;
        }

        var pos = Data.BraveBookPositions.MonsterWorld(423);
        var path = Data.ApproachAreas.PathFor(OuterLaNoscea, pos);
        if (path is null || path.Count == 0)
        {
            _status = "423 未命中 ApproachArea / 没有路径。";
            return;
        }

        var aetheryte = Data.Locations.AetheryteForTerritory(OuterLaNoscea, pos);
        if (aetheryte == 0)
        {
            _status = "找不到拉外以太之光。";
            return;
        }

        Begin(aetheryte, pos ?? default, path, engage, control: false, TargetName);
    }

    // Non-拉外 control: uses a known MonsterNoteTarget outside the ApproachArea and must NOT take
    // the cave approach. It simply teleports and travels to that target.
    public static void StartControl()
    {
        if (_running)
            return;
        if (Plugin.AutomationRunning)
        {
            _status = "自动化正在运行，先停止再测试。";
            return;
        }
        if (Plugin.ObjectTable.LocalPlayer is null)
        {
            _status = "未登录。";
            return;
        }

        const uint row = 416;
        var territory = Data.BraveBookPositions.MonsterTerritory(row);
        var pos = Data.BraveBookPositions.MonsterWorld(row);
        if (territory == 0 || pos is null)
        {
            _status = "非拉外对照目标 416 没有坐标。";
            return;
        }
        if (Data.ApproachAreas.PathFor(territory, pos) is not null)
        {
            _status = "对照目标 416 意外命中 ApproachArea，跳过。";
            return;
        }

        var aetheryte = Data.Locations.AetheryteForTerritory(territory, pos);
        if (aetheryte == 0)
        {
            _status = "非拉外对照目标找不到以太之光。";
            return;
        }

        var name = Data.Sheets.MonsterName(row);
        if (string.IsNullOrWhiteSpace(name))
            name = $"Monster {row}";
        Begin(aetheryte, pos.Value, path: null, engage: true, control: true, name);
    }

    private static void Begin(uint aetheryte, Vector3 pos, List<Vector3>? path,
        bool engage, bool control, string targetName)
    {
        _engage = engage;
        _control = control;
        _targetName = targetName;
        _path = path;
        _targetPos = pos;
        _hasMob = false;
        _mobPos = default;
        Driver.Reset();
        _phase = Phase.Teleport;
        _phaseAt = Environment.TickCount64;
        _running = true;
        _teleport = new AetheryteTeleportExecutor();
        _teleportStep = new StepData { Type = StepType.AetheryteTeleport, AetheryteId = aetheryte };
        _teleport.Start(_teleportStep, Plugin.Context);
        _status = control
            ? $"非拉外对照：传送 {aetheryte} → {targetName}..."
            : $"传送拉外（aetheryte {aetheryte}）...";
        DebugLog.Info($"[拉外测试] 开始：{(control ? "非拉外对照" : engage ? "拉怪" : "只导航")}，目标 {targetName}");
    }

    public static void Stop()
    {
        if (!_running)
            return;
        _running = false;
        _phase = Phase.Done;
        try
        {
            _teleport?.Stop(Plugin.Context);
            Driver.MarkDone(Plugin.Context, "DebugApproach");
            Plugin.Context.Navmesh.Stop();
            Plugin.Context.Rotation.Disable();
        }
        catch
        {
            // Debug cleanup must not throw.
        }
        _teleport = null;
        _teleportStep = null;
        _path = null;
        _status = "已停止";
        DebugLog.Info("[拉外测试] 已停止");
    }

    public static void Tick()
    {
        if (!_running)
            return;
        if (!Plugin.ClientState.IsLoggedIn)
        {
            Stop();
            return;
        }

        var ctx = Plugin.Context;
        var now = Environment.TickCount64;

        switch (_phase)
        {
            case Phase.Teleport:
                if (_teleport is null || _teleportStep is null)
                {
                    Stop();
                    return;
                }
                var ts = _teleport.Update(_teleportStep, ctx);
                if (ts == ExecutorStatus.Failed)
                {
                    _status = "传送失败";
                    Stop();
                }
                else if (ts == ExecutorStatus.Complete)
                {
                    _teleport.Stop(ctx);
                    _teleport = null;
                    _teleportStep = null;
                    _phase = _control ? Phase.Target : Phase.Approach;
                    _phaseAt = now;
                    _status = _control
                        ? $"非拉外对照：前往 {_targetName}..."
                        : "到达拉外；前往 P1（远距离会骑乘/飞行）...";
                    DebugLog.Info(_control
                        ? "[拉外测试] 非拉外对照，前往目标"
                        : "[拉外测试] 到达区域，前往 P1");
                }
                break;

            case Phase.Approach:
                var me = Plugin.ObjectTable.LocalPlayer?.Position ?? _targetPos;
                if (Driver.Tick(ctx, _path!, me, "DebugApproach"))
                {
                    if (Driver.Failed)
                    {
                        _status = $"Approach 失败：{Driver.Failure}";
                        _phase = Phase.Done;
                        _running = false;
                        DebugLog.Warn($"[拉外测试] Approach 失败：{Driver.Failure}");
                        break;
                    }
                    Driver.MarkDone(ctx, "DebugApproach");
                    if (!_engage)
                    {
                        _phase = Phase.Done;
                        _running = false;
                        _status = $"P1-P3 完成；目标搜索点距离 {Vector3.Distance(me, _targetPos):0}y（未拉怪）";
                        DebugLog.Info("[拉外测试] 只导航完成");
                        break;
                    }
                    _phase = Phase.Target;
                    _phaseAt = now;
                    _status = "Approach 完成；等待目标下发...";
                    DebugLog.Info("[拉外测试] Approach 完成，等待目标");
                }
                break;

            case Phase.Target:
                var mob = ctx.Targeting.FindNamed(_targetName);
                if (mob is not null)
                {
                    _hasMob = true;
                    _mobPos = mob.Position;
                    ctx.Targeting.SetTarget(mob);
                }

                // Once the mob has streamed in, commit to it. Do NOT alternate back to the
                // authored search anchor on a tick where FindNamed briefly returns null; that is
                // what made the character shuttle between 141,-699 and 177,-654 forever.
                if (_hasMob)
                {
                    var target = mob?.Position ?? _mobPos;
                    var dist = Vector3.Distance(meOrTarget(), target);
                    TravelTo(ctx, target);
                    _status = mob is not null
                        ? $"发现 {_targetName}：{dist:0}y；靠近中"
                        : $"目标暂时不可选；继续前往最后位置 {dist:0}y";

                    if (dist <= 5f)
                    {
                        if (mob is not null)
                        {
                            ctx.Rotation.EnableManual();
                            Combat.CombatAssist.Engage(ctx);
                        }
                        _status = $"已到达 {_targetName} 附近";
                        _phase = Phase.Done;
                        _running = false;
                        DebugLog.Info("[拉外测试] 已到达目标附近");
                    }
                    break;
                }

                // Never seen yet: go to the authored search anchor so the server streams it in.
                var anchor = ctx.Navmesh.LandableFloorForMapPoint(_targetPos) ?? _targetPos;
                if (Vector3.Distance(meOrTarget(), anchor) > 5f)
                {
                    TravelTo(ctx, anchor);
                    _status = $"目标未出现；前往搜索点 {Vector3.Distance(meOrTarget(), anchor):0}y";
                }
                else
                {
                    _status = "目标搜索点已到达；等待目标下发";
                }

                if (now - _phaseAt > TargetWaitMs)
                {
                    _status = "Approach 完成，但目标未在探测范围内出现";
                    _phase = Phase.Done;
                    _running = false;
                    DebugLog.Warn("[拉外测试] 目标等待超时");
                }
                break;
        }
    }

    private static void TravelTo(ExecutionContext ctx, Vector3 dest)
    {
        var me = Plugin.ObjectTable.LocalPlayer?.Position ?? dest;
        var dist = Vector3.Distance(me, dest);
        Combat.Mount.EnsureMounted(ctx, dist);
        ctx.Navmesh.MoveCloseTo(dest, Flight.ShouldFly(ctx, dist), 3f);
    }

    private static Vector3 meOrTarget()
        => Plugin.ObjectTable.LocalPlayer?.Position ?? _targetPos;
}
