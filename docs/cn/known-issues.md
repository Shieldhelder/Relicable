# 国服已知问题与限制

> 记录当前版本的行为边界，不代替日志排查。最后核对：`1.6.0.3`。

## 分发/开发

- GitHub 账号处于封禁状态：本地构建优先，仓库安装、自动更新与 Release 暂不可用。
- `repo.json` 与 `pluginmaster.json` 的 Relicable 下载链接已移除，恢复账号后统一补回。
- 本地构建产物来自 `.\build.ps1`；重新构建后需重载插件。

## 依赖

- 必需：vnavmesh、战斗后端（BossMod Reborn / RSR / Wrath Combo 三选一）、Lifestream、
  TextAdvance、AutoDuty。
- AutoDuty 国服配置使用 `Meta.*` / `DutyConfig.*`；不要用国际服顶层字段。
- 过场动画中自动丢弃失败是客户端限制，不是插件错误。

## 理符/FATE

- 理符完成到返回提示之间存在状态窗口；当前通过完成时导航保持与 `NpcInteractor` 过场保护处理。
- 护送理符会主动清理玩家/看门犬附近的普通敌对怪；看门犬被攻击也会处理。
- 部分 FATE 有特殊完成条件（如 633 起风珠），已按数据表加入优先目标；其它 FATE 仍按通用目标选择。
- FATE 610 的召唤 NPC 是「千里眼 米安娜」；名称变化会导致 FATE 不出现。

## 导航/坐骑

- 坐骑召唤被打断后，插件不会继续请求飞行；会回到地面移动/等待重新召唤。
- 传送步骤只有在目标地图不同且需要施法时才落地/下坐骑。
- 多水晶区域按目标坐标选最近水晶；路径文件名仍保持上游英文武器名。

## 数据

- CN 校验依赖 raw.githubusercontent.com；网络不可用时校验会失败，但不影响已构建插件运行。
- `tools/generated/` 是参考产物，不随插件发布；不要把它当成运行时数据。
- 同名的关键物品/宝箱必须优先按 DataId 匹配，不能只靠名字。

## 日志

- 日志：`%APPDATA%\XIVLauncherCN\dalamud.log`
- 复现前在 `/relic config` 开启调试日志；附上 `/xllog` 输出。


