#!/usr/bin/env python3
"""Read-only discovery of generated projects in GitHub repositories visible to gh."""
from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

from scan_project_registry import (
    load_json_object,
    parse_provenance,
    valid_repository,
    valid_semver,
    valid_template_id,
    validate_registry,
)


class GitHubCLIError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def run_gh_api(endpoint: str, paginate: bool = False) -> Any:
    command = ["gh", "api"]
    if paginate:
        command.extend(["--paginate", "--slurp"])
    command.append(endpoint)
    try:
        result = subprocess.run(command, check=False, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise GitHubCLIError("GitHub API request timed out") from exc
    if result.returncode != 0:
        match = re.search(r"HTTP\s+(\d{3})", result.stderr)
        status_code = int(match.group(1)) if match else None
        raise GitHubCLIError("GitHub API request failed; check gh authentication, organization access and API rate limits",
                             status_code)
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise GitHubCLIError("GitHub CLI returned invalid JSON") from exc


def decode_contents_response(response: object, label: str) -> dict[str, Any]:
    if not isinstance(response, dict) or response.get("encoding") != "base64":
        raise ValueError(f"{label} is not a base64 GitHub Contents response")
    encoded = response.get("content")
    if not isinstance(encoded, str):
        raise ValueError(f"{label} has no content field")
    try:
        raw = base64.b64decode(encoded, validate=False).decode("utf-8")
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{label} must contain a JSON object")
    return data


def fetch_repository_file(repository: str, branch: str, path: str, api=run_gh_api) -> dict[str, Any] | None:
    ref = quote(branch, safe="")
    endpoint = f"repos/{repository}/contents/{path}?ref={ref}"
    try:
        response = api(endpoint)
    except GitHubCLIError as exc:
        if exc.status_code == 404:
            return None
        raise
    return decode_contents_response(response, f"{repository}/{path}")


def discover_projects(org: str, visibility: str, registry: dict[str, Any],
                      include_archived: bool = False, max_repositories: int = 500,
                      api=run_gh_api) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", org):
        raise ValueError("organization must be a GitHub organization slug")
    if visibility not in {"public", "private", "all"}:
        raise ValueError("visibility must be public, private or all")
    if max_repositories < 1:
        raise ValueError("max_repositories must be positive")

    pages = api(f"orgs/{org}/repos?type={visibility}&per_page=100&sort=full_name", paginate=True)
    if not isinstance(pages, list) or any(not isinstance(page, list) for page in pages):
        raise GitHubCLIError("GitHub organization repository listing returned an unexpected shape")
    repositories = [repo for page in pages for repo in page]
    if len(repositories) > max_repositories:
        raise ValueError(
            f"organization exposes {len(repositories)} repositories, above the safety limit "
            f"{max_repositories}; rerun with an explicitly higher --max-repositories"
        )

    registered = {item["repository"].casefold(): item["registry_project_id"] for item in registry["projects"]}
    projects = []
    errors = []
    skipped_archived = 0

    for repo in repositories:
        if not isinstance(repo, dict):
            continue
        full_name = repo.get("full_name")
        default_branch = repo.get("default_branch")
        if not valid_repository(full_name):
            continue
        if repo.get("archived") and not include_archived:
            skipped_archived += 1
            continue
        if not isinstance(default_branch, str) or not default_branch:
            errors.append({"repository": full_name, "status": "empty_repository"})
            continue

        try:
            manifest = fetch_repository_file(full_name, default_branch, "template-manifest.json", api)
        except (GitHubCLIError, ValueError):
            errors.append({"repository": full_name, "status": "manifest_read_error"})
            continue
        if manifest is None:
            continue

        template = manifest.get("template")
        if not isinstance(template, dict):
            errors.append({"repository": full_name, "status": "manifest_invalid"})
            continue
        if template.get("id") != registry["template_id"]:
            continue
        if not valid_template_id(template.get("id")) or not valid_semver(template.get("version")):
            errors.append({"repository": full_name, "status": "manifest_invalid"})
            continue
        source_repository = template.get("source_repository")
        if not isinstance(source_repository, str) or not source_repository.startswith("https://github.com/"):
            errors.append({"repository": full_name, "status": "manifest_invalid"})
            continue
        source_slug = source_repository[len("https://github.com/"):].strip("/").removesuffix(".git")
        if source_slug.casefold() == full_name.casefold():
            # The template source repository is not one of its generated projects.
            continue

        project_info = None
        project_info_error = False
        try:
            project_info = fetch_repository_file(full_name, default_branch, "project-info.json", api)
        except (GitHubCLIError, ValueError):
            project_info_error = True

        record = {
            "repository": full_name,
            "html_url": repo.get("html_url"),
            "default_branch": default_branch,
            "private": bool(repo.get("private", False)),
            "archived": bool(repo.get("archived", False)),
            "fork": bool(repo.get("fork", False)),
            "registered": full_name.casefold() in registered,
            "template": {
                "id": template["id"],
                "version": template["version"],
                "source_repository": source_repository,
            },
            "provenance": None,
            "project_id": registered.get(full_name.casefold()),
            "status": "ok",
            "warnings": [],
        }
        if project_info_error:
            record["status"] = "project_info_read_error"
            record["warnings"].append("project-info.json could not be read; check repository access or API rate limits")
        elif project_info is None:
            record["status"] = "legacy"
            record["warnings"].append("project-info.json is absent; source provenance is unknown")
        else:
            provenance, state, warnings = parse_provenance(
                project_info, record["template"], registered.get(full_name.casefold())
            )
            record["provenance"] = provenance
            record["project_id"] = provenance["project_id"] if provenance else registered.get(full_name.casefold())
            record["warnings"].extend(warnings)
            if state == "legacy":
                record["status"] = "legacy"
            elif state != "complete":
                record["status"] = "provenance_" + state
            elif warnings:
                record["status"] = "provenance_mismatch"

        projects.append(record)

    projects.sort(key=lambda item: item["repository"].casefold())
    counts: dict[str, int] = {}
    for item in projects:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    return {
        "schema_version": 1,
        "organization": org,
        "template_id": registry["template_id"],
        "visibility": visibility,
        "scope": "repositories visible to the authenticated gh CLI identity within the selected visibility",
        "read_only": True,
        "scanned_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "summary": {
            "repositories_seen": len(repositories),
            "archived_skipped": skipped_archived,
            "matching_projects": len(projects),
            "already_registered": sum(1 for item in projects if item["registered"]),
            "by_status": dict(sorted(counts.items())),
            "scan_errors": len(errors),
        },
        "projects": projects,
        "scan_errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, help="Existing registry JSON; used for template ID and registered flags")
    parser.add_argument("--org", required=True, help="GitHub organization to enumerate")
    parser.add_argument("--visibility", required=True, choices=("public", "private", "all"),
                        help="Explicitly choose public, private or all repositories visible to gh")
    parser.add_argument("--include-archived", action="store_true", help="Include archived repositories")
    parser.add_argument("--max-repositories", type=int, default=500, help="Safety limit for repositories enumerated (default: 500)")
    parser.add_argument("--format", choices=("json", "text"), default="text")
    args = parser.parse_args(argv)

    try:
        if shutil.which("gh") is None:
            raise ValueError("GitHub CLI (gh) is not installed")
        registry_path = Path(args.registry)
        if registry_path.is_symlink():
            raise ValueError("registry must be a regular file, not a symbolic link")
        registry = validate_registry(load_json_object(registry_path, "registry"))
        # A harmless authenticated read verifies gh login before enumerating the organization.
        run_gh_api("user")
        report = discover_projects(
            args.org, args.visibility, registry, args.include_archived, args.max_repositories
        )
    except (OSError, ValueError, GitHubCLIError) as exc:
        print(f"GitHub project discovery: error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        summary = report["summary"]
        print(f"Organization: {report['organization']} ({report['visibility']})")
        print(f"Template: {report['template_id']}")
        print(f"Repositories seen: {summary['repositories_seen']}; matching: {summary['matching_projects']}; registered: {summary['already_registered']}")
        for project in report["projects"]:
            marker = "registered" if project["registered"] else "new"
            print(f"- {project['repository']} [{project['status']}; {marker}] v{project['template']['version']}")
            for warning in project["warnings"]:
                print(f"    warning: {warning}")
        if report["scan_errors"]:
            print(f"Scan errors: {len(report['scan_errors'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
