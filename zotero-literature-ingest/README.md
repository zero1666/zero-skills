# Zotero Literature Ingest v1.7.0

注册名：`zotero-literature-ingest`。入口：[SKILL.md](SKILL.md)。

保留1.5的全库查重、原父条目补附件和保存后核验，参考daily-paper-zotero 1.9.0增加自动多渠道下载兜底：原生获取 → OpenAlex/Unpaywall/PMC等真实全文来源 → 必要时本地下载、核验并自动导入原条目。没有复制每日精选篇数或简读限制。

每篇跨路线最多3次获取操作；中断文件经ETag和哈希校验续传，拒绝HTML伪PDF，记录页数和SHA-256。下载脚本不会直接写Zotero，由执行Skill的AI调用实时可用导入工具并独立回读。缺工具只报告本地文件就绪。

依赖见requirements.txt。此ZIP不包含或安装MCP插件，不改变域名白名单；实际工具及路径权限需要运行时核实。本次仅生成发布包，未替换已安装Skill。

[使用手册](使用手册.md) · [HTML手册](使用手册.html) · [自动兜底规则](references/local-fallback.md) · [验证记录](TEST_REPORT.md)
