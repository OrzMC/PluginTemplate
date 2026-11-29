import json
import shutil
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from prepare_template_upgrade import prepare_changes, write_staging_bundle


PROTECTED = [
    ".git/**", "**/.env", "**/.env.*", "**/*.jks", "**/*.keystore",
    "**/secrets/**", "**/server.properties", "**/eula.txt", "**/world/**",
]


def manifest(version):
    return {
        "schema_version": 1,
        "template": {
            "id": "org.example.paper-plugin",
            "version": version,
            "source_repository": "https://github.com/example/plugin-template",
        },
        "upgrade_policy": {
            "default_ownership": "user",
            "managed_update_strategy": "three_way_merge_only",
            "on_conflict": "stop_and_report",
            "never_force_overwrite": True,
            "managed_paths": ["template-manifest.json", "scripts/**"],
            "protected_paths": PROTECTED,
        },
    }


class TemplateUpgradeStagingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.base = self.root / "base"
        self.target = self.root / "target"
        self.project = self.root / "project"
        for path in (self.base, self.target, self.project):
            (path / "scripts").mkdir(parents=True)
        self.write_template(self.base, "1.0.0")
        self.write_template(self.target, "1.1.0")
        shutil.copytree(self.base, self.project, dirs_exist_ok=True)
        (self.project / "project-info.json").write_text(json.dumps({
            "project_slug": "example-project",
            "plugin_name": "ExamplePlugin",
            "package_name": "com.example.plugin",
            "package_path": "com/example/plugin",
            "command_name": "example",
            "permission_prefix": "example.plugin",
            "project_version": "1.0.0",
            "description": "Example plugin",
            "description_yaml": '"Example plugin"',
            "author": "Example Authors",
            "license": "MIT",
        }), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def write_template(self, root, version):
        (root / "template-manifest.json").write_text(
            json.dumps(manifest(version), indent=2) + "\n", encoding="utf-8"
        )
        (root / "scripts/tool.properties").write_text(
            "left=base\nmiddle=base\nright=base\n", encoding="utf-8"
        )

    def refresh_project_manifest(self):
        (self.project / "template-manifest.json").write_text(
            json.dumps(manifest("1.0.0"), indent=2) + "\n", encoding="utf-8"
        )

    def test_disjoint_edits_merge_into_external_bundle_only(self):
        (self.target / "scripts/tool.properties").write_text(
            "left=template\nmiddle=base\nright=base\n", encoding="utf-8"
        )
        (self.project / "scripts/tool.properties").write_text(
            "left=base\nmiddle=base\nright=user\n", encoding="utf-8"
        )
        before = (self.project / "scripts/tool.properties").read_bytes()

        changes, report = prepare_changes(self.base, self.target, self.project)

        merged = changes["scripts/tool.properties"].decode("utf-8")
        self.assertIn("left=template", merged)
        self.assertIn("right=user", merged)
        self.assertFalse(report["project_modified"])
        self.assertFalse(report["deletions_applied"])
        self.assertEqual((self.project / "scripts/tool.properties").read_bytes(), before)

        output = self.root / "upgrade-bundle"
        write_staging_bundle(output, changes, report, self.project)
        self.assertEqual((output / "scripts/tool.properties").read_text(), merged)
        self.assertTrue((output / "upgrade-report.json").is_file())
        self.assertEqual((self.project / "scripts/tool.properties").read_bytes(), before)

    def test_conflict_aborts_every_change_before_staging(self):
        (self.target / "scripts/tool.properties").write_text(
            "left=template\nmiddle=base\nright=base\n", encoding="utf-8"
        )
        (self.project / "scripts/tool.properties").write_text(
            "left=user\nmiddle=base\nright=base\n", encoding="utf-8"
        )
        output = self.root / "must-not-exist"
        with self.assertRaisesRegex(ValueError, "no staging output created"):
            changes, report = prepare_changes(self.base, self.target, self.project)
            write_staging_bundle(output, changes, report, self.project)
        self.assertFalse(output.exists())

    def test_add_is_staged_but_delete_candidate_is_never_applied(self):
        (self.base / "scripts/obsolete.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        shutil.copy2(self.base / "scripts/obsolete.sh", self.project / "scripts/obsolete.sh")
        (self.target / "scripts/new-helper.sh").write_text("#!/bin/sh\necho new\n", encoding="utf-8")
        (self.project / "scripts/obsolete.sh").write_text("#!/bin/sh\n# project data\n", encoding="utf-8")

        changes, report = prepare_changes(self.base, self.target, self.project)

        self.assertIn("scripts/new-helper.sh", changes)
        self.assertNotIn("scripts/obsolete.sh", changes)
        self.assertTrue((self.project / "scripts/obsolete.sh").exists())
        self.assertFalse(report["deletions_applied"])
        obsolete = next(x for x in report["operations"] if x["path"] == "scripts/obsolete.sh")
        self.assertEqual(obsolete["action"], "skip")

    def test_staging_path_must_be_outside_project_and_new(self):
        output = self.project / "unsafe"
        with self.assertRaisesRegex(ValueError, "outside the generated project"):
            write_staging_bundle(output, {}, {}, self.project)
        output = self.root / "existing"
        output.mkdir()
        with self.assertRaises(FileExistsError):
            write_staging_bundle(output, {}, {}, self.project)


if __name__ == "__main__":
    unittest.main()
