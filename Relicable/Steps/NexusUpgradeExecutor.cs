using Relicable.Model;

namespace Relicable.Steps;

// Nexus stage upgrade: once the Novus relic's Light reaches 2000, perform the Novus -> Nexus
// upgrade at Jalzahn. All the travel/interact/menu machinery lives in
// JalzahnUpgradeExecutorBase; this class only supplies the Nexus-specific needles and target.
public sealed class NexusUpgradeExecutor : JalzahnUpgradeExecutorBase
{
    public override StepType Handles => StepType.NexusUpgrade;

    protected override RelicStage TargetStage => RelicStage.Nexus;

    // Stage 2 (inside the Novus branch): the light/Nexus upgrade action. Best-effort needles.
    protected override string[] SubMenuNeedles => new[] { "镇魂", "光", "灵峰泉水", "nexus", "trueshot", "add light", "sacred spring", "light" };

    // Stage 1: Jalzahn's main menu -> the Novus branch (kept as the full phrase so it does not
    // also match a Novus-branch submenu header). "Relic Weapon: Animus Enhancement" is the
    // sibling we skip.
    protected override string[] MainMenuNeedles => new[] { "绝灵化", "novus enhancement" };

    protected override string FlowLabel => "镇魂强化（加尔赞）";

    protected override string RegisterFailGuidance =>
        "加尔赞的对话已结束，但武器没有强化为镇魂。可能是光之力未满（装备的新星武器需要 " +
        "2000/2000），或没有匹配到强化菜单项（见上方记录的菜单项）。若仍失败，请在加尔赞处" +
        "手动完成「将“上古武器·新星”绝灵化」。";
}
