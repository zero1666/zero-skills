# 开放获取PDF发现与单次下载

优先使用已核实的原Zotero附件。没有附件时，`python <SKILL_DIR>/scripts/pdf_acquire.py discover --doi <本次候选DOI>` 自动查找候选地址。它查询Europe PMC的 DOI→PMCID，再列举PMC官方 `pmc-oa-opendata` 云桶中实际版本的PDF；同时读取OpenAlex `best_oa_location`/`locations` 中明确开放获取的 `pdf_url`、Crossref标记为 `application/pdf` 的链接，以及Springer文章页面标为“Download PDF”的真实链接。顺序是PMC、OpenAlex、Springer页面、Crossref；链接存在不保证可访问，也不证明是目标正文。来源失败会列在 `metadata_errors`，不能当作无论文或无PDF。

对每次PDF请求先在当前候选的 `attempt` 账本预留。随后执行：

```text
python <SKILL_DIR>/scripts/pdf_acquire.py fetch --url <discover返回的HTTPS地址> --output <本次运行目录/论文.pdf>
```

`fetch` 一次调用只发一次 PDF GET，不自动重试。超时等失败保留 `.part`；若预算允许，下一次 `attempt` 后对同一路径调用 `fetch`，使用 HTTP Range 请求续传。只有服务端返回与已存长度吻合的 206，才会追加；返回 200 时从头写入，防止重叠。脚本检查长度、`%PDF-` 文件头和末尾 `%%EOF`，完成后才生成目标文件。返回的 `identity_verified=false` 是明确提醒：宿主仍须从PDF首页/前两页核对标题、DOI、版本，必要时核查正文页可读；不以URL、HTML、文件头或 `fetch` 退出码代替论文身份校验。

`discover` 属元数据发现，不消耗每篇3次正文/PDF请求额度；`fetch` 每调用一次消耗一次，失败及续传均计数。401/403/429按[全文检查点](fulltext-review.md)立即停止，不用云桶或其它地址绕过已触发的访问拒绝。不能通过重新准备任务或复用历史文件重置额度。PMC云数据集与OpenAlex元数据可能有索引延迟；只访问它们明确列出的地址。Springer早期 Article in Press 的实际PDF链接可能带 `_reference.pdf` 后缀，不拼猜文件名。

本脚本不导入Zotero。完成下载后仍须用当前运行时可用的附件导入接口写到已核对的父条目，并独立回读附件与分类。附件写入失败时保留本地PDF和真实失败状态。

官方说明：[PMC云数据集](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/)、[OpenAlex API](https://help.openalex.org/api/)、[Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)。
