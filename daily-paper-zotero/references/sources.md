# 来源与近三天窗口

默认recent/3/北京时区（Asia/Shanghai）：今天及前两个本地日历日，截至本次检索时刻，不是滚动72小时。显式today只取当天；旧活动任务按原策略恢复。修改窗口不改变profile、历史或目标库。首次看三天，以后仍看三天并排除历史，不保证全量覆盖。

精确时间换算为配置时区；只有日期的记录按来源标示日期检查，保留day精度，不补造UTC时间。只有年/月不能证明在窗口内。arXiv取published首次提交/处理时间，不取updated或公告日；Crossref取最早可确认online/print发表日，不取created/indexed/deposited；Europe PMC取firstPublicationDate；OpenAlex取publication_date，但须与出版方/Crossref核对首次发表日。先合并同标识记录，保留更早发表日期，再过滤窗口。旧稿修订或重新索引不算新文。

## Crossref查询

使用query.title和少量明确主题短语，避免把宽泛的audio、recognition、classification分别当高相关证明。音频方向的旧查询audio recognition classification自动映射为audio classification、sound event detection、acoustic scene classification；其他主题保持用户原短语。query.title是相关性检索，不保证完整短语精确匹配。

每个短语分别查journal-article和proceedings-article，from-pub-date至until-pub-date覆盖三个日期，之后本地按实际最早发表日过滤。所有源共享候选预算，默认60条；四源启用时每源15条，Crossref在短语和两种类型之间继续分配。重复记录按DOI/PMID合并，不用重复抓取填满额度。少样本、跨域泛化是偏好，不是必须同时包含的硬过滤条件。

## OpenAlex查询

初始候选检索使用 `/works?search=<短语>&filter=from_publication_date:<起始日>,to_publication_date:<结束日>,type:article|preprint&per_page=<该短语预算>`。OpenAlex索引结果不是出版状态证明；解析日期、DOI/PMID、题目、倒排摘要、开放获取地址和来源，保留可见来源标记后与其它源合并。没有摘要的记录仍需另补摘要才可初筛。OpenAlex API失败记为partial/failed，不把失败说成无论文。

候选提供lexical_relevance及合并后的lexical_relevance_signals：query、title_matches、abstract_matches。宿主参考这些字面信号检查标题/摘要是否直接相关；它们不是自动质量评分，不会把关键词匹配直接标成入选。

Crossref/Europe PMC/OpenAlex暂时性HTTP 429/502/503/504及连接/超时错误最多请求2次，保持TLS证书验证；不降低安全设置。每次请求保存状态、错误、解析数量和attempts。arXiv使用原有最多3次HTTP重试；其请求日志attempts只表示下载回调次数，不是底层重试次数。来源中任一请求失败即反映为partial/failed，不隐藏为整体成功。

## 核验边界

Crossref注册类型、Europe PMC收录和OpenAlex `type=article`均不是同行评审证明。arXiv为预印本，默认exclude；用户已授权allow则保留并明确标注。身份、发表状态、版本和更正/撤回通知仍由宿主核对实际官方页面。来源有索引延迟；检索成功与PDF可取得是两项独立检查。

官方接口参考：[arXiv API](https://info.arxiv.org/help/api/user-manual.html)、[Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)、[Europe PMC API](https://europepmc.org/RestfulWebService)、[OpenAlex API](https://help.openalex.org/api/)。本版实际验证范围见PACKAGE_MANIFEST.json，不用链接存在替代访问/下载验收。


