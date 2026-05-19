# 确认环节问答

为确认步骤提供具体的选项文案。SKILL.md 列出了需要询问哪些问题——本文件给出 Claude Code 中使用的逐字选项。请根据运行环境的原生用户输入工具调整文案；意图比措辞更重要。

## 第 1 轮（始终执行）

将全部五个问题打包在一次 `AskUserQuestion` 调用中。

### Q1：风格

```yaml
header: 风格
question: 这份幻灯片使用哪种视觉风格？
options:
  - label: "{recommended_preset}（推荐）"
    description: 基于内容分析的最佳匹配
  - label: "{alternative_preset}"
    description: "{alternative style description}"
  - label: 自定义维度
    description: 分别选择纹理、情绪、排版、密度
```

### Q2：观众

```yaml
header: 观众
question: 主要读者是谁？
options:
  - label: 大众读者（推荐）
    description: 受众广泛，内容易于理解
  - label: 初学者/学习者
    description: 教学导向，解释清晰
  - label: 专家/专业人士
    description: 技术深度，专业领域知识
  - label: 高管
    description: 高层洞察，细节较少
```

### Q3：幻灯片数量

```yaml
header: 张数
question: 制作多少张幻灯片？
options:
  - label: "{N} 张（推荐）"
    description: 基于内容长度
  - label: "更少（{N-3} 张）"
    description: 更精炼、细节更少
  - label: "更多（{N+3} 张）"
    description: 更详细的分解
```

### Q4：审阅大纲

```yaml
header: 大纲
question: 在生成提示词前先审阅大纲？
options:
  - label: 是，审阅大纲（推荐）
    description: 审阅幻灯片标题与结构
  - label: 否，跳过大纲审阅
    description: 直接进入提示词生成
```

### Q5：审阅提示词

```yaml
header: 提示词
question: 在生成图像前先审阅提示词？
options:
  - label: 是，审阅提示词（推荐）
    description: 审阅图像生成提示词
  - label: 否，跳过提示词审阅
    description: 直接进入图像生成
```

## 第 2 轮 —— 自定义维度

仅当第 1 轮 Q1 选择"自定义维度"时触发。一次性打包四个维度问题。

### 纹理（Texture）

```yaml
header: 纹理
question: 使用哪种视觉纹理？
options:
  - label: clean
    description: 纯色背景，无纹理
  - label: grid
    description: 隐约网格叠加，技术感
  - label: organic
    description: 柔和纹理，手绘感
  - label: pixel
    description: 块状像素，8-bit 美学
```

`paper` 同样有效——通过"其他"接受输入。

### 情绪（Mood）

```yaml
header: 情绪
question: 使用哪种色彩情绪？
options:
  - label: professional
    description: 冷中性色，藏青/金色
  - label: warm
    description: 大地色调，亲切感
  - label: cool
    description: 蓝色、灰色，分析感
  - label: vibrant
    description: 高饱和度，大胆
  - label: macaron
    description: 米色背景上的马卡龙色块
```

`dark`、`neutral` 通过"其他"接受输入。

### 排版（Typography）

```yaml
header: 排版
question: 使用哪种排版风格？
options:
  - label: geometric
    description: 现代无衬线，干净
  - label: humanist
    description: 亲切、易读
  - label: handwritten
    description: 马克笔/毛笔，自然
  - label: editorial
    description: 杂志风，富有戏剧感
```

`technical` 通过"其他"接受输入。

### 密度（Density）

```yaml
header: 密度
question: 信息密度如何？
options:
  - label: balanced（推荐）
    description: 每张 2-3 个要点
  - label: minimal
    description: 单一焦点，最大留白
  - label: dense
    description: 多个数据点，紧凑
```

## 大纲审阅（步骤 4）

```yaml
header: 确认
question: 准备好生成提示词了吗？
options:
  - label: 是的，继续（推荐）
    description: 生成图像提示词
  - label: 先编辑大纲
    description: 我将先修改 outline.md 再继续
  - label: 重新生成大纲
    description: 用不同思路重新创建大纲
```

## 提示词审阅（步骤 6）

```yaml
header: 确认
question: 准备好生成幻灯片图像了吗？
options:
  - label: 是的，继续（推荐）
    description: 生成所有幻灯片图像
  - label: 先编辑提示词
    description: 我将先修改提示词再继续
  - label: 重新生成提示词
    description: 用不同思路重新创建提示词
```

## 已存在内容（步骤 1.3）

```yaml
header: 已存在
question: 检测到已有内容，如何继续？
options:
  - label: 重新生成大纲
    description: 保留图像，仅重新生成大纲
  - label: 重新生成图像
    description: 保留大纲，仅重新生成图像
  - label: 备份后全部重新生成
    description: 备份至 {slug}-backup-{timestamp}，然后全部重新生成
  - label: 退出
    description: 取消，保留已有内容不变
```
