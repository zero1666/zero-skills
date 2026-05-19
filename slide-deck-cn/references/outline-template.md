# 大纲模板

带有风格指令的幻灯片大纲标准结构。

## 大纲格式

```markdown
# 幻灯片大纲

**主题**：[主题描述]
**风格**：[预设名称 或 "custom"]
**维度**：[texture] + [mood] + [typography] + [density]
**观众**：[目标观众]
**语言**：[输出语言]
**幻灯片数量**：N 张
**生成时间**：YYYY-MM-DD HH:mm

---

<STYLE_INSTRUCTIONS>
Design Aesthetic: [用 2-3 句话整合各维度的特征描述]

Background:
  Texture: [来自纹理维度]
  Base Color: [来自情绪维度配色]

Typography:
  Headlines: [来自排版维度——描述视觉外观]
  Body: [来自排版维度——描述视觉外观]

Color Palette:
  Primary Text: [名称] ([Hex]) - [用法]
  Background: [名称] ([Hex]) - [用法]
  Accent 1: [名称] ([Hex]) - [用法]
  Accent 2: [名称] ([Hex]) - [用法]

Visual Elements:
  - [来自纹理 + 情绪组合的元素 1]
  - [元素 2，并附渲染指引]
  - ...

Density Guidelines:
  - Content per slide: [来自密度维度]
  - Whitespace: [来自密度维度]

Style Rules:
  Do: [来自维度组合的指引]
  Don't: [来自维度组合的反模式]
</STYLE_INSTRUCTIONS>

---

[随后是各幻灯片条目……]
```

## 从维度构建 STYLE_INSTRUCTIONS

使用自定义维度或预设时，按以下方式组合构建 STYLE_INSTRUCTIONS：

### 1. 设计美学（Design Aesthetic）

将四个维度的特征整合成 2-3 句话：

| 纹理 | 贡献描述 |
|------|----------|
| clean | "干净的数字精度，边缘锐利" |
| grid | "技术网格叠加，工程感的精确" |
| organic | "手绘感，柔和纹理" |
| pixel | "块状像素美学，8-bit 趣味" |
| paper | "陈年纸张纹理，复古气质" |

| 情绪 | 贡献描述 |
|------|----------|
| professional | "专业的藏青与金色配色" |
| warm | "温暖的大地色调，氛围亲切" |
| cool | "冷色调的分析感蓝灰" |
| vibrant | "大胆、高饱和、富有能量" |
| dark | "深邃的电影感背景配发光点缀" |
| neutral | "极简的灰阶高级感" |

### 2. 背景（Background）

来自 `references/dimensions/texture.md`：
- 纹理描述
- 来自情绪配色的底色

### 3. 排版（Typography）

来自 `references/dimensions/typography.md`：
- 标题视觉描述（不是字体名称）
- 正文视觉描述（不是字体名称）

**重要**：要为图像生成器描述外观，例如"粗体几何无衬线，O 形为完美圆形"，而不是"使用 Inter 字体"。

### 4. 配色方案（Color Palette）

来自 `references/dimensions/mood.md`：
- 直接复制所选情绪对应的配色规范
- 包含十六进制色值与用法说明

### 5. 视觉元素（Visual Elements）

整合纹理与情绪的特征：

| 组合 | 视觉元素 |
|------|----------|
| clean + professional | 干净的图表、描线图标、结构化网格 |
| grid + cool | 技术原理图、尺寸线、蓝图 |
| organic + warm | 手绘图标、笔刷、涂鸦 |
| pixel + vibrant | 像素图标、复古游戏元素 |
| paper + warm | 复古邮戳、做旧元素、棕褐色叠加 |

### 6. 密度指引（Density Guidelines）

来自 `references/dimensions/density.md`：
- 每张幻灯片的内容上限
- 留白要求
- 元素数量指引

### 7. 风格规则（Style Rules）

整合各维度的具体规则：

**按纹理的 Do 规则**：
- clean：保持锐利边缘，按网格对齐
- grid：展示精确尺寸，使用技术图示
- organic：允许不完美，叠加微妙重叠
- pixel：保留锯齿边缘，使用块状元素
- paper：加入微妙做旧效果，使用暖色调

**按纹理的 Don't 规则**：
- clean：不使用手绘元素
- grid：不使用有机曲线
- organic：不使用完美几何
- pixel：不平滑边缘
- paper：不使用明亮的数字色

## 封面幻灯片模板

```markdown
## Slide 1 of N

**Type**: Cover
**Filename**: 01-slide-cover.png

// NARRATIVE GOAL
[此张幻灯片在叙事弧线中达成的目的]

// KEY CONTENT
Headline: [主标题]
Sub-headline: [副标题/标语]

// VISUAL
[详细的视觉描述——具体元素、构图、情绪]

// LAYOUT
Layout: [可选：来自布局画廊的名称，例如 title-hero]
[构图、层级、空间排布]
```

## 内容幻灯片模板

```markdown
## Slide X of N

**Type**: Content
**Filename**: {NN}-slide-{slug}.png

// NARRATIVE GOAL
[此张幻灯片在叙事弧线中达成的目的]

// KEY CONTENT
Headline: [主信息——叙事式而非标签式]
Sub-headline: [支撑性背景]
Body:
- [要点 1，附具体细节]
- [要点 2，附具体细节]
- [要点 3，附具体细节]

// VISUAL
[详细的视觉描述]

// LAYOUT
Layout: [可选：来自布局画廊的名称]
[构图、层级、空间排布]
```

## 封底幻灯片模板

```markdown
## Slide N of N

**Type**: Back Cover
**Filename**: {NN}-slide-back-cover.png

// NARRATIVE GOAL
[有意义的收尾，而不仅是"谢谢"]

// KEY CONTENT
Headline: [难忘的收尾句或行动号召]
Body: [可选的总结要点或下一步]

// VISUAL
[强化核心信息的视觉]

// LAYOUT
Layout: [可选：来自布局画廊的名称]
[干净、有冲击力的构图]
```

## STYLE_INSTRUCTIONS 区块

`<STYLE_INSTRUCTIONS>` 区块是本大纲中风格信息的**唯一权威来源**。

| 段 | 内容 | 来源 |
|----|------|------|
| Design Aesthetic | 整体视觉方向 | 由所有维度组合 |
| Background | 底色与纹理细节 | texture + mood 维度 |
| Typography | 字体描述（视觉，非字体名称） | typography 维度 |
| Color Palette | 命名颜色、十六进制色值与用法 | mood 维度 |
| Visual Elements | 图形元素及其渲染指引 | texture + mood 维度 |
| Density Guidelines | 内容上限与留白 | density 维度 |
| Style Rules | Do/Don't 指引 | 由各维度组合 |

**重要**：
- 排版描述必须刻画视觉外观（例如"圆润无衬线"、"粗体几何"），因为图像生成器无法识别字体名称
- 提示词应从本大纲中提取 STYLE_INSTRUCTIONS，不要重新读取风格文件

## 预设 → 维度 速查

使用预设时，请在 `references/dimensions/presets.md` 中查询对应维度：

| 预设 | 维度组合 |
|------|----------|
| blueprint | grid + cool + technical + balanced |
| sketch-notes | organic + warm + handwritten + balanced |
| corporate | clean + professional + geometric + balanced |
| minimal | clean + neutral + geometric + minimal |
| ... | 完整映射见 presets.md |

## 区段分隔

使用 `---`（水平分隔线）分隔：
- 头部元数据 与 STYLE_INSTRUCTIONS
- STYLE_INSTRUCTIONS 与 第一张幻灯片
- 每个幻灯片条目

## 幻灯片编号

- 封面始终为 Slide 1
- 内容幻灯片连续编号
- 封底始终为最后一张（N）
- 文件名前缀与位置一致：`01-`、`02-`……

## 文件名 slug

依据幻灯片内容生成有意义的 slug：

| 幻灯片类型 | slug 规律 | 示例 |
|------------|-----------|------|
| 封面 | `cover` | `01-slide-cover.png` |
| 内容 | `{topic-slug}` | `02-slide-problem-statement.png` |
| 封底 | `back-cover` | `10-slide-back-cover.png` |

slug 规则：
- kebab-case（小写、用连字符）
- 由标题或主要话题派生
- 最长 30 个字符
- 在整本幻灯片内唯一
