# Wiki 卡片字段规范

每个对象是一张 Markdown 卡片。YAML Frontmatter 是检索和生成索引使用的结构化字段，正文用于补充人可读说明。

## 通用字段

| 字段 | 含义 |
| --- | --- |
| `id` | 全库唯一标识，例如 `skill.perf-prof`、`repo.zotero-mcp` |
| `kind` | `skill`、`repository`、`connector`、`workflow`、`service` |
| `name` | 展示名称 |
| `status` | 生命周期状态 |
| `verification` | 验证级别 |
| `summary` | 一句话用途 |
| `related` | 相关对象 ID |
| `evidence` | 证据文件、章节、URL 或行号 |
| `last_verified` | 最近核验日期。未知时保留 `unknown` |

## 本地 Skill 字段

| 字段 | 含义 |
| --- | --- |
| `local_path` | 顶层 Skill 目录 |
| `entrypoint` | `SKILL.md` 路径 |
| `source_type` | `local` 或 `git_backed` |
| `source_url` | 已知的上游地址 |
| `version` | Skill 自身声明的版本 |
| `triggers` | 触发词或触发条件 |
| `requires` | 运行依赖 |

## 外部仓库字段

| 字段 | 含义 |
| --- | --- |
| `repo_url` | Git 仓库地址 |
| `provides` | 提供的 Skill、工具或运行时 |
| `install_method` | clone、ZIP、包管理器或其他方式 |
| `verified_ref` | 已核验的 tag 或 commit。未知时留空 |

## 连接器字段

| 字段 | 含义 |
| --- | --- |
| `protocol` | MCP、HTTP、STDIO 或其他协议 |
| `endpoint_type` | loopback、remote、stdio 或插件托管 |
| `capabilities` | 已知工具或能力 |
| `permission_boundary` | 读写范围、审批边界和安全限制 |
| `credential_location` | 凭据保存位置的描述，不写凭据值 |

## 维护规则

- `SKILL.md` 是运行规则的来源，Wiki 卡片是发现和溯源入口。
- 外部仓库只登记，不复制源码，也不使用 Git submodule 代替卡片。
- 未实测的连接器使用 `metadata_checked` 或 `unknown`。
- 不为未知核验日期填造日期。
- 关系字段使用 `provides`、`requires`、`uses`、`alternative_to`、`supersedes`、`conflicts_with` 等明确语义。
