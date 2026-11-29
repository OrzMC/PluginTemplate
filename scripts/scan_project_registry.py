#!/usr/bin/env python3
"""Read-only inventory scanner for explicitly registered generated projects."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


def valid_template_id(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9][a-z0-9.-]+", value) is not None


def valid_semver(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"\d+\.\d+\.\d+", value) is not None


def valid_repository(value: object) -> bool:
    if not isinstance(value, str) or value.count("/") != 1:
        return False
    owner, name = value.split("/", 1)
    return all(
        part and part not in {".", ".."} and re.fullmatch(r"[A-Za-z0-9_.-]+", part)
        for part in (owner, name)
    )


def valid_uuid(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return str(uuid.UUID(value)) == value.lower()
    except ValueError:
        return False


def validate_registry(data: object) -> dict[str, Any]:
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValueError("registry schema_version must be 1")
    template_id = data.get("template_id")
    if not valid_template_id(template_id):
        raise ValueError("registry template_id is invalid")
    projects = data.get("projects")
    if not isinstance(projects, list):
        raise ValueError("registry projects must be an array")

    repositories: set[str] = set()
    checkouts: set[str] = set()
    normalized = []
    for index, item in enumerate(projects):
        if not isinstance(item, dict):
            raise ValueError(f"projects[{index}] must be an object")
        repository = item.get("repository")
        if not valid_repository(repository):
            raise ValueError(f"projects[{index}].repository must be owner/name")
        if repository.casefold() in repositories:
            raise ValueError(f"duplicate repository registration: {repository}")
        repositories.add(repository.casefold())

        checkout = item.get("checkout")
        if not isinstance(checkout, str) or not checkout or "\\" in checkout:
            raise ValueError(f"projects[{index}].checkout must be a relative POSIX path")
        relative = PurePosixPath(checkout)
        if relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
            raise ValueError(f"projects[{index}].checkout contains an unsafe path")
        normalized_checkout = relative.as_posix()
        if normalized_checkout.casefold() in checkouts:
            raise ValueError(f"duplicate checkout registration: {normalized_checkout}")
        checkouts.add(normalized_checkout.casefold())

        project_id = item.get("project_id")
        if project_id is not None and not valid_uuid(project_id):
            raise ValueError(f"projects[{index}].project_id must be a UUID when supplied")
        normalized.append({
            "repository": repository,
            "checkout": normalized_checkout,
            "registry_project_id": project_id.lower() if project_id else None,
        })

    return {"template_id": template_id, "projects": normalized}


def load_json_object(path: Path, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be a regular file")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} is unreadable or invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{label} must contain a JSON object")
    return data


def resolve_checkout(workspace_root: Path, relative: str) -> tuple[Path, str | None]:
    candidate = workspace_root
    for part in PurePosixPath(relative).parts:
        candidate = candidate / part
        if candidate.is_symlink():
            return candidate, "checkout path contains a symbolic link"
    resolved = candidate.resolve(strict=False)
    # Compare against the resolved workspace root: an ancestor such as /var (macOS),
    # /tmp -> /private/tmp, or a symlinked home directory would otherwise be read as
    # "escapes workspace root" even though the checkout itself is safe.
    resolved_root = workspace_root.resolve(strict=False)
    try:
        resolved.relative_to(resolved_root)
    except ValueError:
        return resolved, "checkout path escapes workspace root"
    return resolved, None


def scan_git(checkout: Path) -> dict[str, Any]:
    root = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "--show-toplevel"],
        check=False, capture_output=True, text=True,
    )
    if root.returncode != 0:
        return {"is_repository": False, "head": None, "clean": None, "dirty_entry_count": None}
    git_root = Path(root.stdout.strip()).resolve()
    if git_root != checkout.resolve():
        return {
            "is_repository": True, "root_matches_checkout": False,
            "head": None, "clean": None, "dirty_entry_count": None,
        }

    head = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "--verify", "HEAD^{commit}"],
        check=False, capture_output=True, text=True,
    )
    status = subprocess.run(
        ["git", "-C", str(checkout), "status", "--porcelain=v1", "--untracked-files=all"],
        check=False, capture_output=True, text=True,
    )
    if head.returncode != 0 or status.returncode != 0:
        return {
            "is_repository": True, "root_matches_checkout": True,
            "head": None, "clean": None, "dirty_entry_count": None,
        }
    entries = [line for line in status.stdout.splitlines() if line]
    return {
        "is_repository": True,
        "root_matches_checkout": True,
        "head": head.stdout.strip(),
        "clean": not entries,
        "dirty_entry_count": len(entries),
    }


def parse_provenance(project_info: dict[str, Any], manifest_template: dict[str, Any],
                     registry_project_id: str | None) -> tuple[dict[str, Any] | None, str, list[str]]:
    raw = project_info.get("provenance")
    if raw is None:
        return None, "legacy", ["project-info.json has no provenance object"]
    if not isinstance(raw, dict):
        return None, "invalid", ["provenance must be an object"]

    required = ("template_id", "template_version", "source_repository",
                "source_commit", "project_id", "initialized_at")
    missing = [key for key in required if raw.get(key) is None]
    if missing:
        return None, "incomplete", ["provenance is missing: " + ", ".join(missing)]

    if not valid_template_id(raw["template_id"]):
        return None, "invalid", ["provenance.template_id is invalid"]
    if not valid_semver(raw["template_version"]):
        return None, "invalid", ["provenance.template_version is invalid"]
    if not isinstance(raw["source_repository"], str) or not raw["source_repository"].startswith("https://github.com/"):
        return None, "invalid", ["provenance.source_repository is invalid"]
    if not isinstance(raw["source_commit"], str) or re.fullmatch(r"[0-9a-fA-F]{40}", raw["source_commit"]) is None:
        return None, "invalid", ["provenance.source_commit must be a full 40-character SHA"]
    if not valid_uuid(raw["project_id"]):
        return None, "invalid", ["provenance.project_id is invalid"]
    timestamp = raw["initialized_at"]
    if not isinstance(timestamp, str):
        return None, "invalid", ["provenance.initialized_at is invalid"]
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("timezone missing")
    except ValueError:
        return None, "invalid", ["provenance.initialized_at must include a timezone"]

    provenance = {
        "template_id": raw["template_id"],
        "template_version": raw["template_version"],
        "source_repository": raw["source_repository"],
        "source_commit": raw["source_commit"].lower(),
        "project_id": raw["project_id"].lower(),
        "initialized_at": timestamp,
    }
    warnings = []
    if provenance["template_id"] != manifest_template.get("id"):
        warnings.append("provenance template_id differs from template-manifest.json")
    if provenance["template_version"] != manifest_template.get("version"):
        warnings.append("provenance template_version differs from template-manifest.json")
    if provenance["source_repository"] != manifest_template.get("source_repository"):
        warnings.append("provenance source_repository differs from template-manifest.json")
    if registry_project_id and registry_project_id != provenance["project_id"]:
        warnings.append("registry project_id differs from provenance project_id")
    return provenance, "complete", warnings


def scan_project(workspace_root: Path, template_id: str, entry: dict[str, Any]) -> dict[str, Any]:
    checkout, path_error = resolve_checkout(workspace_root, entry["checkout"])
    record: dict[str, Any] = {
        "repository": entry["repository"],
        "checkout": entry["checkout"],
        "status": "ok",
        "template": None,
        "provenance": None,
        "project_id": entry["registry_project_id"],
        "git": None,
        "warnings": [],
    }
    if path_error:
        record["status"] = "unsafe_checkout_path"
        record["warnings"].append(path_error)
        return record
    if not checkout.exists():
        record["status"] = "missing_checkout"
        record["warnings"].append("registered checkout does not exist")
        return record
    if not checkout.is_dir():
        record["status"] = "invalid_checkout"
        record["warnings"].append("registered checkout is not a directory")
        return record

    record["git"] = scan_git(checkout)
    if not record["git"]["is_repository"]:
        record["warnings"].append("checkout is not a Git repository")
    elif record["git"].get("root_matches_checkout") is False:
        record["warnings"].append("checkout path is not the Git repository root")

    manifest_path = checkout / "template-manifest.json"
    try:
        manifest = load_json_object(manifest_path, "template-manifest.json")
        template = manifest.get("template")
        if not isinstance(template, dict) or not valid_template_id(template.get("id")) or not valid_semver(template.get("version")):
            raise ValueError("template identity/version is invalid")
        if not isinstance(template.get("source_repository"), str) or not template["source_repository"].startswith("https://github.com/"):
            raise ValueError("template source_repository must be an HTTPS GitHub URL")
        record["template"] = {
            "id": template["id"],
            "version": template["version"],
            "source_repository": template["source_repository"],
        }
    except ValueError as exc:
        record["status"] = "manifest_invalid" if manifest_path.exists() or manifest_path.is_symlink() else "manifest_missing"
        record["warnings"].append(str(exc))
        return record

    if record["template"]["id"] != template_id:
        record["status"] = "template_mismatch"
        record["warnings"].append("project belongs to a different template_id")
        return record

    project_info_path = checkout / "project-info.json"
    if project_info_path.is_symlink():
        record["status"] = "project_info_invalid"
        record["warnings"].append("project-info.json must be a regular file")
        return record
    if not project_info_path.exists():
        record["status"] = "legacy"
        record["warnings"].append("project-info.json is missing; source provenance is unknown")
        return record
    try:
        project_info = load_json_object(project_info_path, "project-info.json")
    except ValueError as exc:
        record["status"] = "project_info_invalid"
        record["warnings"].append(str(exc))
        return record

    provenance, provenance_state, warnings = parse_provenance(
        project_info, record["template"], entry["registry_project_id"]
    )
    record["provenance"] = provenance
    record["project_id"] = provenance["project_id"] if provenance else entry["registry_project_id"]
    record["warnings"].extend(warnings)
    if provenance_state != "complete":
        record["status"] = "legacy" if provenance_state == "legacy" else "provenance_" + provenance_state
    elif warnings:
        record["status"] = "provenance_mismatch"
    elif record["git"] and not record["git"]["is_repository"]:
        record["status"] = "not_git_repository"
    elif record["git"] and record["git"].get("root_matches_checkout") is False:
        record["status"] = "git_root_mismatch"
    return record


def scan_registry(registry: dict[str, Any], workspace_root: Path) -> dict[str, Any]:
    results = [scan_project(workspace_root, registry["template_id"], entry) for entry in registry["projects"]]
    counts: dict[str, int] = {}
    for item in results:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    return {
        "schema_version": 1,
        "template_id": registry["template_id"],
        "scanned_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "read_only": True,
        "summary": {"registered": len(results), "by_status": dict(sorted(counts.items()))},
        "projects": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True, help="JSON registry file")
    parser.add_argument("--workspace-root", type=Path, required=True, help="Root containing registered project checkouts")
    parser.add_argument("--format", choices=("json", "text"), default="text")
    args = parser.parse_args(argv)
    try:
        if args.registry.is_symlink():
            raise ValueError("registry must be a regular file, not a symbolic link")
        registry_path = args.registry.resolve(strict=True)
        registry = validate_registry(load_json_object(registry_path, "registry"))
        workspace_root = args.workspace_root.resolve(strict=True)
        if not workspace_root.is_dir():
            raise ValueError("workspace-root must be a directory")
        report = scan_registry(registry, workspace_root)
    except (OSError, ValueError) as exc:
        print(f"project registry: error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Template: {report['template_id']}")
        print(f"Registered projects: {report['summary']['registered']}")
        for project in report["projects"]:
            git = project.get("git") or {}
            dirty = "dirty" if git.get("clean") is False else "clean" if git.get("clean") is True else "git-unknown"
            version = project["template"]["version"] if project["template"] else "version-unknown"
            print(f"- {project['repository']} [{project['status']}] {version} {dirty}")
            for warning in project["warnings"]:
                print(f"    warning: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
