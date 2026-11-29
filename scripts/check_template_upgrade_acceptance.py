#!/usr/bin/env python3
"""Read-only preflight for the P5.4c disposable-project acceptance.

This command never writes to the supplied repositories. It verifies Git roots,
clean worktrees, immutable HEADs, shared template ancestry, and manifest versions.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def run_git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ValueError(f"git {' '.join(args)} failed in {root}: {detail}")
    return result.stdout.strip()


def inspect_repo(path: Path, label: str) -> dict:
    root = path.expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"{label} is not a directory: {root}")
    top = Path(run_git(root, "rev-parse", "--show-toplevel")).resolve(strict=True)
    if top != root:
        raise ValueError(f"{label} must be the Git repository root: {root}")
    head = run_git(root, "rev-parse", "--verify", "HEAD")
    branch = run_git(root, "branch", "--show-current")
    dirty = run_git(root, "status", "--porcelain", "--untracked-files=all")
    if dirty:
        raise ValueError(f"{label} worktree is dirty; no stash/reset/clean will be attempted")
    manifest_path = root / "template-manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError(f"{label} is missing a regular template-manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    template = manifest.get("template")
    if not isinstance(template, dict) or not template.get("id") or not template.get("version"):
        raise ValueError(f"{label} template manifest has no template ID/version")
    return {
        "path": str(root),
        "head": head,
        "branch": branch or None,
        "clean": True,
        "template_id": template["id"],
        "template_version": template["version"],
    }


def preflight(base_path: Path, target_path: Path, project_path: Path) -> dict:
    base = inspect_repo(base_path, "base template")
    target = inspect_repo(target_path, "target template")
    project = inspect_repo(project_path, "generated project")

    roots = [Path(item["path"]) for item in (base, target, project)]
    for index, left in enumerate(roots):
        for right in roots[index + 1:]:
            if left == right or left in right.parents or right in left.parents:
                raise ValueError("base template, target template, and project must be separate, non-nested repositories")

    if base["template_id"] != target["template_id"] or base["template_id"] != project["template_id"]:
        raise ValueError("template IDs do not match across base, target, and project")
    if project["template_version"] != base["template_version"]:
        raise ValueError("generated project template version does not match base template version")
    if target["template_version"] == base["template_version"]:
        raise ValueError("target template version must differ from base template version")

    ancestry = subprocess.run(
        ["git", "-C", str(target_path.resolve()), "merge-base", "--is-ancestor", base["head"], target["head"]],
        check=False,
        capture_output=True,
    )
    if ancestry.returncode != 0:
        raise ValueError("base template HEAD must be an ancestor of target template HEAD")

    return {
        "result": "ready",
        "read_only": True,
        "repositories": {"base": base, "target": target, "project": project},
        "checks": {
            "separate_repositories": True,
            "all_worktrees_clean": True,
            "matching_template_id": True,
            "project_matches_base_version": True,
            "target_version_differs": True,
            "base_is_ancestor_of_target": True,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-template", type=Path, required=True)
    parser.add_argument("--target-template", type=Path, required=True)
    parser.add_argument("--project", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(preflight(args.base_template, args.target_template, args.project), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"P5.4c preflight: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
