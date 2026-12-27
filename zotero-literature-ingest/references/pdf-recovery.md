# 官方 PDF 补获取

在标识符导入只产生书目，或已有条目缺 PDF 时读取。优先由Zotero下载并保存；原生工具不足或明确失败后，按 [自动下载兜底](local-fallback.md) 下载、核验并导入原条目。

v1.6.0：进入此分支后按 [来源适配](adaptive-acquisition.md) 自动发现候选地址并核对实时工具支持范围。新增PMC、出版社解析不意味着下述旧扩展白名单已被扩大；未支持来源单列，保留已发现的全文证据。

## 能力与依赖

先读取当前 MCP 工具 schema。已实测的本地 Zotero MCP 1.6.0.1 扩展提供 `fetch_pdf`，内部调用 Zotero.Attachments.importFromURL。该扩展不是上游标准功能或版本承诺；本 Skill ZIP 不包含或自动安装它。另一台机器或插件更新后必须重新发现能力。缺工具时标记原生路线 `direct_download_unsupported` 并检查本地兜底；两条路线都不具备能力时报告 `existing_metadata_missing_pdf`，不得声称只安装 Skill 即可修复，也不自动修改插件。

优先使用宿主连接；若宿主未刷新工具目录且环境支持官方 MCP SDK，可用该 SDK 对已配置、已授权的本机服务做真实发现和调用。沿用实际地址，不硬编码本示例机器的端口，不自行构造协议报文、不输出凭据，不要求用户运行脚本。

## 发现失败不等于没有开放全文

分别报告新建获取与已有条目补附件能力。缺少 fetch_pdf 不代表 add_by_identifier 不能获取新论文；仅相应直接路线本身缺能力时使用 direct_download_unsupported。

`saveAttachments=true` 只是请求 Zotero 尝试获取附件。DOI 解析可能只返回书目，开放获取解析器也可能返回空列表。依据实际响应区分发现失败、下载失败和文件核验失败；不能凭附件为空就归因付费墙、网络或权限。

根据标题、作者、年份和会议/期刊核实出版社或官方会议页面，再取页面指向的 PDF 地址。来源页面、PDF URL、来源版本分别记录。不要机械猜文件名或 DOI，不将预印本或补充材料冒充正式论文。来源存在相互矛盾时保留待核验。

## 已验证的 fetch_pdf 契约

以下仅适用于实时 schema 与该扩展一致时；不是可伪造的工具注册表。

| 参数 | 含义 |
|---|---|
| itemKey | 已存在的正确父条目 key，必需 |
| expectedDOI | 与父条目匹配的已核实 DOI，必需 |
| url | 已核实的官方 HTTPS PDF URL，必需 |
| libraryID | 实际目标库 ID |
| title | 附件标题，例如 Official conference PDF |

此扩展只接受 openaccess.thecvf.com、www.openaccess.thecvf.com、ecva.net、www.ecva.net。未支持的域名记录 `unsupported_pdf_host`，不得换域名伪装或声称覆盖所有出版商。无 DOI 的条目不能使用此扩展的 expectedDOI 参数；只有其他实时工具明确支持相应标识或 URL 时才使用其契约，否则保留待处理。

工具检查写入权限、父条目 DOI、是否已有 PDF；随后由 Zotero 下载并保存。已有可读 PDF 返回 `existing_pdf_requires_verification`；已有不可读 PDF 返回 `EXISTING_PDF_UNREADABLE`，保留附件不自动替换。下载完成返回 `pdf_saved_unverified`，其中可包含 itemKey、attachmentKey、filePath、fileSize、fileReadable、storageMode 和 url。这些状态均不等于论文身份和版本核验已完成。

## 执行与超时恢复

1. 回读父条目、全部附件和目标分类。已有可读正确 PDF 直接复用；仅有链接不算文件。
2. 对缺全文父条目核实官方 URL，发送一次受支持的补附件调用，保留响应和标识。
3. 调用超时不证明服务端已停止。先按原 itemKey 回读附件和已知任务句柄，等待中的状态如实记录。
4. 若新附件出现，核验复用。若明确失败且仍无附件，可在每篇跨路线合计3次的预算内重试一次。状态不明时保留待处理，先查任务/附件直至已知终态，不发新的获取请求。不得重建父条目、重发整批或无限轮询。
5. 网络请求较慢时可延长客户端等待时间；延长等待本身不是下载成功。记录每次失败与最终状态，不删除失败日志。
6. 未完成的调用与后台任务在报告中明确列出，不能提前把整批报为完成。

## 回读验收

- 从 Zotero 回读父条目及附件，确认身份、目标分类、附件关联和存储型 PDF。imported_url 是存储副本，区别于 linked_url。
- 在实际可访问的 Zotero 文件上检查文件存在、PDF 签名、解析页数和页面可读性；有条件才记录字节数、SHA-256。只返回路径或缓存正文不能证明磁盘文件存在。
- 阅读已保存 PDF 的首页、正文及结尾，核对标题、作者、内容与版本。MCP 截断文本可作为部分证据，不能单凭它宣布完整性已核；需要时解析实际文件并查看页面图像。
- CVF/ECVA 官方开放会议版与 IEEE/Springer 排版版可能页码不同。明确报告保存的是哪一版，不要求虚假的字节一致，也不擅改书目年份。
- 全部通过才记 `complete`；存储成功但身份或版本待核记 `verification_pending`。若获授权更新标签，只增删本次状态标签，保留原标签。错误文件不自动删除或覆盖。

逐篇报告标题、年份、DOI、书目新增/复用、PDF 状态、核验范围和版本、父条目/附件 key、未完成原因。分别统计新书目、新 PDF、复用全文和仅书目数量。实际保存不证明云端同步。
