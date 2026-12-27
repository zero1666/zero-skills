# 按任务查找 Skill

先从目标任务进入，再查看具体 Skill 卡片和连接器要求。

| 任务 | 首选入口 | 相关能力 | 主要边界 |
| --- | --- | --- | --- |
| 读取企业微信文档 | [WeComDocumentReader](../skills/WeComDocumentReader.md) | Playwright MCP、企业微信文档 API | 需要宿主提供浏览器和登录态 |
| 文献检索与 Zotero 入库 | [zotero-literature-ingest](../skills/zotero-literature-ingest.md) | Zotero MCP、PDF 获取和核验 | MCP、插件和写入权限必须实时核实 |
| 每日论文精选 | [daily-paper-zotero](../skills/daily-paper-zotero.md) | Zotero MCP、外部文献 API | 预算、正文审阅和入库状态分别验收 |
| 制作 HTML 演示 | [frontend-slides](../skills/frontend-slides.md) | 浏览器、HTML/CSS/JS | 需要遵守视口适配规则 |
| 生成幻灯片图片 | [slide-deck-cn](../skills/slide-deck-cn.md) | Bun、npx、图像生成能力 | 依赖宿主可用的图像生成工具 |
| 股票综合分析 | [stock-analyzer](../skills/stock-analyzer.md) | 东方财富数据服务 | 外部数据可用性和时效需要复核 |
| 股票和宏观数据查询 | [westock-data](../skills/westock-data.md) | WeStock 数据接口 | 查询和选股由不同工具负责 |
| 模型结构总览 | [model-overview](../skills/model-overview.md) | Python 工具和源码仓库 | 不执行模型，只读取源码和配置 |
| Linux 性能分析 | [perf-prof](../skills/perf-prof.md) | perf-prof、Linux perf_event | 需要目标机器权限和工具安装 |
| 需求澄清与产品规划 | [requirement-clarifier](../skills/requirement-clarifier.md) | [socrates-pm](../skills/socrates-pm.md) | 交互式追问和最终产物边界不同 |
| 深度研究和源码分析 | [deep-research](../skills/deep-research.md) | [opensource-deep-dive](../skills/opensource-deep-dive.md) | 外部检索和源码证据需要分别记录 |
| 文章润色和论坛排版 | [de-ai-ify](../skills/de-ai-ify.md) | [forum-html-writer](../skills/forum-html-writer.md) | 保留原文结构和发布格式约束 |

这个页面是人工维护的任务导航。对象详情和状态以对应卡片为准。
