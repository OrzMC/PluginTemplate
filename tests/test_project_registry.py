import json
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from scan_project_registry import scan_registry, validate_registry


TEMPLATE = {
    "schema_version": 1,
    "template": {
        "id": "org.orzmc.paper-plugin",
        "version": "1.0.0",
        "source_repository": "https://github.com/OrzMC/PluginTemplate",
    },
}


class ProjectRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.project = self.workspace / "OrzMC" / "ExamplePlugin"
        self.project.mkdir(parents=True)
        (self.project / "template-manifest.json").write_text(json.dumps(TEMPLATE), encoding="utf-8")
        self.project_id = str(uuid.uuid4())
        self.source_commit = "a" * 40
        (self.project / "project-info.json").write_text(json.dumps({
            "project_slug": "example-plugin",
            "provenance": {
                "template_id": "org.orzmc.paper-plugin",
                "template_version": "1.0.0",
                "source_repository": "https://github.com/OrzMC/PluginTemplate",
                "source_commit": self.source_commit,
                "project_id": self.project_id,
                "initialized_at": "2026-11-29T10:00:00Z",
            },
        }), encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        subprocess.run(["git", "-C", str(self.project), "config", "user.name", "Registry Test"], check=True)
        subprocess.run(["git", "-C", str(self.project), "config", "user.email", "registry-test@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(self.project), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.project), "commit", "-qm", "fixture"], check=True)

    def registry(self, **project_overrides):
        project = {"repository": "OrzMC/ExamplePlugin", "checkout": "OrzMC/ExamplePlugin"}
        project.update(project_overrides)
        return {
            "schema_version": 1,
            "template_id": "org.orzmc.paper-plugin",
            "projects": [project],
        }

    def test_scans_complete_project_provenance_without_writing(self):
        registry = validate_registry(self.registry())
        before = subprocess.run(
            ["git", "-C", str(self.project), "status", "--porcelain"],
            check=True, capture_output=True, text=True,
        ).stdout
        report = scan_registry(registry, self.workspace)
        after = subprocess.run(
            ["git", "-C", str(self.project), "status", "--porcelain"],
            check=True, capture_output=True, text=True,
        ).stdout
        item = report["projects"][0]
        self.assertTrue(report["read_only"])
        self.assertEqual(item["status"], "ok")
        self.assertEqual(item["project_id"], self.project_id)
        self.assertEqual(item["provenance"]["source_commit"], self.source_commit)
        self.assertTrue(item["git"]["clean"])
        self.assertEqual(before, after)

    def test_legacy_project_is_discovered_without_inventing_source_commit(self):
        (self.project / "project-info.json").write_text(json.dumps({"project_slug": "legacy"}), encoding="utf-8")
        report = scan_registry(validate_registry(self.registry()), self.workspace)
        item = report["projects"][0]
        self.assertEqual(item["status"], "legacy")
        self.assertIsNone(item["provenance"])
        self.assertIsNone(item["project_id"])

    def test_dirty_checkout_is_reported_without_cleaning_it(self):
        marker = self.project / "user-change.txt"
        marker.write_text("keep", encoding="utf-8")
        report = scan_registry(validate_registry(self.registry()), self.workspace)
        item = report["projects"][0]
        self.assertEqual(item["status"], "ok")
        self.assertFalse(item["git"]["clean"])
        self.assertEqual(item["git"]["dirty_entry_count"], 1)
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

    def test_workspace_under_symlinked_ancestor_is_not_unsafe(self):
        """Ancestor symlinks (macOS /var, /tmp -> /private/tmp, a symlinked home)
        must not be reported as an escaping checkout path."""
        alias = self.root / "workspace-alias"
        alias.symlink_to(self.workspace, target_is_directory=True)
        report = scan_registry(validate_registry(self.registry()), alias)
        item = report["projects"][0]
        self.assertEqual(item["status"], "ok")
        self.assertEqual(item["project_id"], self.project_id)

    def test_symlinked_checkout_component_is_still_rejected(self):
        linked = self.workspace / "OrzMC" / "LinkedPlugin"
        linked.symlink_to(self.project, target_is_directory=True)
        registry = validate_registry({
            "schema_version": 1,
            "template_id": "org.orzmc.paper-plugin",
            "projects": [{"repository": "OrzMC/LinkedPlugin", "checkout": "OrzMC/LinkedPlugin"}],
        })
        item = scan_registry(registry, self.workspace)["projects"][0]
        self.assertEqual(item["status"], "unsafe_checkout_path")

    def test_missing_checkout_is_reported(self):
        registry = validate_registry({
            "schema_version": 1,
            "template_id": "org.orzmc.paper-plugin",
            "projects": [{"repository": "OrzMC/Missing", "checkout": "OrzMC/Missing"}],
        })
        item = scan_registry(registry, self.workspace)["projects"][0]
        self.assertEqual(item["status"], "missing_checkout")

    def test_template_identity_mismatch_is_reported(self):
        data = dict(TEMPLATE)
        data["template"] = dict(TEMPLATE["template"], id="org.example.other")
        (self.project / "template-manifest.json").write_text(json.dumps(data), encoding="utf-8")
        item = scan_registry(validate_registry(self.registry()), self.workspace)["projects"][0]
        self.assertEqual(item["status"], "template_mismatch")

    def test_symlinked_manifest_is_rejected(self):
        outside = self.root / "outside.json"
        outside.write_text(json.dumps(TEMPLATE), encoding="utf-8")
        (self.project / "template-manifest.json").unlink()
        (self.project / "template-manifest.json").symlink_to(outside)
        item = scan_registry(validate_registry(self.registry()), self.workspace)["projects"][0]
        self.assertEqual(item["status"], "manifest_invalid")

    def test_registry_rejects_path_traversal_and_duplicate_repositories(self):
        with self.assertRaisesRegex(ValueError, "unsafe path"):
            validate_registry(self.registry(checkout="../outside"))
        duplicate = self.registry()
        duplicate["projects"].append({"repository": "orzmc/exampleplugin", "checkout": "other"})
        with self.assertRaisesRegex(ValueError, "duplicate repository"):
            validate_registry(duplicate)

    def test_registry_project_id_mismatch_is_visible(self):
        other_id = str(uuid.uuid4())
        item = scan_registry(validate_registry(self.registry(project_id=other_id)), self.workspace)["projects"][0]
        self.assertEqual(item["status"], "provenance_mismatch")
        self.assertEqual(item["project_id"], self.project_id)
        self.assertTrue(any("registry project_id differs" in x for x in item["warnings"]))


if __name__ == "__main__":
    unittest.main()
