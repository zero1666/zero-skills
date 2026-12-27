#!/usr/bin/env python3
"""Build the Markdown catalog for top-level local Skills and external cards."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog"
SKILLS_DIR = CATALOG / "pages" / "skills"
GENERATED_DIR = CATALOG / "generated"
SKIP_DIRS = {".git", "catalog", "scripts", "__MACOSX"}


def parse_frontmatter(path: Path) -> dict[str, str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    result: dict[str, str] = {}
    index = 1
    while index < len(lines):
        line = lines[index]
        if line.strip() == "---":
            break
        match = re.match(r"^\s*([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not match:
            index += 1
            continue
        key, value = match.groups()
        value = value.strip()
        if value in {">", "|"}:
            parts: list[str] = []
            index += 1
            while index < len(lines):
                nested = lines[index]
                if nested and not nested.startswith((" ", "\t")):
                    break
                if nested.strip():
                    parts.append(nested.strip())
                index += 1
            result[key] = " ".join(parts)
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if value:
            result[key] = value
        index += 1
    return result


def yaml_quote(value: str) -> str:
    return json.dumps(value.replace("\n", " "), ensure_ascii=False)


def local_skill_dirs() -> list[Path]:
    return sorted(
        path
        for path in ROOT.iterdir()
        if path.is_dir() and path.name not in SKIP_DIRS and (path / "SKILL.md").is_file()
    )


def card_for_skill(skill_dir: Path) -> tuple[dict[str, str], str]:
    source = parse_frontmatter(skill_dir / "SKILL.md")
    name = source.get("name", skill_dir.name)
    description = source.get("description", "")
    source_url = source.get("source", "") or source.get("homepage", "")
    version = source.get("version", "")
    identifier = f"skill.{skill_dir.name}"
    metadata = {
        "id": identifier,
        "kind": "skill",
        "name": name,
        "status": "cataloged",
        "verification": "metadata_checked",
        "local_path": f"{skill_dir.name}/",
        "entrypoint": f"{skill_dir.name}/SKILL.md",
        "source_type": "git_backed" if source_url else "local",
        "source_url": source_url,
        "version": version,
        "summary": description or f"顶层 Skill：{name}",
        "last_cataloged": date.today().isoformat(),
    }
    body = f"""---
id: {yaml_quote(identifier)}
kind: skill
name: {yaml_quote(name)}
status: cataloged
verification: metadata_checked
local_path: {yaml_quote(metadata['local_path'])}
entrypoint: {yaml_quote(metadata['entrypoint'])}
source_type: {yaml_quote(metadata['source_type'])}
source_url: {yaml_quote(source_url)}
version: {yaml_quote(version)}
summary: {yaml_quote(metadata['summary'])}
last_verified: unknown
last_cataloged: {metadata['last_cataloged']}
---

# {name}

{metadata['summary']}

## 运行入口

[打开 SKILL.md](../../../{metadata['entrypoint']})

## 目录说明

本卡片由 `scripts/build_catalog.py` 根据顶层 `SKILL.md` 的元数据生成。执行规则、脚本、参考资料和测试以顶层 Skill 目录为准。

## 验证状态

当前状态是 `metadata_checked`。本次目录构建检查了入口文件和元数据，没有把收录声明为运行验证通过。
"""
    return metadata, body


def write_if_changed(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding="utf-8") != content:
        path.write_text(content, encoding="utf-8")


def read_catalog_cards() -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    for path in sorted(CATALOG.glob("pages/**/*.md")):
        if "workflows" in path.parts:
            continue
        frontmatter = parse_frontmatter(path)
        if frontmatter.get("id"):
            frontmatter["card_path"] = str(path.relative_to(CATALOG))
            records.append(frontmatter)
    return records


def render_index(title: str, records: list[dict[str, str]]) -> str:
    lines = [f"# {title}", "", "本页由 `scripts/build_catalog.py` 生成。", ""]
    if not records:
        lines.append("暂无登记对象。")
        return "\n".join(lines) + "\n"
    lines.extend(["| ID | 名称 | 状态 | 验证 | 摘要 |", "| --- | --- | --- | --- | --- |"])
    for record in sorted(records, key=lambda item: item.get("id", "")):
        card = "../" + record["card_path"]
        summary = record.get("summary", "").replace("|", "\\|")
        if len(summary) > 180:
            summary = summary[:177].rstrip() + "..."
        lines.append(
            f"| [{record.get('id', '')}]({card}) | {record.get('name', '')} | "
            f"{record.get('status', '')} | {record.get('verification', '')} | {summary} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    skill_count = 0
    for skill_dir in local_skill_dirs():
        _, body = card_for_skill(skill_dir)
        write_if_changed(SKILLS_DIR / f"{skill_dir.name}.md", body)
        skill_count += 1

    records = read_catalog_cards()
    write_if_changed(GENERATED_DIR / "all.md", render_index("全部能力对象", records))
    write_if_changed(
        GENERATED_DIR / "skills.md",
        render_index("本地 Skill 索引", [record for record in records if record.get("kind") == "skill"]),
    )
    write_if_changed(
        GENERATED_DIR / "repos.md",
        render_index("外部 Git 仓库索引", [record for record in records if record.get("kind") == "repository"]),
    )
    write_if_changed(
        GENERATED_DIR / "connectors.md",
        render_index(
            "连接器和外部服务索引",
            [record for record in records if record.get("kind") in {"connector", "service"}],
        ),
    )
    print(f"built {skill_count} local skill cards and {len(records)} catalog records")


if __name__ == "__main__":
    main()
