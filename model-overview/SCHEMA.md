# JSON 描述 v1

根对象需要 `schema: 1`、`model`、`nodes` 和 `edges`。可选 `stages` 和 `lanes`，两者仅提供语义分组与阅读顺序。省略时使用单阶段与单通路。节点省略 stage 或 lane 时采用对应数组第一项。

| 字段 | 约定 |
|---|---|
| model | `title`、`subtitle`、`version`、`config`，分别说明模型名称、摘要、版本、配置口径。 |
| stages[] | `id`、`label`、`function`，可选 `note`。数组顺序是阶段阅读顺序。每个阶段需要有节点。 |
| lanes[] | `id`、`label`。数组顺序表示通路顺序。 |
| nodes[] | `id`、`kind`、`label`、`function`、`evidence`。可选 `stage`、`lane`、`group`、`shape`、`tokens`、`count`。 |
| nodes[].logic | 可选单段纯文本，最多 1000 字。在源码下方解释本模块的输入、计算与输出。旧文件使用节点已有的 function 作为简述。 |
| nodes[].kind | `tensor`、`operation`、`layer`、`fusion`、`aggregate`、`branch`、`experts`、`output`。 |
| nodes[].shape | 正整数或符号维度组成的数组，最多 4 维。张量节点必填。描述多路输入时把形状口径写进 function 或 group。 |
| nodes[].anatomy | 可选的模块内部结构，用于分层对比。填 `kind`、`parts` 和可选 `note`。每个 part 有纯文本 `label`，可选正整数 `value`。同一组数值应使用同一单位，写在标签或注释里。 |
| nodes[].conditional | 当前作业未走的分支填 `true`，并在 `logic` 说明何时执行。 |
| nodes[].evidence[] | `file` 是仓库相对 Python 路径，`start` 与 `end` 是 1 起始的闭区间，`note` 写明依据。每个节点至少一条。 |
| edges[] | `from`、`to` 引用节点 ID，`role` 可选 `data`（默认）、`condition`、`read`，可选 `label`。 |

ID 以小写字母开头，只含小写字母、数字、下划线和连字符。节点、阶段和通路的 ID 在各自数组中唯一。文字按纯文本转义。未定义字段会报错，包括像素坐标、SVG 路径、HTML 和 JS 字段。上限为 64 节点、96 边、9 阶段、5 通路、每节点 8 条证据及 1 MB 输入。超限直接报错。图必须是 DAG，显式阶段间不能有反向边。层循环用有序的重复节点表示。

布局按拓扑顺序计算阶段内的行，通路只决定列，同一列发生冲突时自动放到下一行。节点文字换行决定框高，阶段注释有单独的高度预算。连续的计算层缩短间距。相邻行用行间接线，跨越节点行的边借用外围轨道。边可能互相交叉，但不穿过节点框。不同节点类型使用张量阵列、专家阵列、层板、选择分支、融合菱形、汇聚漏斗等图形。SVG 由 Python 生成，HTML 脚本只负责查看尺寸。

## 可选模块子图

任意总览节点可增加 `detail`。它需要 `title`、`subtitle`、`config`、`nodes`、`edges` 和 `boundary`，可用同样的 `stages`、`lanes`。模型版本从总览继承。局部节点和边与总览采用同一格式及自动布局，节点 ID 只需在自己的图内唯一。每份总览最多八个模块子图，当前支持一层下钻。

`boundary.inputs` 与 `boundary.outputs` 分别列出全部入度为零、出度为零的节点 ID。各节点需要形状并与局部计算相连。可用 `boundary.primary_output` 指定与父节点形状对应的输出；父节点有形状时，其形状必须等于该输出的末尾各维。例如父节点 `[256,512]` 对应局部 `["B",256,512]`。其他边界状态仍各自标注形状。子图节点没有 `detail` 时没有展开入口，现有 v1 JSON 保持兼容。

## 分层对比

可选顶层字段 `assessment` 用于结构总览末尾的对比总结。用 `difference` 概括两种计算路径最重要的区别。在 `left`、`right` 内分别用 `advantage` 和 `limitation` 写明具体机制及其影响。每侧可用 `nodes` 引用该模型最多四个节点，让读者直接查看依据。可用 `dimensions` 提供逐项对照，每项由比较维度 `topic` 和两侧的 `left`、`right` 说明组成。可用 `note` 注明运行模式、测量条件或结论适用范围。

新对比使用整数 `comparison: 2`。`left` 和 `right` 是同目录的总览文件名。`rows` 从输入排到输出，每行包含标题、两侧阶段 ID 和一段概括。总览页可用顶层 `title`、`intro` 给出对比标题和最主要的架构区别。每行的可选 `keypoint` 是总览中显示的一两句话，`summary` 用于展开后的计算图。每侧的阶段按执行顺序各出现一次。单侧独有的阶段在另一侧填 `null`。例如一行可以写成：

```json
{"title":"特征交叉","left":"backbone","right":"backbone","summary":"左侧先汇总用户历史，再与每首候选歌匹配。右侧让候选在多个层次读取用户历史。"}
```

`summary` 回答两种模型在这一步怎样解决同一个问题。单个节点的 `logic` 解释点击后看到的本模型源码。

对比两条输入通路的交会方式时，可在顶层填 `interaction`。总览会在分层结构图上方并排展示两种模型的关键路径，共用图例和纵向尺度。

- `title` 写明要回答的问题。`streams` 按首行从左到右给两条通路命名。`meetLabel` 简述突出节点发生的计算。
- `left`、`right` 分别填 `rows`、`labels`、`meet` 和 `caption`。`rows` 首行列两个输入节点 ID，后续每行列一至两个节点。`labels` 为每个选中节点提供短标签，`meet` 引用其中一个节点，`caption` 说明该模型的计算路径。
- 连接来自模型总览的 `edges`。选择承担实际计算的模块和中间张量，按执行顺序排列。点击节点可查看同一份源码依据。

模块内部可用 `slots` 表示语义槽，`sequence` 表示串行操作，`parallel` 表示并行输入，`pyramid` 表示逐层变化的容量，`fusion` 表示多路拼接，`experts` 表示专家分组与门控。拼接带宽来自各输入的维数。值未确认时省略。

当一个循环同时更新多路状态，`pyramid.parts` 按执行顺序列出入口和每层的主通路容量。`axis` 给出主通路名，`tracks` 列出随层传递且槽数固定的其他通路，例如 `{"label":"每首候选","size":4,"reads":["main","用户"]}`。每条通路默认承接自身上一层状态。`reads` 表示它在该步还要读取哪些**上一层**状态，`main` 引用主通路，其他名字引用同一模块的通路标签。读取关系发生变化时，另列模块描述。

对比描述可用 `metrics` 引用同目录的指标 JSON。`title` 为标题，`runs` 列出训练或评估实例。每个实例用 `name`、`session`、`source` 和 `note` 标明作业、运行、日志来源及统计口径。图例可用 `label` 指定简短的模型名，省略时使用 `name`。

每条 `series` 的 `scene` 和 `task` 保留来源日志里的场景和任务标记，例如 `minister` 和 `prerank_engage_comp_95`。`target` 表示跨模型匹配的预测目标，默认使用原始 `task`。`head` 可标识同一模型的不同输出头。例如 OneTrans 的两个任务标记 `prerank_engage_comp_95`、`engage_comp_95` 均以 `engage_comp_95` 为目标，分别标注粗排头和精排头。独立粗排只需填写模型短名。每个实例的场景与原始任务组合应唯一，同一场景和目标下的每条曲线也应有不同的头标识。

`points` 按样本日递增。每个点含 `day`（YYYY-MM-DD）、`observed`（该点最近一项指标的记录时间）以及至少一个实测的 `auc` 或 `gauc`。样本数分别写入 `auc_n` 和 `gauc_n`。跳过无样本占位值，缺失项留空。交叉查看不同日期的训练窗口时，在 `note` 标注两侧样本日期、训练或评估阶段，以及指标所属模型版本。示例见 [粗排模型的指标描述](specs/rough-prerank-metrics.json)。

## 旧版对比描述

`comparison` 为整数 1。`left` 和 `right` 分别是同目录的左、右总览文件名。方向为左 → 右。每个 `changes` 条目包含 `id`、`status`、`title`、`summary`，以及 `left` 和 `right` 两组引用。每组含 `nodes` 和 `edges` 两个数组。节点用总览中的 ID，边用 `起点/终点/角色`，角色为 `data`、`condition` 或 `read`。

每侧的每个节点和每条边各归入一个条目。新增只引用右侧，删除只引用左侧，修改与未变引用两侧同类元素。修改可以按职责组合多个节点或连接，未变两侧元素数量相同。不同类型的差异可分开写。依据两份源码填写对应关系，避免从图的 ID 或展示粒度推断计算变化。
