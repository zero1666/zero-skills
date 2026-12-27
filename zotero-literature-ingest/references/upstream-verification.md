# 上游核对与兼容性限制

核对日期：2026-09-16。

## 获取到的依据

- 项目 README 的较新搜索视图列出了 add_by_identifier：标识符解析、Zotero 原生附件获取、collectionKey、saveAttachments 等字段。
- 发布页及部分中文 README／源码抓取视图显示较早的 v1.5.0 内容，没有该新工具；指定 v1.6.0 页面在本次读取中失败。
- 已读取的 streamableMCPServer.ts 明确用 `extensions.zotero.zotero-mcp-plugin.write.enabled` 控制写入，且给出 Write Operations 设置提示。
- 项目 README 说明插件集成 Streamable HTTP 服务，默认端口 23120，提供客户端配置生成入口。
- Codex、Cursor、Claude Code 的配置示例依据各自官方文档；没有套用项目中过时的独立 node/index.js 服务排错说明。

因此：不声称“最新版必为 v1.6.0”，不声称所有发布 XPI 都能直接获取全文；必须以用户安装后的真实 MCP 工具列表和保存一篇实际 PDF 的结果为准。若实际可获得的插件仍缺该工具，本包不会让它凭空出现。

## 本次代码与执行边界

没有下载、改编或编译上游 XPI。本次仍未连接用户 Windows/Zotero，不声明已经安装或联调。当前容器尝试访问 GitHub API 返回域名解析失败，不能通过该请求独立确认发布资产。网页核对不是完整上游源码下载或安全审计。

v1.4 是 Skill 文档及执行路线的更新，不是已实现并验证的新 MCP 网络客户端。实际调用仍由运行 Skill 的 AI 客户端完成。

主要来源：
- https://github.com/cookjohn/zotero-mcp
- https://github.com/cookjohn/zotero-mcp/releases
- https://github.com/cookjohn/zotero-mcp/blob/main/zotero-mcp-plugin/src/modules/streamableMCPServer.ts
- https://developers.openai.com/codex/mcp/
- https://developers.openai.com/codex/skills/
- https://cursor.com/docs/mcp
- https://code.claude.com/docs/en/mcp
- https://www.zotero.org/support/adding_items_to_zotero
- https://www.zotero.org/support/preferences/general
- https://www.zotero.org/support/sync
