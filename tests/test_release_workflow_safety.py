import os
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class MarketplaceReleaseSafetyTest(unittest.TestCase):
    def test_gradle_publishers_are_pinned_and_share_the_plugin_jar(self):
        build = (ROOT / "plugin-paper/build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn('id("io.papermc.hangar-publish-plugin") version "0.1.4"', build)
        self.assertIn('id("com.modrinth.minotaur") version "2.10.0"', build)
        self.assertIn('jar.set(releaseJar.flatMap { it.archiveFile })', build)
        self.assertIn("uploadFile.set(releaseJar)", build)
        self.assertIn('gameVersions.add("26.3")', build)
        self.assertIn('loaders.addAll("paper", "folia")', build)
        self.assertIn('providers.environmentVariable("HANGAR_API_TOKEN")', build)
        self.assertIn('providers.environmentVariable("MODRINTH_TOKEN")', build)
        self.assertIn('providers.environmentVariable("HANGAR_PROJECT_ID")', build)
        self.assertIn('providers.environmentVariable("MODRINTH_PROJECT_ID")', build)

    def test_only_tag_pushes_publish_marketplace_versions(self):
        workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        self.assertIn('tags:\n      - "v*"', workflow)
        self.assertIn("Only stable semantic-version tags may publish to marketplaces.", workflow)
        self.assertIn('[[ "$version" =~ ^[0-9]+\\.[0-9]+\\.[0-9]+$ ]] || {', workflow)
        self.assertIn("if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')", workflow)
        self.assertIn(":plugin-paper:publishPluginPublicationToHangar", workflow)
        self.assertIn(":plugin-paper:modrinth", workflow)
        self.assertIn("if: github.event_name == 'push'", workflow)
        self.assertIn("python3 scripts/validate_marketplace_config.py", workflow)
        self.assertIn("HANGAR_API_TOKEN: ${{ secrets.HANGAR_API_TOKEN }}", workflow)
        self.assertIn("MODRINTH_TOKEN: ${{ secrets.MODRINTH_TOKEN }}", workflow)
        self.assertIn("HANGAR_PROJECT_ID: ${{ vars.HANGAR_PROJECT_ID }}", workflow)
        self.assertIn("MODRINTH_PROJECT_ID: ${{ vars.MODRINTH_PROJECT_ID }}", workflow)
        ci_workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn('grep -F "publishPluginPublicationToHangar"', ci_workflow)
        self.assertIn('grep -F "modrinth"', ci_workflow)
        self.assertIn("scripts/validate_marketplace_config.py", ci_workflow)

    def test_marketplace_config_validator_fails_closed_without_credentials(self):
        script = ROOT / "scripts/validate_marketplace_config.py"
        settings = {
            "HANGAR_API_TOKEN": "fake-hangar-token",
            "HANGAR_PROJECT_ID": "fake-hangar-project",
            "MODRINTH_TOKEN": "fake-modrinth-token",
            "MODRINTH_PROJECT_ID": "fake-modrinth-project",
        }
        env = {"PATH": os.environ.get("PATH", ""), **settings}
        env["MODRINTH_TOKEN"] = "   "
        result = subprocess.run(
            [sys.executable, str(script)],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(1, result.returncode)
        self.assertIn("MODRINTH_TOKEN", result.stderr)
        self.assertNotIn("fake-", result.stdout + result.stderr)

    def test_marketplace_config_validator_accepts_complete_settings_without_echoing_values(self):
        script = ROOT / "scripts/validate_marketplace_config.py"
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HANGAR_API_TOKEN": "fake-hangar-token",
            "HANGAR_PROJECT_ID": "fake-hangar-project",
            "MODRINTH_TOKEN": "fake-modrinth-token",
            "MODRINTH_PROJECT_ID": "fake-modrinth-project",
        }
        result = subprocess.run(
            [sys.executable, str(script)],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(0, result.returncode)
        self.assertIn("Marketplace project identifiers and credentials are present.", result.stdout)
        self.assertNotIn("fake-", result.stdout + result.stderr)

    def test_manual_dispatch_is_build_only(self):
        workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        release_docs = (ROOT / "docs/release.md").read_text(encoding="utf-8")
        manual_build_only = "Manual Actions runs are build-only" in release_docs
        self.assertIn("Only pushed stable semantic-version tags (`vX.Y.Z`) publish", release_docs)
        self.assertTrue(manual_build_only)
        publish_gate = "if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')"
        self.assertGreaterEqual(workflow.count(publish_gate), 3)


if __name__ == "__main__":
    unittest.main()
