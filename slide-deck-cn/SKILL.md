---
name: slide-deck-cn
description: 根据内容生成专业的幻灯片图片。先创建带样式说明的大纲，然后逐张生成幻灯片图片。当用户要求"创建幻灯片"、"做演示文稿"、"生成 deck"、"slide deck"或"PPT"时使用。
version: 1.57.0
metadata:
  openclaw:
    homepage: https://github.com/JimLiu/baoyu-skills#baoyu-slide-deck
    requires:
      anyBins:
        - bun
        - npx
---

# 幻灯片生成器（Slide Deck Generator）

将内容转化为专业的幻灯片图片。本套幻灯片是为**阅读和分享**设计的（每张幻灯片自带说明、滚动浏览有逻辑顺序、对社交媒体友好），而不是为现场演讲设计——这一前提决定了下文中所有的版式与信息密度选择。

## 用户输入工具

当本 skill 需要向用户提问时，按以下优先级选择工具：

1. **优先使用当前 agent 运行时内置的用户输入工具**——例如 `AskUserQuestion`、`request_user_input`、`clarify`、`ask_user` 或任何同等工具。
2. **回退方案**：如果不存在此类工具，则发送一条带编号的纯文本消息，请用户为每个问题回复所选编号或答案。
3. **批量提问**：如果工具支持单次调用提多个问题，把所有相关问题合并到一次调用中；如果只支持单问题，则按优先级一次问一个。

下文具体提到的 `AskUserQuestion` 仅作为示例——在其他运行时中替换为对应的本地工具。

## 图片生成工具

当本 skill 需要渲染图片时，按以下顺序解析后端：

1. **当前请求覆盖**——如果用户在当前消息中指定了某个后端，使用它。
2. **保存的偏好设置**——如果 `EXTEND.md` 中 `preferred_image_backend` 指向当前可用的后端，使用它。
3. **自动选择**（当偏好为 `auto`、未设置，或固定的后端不可用时）：
   - **Codex（`imagegen`）**——首先检查可用 skill / 工具清单。如果列表中存在名为 `imagegen` 的 skill，说明你运行在 Codex 内部，必须使用它：通过 `Skill` 工具调用 `skill: "imagegen"`，传入已保存的 prompt 文件内容（以及按 Codex `imagegen` 自身参数要求的输出路径与宽高比）。在该运行时中，Codex `imagegen` 是官方位图后端，优先级高于任何非原生 skill（如 `baoyu-imagine`），除非用户已显式将 `preferred_image_backend` 固定为其他后端。
   - **其他运行时原生工具**——如果运行时暴露了其他原生图片工具（如 Hermes 的 `image_generate`），同样优先使用。
   - 否则，如果只安装了一个非原生后端（如 `baoyu-imagine`），使用它。
   - 否则（多个非原生后端且无运行时原生工具），向用户询问一次——与其他初始问题合并提问。
4. **如果都不可用**，告知用户并询问如何继续。

**⛔ 绝不能用 SVG、HTML、canvas 或其他基于代码的渲染方式来代替位图图像生成。** Codex `imagegen` 自身的描述写到，应在"输出应为位图资产而非仓库原生代码或矢量"时使用。如果你在第 3 步无法解析出位图后端，应直接进入第 4 步询问用户——**不要**默默输出 SVG、写出内联的 `<svg>` 标签，或用 HTML/CSS 拼出图来替代。即使某段内容看起来"像是图表"也不行：调用本规则的上层 skill 已经决定它需要一张位图。

**⛔ 绝不能通过覆盖已生成位图的方式来修复其中的文字。** 不要使用 ImageMagick、Pillow、Canvas、SVG、HTML/CSS、OCR 脚本或任何其他程序化覆盖手段，去遮盖、改写、擦除、描边或替换已生成幻灯片图片中的标题、要点或任何其他文字。如果文字错误或不清晰，请基于修正后的 prompt 重新生成、简化幻灯片中的图内文字，或询问用户从几个不完美的候选图中保留哪一张。

设置 `preferred_image_backend: ask` 会强制每次运行都执行第 3 步的询问，无论后端是否可用。用户通过下文 `## 修改偏好设置` 章节来更换固定后端。

**Prompt 文件硬性要求**：在调用任何后端之前，必须把每张图片完整、最终的 prompt 写入 `prompts/` 目录下的独立文件（命名规则：`NN-slide-[slug].md`）。该文件是可复现性记录，并允许在不重新生成 prompt 的情况下切换后端。

下文具体的工具名（`imagegen`、`image_generate`、`baoyu-imagine`）仅作示例——按相同规则替换为本地对应工具即可。

## 批量生成策略

在当前生成组的所有 prompt 文件全部保存并验证完成之后，默认按批次生成幻灯片图片。

优先级顺序：

1. 如果所选后端存在原生批处理 / 多任务接口，使用它。每个任务必须保留各自的 prompt 文件、输出路径、宽高比、session ID 以及直接引用图。
2. 如果不存在原生批处理接口但运行时支持并行工具调用，则一次最多并行调度 `generation_batch_size` 张幻灯片。默认值：`4`。当前消息中的显式用户请求（如 `--batch-size 4` 或"并行4张一起生成"）会覆盖 EXTEND.md。
3. 如果原生批处理与并行工具调用都不可用，则顺序生成。

规则：

- 在所选幻灯片的所有 prompt 文件全部落盘之前，绝不能开始第一批生成。
- 失败项重试一次，不重新生成已成功的项。
- 不要仅为并行渲染图片而启用子 agent。子 agent 仅用于独立的 prompt 迭代或创意探索。
- 仅在所有所选幻灯片图片生成完毕后，才合并 PPTX/PDF。

## 确认策略

默认行为：**生成前先确认**。

- 把"显式调用 skill"、"提供文件路径"、"匹配上的信号/预设"、"`EXTEND.md` 默认值"等都视为**仅作为推荐输入**。它们都不构成跳过确认的授权。
- 在用户完成第 2 步之前，**不要**开始第 3 步及之后的步骤。
- 仅当当前请求明确表示要跳过确认时才允许跳过，例如："直接生成"、"不用确认"、"跳过确认"、"按默认出幻灯片"或同义说法。
- 如果显式跳过了确认，需要在生成前的下一条面向用户的更新中，说明所假定的样式 / 受众 / 幻灯片数量 / 语言 / 后端。

## 语言

在提问、进度汇报、错误消息和完成总结中，使用与用户相同的语言进行回复。技术性 token（样式名、文件路径、代码）保持英文。

## 脚本目录

`{baseDir}` = 本 SKILL.md 所在目录。`${BUN_X}` 解析顺序：优先 `bun`；其次 `npx -y bun`；否则建议执行 `brew install oven-sh/bun/bun`。

| 脚本 | 用途 |
|--------|---------|
| `scripts/merge-to-pptx.ts` | 将幻灯片合并为 PowerPoint |
| `scripts/merge-to-pdf.ts` | 将幻灯片合并为 PDF |

## 选项

| 选项 | 说明 |
|--------|-------------|
| `--style <name>` | 预设（见下文 Presets）、`custom`，或自定义样式名 |
| `--audience <type>` | beginners / intermediate / experts / executives / general |
| `--lang <code>` | 输出语言（en、zh、ja……） |
| `--slides <N>` | 目标幻灯片数（建议 8-25，最多 30） |
| `--ref <files...>` | 应用到每张幻灯片的参考图（样式 / 配色 / 构图 / 主体） |
| `--batch-size <n>` | 本次运行的临时幻灯片图片生成批量大小。默认值：EXTEND.md 中的 `generation_batch_size`，否则为 4。范围限制为 1-8。 |
| `--outline-only` | 在大纲后停止 |
| `--prompts-only` | 在 prompts 后停止（跳过图片生成） |
| `--images-only` | 直接跳到第 7 步；要求 `prompts/` 目录已存在 |
| `--regenerate <N>` | 重新生成指定幻灯片：`3` 或 `2,5,8` |

## 样式系统

17 种预设，覆盖技术 / 教育 / 生活 / 编辑设计等使用场景。每个预设都是四个维度（纹理 texture / 氛围 mood / 字体 typography / 密度 density）的组合。如果用户在第 1 轮中选择了"Custom dimensions"（自定义维度），则确认流程的第 2 轮会按维度逐个提问——选项与原文措辞放在 `references/confirmation.md` 中。

### 预设（17 种）

| 预设 | 维度组合 | 适用场景 |
|--------|------------|----------|
| `blueprint`（默认） | grid + cool + technical + balanced | 架构、系统设计 |
| `chalkboard` | organic + warm + handwritten + balanced | 教育、教程 |
| `corporate` | clean + professional + geometric + balanced | 投资人路演、提案 |
| `minimal` | clean + neutral + geometric + minimal | 高管简报 |
| `sketch-notes` | organic + warm + handwritten + balanced | 教育、教程 |
| `hand-drawn-edu` | organic + macaron + handwritten + balanced | 教学图解、流程讲解 |
| `watercolor` | organic + warm + humanist + minimal | 生活方式、健康 |
| `dark-atmospheric` | clean + dark + editorial + balanced | 娱乐、游戏 |
| `notion` | clean + neutral + geometric + dense | 产品演示、SaaS |
| `bold-editorial` | clean + vibrant + editorial + balanced | 产品发布、主题演讲 |
| `editorial-infographic` | clean + cool + editorial + dense | 科技解读、研究 |
| `fantasy-animation` | organic + vibrant + handwritten + minimal | 教育故事 |
| `intuition-machine` | clean + cool + technical + dense | 技术文档、学术 |
| `pixel-art` | pixel + vibrant + technical + balanced | 游戏、开发者演讲 |
| `scientific` | clean + cool + technical + dense | 生物、化学、医学 |
| `vector-illustration` | clean + vibrant + humanist + balanced | 创意、儿童内容 |
| `vintage` | paper + warm + editorial + balanced | 历史、文化遗产 |

每个预设的具体规格：`references/styles/<preset>.md`。预设 → 维度映射：`references/dimensions/presets.md`。

### 维度（当选择"Custom dimensions"时）

| 维度 | 选项 | 用途 |
|-----------|---------|---------|
| **Texture（纹理）** | clean, grid, organic, pixel, paper | 背景处理 |
| **Mood（氛围）** | professional, warm, cool, vibrant, dark, neutral, macaron | 色彩温度 |
| **Typography（字体）** | geometric, humanist, handwritten, editorial, technical | 标题/正文风格 |
| **Density（密度）** | minimal, balanced, dense | 单页信息量 |

每个维度的完整规格：`references/dimensions/*.md`。

### 自动选择

将内容信号与预设进行匹配。挑选第一行——其信号关键词出现在源文件中——作为命中；如果都没匹配上，回退为 `blueprint`。

| 源文件中的信号 | 预设 |
|-------------------|--------|
| tutorial, learn, education, guide, beginner | `sketch-notes` |
| hand-drawn, infographic, diagram, process, onboarding | `hand-drawn-edu` |
| classroom, teaching, school, chalkboard | `chalkboard` |
| architecture, system, data, analysis, technical | `blueprint` |
| creative, children, kids, cute | `vector-illustration` |
| briefing, academic, research, bilingual | `intuition-machine` |
| executive, minimal, clean, simple | `minimal` |
| saas, product, dashboard, metrics | `notion` |
| investor, quarterly, business, corporate | `corporate` |
| launch, marketing, keynote, magazine | `bold-editorial` |
| entertainment, music, gaming, atmospheric | `dark-atmospheric` |
| explainer, journalism, science communication | `editorial-infographic` |
| story, fantasy, animation, magical | `fantasy-animation` |
| gaming, retro, pixel, developer | `pixel-art` |
| biology, chemistry, medical, scientific | `scientific` |
| history, heritage, vintage, expedition | `vintage` |
| lifestyle, wellness, travel, artistic | `watercolor` |

### 幻灯片数量推荐

| 源文件长度 | 建议幻灯片数 |
|---------------|--------------------|
| < 1000 字 | 5-10 |
| 1000-3000 字 | 10-18 |
| 3000-5000 字 | 15-25 |
| > 5000 字 | 20-30（考虑拆分） |

## 参考图

用户可以提供参考图，用于指导样式、配色、版式或主体形象。

**接收方式**：通过 `--ref <files...>` 接受，或当用户在对话中提供文件路径 / 粘贴图片时接收。
- 文件路径 → 复制到 `{slide-deck-dir}/refs/NN-ref-{slug}.{ext}`
- 粘贴的图片但没有路径 → 询问路径，或作为文本回退方式口头提取样式特征

**使用模式**（每张参考图）：

| 用法 | 效果 |
|-------|--------|
| `direct` | 把文件作为参考图传给后端，每张幻灯片都使用 |
| `style` | 提取样式特征（线条处理、纹理、氛围）并附加到每张幻灯片的 prompt 正文中 |
| `palette` | 提取十六进制色值并附加到每张幻灯片的 prompt 正文中 |

在每张幻灯片的 prompt frontmatter 中记录参考图：

```yaml
references:
  - ref_id: 01
    filename: 01-ref-brand.png
    usage: direct
```

生成时验证文件存在。如果 `usage: direct` 且后端接受参考图（如 `baoyu-imagine --ref`），每张幻灯片都传入该文件。否则把提取出的 `style`/`palette` 特征嵌入到 prompt 文本中。

## 文件布局

```
slide-deck/{topic-slug}/
├── source-{slug}.{ext}
├── outline.md
├── prompts/NN-slide-{slug}.md
├── NN-slide-{slug}.png
├── {topic-slug}.pptx
└── {topic-slug}.pdf
```

**Slug**：2-4 个单词、kebab-case、从主题中提取。"Introduction to Machine Learning" → `intro-machine-learning`。

**备份规则**（适用于所有步骤）：如果即将写入的文件已经存在，先重命名为 `<name>-backup-YYYYMMDD-HHMMSS.<ext>` 再写入新文件。这保护了用户的修改并支持回滚。

## 工作流

复制以下 checklist，完成一项就勾选一项：

```
- [ ] Step 1: Setup & analyze（准备与分析）
- [ ] Step 2: Confirmation ⚠️ REQUIRED（第 1 轮；只有选了"Custom dimensions"才会进入第 2 轮）
- [ ] Step 3: Generate outline（生成大纲）
- [ ] Step 4: Review outline (conditional)（审核大纲，按条件触发）
- [ ] Step 5: Generate prompts（生成 prompts）
- [ ] Step 6: Review prompts (conditional)（审核 prompts，按条件触发）
- [ ] Step 7: Generate images（生成图片）
- [ ] Step 8: Merge to PPTX/PDF（合并成 PPTX/PDF）
- [ ] Step 9: Output summary（输出总结）
```

### Step 1：准备与分析

**1.1 加载 EXTEND.md**——按顺序检查以下路径，命中第一个即可：

| 路径 | 作用域 |
|------|-------|
| `.baoyu-skills/baoyu-slide-deck/EXTEND.md` | 项目级 |
| `${XDG_CONFIG_HOME:-$HOME/.config}/baoyu-skills/baoyu-slide-deck/EXTEND.md` | XDG |
| `$HOME/.baoyu-skills/baoyu-slide-deck/EXTEND.md` | 用户主目录 |

如果找到，则读取、解析并打印一份摘要（样式 / 受众 / 语言 / 是否审核 / 生成批量大小）。如果没找到，则使用默认值——首次设置不会阻塞本 skill。Schema 见 `references/config/preferences-schema.md`。

**1.2 分析内容**——遵循 `references/analysis-framework.md`：对内容分类、检测语言、记录用于样式选择的信号、根据长度估算幻灯片数量（见上文样式系统中的 **幻灯片数量推荐**）、生成主题 slug。把源内容保存为 `source.md`（如已存在则遵循备份规则）。

**1.3 检查已有输出** ⚠️ 必须在第 2 步之前完成。如果 `slide-deck/{topic-slug}/` 已经存在，需询问如何继续——四个选项（重新生成大纲 / 重新生成图片 / 备份后重新生成 / 退出），原文措辞见 `references/confirmation.md`。

把分析结果保存到 `analysis.md`：主题、受众、信号、推荐样式与幻灯片数量、检测到的语言。

### Step 2：确认 ⚠️ 必须执行

**硬性卡点**：本步骤是 [确认策略](#确认策略) 强制要求的——除非用户在当前请求中显式选择跳过（如"直接生成"等同义说法），否则在用户在此处确认之前不能开始第 3 步及之后的步骤。

**第 1 轮（始终执行）**——在一次 `AskUserQuestion` 调用中合并 5 个问题：样式、受众、幻灯片数量、是否审核大纲、是否审核 prompts。原文选项见 `references/confirmation.md`。

提问前展示的摘要：
- 内容类型 + 主题
- 检测到的语言
- 推荐样式（基于信号）
- 推荐幻灯片数量（基于长度）

**第 2 轮（仅当第 1 轮选了"Custom dimensions"才执行）**——合并提问 4 个问题：纹理、氛围、字体、密度。原文选项见 `references/confirmation.md`。这 4 个回答会替换原来的预设。

**确认完成后**：用最终选择更新 `analysis.md`，并保存 Q4/Q5 的 `skip_outline_review` / `skip_prompt_review` 标志。

### Step 3：生成大纲

解析样式：预设 → `references/styles/{preset}.md`；自定义维度 → 组合 `references/dimensions/` 中的多个文件。基于解析后的样式构建 `STYLE_INSTRUCTIONS`，套用确认的受众 + 语言 + 幻灯片数量，遵循 `references/outline-template.md`，并保存为 `outline.md`。

如果带了 `--outline-only`，到此为止。如果 `skip_outline_review`，则跳过第 4 步。

### Step 4：审核大纲（条件触发）

按幻灯片展示一个表格（`# | Title | Type | Layout`）以及总数和已解析的样式。提问：继续 / 先编辑大纲 / 重新生成——原文见 `references/confirmation.md`。

选了"先编辑大纲"时，告诉用户去编辑 `outline.md` 并在准备好后再次确认。选了"重新生成大纲"则回到第 3 步。

### Step 5：生成 Prompts

对大纲中的每张幻灯片：
1. 读取 `references/base-prompt.md`
2. 从大纲中提取 `STYLE_INSTRUCTIONS`（不要再次读取样式文件）
3. 加入该幻灯片的内容
4. 如果指定了 `Layout:`，则加入 `references/layouts.md` 中的相应指引
5. 保存到 `prompts/NN-slide-{slug}.md`（适用备份规则）

如果带了 `--prompts-only`，到此为止。如果 `skip_prompt_review`，跳过第 6 步。

### Step 6：审核 Prompts（条件触发）

展示 prompts 索引（`# | Filename | Slide Title`），提问：继续 / 先编辑 prompts / 重新生成——原文见 `references/confirmation.md`。分支处理与第 4 步对称。

### Step 7：生成图片

1. 按文档开头的"图片生成工具"规则解析图片后端——如果安装了多个，询问用户一次。
2. 确认每个 `prompts/NN-slide-{slug}.md` 都存在（硬性要求；不论使用什么后端，prompt 文件都是可复现性记录）。
3. Session ID：`slides-{topic-slug}-{timestamp}`——只有在后端支持 session 时才传给后端。
4. 为所选幻灯片构建任务列表，每张幻灯片包含其 prompt 文件、输出 PNG 路径、宽高比、session ID 和已验证的直接参考图。
5. 按 `## 批量生成策略` 调度幻灯片图片：优先后端原生批处理，其次运行时并行工具调用，仅在前两者不可用时退回到顺序生成。在调度前，PNG 文件适用备份规则。以 `Generated X/N` 的形式汇报进度。仅对失败项重试一次，再失败才报告错误。

`--regenerate N` 直接跳到本步骤，仅处理指定幻灯片。`--images-only` 则在已有 prompts 的基础上从这里开始。

### Step 8：合并

```bash
${BUN_X} {baseDir}/scripts/merge-to-pptx.ts <slide-deck-dir>
${BUN_X} {baseDir}/scripts/merge-to-pdf.ts <slide-deck-dir>
```

### Step 9：总结

```
Slide Deck Complete!
Topic: [topic]
Style: [preset or "custom: texture+mood+typography+density"]
Location: [directory]
Slides: N

- 01-slide-cover.png
- ...
- NN-slide-back-cover.png

Outline: outline.md
PPTX: {topic-slug}.pptx
PDF: {topic-slug}.pdf
```

## 幻灯片修改

| 操作 | 步骤 |
|--------|-----|
| 编辑 | **先**修改 `prompts/NN-slide-{slug}.md`，再 `--regenerate N` |
| 新增 | 在指定位置新建 prompt、生成图片，对后续 `NN` 重新编号（slug 不变），更新 `outline.md`，重新合并 |
| 删除 | 删除 PNG + prompt，对后续重新编号，更新 `outline.md`，重新合并 |

重新生成图片之前，必须先更新 prompt 文件——这样能让 prompts 目录始终是事实来源（source of truth），并使所有改动可复现。重新编号时只有 `NN` 会变，slug 保持稳定，从而保证引用仍然有效。

文字修正策略：

- 如果某张幻灯片的标题、要点或任何渲染出的文字出现拼写错误、乱码、难以辨认或视觉效果差，**不要**用代码去修补位图。
- 在做文字修正的重新生成时，写一个新的 prompt 文件、用一个新的输出路径，从而保留有缺陷的候选图以便对比。
- 后期处理仅限于裁剪、缩放、压缩或格式转换——不能改动文字或主体构图。

完整说明见 `references/modification-guide.md`。

## 引用文件

| 文件 | 内容 |
|------|---------|
| `references/confirmation.md` | 每个确认环节中 AskUserQuestion 选项的原文措辞 |
| `references/analysis-framework.md` | 内容分析框架 |
| `references/outline-template.md` | 大纲结构 |
| `references/base-prompt.md` | 图片生成的基础 prompt 主体 |
| `references/layouts.md` | 版式选项 |
| `references/design-guidelines.md` | 受众、字体、配色选择 |
| `references/content-rules.md` | 内容指引 |
| `references/modification-guide.md` | 编辑/新增/删除工作流 |
| `references/styles/<preset>.md` | 各预设的具体规格 |
| `references/dimensions/*.md` | 各维度的具体规格 |
| `references/config/preferences-schema.md` | EXTEND.md 的 schema |

## 备注

- 每张幻灯片的图片生成大约需要 10-30 秒；过程中应汇报进度。
- 对于敏感的公众人物，优先使用风格化替代方案，避免出现肖像问题。
- 当后端支持 session 时，通过 session ID 保持视觉一致性。

## 修改偏好设置

EXTEND.md 位于第 1.1 步列出的、第一个匹配的路径。两种修改方式：

- **直接编辑**——打开 EXTEND.md 修改字段。完整 schema：`references/config/preferences-schema.md`。
- **常用单行编辑**：
  - `preferred_image_backend: auto`——默认；运行时原生工具优先，回退到唯一一个已安装的后端，仅当存在多个非原生后端时才询问。
  - `preferred_image_backend: codex-imagegen`——固定使用 Codex 内建的后端。
  - `preferred_image_backend: baoyu-imagine`——固定使用 baoyu-imagine skill。
  - `preferred_image_backend: ask`——每次运行都确认后端。
  - `generation_batch_size: 4`——当后端/运行时支持批处理或并行生成时，并发渲染的幻灯片图片数量默认值。
  - `preferred_style: blueprint`、`preferred_audience: experts`、`language: zh`。
