# Building Relicable

Relicable is a Dalamud plugin. This fork targets the **CN client**; the local build is the
primary workflow because the GitHub account is currently suspended.

## 国服本地构建（优先）

### 前置条件

- Windows + .NET 10 SDK (x64)
- 国服 XIVLauncher，至少启动过一次并启用 Dalamud
- 将 [ECommons](https://github.com/NightmareXIV/ECommons) clone 到仓库根目录（不是子模块）
- 国服 dev hook 目录：`%APPDATA%\XIVLauncherCN\addon\Hooks\dev`

### 目录结构

```text
Relicable/                 <- 仓库根
  Relicable/
    Relicable.csproj
  tools/
  ECommons/
    ECommons/
      ECommons.csproj
```

### 构建并加载

```powershell
git clone https://github.com/Shieldhelder/Relicable
cd Relicable
git clone https://github.com/NightmareXIV/ECommons
.\build.ps1
```

`build.ps1` 会从 `%APPDATA%` 推导国服 dev hook，并把 `DalamudLibPath` 同时传给 ECommons。
构建产物在 `Relicable/bin/Debug`（dev hook 只是编译引用库，不是部署目录）。Dev Plugin
Locations 由用户自行在 `/xlsettings` → Experimental 中配置，然后启用/重载
**Relicable**，运行 `/relic`。

重新构建后需要在插件安装器中关闭再启用一次，或使用自动重载，让新 DLL 生效。

### 数据表生成与校验

```powershell
python -m pip install -r tools/requirements.txt
python tools/gen_leve_tables.py
python tools/gen_quest_tables.py
python tools/validate_leve_tables.py --check
python tools/validate_quest_tables.py --check
```

CN 校验读取 `ffxiv-datamining-cn` 的 raw CSV；GitHub 上传被封不影响读取。生成物在
`tools/generated/`，不要手改；`Relicable/Data/*.Generated.cs` 也应由生成器维护。

## 附录：上游/英文构建流程

以下内容保留给恢复上游同步或排查 SDK 差异时参考；日常 CN 开发以本节上面的流程为准。


## Prerequisites

- **Windows.** Dalamud is Windows-only and the target framework is `net10.0-windows`; this
  cannot be built on Linux or macOS.
- **XIVLauncher** ([FFXIVQuickLauncher](https://github.com/goatcorp/FFXIVQuickLauncher)), with
  the game launched through it at least once with Dalamud enabled.
- **.NET 10 SDK (x64).** Dalamud API 15 targets `net10.0-windows`; API 14 was the move to
  .NET 10.
- An editor: Visual Studio 2022 with the *.NET desktop development* workload, JetBrains Rider,
  or VS Code with the C# Dev Kit.

## 1. Clone the repository and ECommons

Relicable references [ECommons](https://github.com/NightmareXIV/ECommons) as a project, not a
NuGet package and not a submodule. Clone ECommons **inside** the repository root:

```bash
git clone https://github.com/Shieldhelder/Relicable
cd Relicable
git clone https://github.com/NightmareXIV/ECommons
```

The result must look exactly like this. Note the repository root and the plugin project
are both called `Relicable`, so the csproj sits two levels down. Its `ProjectReference` to
`..\ECommons\ECommons\ECommons.csproj` resolves relative to that inner folder, so ECommons
has to sit at the repository root — not beside it:

```
Relicable/              <- this repository (the repo root)
  Relicable/            <- the plugin project
    Relicable.csproj
  tools/
  ECommons/             <- clone it HERE
    ECommons/
      ECommons.csproj
```

ECommons is listed in `.gitignore` on purpose, so the clone will not show up as an untracked
change.

> **Reproducing a release build:** CI pins ECommons to an exact commit (the `$sha` line in
> `.github/workflows/release.yml`), because an upstream commit can otherwise break an
> already-tagged Relicable build — most likely just after a game patch, when ECommons is being
> updated frequently. A plain clone as above tracks the default branch instead, which is fine
> for day-to-day work. To match CI exactly, check that SHA out:
>
> ```bash
> git -C ECommons fetch --depth 1 origin <sha> && git -C ECommons checkout --detach FETCH_HEAD
> ```

## 2. Get the Dalamud dev libraries

Run FFXIV through XIVLauncher with Dalamud enabled once. That populates:

```
%AppData%\XIVLauncher\addon\Hooks\dev\
```

with `Dalamud.dll`, `ImGui.NET.dll`, `Lumina.dll`, `Lumina.Excel.dll`, `FFXIVClientStructs.dll`
and friends. `Dalamud.NET.Sdk` finds that path automatically. To use a different location, set
the `DALAMUD_HOME` environment variable to the folder containing `Dalamud.dll`.

**If `Hooks\dev` is empty**, XIVLauncher installed to a version-named folder instead
(`Hooks\15.0.3.0`) — seen on the release track as well as on a beta branch, so being on stable
does not rule it out. Copy the newest `Hooks\<version>` folder over `Hooks\dev` before building.
`DALAMUD_HOME` does not rescue this on its own: `ECommons.csproj` hardcodes the `dev` path on
Windows and reads `DALAMUD_HOME` only in a Linux-conditioned `PropertyGroup`, so the build dies
with roughly 1900 `CS0246`s naming *ECommons* files — which reads like an ECommons problem and is
really an empty folder.

## 3. Build

```bash
dotnet build Relicable/Relicable.csproj -c Release
```

The first build restores `Dalamud.NET.Sdk/15.0.0` from NuGet, so it needs internet access. Output
lands under `Relicable/bin/Release/` as `Relicable.dll`, with `Relicable.json` and the `Data/`
JSON files copied alongside. The SDK also writes a packaged plugin zip to
`Relicable/bin/Release/Relicable/latest.zip`.

**Match the SDK to your Dalamud.** If your installed Dalamud's API level differs from 15, change
`Dalamud.NET.Sdk/15.0.0` at the top of `Relicable.csproj` to the matching version and rebuild —
otherwise some FFXIVClientStructs or Lumina members will not line up.

## 4. Load it in-game as a dev plugin

1. In game, run `/xlsettings` and open the **Experimental** tab.
2. Under **Dev Plugin Locations**, add the full path to the folder containing the built
   `Relicable.dll`, then **Save**.
3. Open `/xlplugins`, find Relicable under installed/dev plugins, and enable it.
4. Run `/relic` to open the window (`/relic config` for settings).

After a rebuild, reload the dev plugin by toggling it off and on in the installer.

## 5. Install the companion plugins

The IPC integrations need these. `/relic config` → **Dependencies** shows live status and has
copy-repo buttons. Paste a repo URL into `/xlsettings` → Experimental → *Custom Plugin
Repositories*, **Save**, then install from `/xlplugins`.

| Plugin | Repository |
| --- | --- |
| vnavmesh | `https://puni.sh/api/repository/veyn` |
| Rotation Solver Reborn | `https://raw.githubusercontent.com/FFXIV-CombatReborn/CombatRebornRepo/main/pluginmaster.json` |
| BossMod Reborn | *(same CombatReborn repo as above)* |
| Wrath Combo | `https://love.puni.sh/ment.json` |
| Lifestream | `https://love.puni.sh/ment.json` |
| TextAdvance | `https://love.puni.sh/ment.json` — enable it globally |
| AutoDuty | `https://love.puni.sh/ment.json` |

## Regenerating the data tables

`Relicable/Data/*.Generated.cs` and the leve/quest tables are derived from XIVAPI by the Python
scripts in `tools/`, not hand-written. To regenerate:

```bash
pip install -r tools/requirements.txt
python tools/gen_leve_tables.py
python tools/gen_quest_tables.py
python tools/validate_leve_tables.py
python tools/validate_quest_tables.py
```

Run the validators after a game patch — they catch territory IDs that moved and names that
drifted, which otherwise fail silently at runtime by skipping a slot.

## Troubleshooting

**"Type or namespace not found" for Dalamud / ImGui / Lumina / FFXIVClientStructs**
The dev libraries are not where the SDK expects. Confirm step 2, or set `DALAMUD_HOME`.

**`NETSDK1045: ... does not support targeting .NET 10`**
Install the .NET 10 SDK.

**Single-symbol errors (`CS1061`, `CS0117`) on one member**
A version-sensitive API name differs in your installed Dalamud / Lumina / FFXIVClientStructs.
These are usually one-line fixes.

**`error MSB4025: An XML comment cannot contain '--'`**
Something added a double hyphen inside an XML comment in a `.csproj`. Use an en dash or reword.
