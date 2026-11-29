#!/usr/bin/env python3
"""Create a read-only three-way template upgrade plan."""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import sys
from pathlib import Path

import template_identity
from init_project import EXCLUDED_DIRS
from validate_template_manifest import validate_manifest

SOURCE_PACKAGE = "cn/orzmc/template"

def version_tuple(value: str) -> tuple[int, int, int]:
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", value)
    if not match:
        raise ValueError(f"unsupported template version: {value}")
    return tuple(int(part) for part in match.groups())

def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))

def expand_managed(root: Path, patterns: list[str]) -> set[str]:
    """Expand managed globs to files, ignoring build/cache artefacts.

    Managed patterns such as ``scripts/**`` also match bytecode caches and build
    output that happen to exist in a checkout (running the initializer from the
    base snapshot creates ``scripts/__pycache__``). Those artefacts are not
    template content: they must never be planned, staged, or pushed. The
    exclusion list is shared with the initializer so both agree on what is
    template content.
    """
    result: set[str] = set()
    for pattern in patterns:
        for path in root.glob(pattern):
            if not path.is_file() or path.is_symlink():
                continue
            relative = path.relative_to(root)
            if any(part in EXCLUDED_DIRS for part in relative.parts):
                continue
            result.add(relative.as_posix())
    return result


def require_regular_manifest(root: Path, label: str) -> Path:
    """Reject a symlinked manifest: resolving it would retarget the whole root."""
    path = root / "template-manifest.json"
    if path.is_symlink():
        raise ValueError(f"{label} template-manifest.json must be a regular file, not a symlink")
    if not path.is_file():
        raise ValueError(f"{label} is missing template-manifest.json")
    return path

def map_to_project_path(source_path: str, package_path: str) -> str:
    return source_path.replace(SOURCE_PACKAGE, package_path)

def protected_path(path: str, patterns: list[str]) -> bool:
    for pattern in patterns:
        if fnmatch.fnmatchcase(path, pattern):
            return True
        if pattern.startswith("**/") and fnmatch.fnmatchcase(path, pattern[3:]):
            return True
    return False

def normalize_project_bytes(content: bytes, project_info: dict, project_path: str) -> bytes:
    """Return project text in template identity terms.

    The undo table is shared with the initializer (``scripts/template_identity.py``)
    so that untouched managed files keep comparing equal to their base copy.
    """
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        return content
    return template_identity.restore(text, project_info).encode("utf-8")

def digest(path: Path, project_info: dict | None = None, project_path: str = "") -> str | None:
    if not path.is_file() or path.is_symlink():
        return None
    content = path.read_bytes()
    if project_info is not None:
        content = normalize_project_bytes(content, project_info, project_path)
    return hashlib.sha256(content).hexdigest()

def classify(base_hash: str | None, target_hash: str | None, project_hash: str | None) -> str:
    if base_hash is None and target_hash is None:
        return "unchanged"
    if base_hash is None:
        if project_hash is None:
            return "add"
        if project_hash == target_hash:
            return "already_current"
        return "conflict"
    if target_hash is None:
        if project_hash is None:
            return "already_absent"
        if project_hash == base_hash:
            return "delete_candidate"
        return "conflict"
    if base_hash == target_hash:
        if project_hash is None:
            return "user_deleted"
        if project_hash == target_hash:
            return "unchanged"
        return "user_modified"
    if project_hash == target_hash:
        return "already_current"
    if project_hash == base_hash:
        return "update"
    if project_hash is None:
        return "conflict"
    return "conflict"

def build_plan(base_root: Path, target_root: Path, project_root: Path) -> dict:
    base_manifest_path = require_regular_manifest(base_root, "base template")
    target_manifest_path = require_regular_manifest(target_root, "target template")
    project_manifest_path = require_regular_manifest(project_root, "generated project")
    base_manifest = validate_manifest(base_manifest_path)
    target_manifest = validate_manifest(target_manifest_path)
    project_manifest = validate_manifest(project_manifest_path)
    project_info = load_json(project_root / "project-info.json")

    base_template = base_manifest["template"]
    target_template = target_manifest["template"]
    project_template = project_manifest["template"]
    if not (base_template["id"] == target_template["id"] == project_template["id"]):
        raise ValueError("base, target and project template IDs must match")
    if project_template["version"] != base_template["version"]:
        raise ValueError(
            "project installed template version must match base template version "
            f"({project_template['version']} != {base_template['version']})"
        )
    if version_tuple(target_template["version"]) <= version_tuple(base_template["version"]):
        raise ValueError("target template version must be newer than base")

    package_name = project_info.get("package_name", "")
    package_path = project_info.get("package_path", "")
    if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", package_name):
        raise ValueError("project-info.json has an invalid package_name")
    if package_path != package_name.replace(".", "/"):
        raise ValueError("project-info.json package_path does not match package_name")

    base_policy = base_manifest["upgrade_policy"]
    target_policy = target_manifest["upgrade_policy"]
    patterns = set(base_policy["managed_paths"]) | set(target_policy["managed_paths"])
    protected = (
        list(base_policy["protected_paths"])
        + list(target_policy["protected_paths"])
        + list(project_manifest["upgrade_policy"]["protected_paths"])
    )
    base_paths = expand_managed(base_root, list(base_policy["managed_paths"]))
    target_paths = expand_managed(target_root, list(target_policy["managed_paths"]))
    source_paths = base_paths | target_paths

    entries = []
    for source_path in sorted(source_paths):
        project_path = map_to_project_path(source_path, package_path)
        if protected_path(source_path, protected) or protected_path(project_path, protected):
            entries.append({"path": project_path, "source_path": source_path, "status": "protected"})
            continue

        base_hash = digest(base_root / source_path)
        target_hash = digest(target_root / source_path)
        project_hash = digest(project_root / project_path, project_info, project_path)
        status = classify(base_hash, target_hash, project_hash)
        entries.append({
            "path": project_path,
            "source_path": source_path,
            "status": status,
            "base_sha256": base_hash,
            "target_sha256": target_hash,
            "project_sha256_normalized": project_hash,
        })

    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    return {
        "template_id": target_template["id"],
        "from_version": base_template["version"],
        "to_version": target_template["version"],
        "mode": "read-only",
        "writes_performed": False,
        "managed_patterns_considered": len(patterns),
        "entries": entries,
        "summary": counts,
        "automatic_apply_allowed": False,
    }

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-template", type=Path, required=True)
    parser.add_argument("--target-template", type=Path, required=True)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)
    try:
        result = build_plan(
            args.base_template.resolve(strict=True),
            args.target_template.resolve(strict=True),
            args.project.resolve(strict=True),
        )
        if args.format == "json":
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(
                f"Read-only template plan: {result['template_id']} "
                f"{result['from_version']} -> {result['to_version']}"
            )
            print("No files were written. Automatic apply is disabled.")
            for status, count in sorted(result["summary"].items()):
                print(f"{status}: {count}")
            for entry in result["entries"]:
                print(f"{entry['status']:>16}  {entry['path']}")
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"template upgrade planner: error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
