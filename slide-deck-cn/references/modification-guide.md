# 幻灯片修改指南

初次生成后对单张幻灯片进行修改的工作流。

## 编辑单张幻灯片

使用修改后的内容重新生成指定幻灯片：

1. 确定要编辑的幻灯片（例如 `03-slide-key-findings.png`）
2. 更新 `prompts/03-slide-key-findings.md` 中的提示词
3. 若内容有较大变化，请同步更新文件名中的 slug
4. 使用相同的 session ID 重新生成图像
5. 重新生成 PPTX 与 PDF

## 新增一张幻灯片

在指定位置插入一张新幻灯片：

1. 指定插入位置（例如第 3 张之后）
2. 用合适的 slug 新建提示词（例如 `04-slide-new-section.md`）
3. 生成新幻灯片图像
4. **重新编号**：之后的所有幻灯片 NN +1
   - `04-slide-conclusion.png` → `05-slide-conclusion.png`
   - slug 保持不变
5. 在 `outline.md` 中加入新幻灯片条目
6. 重新生成 PPTX 与 PDF

## 删除一张幻灯片

删除一张幻灯片并重新编号：

1. 确定要删除的幻灯片（例如 `03-slide-key-findings.png`）
2. 删除其图像文件与提示词文件
3. **重新编号**：之后的所有幻灯片 NN -1
   - `04-slide-conclusion.png` → `03-slide-conclusion.png`
   - slug 保持不变
4. 在 `outline.md` 中删除该幻灯片条目
5. 重新生成 PPTX 与 PDF

## 文件命名约定

文件使用有意义的 slug 以便阅读：

```
NN-slide-[slug].png
NN-slide-[slug].md（位于 prompts/ 中）
```

示例：
- `01-slide-cover.png`
- `02-slide-problem-statement.png`
- `03-slide-key-findings.png`
- `04-slide-back-cover.png`

## Slug 规则

| 规则 | 说明 |
|------|------|
| 格式 | kebab-case（小写、用连字符） |
| 来源 | 由幻灯片标题/内容衍生 |
| 唯一性 | 在整本幻灯片中必须唯一 |
| 更新 | 内容显著变化时同步修改 slug |

## 重新编号规则

| 场景 | 操作 |
|------|------|
| 新增幻灯片 | 将后续所有幻灯片的 NN +1 |
| 删除幻灯片 | 将后续所有幻灯片的 NN -1 |
| 调整顺序 | 将 NN 更新为新的位置 |
| 编辑幻灯片 | NN 不变，必要时更新 slug |

**重要**：重新编号时 slug 保持不变，仅 NN 前缀变化。

## 修改后检查清单

任何修改之后请确认：

- [ ] 图像文件已正确重命名/创建
- [ ] 提示词文件已正确重命名/创建
- [ ] 后续文件已重新编号（如新增/删除）
- [ ] `outline.md` 已同步更新
- [ ] 已重新生成 PPTX
- [ ] 已重新生成 PDF
- [ ] 大纲头部的幻灯片数量已更新
