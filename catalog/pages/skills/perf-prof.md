---
id: "skill.perf-prof"
kind: skill
name: "perf-prof"
status: cataloged
verification: metadata_checked
local_path: "perf-prof/"
entrypoint: "perf-prof/SKILL.md"
source_type: "git_backed"
source_url: "https://github.com/OpenCloudOS/perf-prof.git"
version: "0.1"
summary: "使用perf-prof进行Linux系统问题分析。perf-prof是基于perf_event的系统级分析工具，事件在内存中实时处理，可长期运行。触发场景：(1) CPU使用率高、热点分析 (2) 进程状态异常(D/S状态多) (3) 延迟抖动、响应慢 (4) 内存泄露或增长异常 (5) 块设备IO慢 (6) 虚拟机性能问题 (7) 事件聚合统计 (8) 自定义脚本分析。核心分析器：profile(CPU采样)、task-state(进程状态)、multi-trace(延迟分析)、kmemleak(内存泄露)、blktrace(IO延迟)、top/sql(聚合统计)、kvm-exit(虚拟化退出)、rundelay(调度延迟)、syscalls(系统调用耗时)、python(自定义脚本分析)。适用于：性能问题定位、内核/应用开发调试、学习理解Linux内核机制（调度、内存、IO、中断等）。"
last_verified: unknown
last_cataloged: 2026-12-27
---

# perf-prof

使用perf-prof进行Linux系统问题分析。perf-prof是基于perf_event的系统级分析工具，事件在内存中实时处理，可长期运行。触发场景：(1) CPU使用率高、热点分析 (2) 进程状态异常(D/S状态多) (3) 延迟抖动、响应慢 (4) 内存泄露或增长异常 (5) 块设备IO慢 (6) 虚拟机性能问题 (7) 事件聚合统计 (8) 自定义脚本分析。核心分析器：profile(CPU采样)、task-state(进程状态)、multi-trace(延迟分析)、kmemleak(内存泄露)、blktrace(IO延迟)、top/sql(聚合统计)、kvm-exit(虚拟化退出)、rundelay(调度延迟)、syscalls(系统调用耗时)、python(自定义脚本分析)。适用于：性能问题定位、内核/应用开发调试、学习理解Linux内核机制（调度、内存、IO、中断等）。

## 运行入口

[打开 SKILL.md](../../../perf-prof/SKILL.md)

## 目录说明

本卡片由 `scripts/build_catalog.py` 根据顶层 `SKILL.md` 的元数据生成。执行规则、脚本、参考资料和测试以顶层 Skill 目录为准。

## 验证状态

当前状态是 `metadata_checked`。本次目录构建检查了入口文件和元数据，没有把收录声明为运行验证通过。
