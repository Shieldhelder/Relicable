# Build Relicable against the CN client's Dalamud dev hook.
# The dev hook path is derived from %APPDATA%, so no machine-specific path is stored here.
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$devHook = Join-Path $env:APPDATA 'XIVLauncherCN\addon\Hooks\dev\'

if (-not (Test-Path (Join-Path $devHook 'Dalamud.dll'))) {
    throw "Dalamud dev hook not found: $devHook"
}

if (-not (Test-Path (Join-Path $root 'ECommons\ECommons\ECommons.csproj'))) {
    throw "ECommons is missing. Run: git clone https://github.com/NightmareXIV/ECommons.git ECommons"
}

dotnet build (Join-Path $root 'Relicable\Relicable.csproj') `
    -c Debug `
    -p:Platform=x64 `
    -p:DalamudLibPath="$devHook"

exit $LASTEXITCODE
