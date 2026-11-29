import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from scan_project_registry import scan_registry, validate_registry
from template_drift_report import build_drift_report


TEMPLATE_ID = "org.orzmc.paper-plugin"
TEMPLATE_REPOSITORY = "OrzMC/PluginTemplate"
TEMPLATE_URL = f"https://github.com/{TEMPLATE_REPOSITORY}"
TARGET_COMMIT = "a" * 40
BEHIND_COMMIT = "b" * 40
DIVERGED_COMMIT = "c" * 40
DIRTY_COMMIT = "d" * 40
MISMATCH_COMMIT = "e" * 40


class DisposableMultiProjectAcceptanceTests(unittest.TestCase):
    """Exercise Registry -> drift report with isolated, disposable Git projects."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="p5-5-4-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.entries = []

        self._project("CurrentPlugin", "1.2.0", TARGET_COMMIT)
        self._project("BehindPlugin", "1.0.0", BEHIND_COMMIT)
        self._project("CustomizedPlugin", "1.0.0", BEHIND_COMMIT,
                      custom_file=("user-owned.txt", "keep this committed user content"))
        self._project("LegacyPlugin", "1.0.0", None)
        self._project("DirtyPlugin", "1.0.0", DIRTY_COMMIT, dirty=True)
        self._project("MismatchPlugin", "1.0.0", MISMATCH_COMMIT,
                      provenance_version="0.9.0")
        self._project("DivergedPlugin", "1.0.0", DIVERGED_COMMIT)

        self.registry_path = self.root / "registry.json"
        self.registry_path.write_text(json.dumps({
            "schema_version": 1,
            "template_id": TEMPLATE_ID,
            "projects": self.entries,
        }, indent=2) + "\n", encoding="utf-8")
        self.registry = validate_registry(json.loads(self.registry_path.read_text(encoding="utf-8")))

    def _git(self, project: Path, *args):
        subprocess.run(["git", "-C", str(project), *args], check=True,
                       capture_output=True, text=True)

    def _project(self, name, version, source_commit, custom_file=None,
                 dirty=False, provenance_version=None):
        project = self.workspace / "OrzMC" / name
        project.mkdir(parents=True)
        manifest = {
            "schema_version": 1,
            "template": {
                "id": TEMPLATE_ID,
                "version": version,
                "source_repository": TEMPLATE_URL,
            },
        }
        (project / "template-manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        if source_commit is None:
            info = {"project_slug": name.lower()}
        else:
            info = {
                "project_slug": name.lower(),
                "provenance": {
                    "template_id": TEMPLATE_ID,
                    "template_version": provenance_version or version,
                    "source_repository": TEMPLATE_URL,
                    "source_commit": source_commit,
                    "project_id": str(uuid.uuid4()),
                    "initialized_at": "2026-11-29T10:00:00Z",
                },
            }
        (project / "project-info.json").write_text(
            json.dumps(info, indent=2) + "\n", encoding="utf-8"
        )
        if custom_file:
            (project / custom_file[0]).write_text(custom_file[1], encoding="utf-8")

        subprocess.run(["git", "init", "-q", str(project)], check=True)
        self._git(project, "config", "user.name", "P5.5.4 Acceptance")
        self._git(project, "config", "user.email", "p5-5-4@example.invalid")
        self._git(project, "add", ".")
        self._git(project, "commit", "-qm", "disposable fixture")
        if dirty:
            (project / "uncommitted-user-change.txt").write_text("must remain untouched", encoding="utf-8")

        self.entries.append({
            "repository": f"OrzMC/{name}",
            "checkout": f"OrzMC/{name}",
        })

    def _snapshot(self):
        snapshot = {}
        for path in sorted(self.workspace.rglob("*")):
            if ".git" in path.parts or not path.is_file():
                continue
            relative = path.relative_to(self.workspace).as_posix()
            snapshot[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
        snapshot["registry.json"] = hashlib.sha256(self.registry_path.read_bytes()).hexdigest()
        for project in sorted(p for p in self.workspace.rglob(".git") if p.is_dir()):
            root = project.parent
            head = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            status = subprocess.run(
                ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all"],
                check=True, capture_output=True, text=True,
            ).stdout
            snapshot[f"{root.relative_to(self.workspace).as_posix()}/.git-state"] = (head, status)
        return snapshot

    def test_disposable_multi_project_registry_and_drift_matrix_is_read_only(self):
        before = self._snapshot()
        inventory = scan_registry(self.registry, self.workspace)
        self.assertTrue(inventory["read_only"])
        self.assertEqual(inventory["summary"]["registered"], 7)

        calls = []
        def api(endpoint, paginate=False):
            calls.append(endpoint)
            if BEHIND_COMMIT in endpoint:
                return {"status": "ahead", "ahead_by": 8, "behind_by": 0}
            if DIVERGED_COMMIT in endpoint:
                return {"status": "diverged", "ahead_by": 2, "behind_by": 5}
            raise AssertionError(f"unexpected comparison request: {endpoint}")

        target = {
            "repository": TEMPLATE_REPOSITORY,
            "template_id": TEMPLATE_ID,
            "version": "1.2.0",
            "commit": TARGET_COMMIT,
        }
        report = build_drift_report(inventory, target, api=api)
        actual = {item["repository"].rsplit("/", 1)[-1]: item for item in report["projects"]}

        self.assertEqual(actual["CurrentPlugin"]["status"], "current")
        self.assertEqual(actual["BehindPlugin"]["status"], "behind")
        self.assertEqual(actual["CustomizedPlugin"]["status"], "behind")
        self.assertEqual(actual["LegacyPlugin"]["status"], "unknown")
        self.assertEqual(actual["DirtyPlugin"]["status"], "blocked")
        self.assertEqual(actual["MismatchPlugin"]["status"], "blocked")
        self.assertEqual(actual["DivergedPlugin"]["status"], "blocked")
        self.assertIn("dirty", actual["DirtyPlugin"]["reason"])
        self.assertEqual(report["summary"]["projects"], 7)
        # The two projects with the same source commit share one ancestry request.
        self.assertEqual(len(calls), 2)
        self.assertEqual(report["summary"]["unique_commit_comparisons"], 2)

        after = self._snapshot()
        self.assertEqual(before, after, "Registry and drift reporting must not mutate disposable projects")
        self.assertEqual(
            (self.workspace / "OrzMC" / "CustomizedPlugin" / "user-owned.txt").read_text(encoding="utf-8"),
            "keep this committed user content",
        )
        self.assertEqual(
            (self.workspace / "OrzMC" / "DirtyPlugin" / "uncommitted-user-change.txt").read_text(encoding="utf-8"),
            "must remain untouched",
        )


if __name__ == "__main__":
    unittest.main()
