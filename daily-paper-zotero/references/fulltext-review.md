# 全文候选检查点与CLI（v1.9.0）

流程：prepare → 真实只读查重 → review本地预留 → attempt预算预留 → 宿主一次只读获取 → complete结果 → review比较 → bind-target → record无key预留 → 最终导入/复用 → record真实key → 独立回读 → record验收 → report.md → finish。

所有命令均为 `python <SKILL_DIR>/scripts/daily.py <命令> --run-dir <本次目录>`。除status/finish外还需 `--result <JSON路径>`。prepare/test-once使用 `--config` 而非run-dir。检查点命令不启动Zotero、不发请求；prepare/test-once会启动/探测应用和检索，不能拿它们当离线测试入口。

## 候选schema（review）

沿用selection-example.json的paper_id、selection_reason、selection_check、library_id、dedup_check。paper_id原样来自本次candidates.json。初筛basis=abstract，必须有实际题名摘要；补查缺失摘要需screening_abstract、screening_source_url、screening_note三项。默认decision=pending；建议stage=pending并写note。

- metadata_status固定not_attempted，collection_status固定not_checked；候选不表示已保存书目。
- 不允许item_key、attachment_key、job_id、collection_key、candidate_collection_key、collection_evidence字段（空值也拒绝）；没有候选分类。
- existing_item_key只表示已有父条目出处，须与dedup_check中existing及matched_item_keys一致。已有附件key写在实际request/text_source中，不当作本次写入返回值。
- pdf_status可为not_checked/unconfirmed/missing/failed；不能在候选中声明Zotero file_confirmed/attachment_listed。本地文本证据不等同于入库证明。
- selected必须comparison_reason非空，reading_status=brief_ready、identity_status=matched、text_source为实际非摘要正文出处、source_locations至少两个不同非空定位（忽略大小写和多余空白），selection_check.basis=key_sections，至少一个success尝试。
- rejected需真实comparison_reason。尚未核清尝试不因此释放预算或允许最终入库。

候选预算按profile首次预留日期累计日常3篇/test-once 1篇，失败、中断、复用都占用。最终名额独立，日常不超过daily_limit（最多2）。未结束任务跨日仅恢复已预留候选，不新增；已结束历史候选保守去重，不清除来重试。

## 全文attempt账本

每篇最多3次（首次+2重试），所有来源/已有附件/补充读取共同计算。账本在review-history.json的acquisition_attempts；attempt_id从1递增。计数由账本推导，不接受写acquisition_attempt_count，不允许review改动账本。

1. `attempt` 输入：`{"paper_id":"本次真实ID","source":"规范小写域名或zotero:数字库ID","request":"即将执行的具体只读请求及定位"}`。
2. 成功返回attempt_id前不得请求。attempt先原子写权威review-history.json，再写shortlist.json镜像。即使镜像落盘失败也不能当作未预留；用attempt-status检查。实际工具一次调用不准藏多次网络重试。
3. `complete` 输入：`{"paper_id":"本次真实ID","attempt_id":1,"outcome":"success","evidence_note":"真实响应/本地证据说明"}`；可带http_status整数。
4. outcome允许success/not_found/failed/unknown/rate_limited/access_denied；pending由attempt生成。已完成结果不可覆盖；unknown可在查证后回填同一attempt，不增加或减少次数。
5. `attempt-status` 输入：`{"paper_id":"本次真实ID"}`，返回acquisition_attempts、acquisition_attempt_count、remaining_attempts，同时记录对未决尝试的检查时间。此命令只是查看本地账本，**不证明已查询外部调用**。
6. pending/unknown先查看账本、原调用结果或本地缓存；只核查既有请求，不重新获取正文。unknown回填前要求attempt-status。核不清继续保留未知并报告partial；不能编造failed以重发。
7. 429必须rate_limited，401/403或明确访问拒绝必须access_denied。停止该篇全文获取，不能换来源；该来源在profile账本内也被停止，其他候选不能借用相同来源重试。无自动清零/解除停止CLI。

账本记录宿主行为，不是网络拦截器；宿主跳过attempt、伪报结果或手改磁盘记录无法由此脚本全面阻止。只支持串行宿主，不支持并行/多机共享profile。获取额度针对全文，不是元数据发现接口的重试参数。

## 绑定最终目标（bind-target）

输入字段：

```json
{
  "library_id": 1,
  "collection_key": "FINAL001",
  "verification": {
    "method": "get_collection_details",
    "library_id": 1,
    "collection_key": "FINAL001",
    "collection_name": "与实际config.collection_name一致",
    "library_name": "config.library_name非空时必须一致",
    "checked_at": "实际带时区ISO8601时间",
    "evidence_note": "真实独立分类详情回读摘要"
  }
}
```

这只是结构示意，1/FINAL001不是实际目标，禁止直接用于真实操作。绑定不可变；不以候选分类或导入响应替代目标详情。库/分类的发现、权限与同名歧义仍由宿主真实核验。

## 最终record：首次无key，后续真实key

仅允许同一次任务中已保存decision=selected的paper_id进入history。所有候选完成取舍、所有未决尝试核清后才能预留。

首次record保留候选的selection_reason、dedup_check、library_id及五项正文证据，增加目标collection_key；stage=selected、metadata_status=not_attempted、collection_status=not_checked或pending、pdf_status=not_checked。不带item_key/attachment_key/job_id/collection_evidence。脚本生成final_reserved_at，先写history.json占用名额，再更新results.json和run.json，写失败也不能释放已预留名额。

预留成功才调用真实写入工具。新条目逐篇导入，已有条目复用原条目，只追加最终分类；不为候选建条目。新书目导入设置saveAttachments=false，避免插件在3次正文获取之外隐藏下载。**精选后的PDF验收是单独必做步骤（当用户要求保存PDF时）**：先只读回查该父条目的现有附件或本次已取得的本地PDF；若没有文件，在该paper_id剩余的同一3次全文预算内，执行attempt预留后只从明确的官方PDF链接单次下载，complete回填真实结果，不得通过已selected的状态、另建profile或重开finished任务绕开限制。此时attempt命令只接受pending审阅，因此宿主应先完成正文比较、确认计划精选，再在保存review=selected之前为该PDF预留并完成下载；随后review=selected及最终record。若已选定却未预留PDF，只能如实报告PDF未完成，不擅自补取。验证文件字节/PDF头、题名与DOI/版本后，利用实际可用的本地文件导入工具以原item_key附上，回读attachment_key及文件证据。工具缺失、官方链接不可得、401/403/429或额度用尽则保持PDF待确认/失败，不把HTML、URL或书目冒充PDF。对已finished的历史任务，补附件属独立明确授权的维护操作，不回写或伪造原attempt账本；必须单独记录请求、结果、附件回读，并且仍不能违反原文每篇3次正文获取上限。

返回真实key/job后立即record，metadata_status=saved/reused/uncertain/failed与真实结果一致；初次预留后竞争导入返回exists可如实更新dedup_check=existing并reused，test-once不能因此宣称新增成功或再补一篇。曾保存的item_key、attachment_key、job_id、library_id、collection_key不可清空或替换。

最终reading_status、identity_status、text_source、source_locations及整个selection_check必须与saved selected完全相同，不能降为摘要、换正文、改定位或只保留basis。首次最终预留后这五项及candidate decision在review中也被冻结。

## 独立成员回读与finish

collection_status=confirmed要求collection_evidence：method=get_item_details、真实library_id、item_key、collection_keys数组包含最终collection_key、实际checked_at和evidence_note。三种身份必须匹配绑定目标与真实条目，时间不得早于final_reserved_at。导入成功响应、分类详情或候选状态不是条目成员回读。

PDF确认另需attachment_key和file_evidence（file_readable=true、pdf_header_valid=true）；不保证整篇完整。全部验证完成才stage=done，否则stage=pending并写note。最终正文不得因保存失败降级。finish从权威history恢复，再校验正文与成员回读；已finished的重复调用也复核新策略的最终证据。

review-history.json为候选/预算权威，shortlist.json是派生镜像；history.json为最终预留权威，results.json是镜像。不删除或改写历史来返还预算。无最终结果但有未决候选/尝试时可以finish，outcome_status必须partial。

## 策略与统计

首次run.json写入screening_policy=abstract-fulltext-compare-v2；新非路由任务workflow_version与screening_workflow_version均为1.9.0，已有1.7.1、1.7.2非路由任务可按原检查点恢复但不重置预算。本包拒绝source_routing配置及路由任务；不可删标记伪装旧版。缺字段、未知标记或不一致版本均拒绝。

旧磁盘无screening字段且workflow_version缺省/1.4.0按旧契约恢复；v1.7.0 compare-v1明确拒绝，需原版或授权专项恢复。无prepare legacy选项。不防御人为把全部标记和磁盘内容伪装成旧格式。

status统计fulltext_candidate_count、candidate_selected_count、candidate_pending_count、candidate_rejected_count、acquisition_attempt_count、acquisition_unresolved_count；candidate_new_item_count/candidate_reused_item_count恒为0。candidate_existing_text_count是带已有条目出处的候选数，不代表成功读到正文或发生入库。最终new_item_count/reused_item_count与PDF/简读计数单独报告。
