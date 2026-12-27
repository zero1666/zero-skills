# 多来源适配：发现、能力匹配、补附件

默认优先由Zotero获取并保存，必要时自动本地下载并导入。发现辅助脚本只返回候选URL；新增pdf_download.py负责文件下载与技术校验，宿主AI负责真实MCP导入和论文版本核验。不要搬入每日精选的候选/篇数配额或简读要求。

## 发现

1. 原生获取后无PDF，或已有正确条目缺PDF时，复用原父条目 key。先查本次已保存的候选地址，避免重复元数据请求。
2. 可用Python时由AI执行 `discovery.py resolve --input <实际selected_input.json> --out <新输出目录>`。CLI默认包含 PMC（可用 `--no-pmc` 关闭）、OpenAlex和配置可用的Unpaywall；Semantic Scholar按需要启用。旧Python函数默认保持兼容，调用者须传 `use_pmc=True`。不让用户手填中间文件；无Python时按同一逻辑用宿主联网工具发现。
3. 单篇DOI不必先制作检索文件：`fulltext_locations.py --doi <DOI> --out <新结果.json>`。它查询Europe PMC的DOI→PMCID、PMC云实际目录和逐版本JSON元数据。保留全部合格版本并按已知版本类型排序；不以数字版本最大为正式版。拒绝DOI/PMCID冲突、撤稿记录和不在实际目录中的PDF。部分失败和目录截断明确报告。
4. 宿主从已核实的出版社文章页取得HTML后，可执行 `fulltext_locations.py --doi <DOI> --html <本次页面.html> --page-url <实际页面URL> --out <新结果.json>`，解析 citation_pdf_url 和 Download PDF 按钮。接受同主机实际链接，不拼接文件名；页面DOI冲突拒绝。跨主机CDN地址由宿主另核实官方跳转，不能因此判定无全文。页面候选的访问权限仍须核验。
5. 真实首次发表日期优先用Crossref online/print记录的较早日期；保留来源冲突。只有年/月的记录不能自动通过精确日窗口。手动修订日期仍需解释其它来源的早期日期，禁止静默抹去证据。

## 能力匹配

从本次实时工具schema及明确能力说明读取：能否给已有条目补附件、标识符要求、支持的主机、任务状态查询、附件回读方式。缺说明时标记未确认，不从工具名推断任意URL可用。

可给 `fulltext_locations.py` 重复传 `--supported-host <核实的域名>`，脚本会分别列出 supported/unsupported；参数仅用于匹配，不授予插件权限。未提供时 capability=not_checked。若本次工具仍只支持CVF/ECVA，PMC地址应列为unsupported_pdf_host，而非“无开放全文”。不要调用明显不支持的URL来消耗下载机会，不改域名伪装。

工具支持时，将身份与版本已核实的候选交给真实服务器端补附件接口。找到合法PDF但服务器端工具不支持时，自动进入 [本地下载与导入兜底](local-fallback.md)，沿用原父条目；不扩展插件白名单。缺导入能力则只交付local_pdf_ready，不承诺所有网站都可获取。

## 恢复与证据

宿主在当前任务目录维护逐篇获取记录：DOI/其它标识、libraryID、父条目key、候选来源URL/版本、工具名、尝试时间、返回jobID/附件key、HTTP状态（若可见）、错误分类和回读结果。不存凭据。使用同一任务记录恢复，不靠重新创建父条目重试。

保留超时先回查、单个外部调用明确失败后最多再试一次规则；原生、URL、本地路线共用每篇最多3次获取操作的账本，优先换合法来源。元数据发现次数与实际附件调用次数分开；插件内部若有不可见重试，标记unknown，不能宣称底层HTTP次数已被精确限制。401/403/429尊重访问限制和服务端等待要求，不继续密集请求；超时或TLS错误不能直接推断IP风控。未知状态先查任务和附件，不重发创建。

增加local_pdf_ready（本地已有、尚未入库），并分别报告 location_found、unsupported_pdf_host、download_failed、pdf_saved_unverified、verification_pending、complete。只有实际存储附件可读、身份版本正确且分类回读通过才 complete；API元数据中的MD5不是本地PDF已计算的哈希。

官方依据：https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/ 、 https://europepmc.org/RestfulWebService 。
