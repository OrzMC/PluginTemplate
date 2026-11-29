#!/usr/bin/env python3
"""Build read-only upgrade plans for registered local projects."""
from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlparse

from plan_template_upgrade import build_plan
from scan_project_registry import load_json_object, resolve_checkout, valid_repository, valid_semver, valid_template_id


class MissingTemplateCommit(ValueError):
    pass


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        check=False, capture_output=True, text=True, timeout=120,
    )
    if result.returncode != 0:
        raise ValueError(f"git {' '.join(args)} failed")
    return result.stdout.strip()


def repository_from_remote(value: str) -> str | None:
    if value.startswith("git@github.com:"):
        path = value[len("git@github.com:"):]
    else:
        parsed = urlparse(value)
        if parsed.scheme not in {"https", "ssh"} or parsed.netloc.lower() != "github.com":
            return None
        path = parsed.path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    return path if valid_repository(path) else None


def validate_template_checkout(path: Path, expected_repository: str) -> Path:
    root = path.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("template-repository-path must be a directory")
    git_root = Path(git(root, "rev-parse", "--show-toplevel")).resolve()
    if git_root != root:
        raise ValueError("template-repository-path must be the Git repository root")
    origin = git(root, "remote", "get-url", "origin")
    if repository_from_remote(origin) != expected_repository:
        raise ValueError("template repository origin does not match the pinned target repository")
    return root


def archive_commit(repository: Path, commit: str, destination: Path) -> None:
    if re.fullmatch(r"[0-9a-fA-F]{40}", commit) is None:
        raise MissingTemplateCommit("template source commit is not a full 40-character SHA")
    result = subprocess.run(
        ["git", "-C", str(repository), "archive", "--format=tar", commit],
        check=False, capture_output=True, timeout=120,
    )
    if result.returncode != 0:
        raise MissingTemplateCommit("source commit is not available in the local template repository")
    destination.mkdir(parents=True, exist_ok=False)
    try:
        with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:") as archive:
            for member in archive.getmembers():
                relative = PurePosixPath(member.name)
                if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
                    raise ValueError("template archive contains an unsafe path")
                target = destination.joinpath(*relative.parts)
                if destination.resolve() not in target.resolve(strict=False).parents and target.resolve(strict=False) != destination.resolve():
                    raise ValueError("template archive path escapes its extraction root")
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    source = archive.extractfile(member)
                    if source is None:
                        raise ValueError("template archive contains an unreadable file")
                    target.write_bytes(source.read())
                else:
                    raise ValueError("template archive contains a symlink or unsupported file type")
    except tarfile.TarError as exc:
        raise ValueError("template commit archive is invalid") from exc


def validate_reports(discovery: dict[str, Any], drift: dict[str, Any]) -> tuple[str, dict[str, Any], dict[str, dict[str, Any]]]:
    if discovery.get("schema_version") != 1 or not valid_template_id(discovery.get("template_id")):
        raise ValueError("local discovery report is invalid")
    if drift.get("schema_version") != 1 or drift.get("template_id") != discovery["template_id"]:
        raise ValueError("drift report template identity does not match local discovery")
    target = drift.get("target")
    if not isinstance(target, dict):
        raise ValueError("drift report is missing target metadata")
    if target.get("template_id") != discovery["template_id"]:
        raise ValueError("drift target template ID does not match local discovery")
    if not valid_repository(target.get("repository")):
        raise ValueError("drift target repository is invalid")
    if not valid_semver(target.get("version")):
        raise ValueError("drift target version is invalid")
    if not isinstance(target.get("commit"), str) or re.fullmatch(r"[0-9a-f]{40}", target["commit"]) is None:
        raise ValueError("drift target commit must be a full immutable SHA")
    local_projects = discovery.get("projects")
    drift_projects = drift.get("projects")
    if not isinstance(local_projects, list) or not isinstance(drift_projects, list):
        raise ValueError("discovery and drift reports must contain projects arrays")
    local_by_repository = {}
    for item in local_projects:
        if not isinstance(item, dict) or not valid_repository(item.get("repository")):
            raise ValueError("local discovery contains an invalid project entry")
        key = item["repository"].casefold()
        if key in local_by_repository:
            raise ValueError("local discovery contains duplicate repository entries")
        local_by_repository[key] = item
    return discovery["template_id"], target, local_by_repository


def plan_projects(discovery: dict[str, Any], drift: dict[str, Any],
                  workspace_root: Path, template_repository_path: Path) -> dict[str, Any]:
    template_id, target, local_by_repository = validate_reports(discovery, drift)
    workspace = workspace_root.resolve(strict=True)
    template_repository = validate_template_checkout(template_repository_path, target["repository"])

    with tempfile.TemporaryDirectory(prefix="orzmc-multi-project-plan-") as temporary:
        temp_root = Path(temporary)
        target_root = temp_root / "target"
        archive_commit(template_repository, target["commit"], target_root)
        target_manifest = load_json_object(target_root / "template-manifest.json", "target template manifest")
        target_template = target_manifest.get("template", {})
        if target_template.get("id") != template_id or target_template.get("version") != target["version"]:
            raise ValueError("pinned target commit manifest does not match drift report")
        if repository_from_remote(target_template.get("source_repository", "")) != target["repository"]:
            raise ValueError("pinned target manifest source repository does not match target repository")

        base_roots: dict[str, Path | None] = {}
        results = []
        for drift_item in drift["projects"]:
            if not isinstance(drift_item, dict) or not valid_repository(drift_item.get("repository")):
                raise ValueError("drift report contains an invalid project entry")
            repository = drift_item["repository"]
            status = drift_item.get("status")
            record: dict[str, Any] = {
                "repository": repository,
                "drift_status": status,
                "status": "unknown",
                "reason": None,
                "source_version": drift_item.get("source_version"),
                "source_commit": drift_item.get("source_commit"),
                "target_version": target["version"],
                "target_commit": target["commit"],
                "plan_summary": {},
                "plan_entries": [],
                "automatic_apply_allowed": False,
            }

            if status == "current":
                record["status"] = "current"
                record["reason"] = "project source commit already matches target"
                results.append(record)
                continue
            if status == "unknown":
                record["status"] = "unknown"
                record["reason"] = "source provenance or commit ancestry could not be verified"
                results.append(record)
                continue
            if status == "blocked":
                record["status"] = "blocked"
                record["reason"] = "drift report marked this project blocked"
                results.append(record)
                continue
            if status != "behind":
                record["status"] = "unknown"
                record["reason"] = "unrecognized drift status"
                results.append(record)
                continue

            local = local_by_repository.get(repository.casefold())
            if local is None:
                record["status"] = "unknown"
                record["reason"] = "no local checkout is registered for this repository"
                results.append(record)
                continue
            if local.get("status") != "ok":
                record["status"] = "blocked" if local.get("status") not in {"legacy", "missing_checkout"} else "unknown"
                record["reason"] = f"local Registry status is {local.get('status')}"
                results.append(record)
                continue

            checkout_value = local.get("checkout")
            if not isinstance(checkout_value, str):
                record["status"] = "unknown"
                record["reason"] = "local Registry entry has no checkout path"
                results.append(record)
                continue
            project_root, path_error = resolve_checkout(workspace, checkout_value)
            if path_error or not project_root.is_dir():
                record["status"] = "blocked"
                record["reason"] = path_error or "local checkout is missing"
                results.append(record)
                continue

            git_state = local.get("git") or {}
            if git_state.get("clean") is not True:
                record["status"] = "blocked"
                record["reason"] = "local project worktree was not clean during Registry scan"
                results.append(record)
                continue
            current_head = git(project_root, "rev-parse", "--verify", "HEAD")
            current_status = git(project_root, "status", "--porcelain", "--untracked-files=all")
            if current_status:
                record["status"] = "blocked"
                record["reason"] = "project worktree is dirty after Registry scan"
                results.append(record)
                continue
            if current_head != git_state.get("head"):
                record["status"] = "blocked"
                record["reason"] = "project HEAD changed after Registry scan"
                results.append(record)
                continue

            provenance = local.get("provenance")
            if not isinstance(provenance, dict):
                record["status"] = "unknown"
                record["reason"] = "local project has no immutable provenance"
                results.append(record)
                continue
            source_commit = drift_item.get("source_commit")
            if not isinstance(source_commit, str) or re.fullmatch(r"[0-9a-f]{40}", source_commit) is None:
                record["status"] = "unknown"
                record["reason"] = "drift report has no valid immutable source commit"
                results.append(record)
                continue
            if source_commit != provenance.get("source_commit"):
                record["status"] = "blocked"
                record["reason"] = "drift report source commit differs from local project provenance"
                results.append(record)
                continue
            if drift_item.get("source_version") != provenance.get("template_version"):
                record["status"] = "blocked"
                record["reason"] = "drift report source version differs from local project provenance"
                results.append(record)
                continue

            if source_commit not in base_roots:
                base_root = temp_root / f"base-{source_commit[:12]}"
                try:
                    archive_commit(template_repository, source_commit, base_root)
                    base_roots[source_commit] = base_root
                except MissingTemplateCommit:
                    base_roots[source_commit] = None
            base_root = base_roots[source_commit]
            if base_root is None:
                record["status"] = "unknown"
                record["reason"] = "recorded base commit is not available in the local template repository"
                results.append(record)
                continue

            try:
                plan = build_plan(base_root, target_root, project_root)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                record["status"] = "blocked"
                record["reason"] = f"read-only planner rejected the project: {exc}"
                results.append(record)
                continue

            record["status"] = "plan_ready"
            record["reason"] = "read-only three-way planner completed; staging/merge validation has not run"
            record["plan_summary"] = plan["summary"]
            record["plan_entries"] = [
                {"path": entry["path"], "status": entry["status"]}
                for entry in plan["entries"]
            ]
            results.append(record)

    counts: dict[str, int] = {}
    for item in results:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    return {
        "schema_version": 1,
        "read_only": True,
        "project_writes": False,
        "network_access": False,
        "automatic_apply_allowed": False,
        "template_id": template_id,
        "target": target,
        "summary": {"projects": len(results), "by_status": dict(sorted(counts.items()))},
        "projects": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discovery-report", required=True, help="Local scan_project_registry.py JSON report")
    parser.add_argument("--drift-report", required=True, help="template_drift_report.py JSON report")
    parser.add_argument("--workspace-root", type=Path, required=True)
    parser.add_argument("--template-repository-path", type=Path, required=True,
                        help="Local Git checkout containing the pinned base and target commits")
    parser.add_argument("--format", choices=("json", "text"), default="text")
    args = parser.parse_args(argv)
    try:
        discovery_path = Path(args.discovery_report)
        drift_path = Path(args.drift_report)
        discovery = load_json_object(discovery_path, "local discovery report")
        drift = load_json_object(drift_path, "template drift report")
        report = plan_projects(discovery, drift, args.workspace_root, args.template_repository_path)
    except (OSError, ValueError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        print(f"multi-project upgrade planner: error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Template: {report['template_id']} -> {report['target']['version']} @ {report['target']['commit']}")
        print(f"Projects: {report['summary']['projects']}")
        for project in report["projects"]:
            print(f"- {project['repository']} [{project['status']}]")
            if project["plan_summary"]:
                print("    " + ", ".join(f"{key}={value}" for key, value in sorted(project["plan_summary"].items())))
            if project["reason"]:
                print(f"    {project['reason']}")
        print("Read-only report only. No staging, PR creation or automatic apply.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
