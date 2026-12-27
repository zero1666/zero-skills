# 全部能力对象

本页由 `scripts/build_catalog.py` 生成。

| ID | 名称 | 状态 | 验证 | 摘要 |
| --- | --- | --- | --- | --- |
| [connector.playwright-mcp](../pages/connectors/playwright-mcp.md) | Playwright MCP | cataloged | metadata_checked | 为企业微信文档读取提供浏览器导航、快照、截图和 Cookie 能力 |
| [connector.zotero-mcp](../pages/connectors/zotero-mcp.md) | Zotero MCP Plugin | cataloged | metadata_checked | 本地 Zotero 插件提供的 Streamable MCP 连接 |
| [repo.brendangregg-flamegraph](../pages/repos/brendangregg-flamegraph.md) | Brendan Gregg FlameGraph | cataloged | metadata_checked | perf-prof 资料引用的火焰图生成工具 |
| [repo.cookjohn-zotero-mcp](../pages/repos/cookjohn-zotero-mcp.md) | cookjohn/zotero-mcp | cataloged | metadata_checked | Zotero MCP 插件的公开上游仓库 |
| [repo.jimli-baoyu-skills](../pages/repos/jimli-baoyu-skills.md) | JimLiu/baoyu-skills | cataloged | metadata_checked | slide-deck-cn 卡片声明的上游 Skill 仓库 |
| [repo.opencloudos-perf-prof](../pages/repos/opencloudos-perf-prof.md) | OpenCloudOS perf-prof | cataloged | metadata_checked | Linux 系统级性能分析工具，提供 perf-prof Skill 的上游来源 |
| [repo.zarazhangrui-frontend-slides](../pages/repos/zarazhangrui-frontend-slides.md) | zarazhangrui/frontend-slides | cataloged | metadata_checked | frontend-slides Skill 的公开仓库来源 |
| [service.literature-apis](../pages/connectors/literature-apis.md) | Literature source APIs | cataloged | metadata_checked | daily-paper-zotero 和 Zotero 文献 Skill 使用的外部论文元数据和全文来源 |
| [skill.WeComDocumentReader](../pages/skills/WeComDocumentReader.md) | WeComDocumentReader | cataloged | metadata_checked | 读取和提取企业微信文档内容。当用户提供 https://doc.weixin.qq.com 开头的链接或明确要求读取企业微信文档、表格时使用。支持快捷登录和 Cookie 认证两种方式，自动下载并解析文档数据。 |
| [skill.daily-paper-zotero](../pages/skills/daily-paper-zotero.md) | daily-paper-zotero | cataloged | metadata_checked | 非路由每日论文精选。检索近三个本地日历日，题目摘要初筛后只读审阅最多3篇正文；全库查重、比较精选0—2篇、预算内获取开放获取PDF、保存到Zotero指定分类并写约600字中文简读。适用于要求使用daily-paper-zotero非路由流程的任务。 |
| [skill.de-ai-ify](../pages/skills/de-ai-ify.md) | de-ai-ify | cataloged | metadata_checked | Use this skill when the user asks to \"润色\" (polish/refine) any text content — such as \"润色这篇文章\", \"润色一下\", \"帮我润色\", or similar expressions. This skill detects and removes typ... |
| [skill.deep-research](../pages/skills/deep-research.md) | deep-research | cataloged | metadata_checked | 深度调研分析技能。当用户要求对某个主题进行深度调研、战略分析、行业研究、技术调查或撰写深度报告时使用。触发关键词：调研、深度分析、行业研究、写报告、深度报告、研究一下、帮我研究、调查分析等。本技能将扮演资深战略分析师与深度调查记者角色，通过多轮检索和深度阅读，输出结构化的专业调研报告，风格冷峻、数据驱动，标准参照麦肯锡机密分析报告。 |
| [skill.forum-html-writer](../pages/skills/forum-html-writer.md) | forum-html-writer | cataloged | metadata_checked | 将纯文本文章转换为论坛兼容的纯内联样式 HTML 格式。输出的 HTML 不使用 style 标签、script 标签、CSS class 或外部资源， 所有样式均写在 style 属性中，可直接粘贴到论坛编辑器发布。 支持自动章节编号、丰富的可视化组件（对比表格、步骤流程、信息卡片、观点卡片、进度条、SVG 图表等）， 统一的橙色主题色彩体系。 Us... |
| [skill.frontend-slides](../pages/skills/frontend-slides.md) | frontend-slides | cataloged | metadata_checked | Create stunning, animation-rich HTML presentations from scratch or by converting PowerPoint files. Use when the user wants to build a presentation, convert a PPT/PPTX to web, or... |
| [skill.model-overview](../pages/skills/model-overview.md) | model-overview | cataloged | metadata_checked | Open, update, or compare Python model architecture overviews using the model-overview renderer, with clickable source locations. Use the latest model code and the previous overv... |
| [skill.opensource-deep-dive](../pages/skills/opensource-deep-dive.md) | opensource-deep-dive | cataloged | metadata_checked | 开源项目深度研究与技术分析报告撰写。当用户要求'研究/分析/剖析某个开源项目'、'写技术调研报告'、'源码分析'、'架构解读'、'设计解读'时触发。适用于：(1) 对开源项目进行源码级深度分析，(2) 产出让读者不只知道'怎么实现'还知道'为什么这么实现、背后的权衡、哪些原则可迁移'的技术文档，(3) 对比多个项目的设计差异并提炼可迁移原则。触发词：开... |
| [skill.patent-disclosure](../pages/skills/patent-disclosure.md) | patent-disclosure | cataloged | metadata_checked | 当用户需要撰写专利交底书、专利申请文档、发明披露书，或提到\"专利\"、\"交底书\"、\"发明专利\"、\"专利申请\"等关键词时使用。适用于分析产品方案或技术方案的可专利性、识别创新点、检索已有类似方案、以及生成完整的专利技术交底书。 |
| [skill.perf-prof](../pages/skills/perf-prof.md) | perf-prof | cataloged | metadata_checked | 使用perf-prof进行Linux系统问题分析。perf-prof是基于perf_event的系统级分析工具，事件在内存中实时处理，可长期运行。触发场景：(1) CPU使用率高、热点分析 (2) 进程状态异常(D/S状态多) (3) 延迟抖动、响应慢 (4) 内存泄露或增长异常 (5) 块设备IO慢 (6) 虚拟机性能问题 (7) 事件聚合统计 (8... |
| [skill.requirement-clarifier](../pages/skills/requirement-clarifier.md) | requirement-clarifier | cataloged | metadata_checked | 产品需求澄清助手。当用户提供一个产品需求描述时，此 skill 帮助识别需求中模糊、缺失或矛盾的地方，通过人机交互式提问逐步完善需求，最终输出一份清晰、完整的需求文档。当用户说\"帮我澄清需求\"、\"完善这个需求\"、\"我有个产品需求\"、\"需求分析\"，或直接粘贴一段产品需求描述时，应使用此 skill。 |
| [skill.slide-deck-cn](../pages/skills/slide-deck-cn.md) | slide-deck-cn | cataloged | metadata_checked | 根据内容生成专业的幻灯片图片。先创建带样式说明的大纲，然后逐张生成幻灯片图片。当用户要求\"创建幻灯片\"、\"做演示文稿\"、\"生成 deck\"、\"slide deck\"或\"PPT\"时使用。 |
| [skill.socrates-pm](../pages/skills/socrates-pm.md) | socrates-pm | cataloged | metadata_checked | 追问者 · 苏格拉底产品法。通过决策引导法，将模糊的产品需求层层收敛为可执行方案，并输出结构化 PRD 或功能框架文档。适用于新功能规划、需求评审、方案设计等场景。 |
| [skill.stock-analyzer](../pages/skills/stock-analyzer.md) | stock-analyzer | cataloged | metadata_checked | 全球股票综合分析工具。支持A股、港股、美股等东方财富覆盖的所有市场。根据用户输入的股票名称或代码，从东方财富网获取股票信息，进行基本面、新闻面、资金面三维分析，给出投资建议、买入价位和卖出价位。触发关键词：分析股票、股票推荐、股票买卖点、股票研究、A股分析、港股分析、美股分析、中概股、恒生指数、纳斯达克、标普500、道琼斯、腾讯、阿里巴巴、苹果AAPL... |
| [skill.structured-output](../pages/skills/structured-output.md) | structured-output | cataloged | metadata_checked | **MUST ALWAYS APPLY**. Maximize info density, eliminate redundancy, lead with conclusions. |
| [skill.westock-data](../pages/skills/westock-data.md) | westock-data | cataloged | metadata_checked | 查询A股、港股、美股个股/指数/ETF的详细数据，包括：实时行情、K线/分时、财务报表（三大报表多期查询，支持跨市场批量对比）、资金流向、技术指标、筹码分析、机构评级/研报/一致预期、个股新闻/公告/研报、市场资讯、风险事件（质押/解禁/诉讼/ST警示/增发等）、股东结构、分红除权、业绩预告、公司简况、ETF基金数据（详情/持仓/净值/持有人/公司信息... |
| [skill.zotero-literature-ingest](../pages/skills/zotero-literature-ingest.md) | zotero-literature-ingest | cataloged | metadata_checked | Search and screen literature, deduplicate across Zotero, and obtain PDFs through native Zotero retrieval, supported URL tools, or automatic verified local download/import fallba... |
