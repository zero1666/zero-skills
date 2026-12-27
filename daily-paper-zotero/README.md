# daily-paper-zotero v1.9.0 非路由版（含 2026-11-19 本地补丁）

这是独立非路由工作流包，初始候选检索支持 arXiv、Crossref、Europe PMC、OpenAlex。先阅读 SKILL.md、references/fulltext-review.md 和 references/pdf-sources.md；从 config.example.json 建立实际配置。

在 1.7.1 非路由流程上新增 OpenAlex 初始候选检索，并增加 `scripts/pdf_acquire.py`：自动发现开放获取 PDF 来源、一次下载或按范围续传。每篇 3 次全文/PDF 请求预算及旧任务历史保持不变；下载完成仍须独立核验 Zotero 附件。Windows 绝对路径的 `write_item(action="import")` 附件导入已在 2026-11-04 验证可用，但仍须回读附件 key/size 并检查真实文件字节与 PDF 头，不能据此跳过验收。完整验证边界见 PACKAGE_MANIFEST.json。

## 本地补丁 2026-11-19（非官方原版）

**本包不是 stock v1.9.0。** 新增孤儿锁恢复能力，详见 SKILL.md 第 5 节、PACKAGE_MANIFEST.json 的 `local_patches` 字段，以及 `scripts/daily.py` 中标注 `Local patch 2026-11-19` 的代码。

- **问题**：`prepare` 写锁后若进程被终止（超时、Ctrl+C、断电），清理分支不执行，锁永久残留，`prepare` 一律拒绝再次运行。
- **新增命令**：`python scripts/daily.py release-stale --config <实际配置JSON>`。
- **释放条件**：run 目录完全为空，且 `history.json` / `review-history.json` 均无该 run 引用；写 `stale-lock-recovery.json` 审计记录；不改历史、不返还预算、不自动删锁。
- **运行约束**：检索是串行多请求，429 的 `Retry-After` 可能长达数十秒，宿主应给 `prepare` 至少 300 秒，或把 `sources` / `search_queries` 减到 1–2 个。

`workflow_version`、`screening_workflow_version` 与策略版本均未改动，已有检查点仍可恢复。`SHA256SUMS.txt` 已按本包实际内容重算。
