#!/usr/bin/env python3
"""End-to-end disposable acceptance for local registry, GitHub discovery and drift reporting."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_ID = "org.orzmc.paper-plugin"
TEMPLATE_REPOSITORY = "https://github.com/OrzMC/PluginTemplate"
TARGET_VERSION = "1.2.0"
TARGET_COMMIT = "c" * 40
BASE_VERSION = "1.0.0"
BASE_COMMIT = "b" * 40


def run(command: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(command)}\n"
            f"stdout:\n{result.stdout[-3000:]}\nstderr:\n{result.stderr[-3000:]}"
        )
    return result


def template_manifest(version: str, template_id: str = TEMPLATE_ID) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "template": {
            "id": template_id,
            "version": version,
            "source_repository": TEMPLATE_REPOSITORY if template_id == TEMPLATE_ID else "https://github.com/Other/Template",
        },
    }


def project_info(version: str, source_commit: str) -> dict[str, Any]:
    return {
        "project_slug": "acceptance-project",
        "provenance": {
            "template_id": TEMPLATE_ID,
            "template_version": version,
            "source_repository": TEMPLATE_REPOSITORY,
            "source_commit": source_commit,
            "project_id": str(uuid.uuid4()),
            "initialized_at": "2026-11-29T10:00:00Z",
        },
    }


def create_project(workspace: Path, name: str, version: str,
                   source_commit: str, with_provenance: bool = True,
                   template_id: str = TEMPLATE_ID, dirty: bool = False) -> Path:
    path = workspace / "OrzMC" / name
    path.mkdir(parents=True)
    (path / "template-manifest.json").write_text(
        json.dumps(template_manifest(version, template_id), indent=2), encoding="utf-8"
    )
    info = project_info(version, source_commit) if with_provenance and template_id == TEMPLATE_ID else {"project_slug": name}
    (path / "project-info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    run(["git", "init", "-q", str(path)])
    run(["git", "-C", str(path), "config", "user.name", "Registry Acceptance"])
    run(["git", "-C", str(path), "config", "user.email", "registry-acceptance@example.invalid"])
    run(["git", "-C", str(path), "add", "."])
    run(["git", "-C", str(path), "commit", "-qm", "disposable acceptance fixture"])
    if dirty:
        (path / "user-change.txt").write_text("must remain untouched\n", encoding="utf-8")
    return path


def git_status(path: Path) -> str:
    return run(["git", "-C", str(path), "status", "--porcelain=v1", "--untracked-files=all"]).stdout


def fake_gh_source() -> str:
    return StringRawFakeGH


StringRawFakeGH = r'''#!/usr/bin/env python3
import base64
import json
import os
import sys
from urllib.parse import unquote

fixture = json.load(open(os.environ["REGISTRY_ACCEPTANCE_FIXTURE"], encoding="utf-8"))
args = sys.argv[1:]
if not args or args[0] != "api":
    sys.stderr.write("only read-only gh api requests are supported\n")
    sys.exit(2)
endpoint = args[-1]
if endpoint == "user":
    print(json.dumps({"login": "registry-acceptance"}))
    sys.exit(0)
if endpoint.startswith("orgs/") and "/repos?" in endpoint:
    print(json.dumps([fixture["repositories"]]))
    sys.exit(0)
if "/contents/" in endpoint:
    prefix, rest = endpoint.split("/contents/", 1)
    repository = prefix[len("repos/"):]
    file_path, ref = rest.split("?ref=", 1)
    ref = unquote(ref)
    data = fixture["files"].get(repository, {}).get(file_path)
    if data is None:
        sys.stderr.write("gh: Not Found (HTTP 404)\n")
        sys.exit(1)
    encoded = base64.b64encode(json.dumps(data).encode("utf-8")).decode("ascii")
    print(json.dumps({"encoding": "base64", "content": encoded}))
    sys.exit(0)
if "/compare/" in endpoint:
    comparison = endpoint.split("/compare/", 1)[1]
    data = fixture["comparisons"].get(comparison)
    if data is None:
        sys.stderr.write("gh: Not Found (HTTP 404)\n")
        sys.exit(1)
    print(json.dumps(data))
    sys.exit(0)
sys.stderr.write("unsupported read-only acceptance endpoint\n")
sys.exit(2)
'''


def run_acceptance() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="p5-5-4-project-registry-") as temp:
        root = Path(temp)
        workspace = root / "workspace"
        workspace.mkdir()
        current = create_project(workspace, "CurrentLocal", TARGET_VERSION, TARGET_COMMIT)
        behind = create_project(workspace, "BehindLocal", BASE_VERSION, BASE_COMMIT)
        legacy = create_project(workspace, "LegacyLocal", BASE_VERSION, BASE_COMMIT, with_provenance=False)
        dirty = create_project(workspace, "DirtyLocal", TARGET_VERSION, TARGET_COMMIT, dirty=True)
        mismatch = create_project(workspace, "MismatchLocal", BASE_VERSION, BASE_COMMIT, template_id="org.example.other")

        entries = [
            {"repository": f"OrzMC/{name}", "checkout": f"OrzMC/{name}"}
            for name in ("CurrentLocal", "BehindLocal", "LegacyLocal", "DirtyLocal", "MismatchLocal", "MissingLocal")
        ]
        registry_path = root / "registry.json"
        registry_path.write_text(json.dumps({
            "schema_version": 1, "template_id": TEMPLATE_ID, "projects": entries,
        }, indent=2), encoding="utf-8")

        before = {path.name: git_status(path) for path in (current, behind, legacy, dirty, mismatch)}
        local = json.loads(run([
            sys.executable, str(ROOT / "scripts/scan_project_registry.py"),
            "--registry", str(registry_path), "--workspace-root", str(workspace), "--format", "json",
        ]).stdout)
        local_items = {item["repository"].split("/")[-1]: item for item in local["projects"]}

        remote_repositories = [
            {"full_name": "OrzMC/PluginTemplate", "html_url": "https://github.com/OrzMC/PluginTemplate",
             "default_branch": "main", "private": False, "archived": False, "fork": False},
            {"full_name": "OrzMC/CurrentRemote", "html_url": "https://github.com/OrzMC/CurrentRemote",
             "default_branch": "main", "private": False, "archived": False, "fork": False},
            {"full_name": "OrzMC/BehindRemote", "html_url": "https://github.com/OrzMC/BehindRemote",
             "default_branch": "main", "private": True, "archived": False, "fork": False},
            {"full_name": "OrzMC/LegacyRemote", "html_url": "https://github.com/OrzMC/LegacyRemote",
             "default_branch": "main", "private": False, "archived": False, "fork": False},
            {"full_name": "OrzMC/OtherTemplate", "html_url": "https://github.com/OrzMC/OtherTemplate",
             "default_branch": "main", "private": False, "archived": False, "fork": False},
            {"full_name": "OrzMC/ArchivedPlugin", "html_url": "https://github.com/OrzMC/ArchivedPlugin",
             "default_branch": "main", "private": False, "archived": True, "fork": False},
        ]
        files = {
            "OrzMC/PluginTemplate": {"template-manifest.json": template_manifest(TARGET_VERSION)},
            "OrzMC/CurrentRemote": {
                "template-manifest.json": template_manifest(TARGET_VERSION),
                "project-info.json": project_info(TARGET_VERSION, TARGET_COMMIT),
            },
            "OrzMC/BehindRemote": {
                "template-manifest.json": template_manifest(BASE_VERSION),
                "project-info.json": project_info(BASE_VERSION, BASE_COMMIT),
            },
            "OrzMC/LegacyRemote": {"template-manifest.json": template_manifest(BASE_VERSION)},
            "OrzMC/OtherTemplate": {"template-manifest.json": template_manifest(BASE_VERSION, "org.example.other")},
        }
        fixture_path = root / "gh-fixture.json"
        fixture_path.write_text(json.dumps({
            "repositories": remote_repositories,
            "files": files,
            "comparisons": {
                f"{BASE_COMMIT}...{TARGET_COMMIT}": {"status": "ahead", "ahead_by": 4, "behind_by": 0},
            },
        }), encoding="utf-8")
        fake_bin = root / "bin"
        fake_bin.mkdir()
        gh = fake_bin / "gh"
        gh.write_text(fake_gh_source(), encoding="utf-8")
        gh.chmod(0o755)
        env = dict(os.environ)
        env["PATH"] = str(fake_bin) + os.pathsep + env.get("PATH", "")
        env["REGISTRY_ACCEPTANCE_FIXTURE"] = str(fixture_path)

        remote = json.loads(run([
            sys.executable, str(ROOT / "scripts/discover_github_projects.py"),
            "--registry", str(registry_path), "--org", "OrzMC",
            "--visibility", "all", "--format", "json",
        ], env).stdout)
        discovery_path = root / "remote-discovery.json"
        discovery_path.write_text(json.dumps(remote), encoding="utf-8")
        drift = json.loads(run([
            sys.executable, str(ROOT / "scripts/template_drift_report.py"),
            "--discovery-report", str(discovery_path),
            "--template-repository", "OrzMC/PluginTemplate",
            "--target-version", TARGET_VERSION,
            "--target-commit", TARGET_COMMIT,
            "--format", "json",
        ], env).stdout)
        remote_items = {item["repository"].split("/")[-1]: item for item in remote["projects"]}
        drift_items = {item["repository"].split("/")[-1]: item for item in drift["projects"]}
        after = {path.name: git_status(path) for path in (current, behind, legacy, dirty, mismatch)}

        checks = {
            "local_current_detected": local_items["CurrentLocal"]["status"] == "ok",
            "local_behind_baseline_present": local_items["BehindLocal"]["provenance"]["source_commit"] == BASE_COMMIT,
            "legacy_source_remains_unknown": local_items["LegacyLocal"]["status"] == "legacy",
            "dirty_worktree_reported": local_items["DirtyLocal"]["git"]["clean"] is False,
            "template_mismatch_reported": local_items["MismatchLocal"]["status"] == "template_mismatch",
            "missing_checkout_reported": local_items["MissingLocal"]["status"] == "missing_checkout",
            "template_source_repo_excluded": "PluginTemplate" not in remote_items,
            "non_matching_template_excluded": "OtherTemplate" not in remote_items,
            "archived_repo_skipped": remote["summary"]["archived_skipped"] == 1,
            "remote_current_detected": remote_items["CurrentRemote"]["status"] == "ok",
            "remote_behind_detected": drift_items["BehindRemote"]["status"] == "behind",
            "remote_current_classified": drift_items["CurrentRemote"]["status"] == "current",
            "remote_legacy_unknown": drift_items["LegacyRemote"]["status"] == "unknown",
            "dirty_worktree_unchanged": before == after,
            "no_project_files_modified": all(before[name] == after[name] for name in before),
            "all_scans_read_only": local["read_only"] and remote["read_only"] and drift["read_only"],
        }
        return {
            "acceptance": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks,
            "local_summary": local["summary"],
            "remote_summary": remote["summary"],
            "drift_summary": drift["summary"],
            "scope": "disposable local Git repositories and a fake read-only GitHub CLI; no network or real downstream repository access",
        }


def main() -> int:
    try:
        report = run_acceptance()
    except Exception as exc:
        print(json.dumps({"acceptance": "FAIL", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["acceptance"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
