---
id: service.literature-apis
kind: service
name: Literature source APIs
summary: daily-paper-zotero 和 Zotero 文献 Skill 使用的外部论文元数据和全文来源
status: cataloged
verification: metadata_checked
protocol: HTTPS API or web source
endpoint_type: remote
capabilities: arXiv、Crossref、Europe PMC、OpenAlex、Unpaywall、Semantic Scholar 和出版社来源
permission_boundary: 只使用公开或已获授权的访问，不绕过付费墙、验证码或访问限制
credential_location: 宿主网络和客户端配置，不在仓库记录密钥
related: skill.daily-paper-zotero, skill.zotero-literature-ingest
last_verified: unknown
evidence: daily-paper-zotero/references/sources.md:25, zotero-literature-ingest/SKILL.md:11
---

# Literature source APIs

这是文献 Skill 使用的外部来源集合。来源可用性、开放全文状态和速率限制需要在每次任务中实时核验。

## 使用边界

元数据请求成功不等于正文可读。发现 PDF 地址也不等于已经保存到 Zotero，必须独立回读附件和版本。
