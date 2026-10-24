using System;
using System.Collections.Generic;
using System.Numerics;
using Relicable.Diagnostics;
using Relicable.Model;

namespace Relicable.Steps;

// Formal end-to-end test for the 423 KillTarget step. It builds the SAME StepData/objective as
// RelicNoteDataGenerator (same Position/ApproachPath/TargetName) but uses an impossible completion
// threshold so the formal KillTargetExecutor does not stop immediately on an already-finished book.
// It then runs the REAL KillTargetExecutor: TryAcquireKillTarget, ApproachPathDriver, landing,
// target engagement. The debug runner does not implement its own target phase.
public static class KillTargetFormalTestRunner
{
    private enum Phase { Teleport, Kill, Done }

    private const uint MonsterRow = 423;
    private const uint OuterLaNoscea = 180;
    private const string TargetName = "精英巡逻员";
    private const int SyntheticCount = 999;
    private const long TimeoutMs = 120_000;

    private static bool _running;
    private static Phase _phase;
    private static AetheryteTeleportExecutor? _teleport;
    private static StepData? _teleportStep;
    private static KillTargetExecutor? _kill;
    private static StepData? _killStep;
    private static RelicObjective? _objective;
    private static RelicObjective? _previousObjective;
    private static long _startedAt;
    private static string _status = string.Empty;

    public static bool IsRunning => _running;
    public static string Status => _status;

    public static void Start()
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

        var pos = Data.BraveBookPositions.MonsterWorld(MonsterRow);
        if (pos is null)
        {
            _status = "423 没有 authored 坐标。";
            return;
        }
        var path = Data.ApproachAreas.PathFor(OuterLaNoscea, pos);
        if (path is null || path.Count == 0)
        {
            _status = "423 没有 ApproachPath。";
            return;
        }
        var aetheryte = Data.Locations.AetheryteForTerritory(OuterLaNoscea, pos);
        if (aetheryte == 0)
        {
            _status = "找不到拉外以太之光。";
            return;
        }

        _killStep = new StepData
        {
            Type = StepType.KillTarget,
            Count = SyntheticCount,
            TargetName = TargetName,
            Position = pos,
            ApproachPath = path,
        };
        _objective = new RelicObjective
        {
            Stage = RelicStage.Animus,
            Book = 7,
            Id = "debug-formal-kill-423",
            DisplayName = "正式 KillTarget 测试：精英巡逻员",
            TargetName = TargetName,
            Steps = new List<StepData> { _killStep },
            Completion = new CompletionCondition
            {
                Kind = CompletionKind.MonsterSlot,
                Slot = 0,
                Threshold = SyntheticCount,
                Book = 7,
            },
        };

        _previousObjective = Plugin.Context.CurrentObjective;
        Plugin.Context.CurrentObjective = _objective;
        Plugin.Context.StepStartTicks = Environment.TickCount64;

        _teleport = new AetheryteTeleportExecutor();
        _teleportStep = new StepData { Type = StepType.AetheryteTeleport, AetheryteId = aetheryte };
        _teleport.Start(_teleportStep, Plugin.Context);

        _phase = Phase.Teleport;
        _startedAt = Environment.TickCount64;
        _running = true;
        _status = $"传送拉外（aetheryte {aetheryte}），然后运行正式 KillTarget...";
        DebugLog.Info("[正式KillTarget测试] 开始 423");
    }

    public static void Stop()
    {
        if (!_running)
            return;
        _running = false;
        _phase = Phase.Done;
        try
        {
            _kill?.Stop(Plugin.Context);
            _teleport?.Stop(Plugin.Context);
            Plugin.Context.Navmesh.Stop();
            Plugin.Context.Rotation.Disable();
        }
        catch
        {
            // Debug cleanup must not throw.
        }
        Plugin.Context.CurrentObjective = _previousObjective;
        _previousObjective = null;
        _teleport = null;
        _teleportStep = null;
        _kill = null;
        _killStep = null;
        _objective = null;
        _status = "已停止";
        DebugLog.Info("[正式KillTarget测试] 已停止");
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
        if (now - _startedAt > TimeoutMs)
        {
            _status = "正式 KillTarget 测试超时";
            Stop();
            return;
        }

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
                    _kill = new KillTargetExecutor();
                    _kill.Start(_killStep!, ctx);
                    _phase = Phase.Kill;
                    _status = "正式 KillTarget 运行中（Approach + TryAcquireKillTarget）...";
                    DebugLog.Info("[正式KillTarget测试] 开始正式 KillTarget");
                }
                break;

            case Phase.Kill:
                if (_kill is null || _killStep is null)
                {
                    Stop();
                    return;
                }

                var ks = _kill.Update(_killStep, ctx);
                if (ks == ExecutorStatus.Failed)
                {
                    _status = "正式 KillTarget 失败";
                    Stop();
                    break;
                }
                if (ks == ExecutorStatus.Complete)
                {
                    _status = "正式 KillTarget 报告完成（合成目标不应发生）";
                    Stop();
                    break;
                }

                var target = Plugin.TargetManager.Target;
                if (target is not null
                    && string.Equals(target.Name.TextValue, TargetName, StringComparison.Ordinal)
                    && Vector3.Distance(Plugin.ObjectTable.LocalPlayer?.Position ?? default, target.Position) <= 5f)
                {
                    _status = $"正式目标已锁定：{TargetName}（{Vector3.Distance(Plugin.ObjectTable.LocalPlayer?.Position ?? default, target.Position):0.0}y）";
                    DebugLog.Info("[正式KillTarget测试] 目标已锁定");
                    Stop();
                }
                break;
        }
    }
}
