# 本地开发流程

GitHub 账号封禁期间，发布流程暂停；代码、构建和数据校验全部在本地完成。

## 1. 准备

- Windows + .NET 10 SDK (x64)
- 国服 XIVLauncher 已启用 Dalamud
- ECommons clone 在仓库根目录：`ECommons/ECommons/ECommons.csproj`
- 国服 dev hook：`%APPDATA%\XIVLauncherCN\addon\Hooks\dev`

## 2. 构建并加载

```powershell
.\build.ps1
```

构建必须为 0 warning / 0 error。产物在 Relicable/bin/Debug；dev hook 只是编译引用库路径。

游戏内：

1. 确认用户已在 `/xlsettings` → Experimental 自行配置 Dev Plugin Locations 指向 `Relicable/bin/Debug`；不要自动修改该设置。
2. `/xlplugins` 启用或重载 **Relicable**（开发插件）。
3. 运行 `/relic`。
4. 修改代码后重新构建，再关闭/启用一次插件，或使用自动重载。

## 3. 版本号

发布前/需要让 dev 插件识别为新构建时，同时修改：

- `Relicable/Relicable.csproj`：`Version` / `AssemblyVersion` / `FileVersion`
- `Relicable/Relicable.json`：`AssemblyVersion`
- `repo.json`：`AssemblyVersion` / `TestingAssemblyVersion`

本地调试期间可以不改版本；需要强制重载时按 `0.0.0.1` 递增最后一段。

## 4. 数据工具

```powershell
python -m pip install -r tools/requirements.txt
python tools/gen_leve_tables.py
python tools/gen_quest_tables.py
python tools/gen_quest_tables.py --check
python tools/validate_leve_tables.py --check
python tools/validate_quest_tables.py --check
```

CN 校验通过 `ffxiv-datamining-cn` 的 raw CSV 读取；GitHub 上传被封不影响读取。
生成物不要手改。

## 5. 日志与验证

- 日志：`%APPDATA%\XIVLauncherCN\dalamud.log`
- 排查前在 `/relic config` 开启调试日志，复现后取 `/xllog`
- 每次修复至少验证：构建 0/0、相关校验器通过、进游戏复现路径

## 6. 提交与发布

- 本地提交按功能拆分，信息写清“修了什么/为什么”
- **不要 push**，直到账号恢复
- 发布恢复后再统一处理：版本号、`CHANGELOG.md`、`repo.json` /
  `pluginmaster.json` 下载链接、Release zip

## 7. 文档

- 用户入口：`README.md`
- 构建：`BUILDING.md`
- 架构：`DESIGN.md`
- 国服事实：`docs/cn/`
- 生成物：`tools/generated/`（自动生成，不手改）
