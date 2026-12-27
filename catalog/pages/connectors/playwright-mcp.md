---
id: connector.playwright-mcp
kind: connector
name: Playwright MCP
summary: 为企业微信文档读取提供浏览器导航、快照、截图和 Cookie 能力
status: cataloged
verification: metadata_checked
protocol: MCP
endpoint_type: host_provided
capabilities: browser_navigate、browser_snapshot、browser_take_screenshot、browser_mouse_click_xy、browser_cookies
permission_boundary: 受宿主浏览器、用户登录态和当前审批范围限制
credential_location: 宿主浏览器会话，不记录 Cookie 值
related: skill.WeComDocumentReader
last_verified: unknown
evidence: WeComDocumentReader/SKILL.md:43-47,112-116
---

# Playwright MCP

`WeComDocumentReader` 使用的浏览器自动化连接器。它负责打开企业微信文档、读取页面和处理登录态，具体工具名称以当前宿主工具列表为准。

## 使用边界

- 本卡片只登记 Skill 文档中明确出现的依赖。
- 浏览器连接可用不等于企业微信文档 API 读取成功。
- 不在仓库保存 Cookie、会话数据或登录凭据。
