---
id: connector.zotero-mcp
kind: connector
name: Zotero MCP Plugin
summary: 本地 Zotero 插件提供的 Streamable MCP 连接
status: cataloged
verification: metadata_checked
protocol: Streamable MCP
endpoint_type: loopback
endpoint_example: http://127.0.0.1:23120/mcp
capabilities: Zotero 搜索、条目读取、标识符导入、附件获取或本地导入（以实时工具列表为准）
permission_boundary: 插件服务、客户端工具开关和 Write Operations 共同决定写入能力
credential_location: Zotero 和 AI 客户端当前配置，不记录凭据值
related: repo.cookjohn-zotero-mcp, skill.zotero-literature-ingest, skill.daily-paper-zotero
last_verified: unknown
evidence: zotero-literature-ingest/references/upstream-verification.md:9-24, zotero-literature-ingest/使用手册.md:37-72
---

# Zotero MCP Plugin

本地 Zotero 插件提供的 Streamable MCP 连接。它是文献 Skill 的外部运行依赖，Skill 本身不自动安装插件。

## 使用边界

- 端点示例来自文档，不能代替当前机器的实时发现。
- 连接成功只证明服务响应，不能证明写入、附件获取或 PDF 回读成功。
- 需要独立核验工具列表、库和分类、写入权限、附件可读性及目标成员关系。
- 不在仓库保存 Token、Cookie、密码或私有配置。
