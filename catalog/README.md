# zero-skills 能力 Wiki

这里记录本仓库的本地 Skill、外部 Git 仓库、插件、MCP 连接器和可复用工作流。

## 使用方式

先按任务寻找能力，再打开对应卡片，最后回到实际运行文件。卡片只做导航、溯源和验证状态说明，不复制完整的 Skill 执行规则。

- [按任务查找](pages/workflows/README.md)
- [本地 Skill](generated/skills.md)
- [外部 Git 仓库](generated/repos.md)
- [连接器和外部服务](generated/connectors.md)
- [全部对象](generated/all.md)
- [卡片字段规范](schema.md)

## 对象状态

生命周期和验证级别分开记录。

| 字段 | 可用值 |
| --- | --- |
| `status` | `candidate`、`cataloged`、`installed`、`active`、`deprecated`、`archived` |
| `verification` | `unknown`、`metadata_checked`、`static_checked`、`runtime_checked`、`case_verified` |

`cataloged` 表示已经登记，不能推导出连接可用或任务成功。实际能力以卡片中的证据和目标 Skill 当前文件为准。

## 生成和校验

```bash
python3 scripts/build_catalog.py
python3 scripts/validate_catalog.py
```

`generated/` 中的文件由脚本重建，不能手工维护。
