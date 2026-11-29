#!/usr/bin/env python3
"""Publish a staged template upgrade through an isolated Git worktree and PR.

Dry-run is the default. --publish is required before creating a branch, running
the build, pushing to origin, or opening a pull request.
"""
from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from prepare_template_upgrade import safe_project_path, safe_relative_path

SHA_PATTERN = re.compile(r"^[0-9a-f]{40,64}$")
BRANCH_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")


def git(project: Path, *args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", "-C", str(project), *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if check and result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ValueError(f"git {' '.join(args)} failed: {detail}")
    return result.stdout.strip()


def validate_branch_name(value: str) -> str:
    if (
        not BRANCH_PATTERN.fullmatch(value)
        or ".." in value
        or value.endswith("/")
        or value.endswith(".")
        or "@{" in value
        or "//" in value
        or any(part.startswith(".") or part.endswith(".lock") for part in value.split("/"))
    ):
        raise ValueError(f"unsafe Git branch name: {value}")
    return value


def validate_bundle(bundle: Path, project: Path) -> tuple[dict, list[str]]:
    bundle = bundle.resolve(strict=True)
    project = project.resolve(strict=True)
    if not bundle.is_dir() or bundle.is_symlink():
        raise ValueError("staging bundle must be a regular directory")
    report_path = bundle / "upgrade-report.json"
    if report_path.is_symlink() or not report_path.is_file():
        raise ValueError("staging bundle is missing a regular upgrade-report.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))

    expected = {
        "mode": "local-staging-only",
        "project_modified": False,
        "deletions_applied": False,
        "remote_operations": False,
        "base_worktree_clean": True,
        "target_worktree_clean": True,
        "project_worktree_clean": True,
    }
    for key, value in expected.items():
        if report.get(key) != value:
            raise ValueError(f"staging report has an invalid {key!r} value")

    for key in ("base_commit", "target_commit", "project_head"):
        value = report.get(key)
        if not isinstance(value, str) or not SHA_PATTERN.fullmatch(value):
            raise ValueError(f"staging report is missing an immutable {key}")
    for key in ("template_id", "from_version", "to_version"):
        if not report.get(key):
            raise ValueError(f"staging report is missing {key}")
    if report["from_version"] == report["to_version"]:
        raise ValueError("staging report has identical source and target versions")

    manifest_path = project / "template-manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("generated project template-manifest.json is missing or unsafe")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    template = manifest.get("template", {})
    if template.get("id") != report["template_id"]:
        raise ValueError("staging bundle template ID does not match generated project")
    if template.get("version") != report["from_version"]:
        raise ValueError("staging bundle base version does not match generated project")
    if git(project, "rev-parse", "--verify", "HEAD") != report["project_head"]:
        raise ValueError("generated project HEAD changed after staging; regenerate the bundle")

    staged = report.get("staged_files")
    if not isinstance(staged, list) or not staged:
        raise ValueError("staging bundle contains no files to publish")
    if len(set(staged)) != len(staged):
        raise ValueError("staging report contains duplicate file paths")
    action_by_path = {
        item.get("path"): item.get("action")
        for item in report.get("operations", [])
        if isinstance(item, dict)
    }
    for relative in staged:
        rel = safe_relative_path(relative)
        action = action_by_path.get(relative)
        if action not in {"add", "merge"}:
            raise ValueError(f"staged path is not an approved add/merge operation: {relative}")
        project_path = safe_project_path(project, relative)
        tracked = git(project, "ls-files", "--error-unmatch", "--", relative, check=False)
        if action == "merge":
            if not tracked or project_path.is_symlink() or not project_path.is_file():
                raise ValueError(f"merge source must be a tracked regular project file: {relative}")
        elif tracked or project_path.exists() or project_path.is_symlink():
            raise ValueError(f"add destination must be absent from the generated project: {relative}")
        path = bundle
        for part in rel.parts:
            path = path / part
            if path.is_symlink():
                raise ValueError(f"staged payload has a symlink component: {relative}")
        if not path.is_file():
            raise ValueError(f"staged payload is missing or unsafe: {relative}")
        if bundle not in path.resolve(strict=True).parents:
            raise ValueError(f"staged payload escapes bundle: {relative}")

    actual_files = {
        path.relative_to(bundle).as_posix()
        for path in bundle.rglob("*")
        if path.is_file() and path.name != "upgrade-report.json"
    }
    if actual_files != set(staged):
        raise ValueError("staging bundle payload does not exactly match staged_files")
    return report, sorted(staged)


def inspect_project(project: Path, requested_base: str | None) -> tuple[str, str]:
    top = Path(git(project, "rev-parse", "--show-toplevel")).resolve(strict=True)
    if top != project.resolve(strict=True):
        raise ValueError("--project must point to the Git repository root")
    branch = git(project, "branch", "--show-current")
    if not branch:
        raise ValueError("detached HEAD is not supported")
    base = requested_base or branch
    if base != branch:
        raise ValueError("current branch must equal --base-branch; checkout the intended PR base first")
    if git(project, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("project worktree must be completely clean; no stash/reset/clean will be attempted")
    origin = git(project, "config", "--get", "remote.origin.url")
    if not origin:
        raise ValueError("Git remote origin is required")
    return base, origin


def action_for(report: dict, path: str) -> str | None:
    for item in report.get("operations", []):
        if item.get("path") == path:
            return item.get("action")
    return None


def build_pr_body(report: dict, files: list[str]) -> str:
    rows = "\n".join(f"- {path}" for path in files)
    return (
        "## Template upgrade\n\n"
        f"- Template: {report['template_id']}\n"
        f"- Version: {report['from_version']} -> {report['to_version']}\n"
        f"- Base template commit: {report['base_commit']}\n"
        f"- Target template commit: {report['target_commit']}\n"
        f"- Generated project base commit: {report['project_head']}\n\n"
        "## Managed files\n\n"
        f"{rows}\n\n"
        "## Safety\n"
        "- Only manifest-managed add/merge operations are included.\n"
        "- Delete candidates were not applied.\n"
        "- No user working-tree changes were overwritten.\n"
        "- Human review is required; this PR is never merged automatically.\n"
    )


def remove_unpublished_worktree(project: Path, worktree: Path, branch: str, parent: Path) -> None:
    git(project, "worktree", "remove", "--force", str(worktree), check=False)
    git(project, "branch", "-D", branch, check=False)
    shutil.rmtree(parent, ignore_errors=True)


def publish(
    project: Path,
    bundle: Path,
    report: dict,
    files: list[str],
    branch: str,
    base_branch: str,
    title: str,
    validation_command: str,
) -> str:
    validate_branch_name(branch)
    local_branch = subprocess.run(
        ["git", "-C", str(project), "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        check=False,
    )
    if local_branch.returncode == 0:
        raise ValueError(f"local branch already exists: {branch}")
    if git(project, "ls-remote", "--heads", "origin", f"refs/heads/{branch}"):
        raise ValueError(f"remote branch already exists: {branch}")

    auth = subprocess.run(["gh", "auth", "status"], check=False, capture_output=True, text=True)
    if auth.returncode != 0:
        raise ValueError("GitHub CLI is not authenticated; run gh auth login before --publish")
    gh_repo = subprocess.run(
        ["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
        cwd=project,
        check=False,
        capture_output=True,
        text=True,
    )
    if gh_repo.returncode != 0 or not gh_repo.stdout.strip():
        raise ValueError("GitHub CLI could not resolve the repository for origin")
    origin = git(project, "config", "--get", "remote.origin.url")
    match = re.search(r"(?:github\.com[:/])([^/]+/[^/]+?)(?:\.git)?$", origin)
    if not match or match.group(1).lower() != gh_repo.stdout.strip().lower():
        raise ValueError("origin URL does not match the GitHub repository selected by gh")

    parent = Path(tempfile.mkdtemp(prefix="orzmc-template-upgrade-"))
    worktree = parent / "checkout"
    created = False
    push_attempted = False
    pushed = False
    try:
        git(project, "worktree", "add", "-b", branch, str(worktree), base_branch)
        created = True

        for relative in files:
            rel = safe_relative_path(relative)
            source = bundle / rel
            destination = worktree / rel
            cursor = worktree
            for part in rel.parts:
                cursor = cursor / part
                if cursor.is_symlink():
                    raise ValueError(f"worktree contains a symlink path component: {relative}")
            if destination.exists() and action_for(report, relative) == "add":
                raise ValueError(f"add destination unexpectedly exists in worktree: {relative}")
            if destination.exists() and not destination.is_file():
                raise ValueError(f"worktree destination is not a regular file: {relative}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source.read_bytes())

        command = shlex.split(validation_command)
        if not command:
            raise ValueError("validation command cannot be empty")
        try:
            result = subprocess.run(command, cwd=worktree, check=False, timeout=900)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("generated project validation exceeded the 15-minute limit") from exc
        if result.returncode != 0:
            raise ValueError(f"generated project validation failed with exit code {result.returncode}")

        git(worktree, "add", "--", *files)
        staged_names = sorted(git(worktree, "diff", "--cached", "--name-only").splitlines())
        if staged_names != files:
            raise ValueError("Git staged-file set differs from the approved bundle file list")
        git(worktree, "diff", "--cached", "--check")
        git(worktree, "var", "GIT_AUTHOR_IDENT")
        git(worktree, "var", "GIT_COMMITTER_IDENT")
        git(
            worktree, "commit", "-m",
            f"chore: upgrade template {report['from_version']} to {report['to_version']}",
        )
        push_attempted = True
        git(project, "push", "-u", "origin", branch)
        pushed = True

        body = build_pr_body(report, files)
        result = subprocess.run(
            ["gh", "pr", "create", "--base", base_branch, "--head", branch, "--title", title, "--body", body],
            cwd=worktree,
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(
                "branch was pushed but PR creation failed; worktree and remote branch were preserved. "
                f"Create the PR manually with gh pr create --base {base_branch} --head {branch}. {detail}"
            )
        url = result.stdout.strip()
        git(project, "worktree", "remove", "--force", str(worktree))
        git(project, "branch", "-D", branch)
        shutil.rmtree(parent, ignore_errors=True)
        return url
    except Exception:
        if created and not push_attempted:
            remove_unpublished_worktree(project, worktree, branch, parent)
        elif created and pushed:
            print(
                f"Recovery: remote branch {branch} was pushed. Preserve worktree at {worktree} "
                "and create the PR manually if needed.",
                file=sys.stderr,
            )
        elif created and push_attempted:
            print(
                f"Recovery: a push of {branch} was attempted and did not succeed. The remote state is "
                f"unknown, so nothing was deleted: verify with 'git -C {project} ls-remote --heads origin "
                f"refs/heads/{branch}'. The local worktree is preserved at {worktree} and the local branch "
                f"{branch} was not removed.",
                file=sys.stderr,
            )
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--base-branch")
    parser.add_argument("--title")
    parser.add_argument(
        "--validation-command",
        default="./gradlew --no-daemon clean check build",
        help="command executed in the isolated worktree; parsed without a shell",
    )
    parser.add_argument("--publish", action="store_true", help="create isolated worktree, push branch and open PR")
    args = parser.parse_args(argv)

    try:
        project = args.project.resolve(strict=True)
        bundle = args.bundle.resolve(strict=True)
        report, files = validate_bundle(bundle, project)
        base_branch, origin = inspect_project(project, args.base_branch)
        branch = validate_branch_name(args.branch)
        title = args.title or f"chore: upgrade template {report['from_version']} to {report['to_version']}"
        print(json.dumps({
            "mode": "publish" if args.publish else "dry-run",
            "origin": origin,
            "base_branch": base_branch,
            "branch": branch,
            "title": title,
            "template_id": report["template_id"],
            "from_version": report["from_version"],
            "to_version": report["to_version"],
            "base_commit": report["base_commit"],
            "target_commit": report["target_commit"],
            "project_head": report["project_head"],
            "files": files,
            "project_worktree_modified": False,
            "automatic_merge": False,
        }, ensure_ascii=False, indent=2))
        if not args.publish:
            print("Dry-run only. Pass --publish to create a separate worktree, validate, push and open a PR.")
            return 0
        url = publish(project, bundle, report, files, branch, base_branch, title, args.validation_command)
        print(f"Pull request created: {url}")
        return 0
    except (OSError, ValueError, json.JSONDecodeError, RuntimeError) as exc:
        print(f"template upgrade PR: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
