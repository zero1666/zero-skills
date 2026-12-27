# 自动下载与导入兜底（v1.7.0）

由执行Skill的AI完成以下步骤，不让用户手动下载或填写中间文件。保留原生路线优先；用户明确限定原生时不开启兜底。此模块只下载文件，Zotero写入必须由宿主真实调用已发现的工具完成。

## 路线与来源

1. 查全库并复用正确父条目，先检查已有附件与未结束任务。已有全文无需下载。
2. 新论文优先原生标识符获取；已有条目用明确支持补附件的接口。工具不可用或来源不受支持时跳过，不浪费下载机会。
3. 用 `discovery.py resolve` 汇总 OpenAlex、Unpaywall（配置可用时）、PMC，按需启用Semantic Scholar；出版社/会议/机构库页面可提供真实PDF链接。按正式版、作者接受稿排序，默认不取预印本和补充材料。聚合网站只是地址线索，实际来源、许可和版本仍需核对。
4. 受支持的URL优先交给Zotero补附件；无合适服务器端能力或明确失败后，用下列脚本自动下载到本次任务目录。出版社/CDN跳转必须逐跳验证；不猜URL、不改写域名、不绕过验证。
5. 本地校验通过后，AI阅读首页题名/作者/DOI、正文和结尾，核对版本；然后自动调用真实本地文件导入能力，挂到原父条目。最后独立回读附件与分类。

## 一份账本、每篇最多三次获取操作

本次任务所有路线共用一个 `acquisition.json`，恢复时继续使用，不新建账本重置预算。每篇原生获取、URL补附件、本地GET合计最多3次；元数据查询、回读、附件文件导入不属于再次网络获取。插件内部不可见HTTP重试数量必须标未知，这不是底层所有HTTP请求最多三次的保证。

原生/URL调用前，AI先运行 `pdf_download.py reserve --ledger <账本> --doi <DOI> --route zotero_native或zotero_url --request <实际工具名或PDF地址>`，取得attempt编号，再调用工具。结束后运行 `complete --ledger <账本> --doi <DOI> --attempt <编号> --outcome <结果> --evidence <真实响应摘要>`。无附件且确认结束记failed，已取得附件记success，未决记unknown。账本不含凭据。工具名不能替代URL主机信息；若原生响应指出被拒绝的来源，宿主同时在候选筛选中禁用该主机。

pending/unknown会阻止下一次获取，必须先查原任务和附件，不能推断超时即失败。单个外部调用明确失败后至多重试一次，且仍受总计3次上限约束。401/403/429停止该主机在本任务中的请求，记录Retry-After；可在余量内转到独立合法OA来源。验证码HTML也停止该源，不反复刷新。预算不足时保留待全文。

## 脚本用法（AI执行）

本地下载依赖 `requirements.txt` 中的requests和pypdf；AI先检查依赖再下载，不把环境缺失误算成论文失败。不修改用户已有代理；沿用api_network的显式代理/系统代理和证书设置，不关闭TLS校验。

```text
python scripts/fulltext_locations.py --doi <核实DOI> --out <候选.json>
python scripts/pdf_download.py auto --doi <核实DOI> --locations <候选.json或resolve的resolved_input.json> --ledger <账本.json> --output <任务目录/论文.pdf>
```

auto自动依次尝试已确认开放访问且标明publishedVersion/acceptedVersion的候选，遇到成功、身份待核或预算耗尽就停止。同一URL不会被auto反复请求。未知版本、出版社解析得到的未确认访问候选由AI先核实；确认后可用 `fetch --doi <DOI> --url <真实PDF地址> --ledger <同一账本> --output <文件>` 执行单次下载。缺DOI时本脚本不适用，使用明确支持其它标识符的工具，否则保留待处理。

下载不隐藏重定向和重试；每次GET有时间与80MB大小上限。中断文件保留为.pdf.part，只有相同URL、DOI、强ETag及片段SHA-256一致才能续传；服务器的206范围/总长必须一致，200则从头写。若要续传，由AI用fetch在剩余预算内执行一次。不能盲目拼接不同来源或版本。

文件检查PDF签名、EOF、可解析性、页数、正文提取与前两页DOI，并计算SHA-256。HTML验证页不会被当PDF成功。文本不全或DOI未匹配记identity_pending，保留临时文件供AI读页/OCR核验，不能自动报完整正文。脚本success仅代表本地技术检查通过，仍需人工智能阅读核对题名/作者/版本；DOI可能出现在参考文献中，不能单凭命中认定论文身份。

## 自动导入与回读

从实时schema核实导入工具支持：真实本地文件、明确父条目key、目标libraryID、存储副本模式。不得臆造write_item.import参数或默认它能附加到已有条目；仅能创建新父条目的导入模式不得用来绕过全库查重。远程下载路径必须对Zotero服务可读，不能把容器路径冒充Windows路径。

导入前重新读取父条目DOI和附件；若前次延迟下载已完成则复用，不重复附加。若尚无父条目，仅在已查全库且工具明确支持时创建一次正确书目，然后保存key。按当前任务收集授权调用导入，不重复要求逐篇确认。导入超时先回查，不能重新下载/创建来试错。

导入后核实真实attachmentKey、parentItem、存储型PDF、实际文件可读、目标分类成员关系。能读取存储文件字节时比对本地SHA-256；仅有缓存内容时不能声明哈希一致。缺导入工具或路径不可达则交付local_pdf_ready；附件已存但身份未核记verification_pending；全部满足才complete。本地文件和下载日志保留，不自动删除失败附件、不修改同步设置。
