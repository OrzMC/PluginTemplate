import json
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from plan_registered_projects import plan_projects
from scan_project_registry import scan_registry, validate_registry
from template_drift_report import build_drift_report


TEMPLATE_ID = "org.orzmc.paper-plugin"
TEMPLATE_REPOSITORY = "https://github.com/OrzMC/PluginTemplate"
PROTECTED = [
    ".git/**", "**/.env", "**/.env.*", "**/*.jks", "**/*.keystore",
    "**/secrets/**", "**/server.properties", "**/eula.txt", "**/world/**",
]


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def manifest(version: str) -> dict:
    return {
        "schema_version": 1,
        "template": {
            "id": TEMPLATE_ID,
            "version": version,
            "source_repository": TEMPLATE_REPOSITORY,
        },
        "upgrade_policy": {
            "default_ownership": "user",
            "managed_update_strategy": "three_way_merge_only",
            "on_conflict": "stop_and_report",
            "never_force_overwrite": True,
            "managed_paths": ["src/**"],
            "protected_paths": PROTECTED,
        },
    }


class MultiProjectPlannerAcceptanceTests(unittest.TestCase):
    """Exercise Registry -> drift -> multi-project planner using disposable repositories."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="p5-6-1-planner-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.template = self.root / "PluginTemplate"
        (self.template / "src").mkdir(parents=True)
        (self.template / "template-manifest.json").write_text(
            json.dumps(manifest("1.0.0"), indent=2) + "\n", encoding="utf-8"
        )
        (self.template / "src/Plugin.java").write_text(
            "class Plugin {\n    String message = \"base\";\n}\n", encoding="utf-8"
        )
        git(self.template, "init", "-q")
        git(self.template, "config", "user.name", "Planner Acceptance")
        git(self.template, "config", "user.email", "planner-acceptance@example.invalid")
        git(self.template, "add", ".")
        git(self.template, "commit", "-qm", "template base")
        self.base_commit = git(self.template, "rev-parse", "HEAD")
        git(self.template, "remote", "add", "origin", "https://github.com/OrzMC/PluginTemplate.git")

        (self.template / "template-manifest.json").write_text(
            json.dumps(manifest("1.1.0"), indent=2) + "\n", encoding="utf-8"
        )
        (self.template / "src/Plugin.java").write_text(
            "class Plugin {\n    String message = \"target\";\n}\n", encoding="utf-8"
        )
        (self.template / "src/NewFeature.java").write_text(
            "class NewFeature {}\n", encoding="utf-8"
        )
        git(self.template, "add", ".")
        git(self.template, "commit", "-qm", "template target")
        self.target_commit = git(self.template, "rev-parse", "HEAD")

        self._create_project(
            "BehindPlugin", "1.0.0", self.base_commit,
            {"src/Plugin.java": "class Plugin {\n    String message = \"base\";\n}\n",
             "README-local.md": "user-owned content\n"},
        )
        self._create_project(
            "ConflictPlugin", "1.0.0", self.base_commit,
            {"src/Plugin.java": "class Plugin {\n    String message = \"user\";\n}\n"},
        )
        self._create_project(
            "CurrentPlugin", "1.1.0", self.target_commit,
            {"src/Plugin.java": "class Plugin {\n    String message = \"target\";\n}\n",
             "src/NewFeature.java": "class NewFeature {}\n"},
        )
        self._create_project(
            "DirtyPlugin", "1.0.0", self.base_commit,
            {"src/Plugin.java": "class Plugin {\n    String message = \"base\";\n}\n"},
            dirty=True,
        )
        self._create_project(
            "LegacyPlugin", "1.0.0", None,
            {"src/Plugin.java": "class Plugin {\n    String message = \"base\";\n}\n"},
        )
        self._create_project(
            "MismatchPlugin", "1.0.0", self.base_commit,
            {"src/Plugin.java": "class Plugin {\n    String message = \"base\";\n}\n"},
            provenance_version="0.9.0",
        )

        self.registry = validate_registry({
            "schema_version": 1,
            "template_id": TEMPLATE_ID,
            "projects": [
                {"repository": f"OrzMC/{name}", "checkout": f"OrzMC/{name}"}
                for name in (
                    "BehindPlugin", "ConflictPlugin", "CurrentPlugin",
                    "DirtyPlugin", "LegacyPlugin", "MismatchPlugin",
                )
            ] + [{"repository": "OrzMC/MissingPlugin", "checkout": "OrzMC/MissingPlugin"}],
        })

    def _create_project(self, name, version, source_commit, files, dirty=False,
                        provenance_version=None):
        project = self.workspace / "OrzMC" / name
        project.mkdir(parents=True)
        (project / "template-manifest.json").write_text(
            json.dumps(manifest(version), indent=2) + "\n", encoding="utf-8"
        )
        info = {"project_slug": name.lower(), "package_name": "cn.example.plugin",\n                "package_path": "cn/example/plugin"}
        if source_commit is not None:
            info["provenance"] = {
                "template_id": TEMPLATE_ID,
                "template_version": provenance_version or version,
                "source_repository": TEMPLATE_REPOSITORY,
                "source_commit": source_commit,
                "project_id": str(uuid.uuid4()),
                "initialized_at": "2026-11-29T10:00:00Z",
            }
        (project / "project-info.json").write_text(
            json.dumps(info, indent=2) + "\n", encoding="utf-8"
        )
        for relative, value in files.items():
            path = project / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value, encoding="utf-8")
        git(project, "init", "-q")
        git(project, "config", "user.name", "Planner Acceptance")
        git(project, "config", "user.email", "planner-acceptance@example.invalid")
        git(project, "add", ".")
        git(project, "commit", "-qm", "generated project baseline")
        if dirty:
            (project / "uncommitted-user-change.txt").write_text(
                "preserve this uncommitted file\n", encoding="utf-8"
            )

    def _snapshot(self):
        result = {}
        for path in sorted(self.workspace.rglob("*")):
            if ".git" in path.parts or not path.is_file():
                continue
            result[path.relative_to(self.workspace).as_posix()] = path.read_bytes()
        for git_dir in sorted(self.workspace.rglob(".git")):
            if git_dir.is_dir():
                project = git_dir.parent
                key = project.relative_to(self.workspace).as_posix()
                result[f"{key}/.git-state"] = (
                    git(project, "rev-parse", "HEAD"),
                    git(project, "status", "--porcelain", "--untracked-files=all"),
                )
        return result

    def test_multi_project_registry_drift_and_planning_are_read_only(self):
        inventory = scan_registry(self.registry, self.workspace)
        self.assertTrue(inventory["read_only"])

        comparisons = []

        def fake_api(endpoint, paginate=False):
            comparisons.append(endpoint)
            if self.base_commit in endpoint:
                return {"status": "ahead", "ahead_by": 4, "behind_by": 0}
            raise AssertionError(f"unexpected commit comparison: {endpoint}")

        target = {
            "repository": "OrzMC/PluginTemplate",
            "template_id": TEMPLATE_ID,
            "version": "1.1.0",
            "commit": self.target_commit,
        }
        drift = build_drift_report(inventory, target, api=fake_api)
        before = self._snapshot()
        report = plan_projects(inventory, drift, self.workspace, self.template)

        projects = {item["repository"].rsplit("/", 1)[-1]: item for item in report["projects"]}
        self.assertEqual(report["summary"]["projects"], 7)
        self.assertTrue(report["read_only"])
        self.assertFalse(report["project_writes"])
        self.assertFalse(report["network_access"])
        self.assertFalse(report["automatic_apply_allowed"])

        self.assertEqual(projects["BehindPlugin"]["status"], "plan_ready")
        self.assertEqual(projects["CurrentPlugin"]["status"], "current")
        self.assertEqual(projects["DirtyPlugin"]["status"], "blocked")
        self.assertEqual(projects["LegacyPlugin"]["status"], "unknown")
        self.assertEqual(projects["MismatchPlugin"]["status"], "blocked")
        self.assertEqual(projects["MissingPlugin"]["status"], "unknown")
        self.assertEqual(projects["ConflictPlugin"]["status"], "plan_ready")

        behind_entries = projects["BehindPlugin"]["plan_entries"]
        self.assertIn("src/Plugin.java", [entry["path"] for entry in behind_entries])
        conflict_entries = projects["ConflictPlugin"]["plan_entries"]
        self.assertIn("src/Plugin.java", [entry["path"] for entry in conflict_entries])
        self.assertEqual(len(comparisons), 1, "projects sharing one base commit should share one ancestry comparison")

        after = self._snapshot()
        self.assertEqual(before, after, "planning must not change any project file, HEAD or worktree state")
        self.assertEqual(
            (self.workspace / "OrzMC/BehindPlugin/README-local.md").read_text(encoding="utf-8"),
            "user-owned content\n",
        )
        self.assertTrue(
            (self.workspace / "OrzMC/DirtyPlugin/uncommitted-user-change.txt").exists()
        )


if __name__ == "__main__":
    unittest.main()
