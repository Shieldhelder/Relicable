# 国服数据工具

> 完整说明见 [tools/README.md](../../tools/README.md)。本页只记录国服分支的约定。

## 数据源

| 用途 | 数据源 |
|---|---|
| 结构/国际服 ID | XIVAPI v2 |
| 国服名称 | [ffxiv-datamining-cn](https://github.com/thewakingsands/ffxiv-datamining-cn) raw CSV |
| 运行时 | 国服客户端 Lumina（`ChineseSimplified`） |

GitHub 上传被封不影响拉取 raw CSV；若需要完全离线，可在 `tools/cn_sheets.py` 的缓存基础上
增加本地快照。

## 生成器

```powershell
python tools/gen_leve_tables.py
python tools/gen_quest_tables.py
```

- `gen_leve_tables.py` 会保留国服理符名与已提交的中文机制值；巡逻标记为「巡视地点」。
- `gen_quest_tables.py` 用 CN 表覆盖任务/NPC/分类名称，生成物在 `tools/generated/`。
- 生成物与 `Relicable/Data/*.Generated.cs` 不要手改；修改生成逻辑而不是改输出。

## 校验器

```powershell
python tools/validate_leve_tables.py --check
python tools/validate_quest_tables.py --check
```

- 两个校验器默认按国服数据校验。
- `--check` 会检查已提交生成物是否与当前生成结果一致。
- 需要 `requests`；CN 校验通过 HTTP 读取 raw GitHub CSV。

## 生成物

| 路径 | 性质 |
|---|---|
| `tools/generated/` | 参考/采集产物，不随插件发布 |
| `Relicable/Data/*.Generated.cs` | 运行时参考表，由生成器维护 |
| `Relicable/Data/relics/*.json` | 手工编写目标 |
| `Relicable/Data/questpaths/*.json` | 手工/上游任务路径 |

生成物文件头应保留自动生成标记。重新生成后，先跑校验器，再构建插件。
