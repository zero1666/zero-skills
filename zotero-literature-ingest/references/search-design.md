# 外部检索仍然独立于 Zotero 库内查找

本版默认用宿主可用的真实联网检索。需要结构化 API 查询时，可由宿主使用附带 `scripts/discovery.py` 和 `scripts/api_network.py`。1.6.0保留已有四源并新增europepmc，支持start_date/end_date精确日期窗口（与start_year/end_year一起提供），修正Crossref首次发表日期；只做检索、规范化、筛选或全文位置查询，不写Zotero，也不把PDF下载进Zotero。精确窗口结果含date_scope，unknown/out_of_range不能无说明纳入。

主题转为 3–6 条互补检索式；来源可以包括可用的学术 API、出版商、正式会议论文页及机构仓储。缺少 API 密钥／网络时，用已可用的网页工具补查，记录实际失败；不强迫用户配齐每个可选源。不使用伪造邮箱或 API Key。

初始时间、数量、类型遵循用户请求；默认上限 20 篇而非必须凑满。已有论文清单不重新扩展主题。记录真实题名、摘要来源、作者、年份、正式发表依据和 DOI/标识符，模型概述明确标记。

同 DOI 结合题名/作者核对后去重；相似题名、预印本和正式版不能未经核实混成一项。缺 DOI 不排除相关论文，但可能受直接获取工具能力限制，需单列待处理。

通过筛选后，将实际标识符和来源证据交给 `SKILL.md` 的 Zotero 原生获取阶段。原 discovery.py 的 selected_input.json / resolved_input.json 是辅助中间结果，不要求后接本地下载器；不会因为输出了 URL 就声称拿到全文。

宿主有 Python 时可选择内部运行以下命令；这不是需要交给用户的日常操作清单：

```text
python scripts/discovery.py search --plan templates/search.generic.example.json --out runs/<task>/search
```

无 Python 仍可用网页搜索和真实 MCP 完成默认路线。不会为了调用 Zotero 而安装新的上传器或保存官网 API 密钥。
