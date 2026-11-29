import argparse
import json
import subprocess
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from init_project import instantiate, plan, project_slug, validate


class InitializerTests(unittest.TestCase):
    def args(self, **overrides):
        values = dict(
            project_name="Example Plugin",
            plugin_name="ExamplePlugin",
            package_name="com.example.plugin",
            command_name="example",
            permission_prefix=None,
            version="1.2.3",
            description="Example plugin description.",
            author="Example Authors",
            license="MIT",
        )
        values.update(overrides)
        return argparse.Namespace(**values)

    def fixture(self, root: Path):
        (root / "settings.gradle.kts").write_text(
            'rootProject.name = "orzmc-plugin-template"\n', encoding="utf-8"
        )
        source = root / "plugin-paper/src/main/java/cn/orzmc/template/paper"
        source.mkdir(parents=True)
        (source / "Example.java").write_text(
            'package cn.orzmc.template.paper;\n'
            'var node = "orzmc.template.admin";\n'
            'var command = Commands.literal("template");\n',
            encoding="utf-8",
        )
        (root / "build.gradle.kts").write_text(
            'allprojects { version = "0.1.0-SNAPSHOT" }\n', encoding="utf-8"
        )
        (root / "template-manifest.json").write_text(json.dumps({
            "schema_version": 1,
            "template": {
                "id": "org.orzmc.paper-plugin",
                "version": "1.0.0",
                "source_repository": "https://github.com/OrzMC/PluginTemplate",
            },
        }), encoding="utf-8")
        descriptor = root / "plugin-paper/src/main/resources"
        descriptor.mkdir(parents=True)
        (descriptor / "plugin.yml").write_text(
            'name: OrzMCPluginTemplate\nversion = "0.1.0-SNAPSHOT"\ndescription: "A reusable Paper plugin template"\n', encoding="utf-8"
        )
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(["git", "-C", str(root), "config", "user.name", "Template Test"], check=True)
        subprocess.run(["git", "-C", str(root), "config", "user.email", "template-test@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(root), "add", "."], check=True)
        subprocess.run(["git", "-C", str(root), "commit", "-qm", "fixture baseline"], check=True)

    def test_invalid_version_is_rejected(self):
        with self.assertRaises(ValueError):
            validate(self.args(version="not-a-version"))

    def test_multiline_description_is_rejected(self):
        with self.assertRaises(ValueError):
            validate(self.args(description="line one\nline two"))

    def test_slug_normalization(self):
        self.assertEqual(project_slug("My Example_Plugin"), "my-example-plugin")

    def test_invalid_package_is_rejected(self):
        with self.assertRaises(ValueError):
            validate(self.args(package_name="Com.Example.Plugin"))

    def test_dry_run_reports_changes_without_mutating_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            root.mkdir()
            self.fixture(root)
            values = validate(self.args())
            changed, moves = plan(root, values)
            self.assertTrue(changed)
            self.assertEqual(len(moves), 1)
            self.assertIn("orzmc-plugin-template", (root / "settings.gradle.kts").read_text())

    def test_apply_rewrites_identity_moves_package_and_writes_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            root.mkdir()
            self.fixture(root)
            output = Path(temp) / "generated"
            instantiate(root, output, validate(self.args()))
            self.assertFalse((output / "plugin-paper/src/main/java/cn/orzmc/template").exists())
            java = output / "plugin-paper/src/main/java/com/example/plugin/paper/Example.java"
            self.assertTrue(java.exists())
            content = java.read_text()
            self.assertIn("com.example.plugin.paper", content)
            self.assertIn('"example"', content)
            self.assertIn("example.plugin.admin", content)
            manifest = json.loads((output / "project-info.json").read_text())
            self.assertEqual(manifest["plugin_name"], "ExamplePlugin")
            self.assertEqual(manifest["project_version"], "1.2.3")
            self.assertEqual(manifest["author"], "Example Authors")
            self.assertEqual((output / "template-manifest.json").read_text(), (root / "template-manifest.json").read_text())
            provenance = manifest["provenance"]
            source_commit = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            self.assertEqual(provenance["template_id"], "org.orzmc.paper-plugin")
            self.assertEqual(provenance["template_version"], "1.0.0")
            self.assertEqual(provenance["source_repository"], "https://github.com/OrzMC/PluginTemplate")
            self.assertEqual(provenance["source_commit"], source_commit)
            self.assertRegex(provenance["project_id"], r"^[0-9a-f-]{36}$")
            self.assertTrue(provenance["initialized_at"].endswith("Z"))
            self.assertIn('version = "1.2.3"', (output / "build.gradle.kts").read_text())
            descriptor = (output / "plugin-paper/src/main/resources/plugin.yml").read_text()
            self.assertIn('name: ExamplePlugin', descriptor)
            self.assertIn('description: "Example plugin description."', descriptor)

    def test_generated_project_keeps_its_own_upgrade_tests_consistent(self):
        """Regression for P5.4c D1: a blanket ``/template`` rewrite corrupted
        ``refs/heads/template-upgrade/...`` inside the generated project, so every
        generated project started with a red CI run."""
        source = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "generated"
            instantiate(source, output, validate(self.args()))
            upgrade_tests = (output / "tests/test_template_upgrade_pr.py").read_text(encoding="utf-8")
            self.assertIn('"refs/heads/template-upgrade/1.1.0"', upgrade_tests)
            self.assertNotIn("refs/heads/example-upgrade", upgrade_tests)
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "tests.test_template_upgrade_pr"],
                cwd=output,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr[-2000:] + result.stdout[-2000:])

    def test_apply_rejects_dirty_source_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            root.mkdir()
            self.fixture(root)
            (root / "uncommitted.txt").write_text("not in HEAD", encoding="utf-8")
            output = Path(temp) / "generated"
            with self.assertRaisesRegex(ValueError, "worktree must be clean"):
                instantiate(root, output, validate(self.args()))
            self.assertFalse(output.exists())

    def test_existing_output_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            root.mkdir()
            self.fixture(root)
            output = Path(temp) / "generated"
            output.mkdir()
            marker = output / "keep.txt"
            marker.write_text("keep")
            with self.assertRaises(FileExistsError):
                instantiate(root, output, validate(self.args()))
            self.assertEqual(marker.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
