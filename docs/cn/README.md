# 国服文档

本目录是 Relicable 国服分支的事实文档入口。代码是唯一事实源；本文档只记录当前工作流、
已验证结论和待核实项。

## 文档索引

| 文件 | 内容 |
|---|---|
| [local-workflow.md](local-workflow.md) | 本地构建、重载、打包与提交流程 |
| [localization.md](localization.md) | 术语、菜单与功能性名称 |
| [verification.md](verification.md) | 已核实 / 待核实项 |
| [data-tooling.md](data-tooling.md) | 生成器、校验器与生成物规则 |
| [known-issues.md](known-issues.md) | 已知行为、限制与排查提示 |
| [../../tools/README.md](../../tools/README.md) | 数据工具完整说明 |
| [../RSR-ACR适配.md](../RSR-ACR适配.md) | RSR 目标覆盖、Ifrit EX 爆发循环切换、ACR 限制与排查 |
| [../NGA-古武魂武流程攻略-整理.md](../NGA-古武魂武流程攻略-整理.md) | 外部攻略参考，非代码事实源 |
| [../NGA-古武小黄书-九卷目标表.md](../NGA-古武小黄书-九卷目标表.md) | 外部攻略参考，非代码事实源 |

## 当前状态

- 当前分支版本：`1.6.0.5`
- GitHub 账号处于封禁状态：本地开发优先，仓库安装/自动更新暂不可用
- 本地构建：`.\build.ps1`，产物写入国服 dev hook
- CN 校验：`tools/validate_quest_tables.py --check` 和
  `tools/validate_leve_tables.py --check`
- 生成物：`tools/generated/` 与 `Relicable/Data/*.Generated.cs`，不要手改

## 维护规则

1. 不写易漂移的行号；引用代码时写 `文件:符号`。
2. 不把外部攻略当作事实源；菜单/物品名必须在国服客户端或 EXD 中核实。
3. 版本号、状态和“最后核实”信息随改动更新。
4. 生成器输出由脚本维护；手工内容放在 `Relicable/Data/` 的非 Generated 文件。
5. 本地开发说明优先于 GitHub 发布说明。



