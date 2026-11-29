import json
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_template_manifest import validate_manifest


class TemplateManifestTests(unittest.TestCase):
    def valid_manifest(self):
        return {
            "schema_version": 1,
            "template": {
                "id": "org.example.paper-plugin",
                "version": "1.0.0",
                "source_repository": "https://github.com/example/template",
            },
            "upgrade_policy": {
                "default_ownership": "user",
                "managed_update_strategy": "three_way_merge_only",
                "on_conflict": "stop_and_report",
                "never_force_overwrite": True,
                "managed_paths": ["README.md"],
                "protected_paths": [
                    ".git/**", "**/.env", "**/.env.*", "**/*.jks", "**/*.keystore",
                    "**/secrets/**", "**/server.properties", "**/eula.txt", "**/world/**",
                ],
            },
        }

    def write_manifest(self, root: Path, data):
        (root / "README.md").write_text("sample", encoding="utf-8")
        path = root / "template-manifest.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_accepts_valid_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = self.write_manifest(root, self.valid_manifest())
            self.assertEqual(validate_manifest(path)["schema_version"], 1)

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = self.valid_manifest()
            data["upgrade_policy"]["managed_paths"] = ["../outside"]
            path = self.write_manifest(root, data)
            with self.assertRaisesRegex(ValueError, "unsafe path"):
                validate_manifest(path)

    def test_rejects_missing_secret_protection(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = self.valid_manifest()
            data["upgrade_policy"]["protected_paths"].remove("**/.env")
            path = self.write_manifest(root, data)
            with self.assertRaisesRegex(ValueError, "missing mandatory"):
                validate_manifest(path)

    def test_rejects_overwrite_policy(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = self.valid_manifest()
            data["upgrade_policy"]["never_force_overwrite"] = False
            path = self.write_manifest(root, data)
            with self.assertRaisesRegex(ValueError, "never_force_overwrite"):
                validate_manifest(path)


if __name__ == "__main__":
    unittest.main()
