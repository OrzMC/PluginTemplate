#!/usr/bin/env python3
"""Read-only comparison of discovered projects against one immutable template commit."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from discover_github_projects import (
    GitHubCLIError,
    fetch_repository_file,
    run_gh_api,
)
from scan_project_registry import (
    load_json_object,
    parse_provenance,
    valid_repository,
    valid_semver,
    valid_template_id,
)


def repository_from_url(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
        return None
    path = parsed.path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    return path if valid_repository(path) else None


def validate_discovery_report(data: object) -> dict[str, Any]:
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValueError("discovery report schema_version must be 1")
    if not valid_template_id(data.get("template_id")):
        raise ValueError("discovery report template_id is invalid")
    projects = data.get("projects")
    if not isinstance(projects, list) or any(not isinstance(item, dict) for item in projects):
        raise ValueError("discovery report projects must be an array of objects")
    return {"template_id": data["template_id"], "projects": projects}


def validate_target(template_repository: str, target_version: str, target_commit: str,
                    template_id: str, api=run_gh_api) -> dict[str, Any]:
    if not valid_repository(template_repository):
        raise ValueError("template_repository must be owner/name")
    if not valid_semver(target_version):
        raise ValueError("target_version must be semantic version x.y.z")
    if not isinstance(target_commit, str) or re.fullmatch(r"[0-9a-fA-F]{40}", target_commit) is None:
        raise ValueError("target_commit must be a full 40-character immutable SHA")
    target_commit = target_commit.lower()
    manifest = fetch_repository_file(
        template_repository, target_commit, "template-manifest.json", api
    )
    if manifest is None:
        raise ValueError("template-manifest.json was not found at target_commit")
    template = manifest.get("template")
    if not isinstance(template, dict):
        raise ValueError("target template manifest is invalid")
    if template.get("id") != template_id:
        raise ValueError("target template ID does not match discovery report")
    if template.get("version") != target_version:
        raise ValueError("target_version does not match the manifest at target_commit")
    if repository_from_url(template.get("source_repository")) != template_repository:
        raise ValueError("target manifest source_repository does not match template_repository")
    return {
        "repository": template_repository,
        "template_id": template_id,
        "version": target_version,
        "commit": target_commit,
    }


def compare_commits(template_repository: str, source_commit: str, target_commit: str,
                    api=run_gh_api) -> dict[str, Any]:
    endpoint = f"repos/{template_repository}/compare/{source_commit}...{target_commit}"
    return api(endpoint)


def version_relation(source_version: str, target_version: str) -> str:
    source = tuple(int(part) for part in source_version.split("."))
    target = tuple(int(part) for part in target_version.split("."))
    if source == target:
        return "same"
    return "older" if source < target else "newer"


def classify_project(project: dict[str, Any], target: dict[str, Any],
                     comparison_cache: dict[str, dict[str, Any] | GitHubCLIError],
                     api=run_gh_api, max_comparisons: int = 500) -> dict[str, Any]:
    repository = project.get("repository")
    status = project.get("status", "unknown")
    record: dict[str, Any] = {
        "repository": repository,
        "registered": bool(project.get("registered", False)),
        "status": "unknown",
        "reason": None,
        "source_version": None,
        "source_commit": None,
        "version_relation": None,
        "target_version": target["version"],
        "target_commit": target["commit"],
        "ahead_by": None,
        "behind_by": None,
    }

    blocked_input_states = {
        "provenance_invalid", "provenance_mismatch", "template_mismatch",
        "manifest_invalid", "manifest_missing", "project_info_invalid",
        "unsafe_checkout_path", "invalid_checkout", "git_root_mismatch",
        "not_git_repository",
    }
    unknown_input_states = {
        "legacy", "provenance_incomplete", "missing_checkout",
        "project_info_read_error", "unknown",
    }
    if status in blocked_input_states:
        record["status"] = "blocked"
        record["reason"] = f"source inventory state is {status}"
        return record
    if status in unknown_input_states or status != "ok":
        record["status"] = "unknown"
        record["reason"] = f"source inventory state is {status}"
        return record

    git = project.get("git")
    if isinstance(git, dict):
        if git.get("clean") is False:
            record["status"] = "blocked"
            record["reason"] = "local project worktree is dirty; no cleanup was attempted"
            return record
        if git.get("root_matches_checkout") is False:
            record["status"] = "blocked"
            record["reason"] = "registered checkout is not the Git repository root"
            return record

    template = project.get("template")
    if not isinstance(template, dict) or template.get("id") != target["template_id"]:
        record["status"] = "blocked"
        record["reason"] = "project template identity does not match target"
        return record

    raw_provenance = project.get("provenance")
    if not isinstance(raw_provenance, dict):
        record["status"] = "unknown"
        record["reason"] = "immutable source provenance is absent"
        return record
    provenance, provenance_state, warnings = parse_provenance(
        {"provenance": raw_provenance}, template, project.get("project_id")
    )
    if provenance_state == "legacy" or provenance_state == "incomplete":
        record["status"] = "unknown"
        record["reason"] = "immutable source commit is unavailable"
        return record
    if provenance_state != "complete" or warnings:
        record["status"] = "blocked"
        record["reason"] = "project provenance is invalid or inconsistent"
        return record

    source_repository = repository_from_url(provenance["source_repository"])
    if source_repository != target["repository"]:
        record["status"] = "blocked"
        record["reason"] = "project provenance points to a different template repository"
        return record

    source_commit = provenance["source_commit"]
    source_version = provenance["template_version"]
    record["source_version"] = source_version
    record["source_commit"] = source_commit
    record["version_relation"] = version_relation(source_version, target["version"])

    if source_commit == target["commit"]:
        record["status"] = "current"
        record["reason"] = "source commit exactly matches the pinned target commit"
        record["ahead_by"] = 0
        record["behind_by"] = 0
        return record

    if source_commit not in comparison_cache:
        if len(comparison_cache) >= max_comparisons:
            raise ValueError(f\"unique source commits exceed safety limit {max_comparisons}; rerun with an explicitly higher --max-comparisons\")
        try:
            comparison_cache[source_commit] = compare_commits(
                target["repository"], source_commit, target["commit"], api
            )
        except GitHubCLIError as exc:
            comparison_cache[source_commit] = exc
    comparison = comparison_cache[source_commit]
    if isinstance(comparison, GitHubCLIError):
        record["status"] = "unknown"
        record["reason"] = "GitHub could not compare the recorded source commit with the pinned target"
        return record

    compare_status = comparison.get("status")
    record["ahead_by"] = comparison.get("ahead_by")
    record["behind_by"] = comparison.get("behind_by")
    if compare_status == "ahead":
        record["status"] = "behind"
        record["reason"] = "target template commit is ahead of the project's source commit"
    elif compare_status == "identical":
        record["status"] = "current"
        record["reason"] = "source commit is identical to target"
    elif compare_status == "behind":
        record["status"] = "blocked"
        record["reason"] = "project source commit is newer than the selected target"
    elif compare_status == "diverged":
        record["status"] = "blocked"
        record["reason"] = "project source and target template histories have diverged"
    else:
        record["status"] = "unknown"
        record["reason"] = "GitHub returned an unrecognized commit comparison status"
    return record


def build_drift_report(discovery: dict[str, Any], target: dict[str, Any],
                       max_comparisons: int = 500, api=run_gh_api) -> dict[str, Any]:
    if max_comparisons < 1:
        raise ValueError("max_comparisons must be positive")
    comparison_cache: dict[str, dict[str, Any] | GitHubCLIError] = {}
    results = []
    for project in discovery["projects"]:
        result = classify_project(project, target, comparison_cache, api)
        results.append(result)
        if len(comparison_cache) > max_comparisons:
            raise ValueError(
                f"unique source commits exceed safety limit {max_comparisons}; "
                "rerun with an explicitly higher --max-comparisons"
            )
    counts: dict[str, int] = {}
    for item in results:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    return {
        "schema_version": 1,
        "read_only": True,
        "template_id": target["template_id"],
        "target": target,
        "scanned_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "summary": {
            "projects": len(results),
            "by_status": dict(sorted(counts.items())),
            "unique_commit_comparisons": len(comparison_cache),
        },
        "projects": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discovery-report", required=True, help="JSON output from local Registry or GitHub discovery")
    parser.add_argument("--template-repository", required=True, help="Immutable template source owner/name")
    parser.add_argument("--target-version", required=True, help="Semantic version at target commit")
    parser.add_argument("--target-commit", required=True, help="Full 40-character immutable template commit SHA")
    parser.add_argument("--max-comparisons", type=int, default=500)
    parser.add_argument("--format", choices=("json", "text"), default="text")
    args = parser.parse_args(argv)

    try:
        if shutil.which("gh") is None:
            raise ValueError("GitHub CLI (gh) is not installed")
        report_path = Path(args.discovery_report)
        if report_path.is_symlink():
            raise ValueError("discovery report must be a regular file, not a symbolic link")
        discovery = validate_discovery_report(load_json_object(report_path, "discovery report"))
        run_gh_api("user")
        target = validate_target(
            args.template_repository, args.target_version, args.target_commit,
            discovery["template_id"],
        )
        result = build_drift_report(discovery, target, args.max_comparisons)
    except (OSError, ValueError, GitHubCLIError) as exc:
        print(f"template drift report: error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Template: {result['template_id']}")
        print(f"Target: {target['version']} @ {target['commit']}")
        print(f"Projects: {result['summary']['projects']}; comparisons: {result['summary']['unique_commit_comparisons']}")
        for project in result["projects"]:
            print(f"- {project['repository']} [{project['status']}] {project['source_version'] or 'version-unknown'}")
            print(f"    {project['reason']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
