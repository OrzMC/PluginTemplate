#!/usr/bin/env python3
"""Prepare a transactional, local-only template upgrade staging bundle.

The project checkout is never modified. Use --stage explicitly to write a bundle
outside the project; remote branch/PR publishing is a separate later stage.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

from init_project import REPLACEMENTS
from plan_template_upgrade import build_plan


SKIP_STATUSES = {
    "unchanged", "already_current", "already_absent", "user_modified",
    "user_deleted", "delete_candidate", "protected",
}


def safe_relative_path(value: str) -> Path:
    pure = PurePosixPath(value)
    if pure.is_absolute() or not pure.parts or any(part in ("", ".", "..") for part in pure.parts):
        raise ValueError(f"unsafe project path: {value}")
    if "\\" in value:
        raise ValueError(f"unsafe project path separator: {value}")
    return Path(*pure.parts)


def safe_project_path(root: Path, relative: str) -> Path:
    root = root.resolve(strict=True)
    path = root
    for part in safe_relative_path(relative).parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"symlink path component is not allowed: {path}")
    resolved = path.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"path escapes repository root: {relative}")
    return path


def ensure_regular_file(path: Path, label: str) -> bytes:
    if path.is_symlink():
        raise ValueError(f"{label} is a symlink: {path}")
    if not path.is_file():
        raise ValueError(f"{label} is not a regular file: {path}")
    return path.read_bytes()


def render_template_bytes(source: Path, values: dict[str, str]) -> bytes:
    if source.is_symlink() or not source.is_file():
        raise ValueError(f"template source is missing or not a regular file: {source}")
    raw = source.read_bytes()
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw
    for old, new in REPLACEMENTS:
        replacement = new.format(**values)
        content = content.replace(old, replacement)
    return content.encode("utf-8")


def merge_text(base: bytes, project: bytes, target: bytes, path: str) -> bytes:
    try:
        base_text = base.decode("utf-8")
        project_text = project.decode("utf-8")
        target_text = target.decode("utf-8")
    except UnicodeDecodeError:
        if project == base:
            return target
        if project == target:
            return project
        raise ValueError(f"binary file changed on both sides; refusing merge: {path}")

    with tempfile.TemporaryDirectory(prefix="orzmc-template-merge-") as temp:
        root = Path(temp)
        project_file = root / "project"
        base_file = root / "base"
        target_file = root / "target"
        project_file.write_text(project_text, encoding="utf-8", newline="")
        base_file.write_text(base_text, encoding="utf-8", newline="")
        target_file.write_text(target_text, encoding="utf-8", newline="")
        try:
            result = subprocess.run(
                [
                    "git", "merge-file", "-p",
                    "-L", "generated-project",
                    "-L", "base-template",
                    "-L", "target-template",
                    str(project_file), str(base_file), str(target_file),
                ],
                check=False,
                capture_output=True,
            )
        except FileNotFoundError as exc:
            raise ValueError("git is required for three-way text merging") from exc
        if result.returncode == 1:
            raise ValueError(f"three-way merge conflict: {path}")
        if result.returncode != 0:
            detail = result.stderr.decode("utf-8", errors="replace").strip()
            raise ValueError(f"git merge-file failed for {path}: {detail}")
        return result.stdout


def git_worktree_clean(root: Path) -> bool | None:
    result = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    return result.stdout.strip() == ""


def git_revision(root: Path) -> str | None:
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def prepare_changes(base_root: Path, target_root: Path, project_root: Path) -> tuple[dict[str, bytes], dict]:
    plan = build_plan(base_root, target_root, project_root)
    project_info_path = project_root / "project-info.json"
    if project_info_path.is_symlink() or not project_info_path.is_file():
        raise ValueError("project-info.json must be a regular file")
    project_info = json.loads(project_info_path.read_text(encoding="utf-8"))
    changes: dict[str, bytes] = {}
    operations: list[dict] = []
    failures: list[str] = []

    for entry in plan["entries"]:
        status = entry["status"]
        source_path = entry["source_path"]
        try:
            if status in SKIP_STATUSES:
                operations.append({"path": entry["path"], "status": status, "action": "skip"})
                continue

            destination_path = safe_project_path(project_root, entry["path"])
            source_file = safe_project_path(target_root, source_path)
            base_file = safe_project_path(base_root, source_path)

            # A target-side deletion is always report-only in this phase, even
            # when the generated project edited the file. Preserve it unchanged.
            if not source_file.exists() and base_file.exists():
                operations.append({"path": entry["path"], "status": "delete_candidate", "action": "skip"})
                continue

            if status == "add":
                if destination_path.exists() or destination_path.is_symlink():
                    raise ValueError(f"add destination already exists: {entry['path']}")
                payload = render_template_bytes(source_file, project_info)
                changes[entry["path"]] = payload
                operations.append({"path": entry["path"], "status": status, "action": "add"})
                continue

            if status not in ("update", "conflict"):
                raise ValueError(f"unsupported planner status {status!r} for {entry['path']}")

            if destination_path.is_symlink() or not destination_path.is_file():
                raise ValueError(f"merge destination is missing or not a regular file: {entry['path']}")

            base_bytes = render_template_bytes(base_file, project_info)
            target_bytes = render_template_bytes(source_file, project_info)
            project_bytes = ensure_regular_file(destination_path, "project file")
            merged = merge_text(base_bytes, project_bytes, target_bytes, entry["path"])
            if merged != project_bytes:
                changes[entry["path"]] = merged
                operations.append({"path": entry["path"], "status": status, "action": "merge"})
            else:
                operations.append({"path": entry["path"], "status": "already_current", "action": "skip"})
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            failures.append(f"{entry['path']}: {exc}")

    if failures:
        raise ValueError("upgrade preparation aborted; no staging output created:\n- " + "\n- ".join(failures))

    report = {
        "template_id": plan["template_id"],
        "from_version": plan["from_version"],
        "to_version": plan["to_version"],
        "mode": "local-staging-only",
        "project_modified": False,
        "deletions_applied": False,
        "remote_operations": False,
        "base_commit": git_revision(base_root),
        "target_commit": git_revision(target_root),
        "project_head": git_revision(project_root),
        "base_worktree_clean": git_worktree_clean(base_root),
        "target_worktree_clean": git_worktree_clean(target_root),
        "project_worktree_clean": git_worktree_clean(project_root),
        "operations": operations,
        "staged_files": sorted(changes),
    }
    return changes, report


def write_staging_bundle(output: Path, changes: dict[str, bytes], report: dict, project_root: Path) -> None:
    output = output.expanduser().resolve()
    project_root = project_root.resolve(strict=True)
    if output == project_root or project_root in output.parents:
        raise ValueError("staging output must be outside the generated project")
    if output.exists():
        raise FileExistsError(f"staging output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=f".{output.name}.stage-", dir=output.parent))
    try:
        for relative, payload in changes.items():
            path = safe_relative_path(relative)
            destination = temp / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        (temp / "upgrade-report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temp.rename(output)
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-template", type=Path, required=True)
    parser.add_argument("--target-template", type=Path, required=True)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--stage", action="store_true", help="write a bundle outside the project; otherwise report only")
    parser.add_argument("--stage-dir", type=Path, help="new output directory for the staged patch bundle")
    args = parser.parse_args(argv)

    try:
        base = args.base_template.resolve(strict=True)
        target = args.target_template.resolve(strict=True)
        project = args.project.resolve(strict=True)
        if not base.is_dir() or not target.is_dir() or not project.is_dir():
            raise ValueError("base-template, target-template and project must be directories")
        if args.stage and not args.stage_dir:
            raise ValueError("--stage requires --stage-dir")
        if not args.stage and args.stage_dir:
            raise ValueError("--stage-dir requires --stage")
        changes, report = prepare_changes(base, target, project)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if args.stage:
            clean_keys = ("base_worktree_clean", "target_worktree_clean", "project_worktree_clean")
            if any(report.get(key) is not True for key in clean_keys):
                raise ValueError(
                    "staging requires clean Git checkouts for base template, target template and project"
                )
            write_staging_bundle(args.stage_dir, changes, report, project)
            print(f"Staging bundle created outside project: {args.stage_dir.resolve()}")
        else:
            print("Report only. No files were written.")
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"template upgrade staging: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
