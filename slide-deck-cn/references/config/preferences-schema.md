# EXTEND.md 配置模式

`.baoyu-skills/baoyu-slide-deck/EXTEND.md` 中用户偏好的结构定义。

## 完整模式

```yaml
# 幻灯片偏好设置

## 默认值
style: blueprint              # 预设名称 或 "custom"（自定义）
audience: general             # beginners（初学者）| intermediate（中级）| experts（专家）| executives（高管）| general（通用）
language: auto                # auto（自动）| en（英文）| zh（中文）| ja（日文）| 等
review: true                  # true = 在生成前审核大纲
preferred_image_backend: auto # auto（自动）| ask（询问）| <backend-id>（后端 ID）
generation_batch_size: 4      # 1-8，当后端/运行时支持批量或并行幻灯片生成时使用

## 自定义维度（仅在 style: custom 时使用）
dimensions:
  texture: clean              # clean（简洁）| grid（网格）| organic（有机）| pixel（像素）| paper（纸质）
  mood: professional          # professional（专业）| warm（温暖）| cool（冷静）| vibrant（鲜艳）| dark（暗色）| neutral（中性）
  typography: geometric       # geometric（几何）| humanist（人文）| handwritten（手写）| editorial（编辑）| technical（技术）
  density: balanced           # minimal（极简）| balanced（平衡）| dense（密集）

## 自定义风格（可选）
custom_styles:
  my-style:
    texture: organic
    mood: warm
    typography: humanist
    density: minimal
    description: "我的自定义温暖友好风格"
```

## 字段说明

### 默认值

| 字段 | 类型 | 默认值 | 描述 |
|------|------|--------|------|
| `style` | string | `blueprint` | 预设名称、`custom` 或自定义风格名称 |
| `audience` | string | `general` | 默认目标受众 |
| `language` | string | `auto` | 输出语言（auto = 从输入自动检测） |
| `review` | boolean | `true` | 在生成前显示大纲审核 |
| `preferred_image_backend` | string | `auto` | 图像后端选择。`auto` = 优先使用运行时原生工具，回退到唯一已安装的后端，若存在多个非原生后端则询问。`ask` = 每次运行都确认。`<backend-id>`（例如 `codex-imagegen`、`baoyu-imagine`、`image_generate`）= 当此后端可用时固定使用；不可用时回退到 `auto`。缺省 = `auto`。解析逻辑详见 `SKILL.md` 的 `## 图像生成工具` 章节。 |
| `generation_batch_size` | int | 4 | 当后端具备原生批量支持或运行时能并行发起生成调用时，每批次派发的幻灯片图像数量。无效值会被限制在 1-8 范围内。当前用户请求会覆盖此值。 |

### 自定义维度

仅在 `style: custom` 时使用。直接定义维度值。

| 字段 | 选项 | 默认值 |
|------|------|--------|
| `texture` | clean, grid, organic, pixel, paper | clean |
| `mood` | professional, warm, cool, vibrant, dark, neutral | professional |
| `typography` | geometric, humanist, handwritten, editorial, technical | geometric |
| `density` | minimal, balanced, dense | balanced |

### 自定义风格

定义可复用的自定义维度组合。

```yaml
custom_styles:
  style-name:
    texture: <texture>
    mood: <mood>
    typography: <typography>
    density: <density>
    description: "可选描述"
```

然后通过以下方式使用：`/baoyu-slide-deck content.md --style style-name`

## 最小化示例

### 仅修改默认风格

```yaml
style: sketch-notes
```

### 不需要审核

```yaml
review: false
```

### 自定义默认维度

```yaml
style: custom
dimensions:
  texture: organic
  mood: professional
  typography: humanist
  density: minimal
```

### 定义可复用的自定义风格

```yaml
custom_styles:
  brand-style:
    texture: clean
    mood: vibrant
    typography: editorial
    density: balanced
    description: "公司品牌风格"
```

## 文件位置

优先顺序（首次找到即生效）：

1. `.baoyu-skills/baoyu-slide-deck/EXTEND.md`（项目级）
2. `$HOME/.baoyu-skills/baoyu-slide-deck/EXTEND.md`（用户级）

## 首次设置

当不存在 EXTEND.md 时，技能会提示进行初始偏好设置：

1. 首选风格（预设或自定义）
2. 默认受众
3. 语言偏好
4. 审核偏好
5. 保存位置（项目级或用户级）

在所选位置创建 EXTEND.md。
