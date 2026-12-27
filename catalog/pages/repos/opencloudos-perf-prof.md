---
id: repo.opencloudos-perf-prof
kind: repository
name: OpenCloudOS perf-prof
summary: Linux 系统级性能分析工具，提供 perf-prof Skill 的上游来源
status: cataloged
verification: metadata_checked
repo_url: https://github.com/OpenCloudOS/perf-prof.git
provides: skill.perf-prof
install_method: git clone
verified_ref: unknown
last_verified: unknown
evidence: perf-prof/SKILL.md:5,23-31
---

# OpenCloudOS perf-prof

Linux 系统级性能分析工具，`perf-prof` Skill 负责说明使用流程和问题定位方法。

## 关系

- 提供 [perf-prof Skill](../skills/perf-prof.md)
- 参考工具包括 Brendan Gregg 的 FlameGraph

## 核验边界

本卡片记录仓库来源和 Skill 中的安装说明。目标机器是否安装、依赖是否满足以及实际分析是否成功，需要单独核验。
