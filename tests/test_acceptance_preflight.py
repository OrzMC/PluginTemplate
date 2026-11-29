import json
import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_template_upgrade_acceptance import preflight


class AcceptancePreflightTests(unittest.TestCase):
    def git(self, root: Path, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout.strip()

    def repo(self, root: Path, version: str) -> None:
        root.mkdir(parents=True)
        self.git(root, "init", "-b", "main")
        self.git(root, "config", "user.name", "Acceptance Test")
        self.git(root, "config", "user.email", "acceptance@example.invalid")
        (root / "template-manifest.json").write_text(
            json.dumps({"template": {"id": "org.orzmc.paper-plugin", "version": version}}),
            encoding="utf-8",
        )
        self.git(root, "add", ".")
        self.git(root, "commit", "-m", "fixture")

    def test_clean_separate_repositories_with_ancestry_pass(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base = root / "base"
            target = root / "target"
            project = root / "project"
            self.repo(base, "1.0.0")
            self.git(base, "clone", str(base), str(target))
            self.git(target, "config", "user.name", "Acceptance Test")
            self.git(target, "config", "user.email", "acceptance@example.invalid")
            manifest = json.loads((target / "template-manifest.json").read_text())
            manifest["template"]["version"] = "1.0.1"
            (target / "template-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            self.git(target, "add", ".")
            self.git(target, "commit", "-m", "target fixture")
            self.repo(project, "1.0.0")

            result = preflight(base, target, project)
            self.assertEqual(result["result"], "ready")
            self.assertTrue(result["read_only"])
            self.assertTrue(result["checks"]["base_is_ancestor_of_target"])

    def test_dirty_project_is_rejected_without_cleanup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base = root / "base"
            target = root / "target"
            project = root / "project"
            self.repo(base, "1.0.0")
            self.git(base, "clone", str(base), str(target))
            self.git(target, "config", "user.name", "Acceptance Test")
            self.git(target, "config", "user.email", "acceptance@example.invalid")
            manifest = json.loads((target / "template-manifest.json").read_text())
            manifest["template"]["version"] = "1.0.1"
            (target / "template-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            self.git(target, "add", ".")
            self.git(target, "commit", "-m", "target fixture")
            self.repo(project, "1.0.0")
            marker = project / "keep.txt"
            marker.write_text("keep", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "worktree is dirty"):
                preflight(base, target, project)
            self.assertEqual(marker.read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
