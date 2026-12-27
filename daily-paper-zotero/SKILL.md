---
name: daily-paper-zotero
description: 非路由每日论文精选。检索近三个本地日历日，题目摘要初筛后只读审阅最多3篇正文；全库查重、比较精选0—2篇、预算内获取开放获取PDF、保存到Zotero指定分类并写约600字中文简读。适用于要求使用daily-paper-zotero非路由流程的任务。
disable-model-invocation: false
---

# 每日论文精选 · 非路由 v1.9.0

本分发包只接受无 `source_routing` 的配置和 v1.9.0 非路由运行，并可恢复已有 v1.7.1、v1.7.2 非路由检查点；不重置历史或获取预算。共享引擎中保留的路由代码不构成本包可用功能；`validate_config` 与 `validate_policy` 在入口拒绝路由配置/运行。不要删除旧路由标记将路由任务伪装成非路由任务。安装本包前先保留旧版本和运行历史；不得以打包或安装重置配额。

需要 Python >=3.10、真实联网检索与具备权限的 Zotero MCP。本包维护本地检查点，并提供单次PDF下载辅助；实际正文阅读、MCP调用和报告由宿主执行。以 [config.example.json](config.example.json) 配置主题、英文短语、来源、目标库/分类；初始检索来源支持 arXiv、Crossref、Europe PMC、OpenAlex，默认四源共享候选预算。已有配置显式指定 `sources` 时，需在该列表加入 `openalex` 才会启用。配置空白示例不得直接运行。不含调度器，不自动安装 Zotero 插件。

## 1. 候选与查重

先检查同一 profile 活动任务并恢复，按北京时区默认今天及前两天的日历窗口检索，候选最多60条。来源请求失败如实报告，不能说“没有论文”。看实际题名和摘要，少量核对官方身份、首次日期、论文类型、更新/撤稿及评审依据；预印本默认排除。不以关键词、数据库类型或 DOI 存在替代质量判断。对拟审阅候选，在 Zotero 全库按 DOI、arXiv主ID、PMID、关联标识和完整题名分别查重，分页并回读身份；有疑义则不新建。

执行 `python <SKILL_DIR>/scripts/daily.py prepare --config <实际配置JSON>`；仅用户明确授权测试时用 `test-once`。最多3篇本地全文候选/日；test-once最多1篇。review只记录候选与只读证据，不写 Zotero。详见[来源日期](references/sources.md)、[筛选](references/selection-policy.md)、[运行模式](references/run-modes.md)、[MCP接口](references/mcp-contract.md)。

## 2. 正文、PDF与决策

每篇全文获取（包括失败重试、换源、现有附件读取和拟精选PDF下载）共最多3次，先 `attempt` 持久预留，再做一次实际请求并 `complete` 记录；无隐藏重试。pending/unknown先核原调用，不重新获取；429和访问拒绝立即停止该篇与该来源。读取实际正文的引言、方法、实验/主要结果、结论或局限，核对身份与版本，至少保留两个不同的实际章节定位，不能以摘要冒充正文。比较后最终可精选0—2篇。

**PDF获取：**对拟精选论文先查看已有附件或本次已取得的PDF。需要联网时，在候选仍为 `pending` 阶段运行 `scripts/pdf_acquire.py discover --doi <DOI>` 自动发现候选：OpenAlex开放获取地址、Europe PMC标识关联的PMC官方云PDF、Crossref PDF链接、Springer页面实际下载按钮；发现请求只取元数据，不等于PDF已取得。对每个实际PDF GET，先用该篇剩余预算执行 `attempt`，再调用 `pdf_acquire.py fetch --url <已发现URL> --output <本次路径>` 单次下载或续传，核验PDF与题名/DOI/版本，最后 `complete`。不隐藏重试；失败后换来源或续传也占一次，401/403/429沿用停止规则。下载成功后才提交 `review=selected`。不能因为精选了就清零额度、开启新任务或复用未经本次联网获取的旧本地PDF充当本次下载。PDF不可得时仍可如实精选，但必须标记未完成。详见[PDF来源与下载](references/pdf-sources.md)及[全文检查点](references/fulltext-review.md)。

## 3. 最终预留与Zotero入库

所有预留候选先确定 selected/rejected，核清未决尝试，真实核对目标分类并 `bind-target`；selected必须 matched、brief_ready、非摘要正文、两个不同定位且 `selection_check.basis=key_sections`。执行无 key 的 `record` 预留成功后才可写 Zotero。对新条目 `add_by_identifier` 使用真实 libraryID/collectionKey、`skipExisting=true`、`fileExisting=true`、`titleDuplicates="flag"`、`async=false`、`saveAttachments=false`；最后一项只关闭不可计数的隐式附件下载，不免除用户要求的 PDF 保存。已有条目复用原 key 并只追加目标分类。

通过运行时核实可用的本地导入接口，将经核验的 PDF 附至原父条目，回读附件 key、文件可读性与 PDF 头；随后 `get_item_details` 独立回读目标分类成员关系。失败时保留未确认/失败状态，不报完成。**Windows 附件导入（2026-11-04 更正）**：反斜杠盘符绝对路径单次 `write_item(action="import")` 已实测成功——附件回读 `size` 与下载副本字节数一致，`storage\<attachmentKey>\` 落盘且 Zotero 生成 `.zotero-ft-cache`；旧表述"Windows 对两种盘符路径均报 `NS_ERROR_FILE_UNRECOGNIZED_PATH`"不再成立，不应据此跳过附件导入。但导入仍须按上面的回读附件 key/size + 真实文件字节与 PDF 头确认，未确认即如实标记，不报完成。已结束旧任务不回写历史，可在独立授权的维护任务中处理，但不可篡改原预算。

## 4. 报告与边界

每篇简读约500—700字，涵盖研究问题、创新、方法、实验设置、关键结果、局限及推荐理由；如实区分书目保存、分类回读、正文阅读、PDF下载和附件入库。执行 `finish` 结束本次任务；finished不是验收通过。阅读[报告模板](references/report-template.md)与[全文检查点](references/fulltext-review.md)。脚本只能核对本地记录，不能拦截宿主绕过检查点、证明外部证据真实、绕过访问限制或保证 PDF 一定可下载。

## 5. 中断恢复（本地补丁 2026-11-19）

进程若在 `prepare` 写锁后被终止（超时、Ctrl+C、断电等），会留下 `.active-run.json` 且对应 run 目录为空，`prepare` 会拒绝再次运行。此时执行 `python <SKILL_DIR>/scripts/daily.py release-stale --config <实际配置JSON>`。该命令仅在 run 目录完全为空、且 `history.json` 与 `review-history.json` 均无该 run 引用时释放锁，并在 profile 下追加 `stale-lock-recovery.json` 审计记录；不改历史、不返还预算，也不释放任何已有候选或已预留额度的锁。条件不满足时拒绝释放，仍须恢复原任务。禁止手工删锁来绕过检查点。检索为串行多请求且 429 的 `Retry-After` 可能长达数十秒，宿主应给 `prepare` 至少 300 秒执行时间，或把 `sources` / `search_queries` 减到 1–2 个以缩短单批耗时。
