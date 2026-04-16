# 企业微信文档读取器

独立的企业微信文档读取工具，无需依赖其他 skill。

## 🚀 快速开始

### 使用方法

```python
# 加载 skill
use_skill("/path/to/wecom-doc-reader")

# 直接发送文档链接
"读取这个表格 https://doc.weixin.qq.com/sheet/e3_xxx"
```

## 📦 文件结构

```
wecom-doc-reader/
├── SKILL.md              # Skill 完整文档
├── README.md             # 本文件
└── scripts/
    └── download_document.py  # 文档下载脚本
```

## ✨ 功能特性

- ✅ **双重认证方案**：快捷登录 + Cookie 下载
- ✅ **支持三种格式**：DOCX、XLSX、PPTX
- ✅ **独立运行**：无需依赖其他 skill
- ✅ **自动解析**：支持 pandas、python-docx、python-pptx
- ✅ **完整文档**：详细的中文说明和示例

## 📖 详细文档

完整的使用说明请参考 [SKILL.md](SKILL.md)

## 🔧 依赖安装

### 核心依赖（必需）

```bash
pip3 install requests -q
```

### 数据解析依赖（按需安装）

```bash
# Excel 文件解析
pip3 install pandas openpyxl tabulate -q

# Word 文件解析
pip3 install python-docx docx2txt -q

# PowerPoint 文件解析
pip3 install python-pptx -q
```

## 💡 使用示例

### 示例1：快速读取表格

```
用户：读取 https://doc.weixin.qq.com/sheet/e3_xxx

Agent 自动执行：
1. 尝试快捷登录
2. Cookie 下载文档
3. pandas 解析数据
4. 生成 Markdown 报告
5. 展示数据内容
```

### 示例2：下载并分析文档

```
用户：下载并分析这个文档 https://doc.weixin.qq.com/doc/w3_xxx

Agent 自动执行：
1. 登录并下载为 .docx
2. python-docx 读取内容
3. 提取关键信息
4. 生成摘要报告
```

## 🎯 适用场景

- 快速读取企业微信文档内容
- 批量下载文档到本地
- 自动化数据提取和分析
- 文档内容备份和归档

## ⚠️ 注意事项

1. 需要有文档访问权限
2. Cookie 有效期有限，过期需重新登录
3. 大文件建议使用 Cookie 下载方案
4. 企业微信 API 可能会变化

## 📝 版本信息

**当前版本**: v2.0.0

**更新内容**:
- 移除对 `doc_weixin` 的依赖
- 内置完整的下载和解析功能
- 独立运行，开箱即用

## 📧 支持

如遇到问题，请查看 [SKILL.md](SKILL.md) 中的"故障排查与应对"章节。
