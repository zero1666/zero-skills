# 运行模式与结果

v1.9.0采用[全文候选检查点](fulltext-review.md)：日常review最多3篇全文候选，record最多daily_limit（默认2）篇最终精选。两种历史分开，候选失败、落选不计精选名额。最终精选必须有关键正文比较依据；仅摘要可交付待全文说明。

## 日常与真实测试

`prepare --config <路径>` 是日常模式，遵守daily_limit；额度用尽时不发网络请求。`test-once --config <路径>` 仅在用户明确要求真实测试时使用，授权本次最多一个额外预留名额。两者会先自动确保Zotero MCP就绪，再由宿主AI继续执行筛选、真实MCP查重、review本地预留、attempt预留/只读获取/complete结果、正文比较、bind-target、record无key精选预留、最终导入/复用、独立成员回读、报告和finish；Python没有隐藏的MCP客户端。

测试不修改daily_limit，不修改候选日期，不删历史或换目录。两种模式共用profile和活动锁。测试预留写入同一历史并计入之后的日常额度；因此测试先运行时，可能用尽日常额度。恢复同一测试可以更新原检查点，不能预留第二篇。每次新测试都必须有用户明确请求，不自动反复测试以突破日常上限。

初次查重已存在的论文不参与“新增一篇”测试；全部重复/没有合格论文时允许结束但测试未通过。预留后发现竞争导入而复用，或者新增条目后PDF失败，保留partial，不删除、不补第二篇。任何测试都不承诺必然有合格新文。

## 三组独立状态

`status`只表示生命周期：prepared / finished。finished表示报告已落盘且锁已释放，**不表示成功入库、下载或阅读**。

`retrieval_state`表示检索：complete / partial / failed / skipped_quota。每个来源的`source_states`为ok / partial / failed / not_queried：同一来源部分请求失败必须标partial，不能因为一次成功就掩盖错误。旧任务缺少请求记录时为legacy_unverified，各来源unverified，不追认过去检索成功或失败。

`outcome_status`表示本次结果：

| 状态 | 含义 |
|---|---|
| quota_exhausted | 当日额度已满，本次未检索；不等于无论文 |
| retrieval_failed | 没有来源成功返回；不能推断不存在论文 |
| retrieval_partial | 来源部分失败且尚未有选择结果，覆盖不完整 |
| no_candidates | 成功检索范围内没有符合日期窗口的候选，不是全网无文章 |
| no_eligible_candidates | 有返回，但历史去重或人工筛选后无可选；需报告实际原因 |
| ready | 已获取候选，等待筛选和查重；未开始入库 |
| in_progress | 已预留论文，仍在处理 |
| complete | 检索无失败，所选论文的书目/分类/PDF/身份/正文简读均有证据；测试还必须恰有一篇新增 |
| partial | 保存、附件、阅读或检索仍有未完成项；测试复用已有条目也属于此状态 |
| offline_test_only | 合成测试结果，不能作为真实新增或下载通过 |

同时给出fulltext_candidate_count、candidate_new_item_count、candidate_reused_item_count、candidate_rejected_count、candidate_pending_count。候选新增/入库复用计数恒为0，candidate_existing_text_count仅是已有正文出处数。status另给acquisition_attempt_count/acquisition_unresolved_count；每篇最多3次，pending/unknown先查不重发，429/拒绝停止。候选pending或未决尝试使最终结论partial。原有精选计数仍为new_item_count、reused_item_count、pdf_confirmed_count、brief_ready_count；单篇仍分别报告metadata_status、collection_status、pdf_status、identity_status和reading_status。不要仅输出“运行完成”。

## 重复拦截

检索合并同DOI/PMID/arXiv主ID；历史过滤及record再次检查主标识、标准化完整题名和关联版本，宁可跳过待核对，不自动合并。预印本与正式版保留各自身份，但已有相关工作时默认不再新增。

历史只覆盖本Skill处理过的论文，所以仍必须对目标库所有分类进行真实MCP查询。先按全部已知标识符分别查询，再查完整题名，处理分页并读取匹配条目详情；无法排除重复时停止该篇。把实际查询与判断写入dedup_check。程序检查字段一致性，不能替代真实工具调用。

skipExisting=true是最后一道并发保护，不替代跨标识符与题名查重。已存在的条目复用，保留原附件、原分类；同题名疑点不自动删除、合并或重建。


## Zotero启动状态

每次命令返回`zotero_runtime`：`ready`表示loopback MCP已响应，`started`表示本次由Skill启动了桌面程序，`disabled`只在明确关闭自动启动时出现。MCP健康探测失败时，Skill先尝试启动已确认的`zotero.exe`并等待；找不到程序或超时则阻断，不能退化为“无候选”或假装查重完成。启动器只负责进程和端点就绪，书目、附件和正文仍分别验收。
