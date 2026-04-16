---
name: WeComDocumentReader
description: 读取和提取企业微信文档内容。当用户提供 https://doc.weixin.qq.com 开头的链接或明确要求读取企业微信文档、表格时使用。支持快捷登录和 Cookie 认证两种方式，自动下载并解析文档数据。
version: 2.0.0
author: Box Agent
---

# 企业微信文档读取器

独立的企业微信文档读取工具，无需依赖其他 skill，支持文档、表格、演示文稿的自动读取和数据提取。

## 📋 适用场景

当遇到以下情况时使用本 skill：

- 用户提供 `https://doc.weixin.qq.com` 开头的链接
- 用户要求"读取"、"获取"、"提取"、"下载"企业微信文档内容
- 用户提到"企业微信文档"、"腾讯文档"、"在线文档"
- 需要分析企业微信文档数据

## 🎯 核心能力

### 双重认证方案
1. **方案A：快捷登录（优先）** - 自动点击"企业微信快捷登录"按钮
2. **方案B：Cookie认证（备选）** - 使用 cookie 直接调用 API 下载文档

### 支持的文档类型
- **文档** (`.docx`) - 文档ID前缀 `w3_`
- **表格** (`.xlsx`) - 文档ID前缀 `e3_`
- **演示** (`.pptx`) - 文档ID前缀 `p3_`

### 独立运行
- ✅ **无需依赖其他 skill** - 所有功能都内置实现
- ✅ **自带下载脚本** - `scripts/download_document.py`
- ✅ **自带数据解析** - 支持 Excel、Word、PPT 格式解析

## 🔧 完整工作流程

### 阶段1：尝试快捷登录（优先方案）

#### 步骤1：导航到文档页面

```javascript
mcp_call_tool("playwright", "browser_navigate", {
  "url": "<用户提供的文档URL>"
})
```

#### 步骤2：检查页面状态

```javascript
mcp_call_tool("playwright", "browser_snapshot", {})
```

检查是否出现以下登录提示：
- "企业微信快捷登录"
- "企业微信登录"
- 登录二维码
- 缺少文档内容

#### 步骤3：定位并点击登录按钮

如果检测到登录页面，使用图像分析定位按钮坐标：

```python
# 1. 截取当前页面
mcp_call_tool("playwright", "browser_take_screenshot", {
  "screenshot_dir": "<session_temp_dir>",
  "filename": "login_page.png"
})

# 2. 使用图像工具定位"企业微信快捷登录"按钮坐标
image(screenshot_path, task="coordinate", prompt="找到企业微信快捷登录按钮中心坐标")

# 3. 点击坐标
mcp_call_tool("playwright", "browser_mouse_click_xy", {
  "x": <x坐标>,
  "y": <y坐标>,
  "element": "企业微信快捷登录按钮"
})
```

**为什么使用坐标点击？**  
登录按钮通常在 iframe 中，跨域限制导致无法直接通过 selector 点击。图像识别 + 坐标点击是最可靠的方案。

#### 步骤4：等待页面跳转

```javascript
mcp_call_tool("playwright", "browser_wait_for", {
  "time": 5  // 等待5秒让页面完全加载
})
```

#### 步骤5：验证登录成功

重新获取页面快照，检查：
- 页面标题是否变为文档标题（不再是"企业微信文档"）
- 是否出现文档工具栏（"开始"、"插入"、"数据"等菜单）
- 是否消失登录提示

### 阶段2：Cookie认证下载（备选方案）

**触发条件**：
- 快捷登录按钮点击失败（iframe/跨域问题）
- 登录后仍无法访问文档内容
- 用户主动要求使用 cookie 方式
- 需要下载原始文件到本地

#### 步骤1：获取当前浏览器 Cookie

```javascript
mcp_call_tool("playwright", "browser_cookies", {})
```

返回的 cookie 数组转换为字符串格式：

```python
cookie_str = "; ".join([f"{c['name']}={c['value']}" for c in cookies_json])
```

#### 步骤2：保存 Cookie 到文件

```python
cookies_file = "<session_temp_dir>/cookies.txt"
with open(cookies_file, 'w') as f:
    f.write(cookie_str)
```

#### 步骤3：提取文档 ID

从 URL 中提取文档 ID：

```python
# URL 示例: https://doc.weixin.qq.com/sheet/e3_AZ0A3AZwAEk...?scode=xxx
# 文档ID: e3_AZ0A3AZwAEk...

import re
match = re.search(r'/(w3_|e3_|p3_)([^?/]+)', url)
if match:
    doc_id = match.group(1) + match.group(2)
```

#### 步骤4：调用下载脚本

使用本 skill 自带的下载脚本：

```bash
python <skill_dir>/scripts/download_document.py \
  <doc_id> \
  --output <output_dir>/wecom_document.<ext> \
  --cookies-file <cookies_file>
```

**文件扩展名规则**：
- `e3_` 开头 → `.xlsx`
- `w3_` 开头 → `.docx`
- `p3_` 开头 → `.pptx`

#### 步骤5：安装必要的 Python 依赖

下载脚本需要 `requests` 库：

```bash
pip3 install requests -q
```

### 阶段3：解析并展示数据

根据文档类型使用不同的解析工具：

#### 对于表格 (.xlsx)

使用 pandas 读取数据：

```python
import pandas as pd

# 安装依赖
# pip3 install pandas openpyxl tabulate -q

# 读取Excel
df = pd.read_excel(file_path)

# 清洗数据（去除空行、重复表头）
df_clean = df[df['column_name'].notna() & (df['column_name'] != 'column_name')]

# 展示数据
print(df_clean.to_string())

# 保存为Markdown
with open(output_md_file, 'w', encoding='utf-8') as f:
    f.write(f"# {document_title}\n\n")
    f.write(f"**数据来源**: {original_url}\n\n")
    f.write(f"**总条数**: {len(df_clean)} 条\n\n")
    f.write("---\n\n")
    f.write(df_clean.to_markdown(index=False))
```

#### 对于文档 (.docx)

使用 `python-docx` 或 `docx2txt` 读取：

```python
# 方法1: 使用 docx2txt（简单文本提取）
import docx2txt
text = docx2txt.process(file_path)
print(text)

# 方法2: 使用 python-docx（保留格式）
from docx import Document
doc = Document(file_path)
for para in doc.paragraphs:
    print(para.text)
```

#### 对于演示 (.pptx)

使用 `python-pptx` 读取：

```python
from pptx import Presentation

prs = Presentation(file_path)
for slide_num, slide in enumerate(prs.slides, 1):
    print(f"\n=== 幻灯片 {slide_num} ===")
    for shape in slide.shapes:
        if hasattr(shape, "text"):
            print(shape.text)
```

## 📦 内置工具

### scripts/download_document.py

**功能**: 下载企业微信文档到本地

**用法**:
```bash
python scripts/download_document.py <doc_id> \
  --output <输出文件路径> \
  --cookies-file <cookie文件路径> \
  [--max-wait 60]
```

**参数说明**:
- `doc_id`: 文档ID（必需），例如 `e3_AZ0A3AZwAEk...`
- `--output, -o`: 输出文件路径（必需）
- `--cookies-file, -c`: Cookie 文件路径（必需）
- `--max-wait`: 最大等待时间，默认60秒

**工作流程**:
1. 解析 cookie 文件
2. 根据文档ID判断文档类型
3. 调用企业微信导出API发起导出请求
4. 轮询查询导出进度
5. 下载导出的文件到本地
6. 显示下载进度和结果

**API 接口**:
- 导出接口: `https://doc.weixin.qq.com/v1/export`
- 查询接口: `https://doc.weixin.qq.com/v1/export/query`

## 🚨 故障排查与应对

### 问题1：快捷登录按钮无法点击

**症状**：
- 执行 `browser_click` 报错 "Element not found"
- 或者点击后无任何反应

**原因**：登录按钮在跨域 iframe 中，无法通过 selector 访问

**解决方案**：使用坐标点击
1. 截图获取页面
2. 使用 `image` 工具的 `coordinate` 模式定位按钮
3. 使用 `browser_mouse_click_xy` 点击坐标

### 问题2：登录成功但内容无法提取

**症状**：
- 页面已加载文档标题
- 但 `browser_snapshot` 只返回 UI 元素，没有实际数据

**原因**：企业微信表格使用 Canvas 渲染，数据不在 DOM 中

**解决方案**：切换到 Cookie 下载方案
1. 从当前浏览器获取 cookie
2. 使用内置的 `scripts/download_document.py`
3. 下载为本地文件后用工具解析

### 问题3：Cookie 认证失败

**症状**：
- 下载脚本返回认证错误
- 或下载的文件是登录页HTML

**原因**：Cookie 已过期或不完整

**解决方案**：
1. 关闭当前浏览器会话
2. 使用 headful 模式打开浏览器
3. 让用户手动完成登录
4. 重新获取 cookie

### 问题4：文档已迁移到智能表格

**症状**：
- 页面提示"表格已不再使用"
- "文档管理员已将表格升级为新的智能表格"

**应对方案**：
1. 仍然可以使用 Cookie 下载方案获取数据
2. 下载的 `.xlsx` 文件包含旧版本的完整数据
3. 新的智能表格链接通常在页面上有显示

### 问题5：下载脚本依赖缺失

**症状**：
- 执行脚本报错 `ModuleNotFoundError: No module named 'requests'`

**解决方案**：
```bash
pip3 install requests -q
```

对于数据解析，根据文件类型安装相应依赖：
```bash
# Excel 文件
pip3 install pandas openpyxl tabulate -q

# Word 文件
pip3 install python-docx docx2txt -q

# PowerPoint 文件
pip3 install python-pptx -q
```

## 📦 输出规范

### 1. 保存原始文件

将下载的文件保存到 output 目录：

```
<output_dir>/wecom_document.<ext>
```

### 2. 生成可读报告

对于表格数据，生成 Markdown 格式报告：

```markdown
# <文档标题>

**数据来源**: <原始URL>
**总条数**: <记录数> 条

---

<数据表格>
```

保存为：`<output_dir>/wecom_doc_data.md`

### 3. 声明最终产物

```python
declare_artifact(excel_file_path, title="企业微信文档数据 (Excel)")
declare_artifact(markdown_file_path, title="企业微信文档数据 (Markdown)")
```

## 💡 最佳实践

### 认证方案选择策略

```
用户请求读取文档
    ↓
【优先】尝试快捷登录
    ↓
检查是否成功？
    ├─ 成功 → 尝试提取内容
    │         ↓
    │    提取成功？
    │         ├─ 是 → 展示数据 → 结束
    │         └─ 否 → 切换到Cookie下载方案
    │
    └─ 失败 → 切换到Cookie下载方案
              ↓
          获取Cookie → 下载文档 → 解析 → 结束
```

### 何时直接使用 Cookie 方案

- 用户明确要求"下载"而非"查看"
- 文档类型为复杂表格（大量数据）
- 快捷登录已知不可用
- 需要离线处理文档

### Python 依赖管理

建议在首次使用时一次性安装所有依赖：

```bash
# 核心依赖
pip3 install requests -q

# 数据处理依赖（按需安装）
pip3 install pandas openpyxl tabulate -q        # Excel
pip3 install python-docx docx2txt -q            # Word
pip3 install python-pptx -q                     # PowerPoint
```

### 文档 ID 提取

从 URL 中提取文档 ID 的正则表达式：

```python
import re

def extract_doc_id(url):
    """从企业微信文档URL中提取文档ID"""
    # 匹配模式: /(w3_|e3_|p3_)后跟字符直到?或/或结尾
    match = re.search(r'/(w3_|e3_|p3_)([A-Za-z0-9_-]+)', url)
    if match:
        return match.group(1) + match.group(2)
    return None

# 示例
url = "https://doc.weixin.qq.com/sheet/e3_AZ0A3AZwAEk?scode=xxx"
doc_id = extract_doc_id(url)  # 返回: e3_AZ0A3AZwAEk
```

## 📝 完整示例

### 示例1：快捷登录成功

```
用户：读取这个表格 https://doc.weixin.qq.com/sheet/e3_xxx

Agent：
1. 使用 Playwright 导航到 URL
2. 检测到"企业微信快捷登录"页面
3. 截图并使用图像识别定位按钮坐标 (639, 472)
4. 点击坐标完成登录
5. 等待5秒页面加载
6. 页面标题变为"2601模型迭代文案库"
7. 发现 Canvas 渲染无法提取数据
8. 切换到 Cookie 下载方案
9. 获取浏览器 cookie 并保存
10. 提取文档ID: e3_AZ0A3AZwAEk
11. 调用 scripts/download_document.py 下载
12. 文件下载成功: wecom_document.xlsx (18.72 KB)
13. 使用 pandas 解析数据
14. 生成 Markdown 报告
15. 展示 40 条文案记录 ✅
```

### 示例2：直接使用 Cookie 下载

```
用户：下载这个文档 https://doc.weixin.qq.com/doc/w3_xxx

Agent：
1. 识别用户意图：下载文档
2. 使用 Playwright 导航到 URL（获取 cookie）
3. 点击快捷登录（如需要）
4. 从浏览器获取 cookie
5. 保存到临时文件: /tmp/cookies.txt
6. 提取文档ID: w3_xxx
7. 调用下载脚本:
   python scripts/download_document.py w3_xxx \
     --output output/document.docx \
     --cookies-file /tmp/cookies.txt
8. 下载成功 (125 KB)
9. 使用 python-docx 读取内容
10. 展示文档摘要 ✅
```

### 示例3：完整数据分析流程

```
用户：分析这个表格的数据 https://doc.weixin.qq.com/sheet/e3_xxx

Agent：
1. 快捷登录
2. Cookie 下载文档
3. pandas 读取 Excel
4. 数据清洗（去除空行、无效数据）
5. 统计分析：
   - 总条数: 40
   - 列名: ['tag_info_id', '文案-中文', '文案-英文', ...]
   - 数据类型: tag_info_id 为数值，文案为文本
6. 生成 Markdown 报告
7. 保存可视化图表（如需要）
8. 向用户展示关键发现 ✅
```

## ⚠️ 注意事项

1. **浏览器会话管理**：操作完成后记得关闭浏览器 `browser_close()`
2. **临时文件清理**：截图、cookie 文件保存在 session temp 目录，会自动清理
3. **权限问题**：用户必须对文档有访问权限，否则即使登录也无法获取内容
4. **大文件处理**：超大表格（数万行）建议直接使用 Cookie 下载，避免浏览器内存溢出
5. **中文文件名**：下载的文件会保留原始中文文件名
6. **Cookie 有效期**：Cookie 通常有效期为几小时到几天，过期需要重新登录
7. **API 稳定性**：企业微信 API 可能会变化，如遇到接口错误请检查是否需要更新

## 🎯 成功标准

任务完成的标志：

✅ 成功登录并访问文档页面  
✅ 文档内容完整下载到本地  
✅ 数据成功解析为结构化格式  
✅ 生成易读的 Markdown 报告（如适用）  
✅ 向用户展示核心数据内容  
✅ 所有产物文件已声明为 artifact

## 🔄 版本历史

### v2.0.0 (当前版本)
- ✅ 移除对 `doc_weixin` skill 的依赖
- ✅ 内置文档下载脚本
- ✅ 支持完整的下载和解析流程
- ✅ 独立运行，无需外部 skill

### v1.0.0
- 基础功能：快捷登录 + 调用 doc_weixin 下载
