#!/usr/bin/env python3
"""Validate top-level Skill install boundaries and catalog references."""

from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog"
SKIP_DIRS = {".git", "catalog", "scripts", "__MACOSX"}


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}
    result: dict[str, str] = {}
    for line in text.split("\n")[1:]:
        if line == "---":
            break
        match = re.match(r"^\s*([A-Za-z0-9_-]+):\s*(.*)$", line)
        if match and match.group(2).strip():
            result[match.group(1)] = match.group(2).strip().strip('"').strip("'")
    return result


def main() -> int:
    errors: list[str] = []
    top_level_skills = [
        path
        for path in ROOT.iterdir()
        if path.is_dir() and path.name not in SKIP_DIRS and (path / "SKILL.md").is_file()
    ]

    nested_skill_files = list(CATALOG.rglob("SKILL.md"))
    if nested_skill_files:
        errors.append("catalog/ 不能包含 SKILL.md")

    cards = sorted(CATALOG.glob("pages/**/*.md"))
    ids: dict[str, Path] = {}
    for card in cards:
        data = frontmatter(card)
        if not data.get("id"):
            continue
        identifier = data["id"]
        if identifier in ids:
            errors.append(f"重复 ID {identifier}: {ids[identifier]} 与 {card}")
        ids[identifier] = card
        if data.get("kind") == "skill":
            local_path = data.get("local_path", "").rstrip("/")
            entrypoint = data.get("entrypoint", "")
            if not local_path or not (ROOT / local_path / "SKILL.md").is_file():
                errors.append(f"Skill 卡片缺少有效 local_path: {card}")
            if not entrypoint or not (ROOT / entrypoint).is_file():
                errors.append(f"Skill 卡片缺少有效 entrypoint: {card}")
        if data.get("kind") == "repository" and not data.get("repo_url"):
            errors.append(f"仓库卡片缺少 repo_url: {card}")
        if data.get("kind") == "connector":
            for field in ("protocol", "endpoint_type", "permission_boundary"):
                if not data.get(field):
                    errors.append(f"连接器卡片缺少 {field}: {card}")

    expected_cards = {path.name for path in top_level_skills}
    actual_cards = {path.stem for path in CATALOG.glob("pages/skills/*.md")}
    missing = expected_cards - actual_cards
    if missing:
        errors.append("缺少本地 Skill 卡片: " + ", ".join(sorted(missing)))

    for generated in ("all.md", "skills.md", "repos.md", "connectors.md"):
        if not (CATALOG / "generated" / generated).is_file():
            errors.append(f"缺少生成索引: catalog/generated/{generated}")

    if errors:
        print("catalog validation failed")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"catalog validation passed: {len(top_level_skills)} top-level skills, {len(ids)} cards")
    return 0


if __name__ == "__main__":
    sys.exit(main())
