import json
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from plan_registered_projects import plan_projects
from scan_project_registry import scan_registry, validate_registry


TEMPLATE_ID = "org.orzmc.paper-plugin"
TEMPLATE_REPOSITORY = "https://github.com/OrzMC/PluginTemplate"
PROTECTED = [
    ".git/**", "**/.env", "**/.env.*", "**/*.jks", "**/*.keystore",
    "**/secrets/**", "**/server.properties", "**/eula.txt", "**/world/**",
]


def run_git(root, *args):
    result = subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True)
    return result.stdout.strip()


def manifest(version):
    return {
        "schema_version": 1,
        "template": {"id": TEMPLATE_ID, "version": version, "source_repository": TEMPLATE_REPOSITORY},
        "upgrade_policy": {
            "default_ownership": "user",
            "managed_update_strategy": "three_way_merge_only",
            "on_conflict": "stop_and_report",
            "never_force_overwrite": True,
            "managed_paths": ["src/**"],
            "protected_paths": PROTECTED,
        },
    }


class RegisteredProjectPlannerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.template_repo = self.root / "PluginTemplate"
        self.template_repo.mkdir()
        (self.template_repo / "src").mkdir()
        (self.template_repo / "template-manifest.json").write_text(json.dumps(manifest("1.0.0")), encoding="utf-8")
        (self.template_repo / "src/main.txt").write_text("base content\n", encoding="utf-8")
        run_git(self.template_repo, "init", "-q")
        run_git(self.template_repo, "config", "user.name", "Planner Test")
        run_git(self.template_repo, "config", "user.email", "planner-test@example.invalid")
        run_git(self.template_repo, "add", ".")
        run_git(self.template_repo, "commit", "-qm", "template base")
        self.base_commit = run_git(self.template_repo, "rev-parse", "HEAD")
        run_git(self.template_repo, "remote", "add", "origin", "https://github.com/OrzMC/PluginTemplate.git")

        (self.template_repo / "template-manifest.json").write_text(json.dumps(manifest("1.1.0")), encoding="utf-8")
        (self.template_repo / "src/main.txt").write_text("target content\n", encoding="utf-8")
        (self.template_repo / "src/new.txt").write_text("new template file\n", encoding="utf-8")
        run_git(self.template_repo, "add", ".")
        run_git(self.template_repo, "commit", "-qm", "template target")
        self.target_commit = run_git(self.template_repo, "rev-parse", "HEAD")

        self.project = self.workspace / "OrzMC" / "ExamplePlugin"
        self.project.mkdir(parents=True)
        (self.project / "src").mkdir()
        (self.project / "template-manifest.json").write_text(json.dumps(manifest("1.0.0")), encoding="utf-8")
        (self.project / "src/main.txt").write_text("base content\n", encoding="utf-8")
        self.project_info = {
            "project_slug": "example-plugin",
            "package_name": "cn.example.plugin",
            "package_path": "cn/example/plugin",
            "provenance": {
                "template_id": TEMPLATE_ID,
                "template_version": "1.0.0",
                "source_repository": TEMPLATE_REPOSITORY,
                "source_commit": self.base_commit,
                "project_id": str(uuid.uuid4()),
                "initialized_at": "2026-11-29T10:00:00Z",
            },
        }
        (self.project / "project-info.json").write_text(json.dumps(self.project_info), encoding="utf-8")
        run_git(self.project, "init", "-q")
        run_git(self.project, "config", "user.name", "Planner Test")
        run_git(self.project, "config", "user.email", "planner-test@example.invalid")
        run_git(self.project, "add", ".")
        run_git(self.project, "commit", "-qm", "generated project baseline")

        self.registry = validate_registry({
            "schema_version": 1,
            "template_id": TEMPLATE_ID,
            "projects": [{"repository": "OrzMC/ExamplePlugin", "checkout": "OrzMC/ExamplePlugin"}],
        })
        self.discovery = scan_registry(self.registry, self.workspace)
        self.drift = {
            "schema_version": 1,
            "template_id": TEMPLATE_ID,
            "target": {
                "repository": "OrzMC/PluginTemplate",
                "template_id": TEMPLATE_ID,
                "version": "1.1.0",
                "commit": self.target_commit,
            },
            "projects": [{
                "repository": "OrzMC/ExamplePlugin",
                "status": "behind",
                "source_version": "1.0.0",
                "source_commit": self.base_commit,
            }],
        }

    def test_behind_project_gets_read_only_plan(self):
        before_head = run_git(self.project, "rev-parse", "HEAD")
        before_status = run_git(self.project, "status", "--porcelain", "--untracked-files=all")
        report = plan_projects(self.discovery, self.drift, self.workspace, self.template_repo)
        item = report["projects"][0]
        self.assertTrue(report["read_only"])
        self.assertFalse(report["project_writes"])
        self.assertEqual(item["status"], "plan_ready")
        self.assertEqual(item["plan_summary"], {"update": 1, "add": 1})
        self.assertEqual(run_git(self.project, "rev-parse", "HEAD"), before_head)
        self.assertEqual(run_git(self.project, "status", "--porcelain", "--untracked-files=all"), before_status)

    def test_dirty_project_is_blocked_without_cleanup(self):
        marker = self.project / "local-change.txt"
        marker.write_text("preserve\n", encoding="utf-8")
        report = plan_projects(self.discovery, self.drift, self.workspace, self.template_repo)
        item = report["projects"][0]
        self.assertEqual(item["status"], "blocked")
        self.assertTrue(marker.exists())
        self.assertIn("dirty", item["reason"])

    def test_missing_historical_template_commit_is_unknown(self):
        unknown = "d" * 40
        self.discovery["projects"][0]["provenance"]["source_commit"] = unknown
        self.drift["projects"][0]["source_commit"] = unknown
        report = plan_projects(self.discovery, self.drift, self.workspace, self.template_repo)
        self.assertEqual(report["projects"][0]["status"], "unknown")

    def test_source_commit_disagreement_is_blocked(self):
        self.drift["projects"][0]["source_commit"] = "e" * 40
        report = plan_projects(self.discovery, self.drift, self.workspace, self.template_repo)
        self.assertEqual(report["projects"][0]["status"], "blocked")

    def test_current_project_does_not_run_planner(self):
        self.drift["projects"][0]["status"] = "current"
        self.drift["projects"][0]["source_commit"] = self.target_commit
        report = plan_projects(self.discovery, self.drift, self.workspace, self.template_repo)
        self.assertEqual(report["projects"][0]["status"], "current")

    def test_template_origin_must_match_target_repository(self):
        run_git(self.template_repo, "remote", "set-url", "origin", "https://github.com/Other/Template.git")
        with self.assertRaisesRegex(ValueError, "origin does not match"):
            plan_projects(self.discovery, self.drift, self.workspace, self.template_repo)


if __name__ == "__main__":
    unittest.main()
