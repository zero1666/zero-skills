#!/usr/bin/env python3
"""Register the packaged skill without copying or rewriting its instructions."""
import argparse
import os
from pathlib import Path


def install(destination):
    source = Path(__file__).resolve().parents[1] / "skills/model-overview"
    if not (source / "SKILL.md").is_file():
        raise ValueError(f"Missing packaged skill: {source}")
    destination = destination.expanduser().absolute()
    if destination.is_symlink() or destination.exists():
        if destination.resolve() == source:
            return destination
        raise ValueError(f"Existing skill preserved: {destination}. Choose another --skills-dir.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.symlink_to(source, target_is_directory=True)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("claude-internal", "claude", "codex"), default="claude-internal")
    parser.add_argument("--skills-dir", type=Path, help="Override the target application's skill directory")
    args = parser.parse_args()
    roots = {
        "claude-internal": Path.home() / ".claude-internal",
        "claude": Path(os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude"))),
        "codex": Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))),
    }
    directory = args.skills_dir if args.skills_dir is not None else roots[args.target] / "skills"
    try:
        target = install(directory / "model-overview")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Installed: {target} -> {target.resolve()}")
    print("Keep the tool directory in place. Start a new AI session if its skill list is already loaded.")


if __name__ == "__main__":
    main()
