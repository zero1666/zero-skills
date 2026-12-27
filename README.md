# zero-skills

个人 Skill 记录仓库。

## 仓库结构

- 顶层目录是可直接导入的本地 Skill。每个 Skill 的入口是该目录下的 `SKILL.md`。
- [`catalog/`](catalog/README.md) 是面向人和 LLM 的能力 Wiki，记录用途、来源、依赖、连接器和验证状态。
- [`catalog/generated/`](catalog/generated/all.md) 是由脚本生成的索引，不手工编辑。
- [`scripts/`](scripts/) 保存目录构建和校验脚本。

本地 Skill 必须保持在仓库顶层。`catalog/` 和 `scripts/` 不包含 `SKILL.md`，不会成为可安装 Skill。

## 从哪里开始

- [能力 Wiki 总入口](catalog/README.md)
- [本地 Skill 索引](catalog/generated/skills.md)
- [外部 Git 仓库索引](catalog/generated/repos.md)
- [连接器和外部服务索引](catalog/generated/connectors.md)
- [按任务查找](catalog/pages/workflows/README.md)

## 维护

新增或更新本地 Skill 后运行：

```bash
python3 scripts/build_catalog.py
python3 scripts/validate_catalog.py
```

卡片会保留“已收录”和“已验证”的差异。未经过实际运行的能力不能标为运行验证通过。连接器卡片只记录协议、能力和权限边界，不保存 Token、Cookie 或密码。
