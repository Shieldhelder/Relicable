using FFXIVClientStructs.FFXIV.Client.Game;
using Relicable.BaseRelic;
using Relicable.Data;
using Relicable.Model;

namespace Relicable.Steps;

// Atma stage upgrade: once all 12 atmas are held, perform the Zenith -> Atma enhancement at
// Jalzahn ("Relic Weapon Zenith Enhancement": the UNEQUIPPED Zenith weapon + the 12 atmas forge
// the il100 Atma/Zodiac weapon). The travel/interact/menu machinery lives in
// JalzahnUpgradeExecutorBase; this class supplies the Atma-specific behaviour that differs from
// the Nexus upgrade:
//   * the weapon must be UNEQUIPPED to appear in Jalzahn's turn-in list, so it is unequipped
//     before the trip and picked in the menu by the HELD Zenith weapon's name (not the equipped
//     one), and the result (an Atma weapon delivered unequipped) is re-equipped afterwards;
//   * completion is the equipped weapon reaching the Atma tier -- but since the atmas are consumed
//     by the trade, the item count is never the signal;
//   * the trade is gated on the "Up in Arms" quest (which unlocks Jalzahn's enhancement services)
//     and on holding all 12 atmas and a Zenith weapon.
//
// SEAM: the "Relic Weapon Zenith Enhancement" main-menu wording is confirmed against game data
// (CustomTalk 721061), but the turn-in submenu structure is not, so the weapon pick + confirm are
// best-effort with logging and safe-fail (see the base class).
public sealed class AtmaUpgradeExecutor : JalzahnUpgradeExecutorBase
{
    // "Up in Arms" (Quest.csv 66971, once-ever): Gerolt -> Jalzahn; it introduces Jalzahn and
    // unlocks his relic enhancement services. Without it complete, the Zenith enhancement is not
    // offered, so a first-relic player who never accepted it would farm 12/12 then stall at Jalzahn.
    private const uint UpInArmsQuestId = 66971;

    public override StepType Handles => StepType.AtmaUpgrade;

    protected override RelicStage TargetStage => RelicStage.Atma;

    // Deliberately EMPTY: an "atma" needle would match Jalzahn's sibling main-menu line "Relic
    // Weapon Atma Enhancement" (CustomTalk 721062) before "zenith enhancement" is tried. The
    // weapon-pick (by the held Zenith name) covers the turn-in submenu, so no sub needle is needed.
    protected override string[] SubMenuNeedles => System.Array.Empty<string>();

    // Jalzahn's main menu -> the Zenith enhancement branch (CustomTalk 721061). Full phrase so it
    // cannot match the "Atma/Novus/Animus Enhancement" siblings or "Zodiac Weapon Awakening".
    protected override string[] MainMenuNeedles => new[] { "上古武器·天极", "天极强化", "zenith enhancement" };

    protected override string FlowLabel => "Atma upgrade (加尔赞)";

    protected override string RegisterFailGuidance =>
        "加尔赞的 dialogue ended but no Atma weapon appeared. Make sure the Zenith weapon is " +
        "UNEQUIPPED, all 12 atmas are held, and 'Up in Arms' is complete, then choose 'Relic Weapon " +
        "Zenith Enhancement' at 加尔赞 (秋瓜浮村, 黑衣森林北部林区) and select the weapon to turn " +
        "in. Do it manually if this persists (see the logged menu entries above).";

    // The held Zenith weapon's display name, captured at Start; the turn-in menu lists it (the
    // weapon is unequipped, so the equipped-hand name would be wrong/empty).
    private string _menuWeaponName = string.Empty;
    // True when this executor unequipped the Zenith weapon (so Stop can restore it on an abort).
    private bool _unequipped;

    // This executor is a reused singleton (one per StepType), so per-run fields MUST be cleared each
    // Start -- especially _unequipped, which is otherwise a one-way latch that would make OnStop
    // re-equip a bag relic on a later, unrelated abort.
    protected override void OnReset()
    {
        _menuWeaponName = string.Empty;
        _unequipped = false;
    }

    protected override string WeaponMenuName(ExecutionContext ctx) => _menuWeaponName;

    // Completion: the ACTIVE JOB's Atma-tier weapon is EQUIPPED. Checking only the tier would
    // accept another job's Atma weapon parked in the main hand (the reported "Warrior run upgraded
    // the Paladin swords"), so the item's job must match the class the player is on.
    protected override bool IsUpgraded(ExecutionContext ctx) => IsActiveJobAtmaEquipped();

    // Already have the Atma weapon (the trade happened, or a re-select mid-flow): equip it if it is
    // sitting unequipped and finish, WITHOUT travelling. Runs before BlockedReason because the
    // consumed atmas make the count 0, which would otherwise trip the <12 block.
    protected override bool TryFinishEarly(ExecutionContext ctx) => EquipHeldAtmaWeapon();

    protected override string? BlockedReason(ExecutionContext ctx)
    {
        if (BaseRelicState.ActiveRelicJob() == RelicJob.None)
            return "无法确定当前职业的古武任务。请切换到要制作古武的职业（并装备灵魂水晶）后重试。";
        if (!GameState.IsQuestComplete(UpInArmsQuestId))
            return "the 'Up in Arms' quest is not complete, so 加尔赞 does not offer the Zenith " +
                   "enhancement. Accept it from 盖罗尔特 (林场水车, 黑衣森林北部林区) and finish it -- it " +
                   "sends you to 加尔赞 -- then /relic start.";
        var held = GameState.AtmaCollectedCount();
        if (held < 12)
            return $"only {held}/12 atmas held -- the Zenith enhancement needs all 12. Finish the atma FATE farm first.";
        if (!GameState.TryFindHeldRelic(IsActiveJobZenith, includeEquipped: true, out _, out _, out _))
            return "no Zenith weapon for the current job found in your hands, armoury chest, or bags. " +
                   "Trade your base relic + 萨维奈灵药 at 冶炼炉 (盖罗尔特, 林场水车) for its Zenith form first.";
        return null;
    }

    // Before the trip: the weapon must be UNEQUIPPED to appear in Jalzahn's turn-in list. Capture
    // the ACTIVE JOB's held Zenith weapon for the menu pick; if it is equipped, unequip it. The
    // weapon list contains every job's Zenith relic, so an unfiltered pick can trade another job's
    // weapon -- exactly what happened when a Warrior run upgraded Curtana and Holy Shield.
    protected override void OnBeforeTrip(ExecutionContext ctx)
    {
        var equipped = GameState.EquippedWeaponItemId(0);
        if (IsActiveJobZenith(equipped))
        {
            _menuWeaponName = GameState.ItemName(equipped);
            // Remember the tier before it leaves the hands: stage is read off the EQUIPPED
            // weapon, so for the length of this trip the live read is None -- which would widen
            // Auto selection back to stages this character finished long ago. See RelicStageMemo.
            RelicStageMemo.Note(RelicStage.Relic);
            if (GameState.TryUnequipWeapon(0))
                _unequipped = true;
            else
                RelicStageMemo.Clear(); // nothing moved; the live read is still authoritative
            return;
        }

        if (GameState.TryFindHeldRelic(IsActiveJobZenith, includeEquipped: false,
                out _, out _, out var id))
            _menuWeaponName = GameState.ItemName(id);
    }

    // Each Interact tick: if the trade produced an Atma weapon sitting unequipped, equip it so the
    // completion (Atma tier equipped) fires. Returns true when it did the equip.
    protected override bool OnInteractTick(ExecutionContext ctx) => EquipHeldAtmaWeapon();

    protected override void OnStop(ExecutionContext ctx)
    {
        // If we unequipped the Zenith and the trade did not happen (aborted mid-flow), the character
        // is left bare-handed; re-equip a held relic so the next Start reads the correct stage.
        if (_unequipped && GameState.EquippedRelicItemId() == 0
            && GameState.TryFindRelicInBags(out var c, out var s))
            GameState.TryEquipFromBag(c, s);
    }

    // Equip an Atma-tier relic weapon for the ACTIVE JOB that is held but not currently in the
    // main hand. True when it did an equip; false otherwise. Filtering by job prevents a Warrior
    // run from equipping the Paladin Atma weapons the buggy trade left in the bags.
    private static bool EquipHeldAtmaWeapon()
    {
        if (IsActiveJobAtmaEquipped())
            return false;
        if (GameState.TryFindHeldRelic(IsActiveJobAtma,
                includeEquipped: false, out var c, out var s, out _))
        {
            GameState.TryEquipFromBag(c, s);
            return true;
        }
        return false;
    }

    // The player's current relic job, or None when the class is not a relic job.
    private static RelicJob ActiveJob => BaseRelicState.ActiveRelicJob();

    // The item is a Zenith weapon belonging to the active job (any job when the job is unknown).
    private static bool IsActiveJobZenith(uint itemId)
    {
        if (!RelicWeaponStages.IsZenithWeapon(itemId))
            return false;
        var job = ActiveJob;
        return job == RelicJob.None || RelicWeaponStages.JobOf(itemId) == job;
    }

    // The item is an Atma-tier relic belonging to the active job (any job when unknown).
    private static bool IsActiveJobAtma(uint itemId)
    {
        if (RelicWeaponStages.StageOf(itemId) != RelicStage.Atma)
            return false;
        var job = ActiveJob;
        return job == RelicJob.None || RelicWeaponStages.JobOf(itemId) == job;
    }

    // True when the main hand holds an Atma-tier relic for the active job.
    private static bool IsActiveJobAtmaEquipped()
        => IsActiveJobAtma(GameState.EquippedRelicItemId());
}
