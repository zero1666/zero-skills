# 模型结构总览工具

页面展示一张已审阅的总览图。点击节点查看当前源码。在你使用的 AI 工具里更新内部描述后，点击「更新总览」加载新图。

```sh
tar -xzf model-overview.tar.gz
cd model-overview
python3 -m tool serve REPO MODEL --spec specs/onetrans-v15.json --port 8769
```

打开 [模型总览](http://127.0.0.1:8769/)。查看[更新流程](LIVE.md)和[描述格式](SCHEMA.md)。

如需在 AI 工具中使用更新流程，可以安装配套技能：

```sh
python3 scripts/install_skill.py --target codex
```

`validate` 检查描述文件，`render` 导出独立的 HTML。服务和离线命令均使用 Python 3.9 或以上版本。

[双模型对比](LIVE.md#比较两个模型)可并列查看两份总览、计算差异及各自源码。RankMixer → OneTrans 的实例入口为 [any1 内网对比页](http://tianpouyang-any1.devcloud.woa.com:8770/)。

[RoughOneTransSampleV8 与 MinisterRankOneTransV15PrerankV2](http://tianpouyang-any1.devcloud.woa.com:8772/)按输入、token、骨干和任务头排列。点击节点可在源码下方查看模块说明。[训练指标](http://tianpouyang-any1.devcloud.woa.com:8772/#metrics)按场景和预测目标叠加各模型的曲线。选择图上的观测日可查看实际样本日期、AUC、GAUC 和样本数。

指标页默认查看各模型截止样本日往前 30 个日历日，也可切换近 7 天、近 14 天或全部记录。图例列出所选任务的实际日期和有观测的天数。切换周期会同时更新曲线、读数和日志明细。
