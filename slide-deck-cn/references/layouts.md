# 布局画廊

为单张幻灯片提供可选的布局提示。在大纲的 `// LAYOUT` 区段中指定。

## 单张幻灯片布局

| 布局 | 说明 | 最适用 |
|------|------|--------|
| `title-hero` | 居中大标题 + 副标题 | 封面、章节分隔页 |
| `quote-callout` | 突出的引言并附署名 | 证言、关键洞察 |
| `key-stat` | 单个大数字作为视觉焦点 | 冲击数据、关键指标 |
| `split-screen` | 一半图像、一半文字 | 特性亮点、对比 |
| `icon-grid` | 带文字标签的图标网格 | 特性、能力、收益 |
| `two-columns` | 平衡的双栏内容 | 并列信息、对偶要点 |
| `three-columns` | 三栏内容 | 三项对比、分类 |
| `image-caption` | 满版图像 + 文字叠加 | 视觉叙事、情感渲染 |
| `agenda` | 带高亮的编号列表 | 会议概览、路线图 |
| `bullet-list` | 结构化要点 | 简单内容、列表 |

## 信息图衍生布局

| 布局 | 说明 | 最适用 |
|------|------|--------|
| `linear-progression` | 从左到右的顺序流 | 时间线、分步 |
| `binary-comparison` | A 与 B 并排 | 前后对比、利弊 |
| `comparison-matrix` | 多因素对比网格 | 特性对比 |
| `hierarchical-layers` | 金字塔或堆叠层级 | 优先级、重要性 |
| `hub-spoke` | 中心节点 + 放射元素 | 概念图、生态 |
| `bento-grid` | 大小不一的方块拼接 | 概览、总结 |
| `funnel` | 逐级收窄的阶段 | 转化、筛选 |
| `dashboard` | 图表/数字组合的指标面板 | KPI、数据展示 |
| `venn-diagram` | 相交的圆形 | 关系、交集 |
| `circular-flow` | 连续循环 | 周期性流程 |
| `winding-roadmap` | 带里程碑的弯曲路径 | 旅程、时间线 |
| `tree-branching` | 父子层级 | 组织架构、分类 |
| `iceberg` | 可见层 vs 隐藏层 | 表面 vs 深层 |
| `bridge` | 鸿沟与连接 | 问题-解决 |

**用法**：在幻灯片的 `// LAYOUT` 区段中加入 `Layout: <名称>`。

## 布局选择技巧

**让布局匹配内容**：
| 内容类型 | 推荐布局 |
|----------|----------|
| 单一叙事 | `bullet-list`、`image-caption` |
| 两个概念 | `split-screen`、`binary-comparison` |
| 三个要素 | `three-columns`、`icon-grid` |
| 流程/步骤 | `linear-progression`、`winding-roadmap` |
| 数据/指标 | `dashboard`、`key-stat` |
| 关系 | `hub-spoke`、`venn-diagram` |
| 层级 | `hierarchical-layers`、`tree-branching` |

**布局节奏模式**：
| 位置 | 推荐布局 |
|------|----------|
| 开场 | `title-hero`、`agenda` |
| 中段 | 与内容相关的布局 |
| 收尾 | `quote-callout`、`key-stat` |

**应避免的常见错误**：
- 用三栏布局承载两项内容（会留空一栏）
- 把图表/表格堆叠在文字下方（应改为并排）
- 没有真实图像却使用图像类布局
- 仅为强调而用引言布局（应仅用于带署名的真实引言）
