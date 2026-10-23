# 国服验证状态

> 只记录能复现、能定位的结论。代码是事实源；“已验证”指在当前国服客户端/版本上实际通过。
> 最后核对版本：`1.6.0.1`。

## 已验证

- [x] 国服客户端语言为 `ChineseSimplified`
- [x] 国服 dev hook 构建 0 error / 0 warning
- [x] `BaseRelicCatalog` 使用本地 Lumina 表按名称建索引
- [x] `MatchesIdentity` 优先 `BaseId`，其次精确名称
- [x] 武器升级后缀与半成品命名在国服 Item 表存在
- [x] 12 个魂晶名、主要副本名、材料名、理符名来自国服表
- [x] 任务表、武器/关卡名称与任务全 ID 对应（CN 校验器通过）
- [x] 加尔赞强化按当前职业过滤武器
- [x] FATE 610 召唤 NPC、633 起风珠、宝箱「宝箱」、巡逻「巡视地点」等对象名
- [x] AutoDuty 嵌套配置路径生效（`Meta.Unsynced` read-back `True`）
- [x] 理符完成后导航停止，返回/收奖励交接不再在加载中重发 vnav
- [x] 上坐骑失败后不再请求飞行；坐骑召唤期间不先步行
- [x] 已处于目标地图的传送步骤不会强制落地/下坐骑
- [x] Animus 怪物/FATE/理符与古武路径按目标坐标选择最近水晶

## 待进游戏核实

- [ ] 雷蒙处圣魂菜单的逐字措辞
- [ ] 冶炼炉 EObj 的准确名称
- [ ] G'Jusana 换书分组/单册的逐字措辞
- [ ] 奥里亚娜兑换分类的准确名称
- [ ] 雇员菜单「委托或取出物品 / 退出」的准确措辞
- [ ] 同名关键物品多行时 `KeyItemCount` 命中的实际行
- [ ] 少数 FATE/理符的特殊目标与完成条件

## 已知正常现象

- 过场动画中自动丢弃失败是正常限制，不是流程错误。
- 理符返回提示可能由 TextAdvance/YesAlready 代点；导航保持由 `LeveRunner` 完成时统一设置，
  不依赖提示由谁点击。
- 生成物 `tools/generated/` 是参考/采集产物，不随插件运行。

## 排查顺序

1. 确认版本与日志：`%APPDATA%\XIVLauncherCN\dalamud.log`
2. 在 `/relic config` 开启调试日志，复现后取 `/xllog`
3. 检查依赖状态：`/relic config` → 依赖
4. 若是数据表问题，运行 `tools/validate_*_tables.py --check`
5. 若是导航/坐骑，先确认 `Mounted/InFlight` 与实际状态，再看 vnav 日志


