import json
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from open_template_upgrade_pr import (
    build_pr_body,
    inspect_project,
    validate_branch_name,
    validate_bundle,
)


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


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
            "protected_paths": [
                ".git/**", "**/.env", "**/.env.*", "**/*.jks", "**/*.keystore",
                "**/secrets/**", "**/server.properties", "**/eula.txt", "**/world/**",
            ],
        },
    }


class UpgradePrPublisherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.base = self.root / "base"
        self.target = self.root / "target"
        self.project = self.root / "project"
        self.bundle = self.root / "bundle"
        for repo, version in ((self.base, "1.0.0"), (self.target, "1.1.0"), (self.project, "1.0.0")):
            repo.mkdir()
            git(repo, "init", "-b", "main")
            git(repo, "config", "user.name", "Test User")
            git(repo, "config", "user.email", "test@example.invalid")
            (repo / "scripts").mkdir()
            (repo / "template-manifest.json").write_text(
                json.dumps(manifest(version), indent=2) + "\n", encoding="utf-8"
            )
            (repo / "scripts/tool.txt").write_text("value=1\n", encoding="utf-8")
            git(repo, "add", ".")
            git(repo, "commit", "-m", "fixture")
        git(self.project, "remote", "add", "origin", "https://github.com/example/generated-plugin.git")
        self.base_sha = git(self.base, "rev-parse", "HEAD")
        self.target_sha = git(self.target, "rev-parse", "HEAD")
        self.project_sha = git(self.project, "rev-parse", "HEAD")
        self.bundle.mkdir()
        (self.bundle / "scripts").mkdir()
        (self.bundle / "scripts/tool.txt").write_text("value=2\n", encoding="utf-8")
        report = {
            "template_id": "org.example.paper-plugin",
            "from_version": "1.0.0",
            "to_version": "1.1.0",
            "mode": "local-staging-only",
            "project_modified": False,
            "deletions_applied": False,
            "remote_operations": False,
            "base_commit": self.base_sha,
            "target_commit": self.target_sha,
            "project_head": self.project_sha,
            "base_worktree_clean": True,
            "target_worktree_clean": True,
            "project_worktree_clean": True,
            "operations": [{"path": "scripts/tool.txt", "status": "update", "action": "merge"}],
            "staged_files": ["scripts/tool.txt"],
        }
        (self.bundle / "upgrade-report.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_valid_bundle_matches_project_identity_and_head(self):
        report, files = validate_bundle(self.bundle, self.project)
        self.assertEqual(files, ["scripts/tool.txt"])
        self.assertEqual(report["target_commit"], self.target_sha)

    def test_rejects_bundle_after_project_head_changes(self):
        (self.project / "custom.txt").write_text("changed\n", encoding="utf-8")
        git(self.project, "add", "custom.txt")
        git(self.project, "commit", "-m", "advance project")
        with self.assertRaisesRegex(ValueError, "HEAD changed"):
            validate_bundle(self.bundle, self.project)

    def test_rejects_unsafe_staged_path(self):
        report_path = self.bundle / "upgrade-report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["staged_files"] = ["../outside.txt"]
        report["operations"][0]["path"] = "../outside.txt"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unsafe project path"):
            validate_bundle(self.bundle, self.project)

    def test_rejects_missing_immutable_template_revision(self):
        report_path = self.bundle / "upgrade-report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["target_commit"] = None
        report_path.write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "immutable target_commit"):
            validate_bundle(self.bundle, self.project)

    def test_requires_clean_project_and_expected_base_branch(self):
        base, origin = inspect_project(self.project, "main")
        self.assertEqual(base, "main")
        self.assertIn("github.com/example/generated-plugin", origin)
        (self.project / "dirty.txt").write_text("dirty\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "completely clean"):
            inspect_project(self.project, "main")

    def test_branch_names_and_pr_body(self):
        self.assertEqual(validate_branch_name("template-upgrade/1.1.0"), "template-upgrade/1.1.0")
        for invalid in ("../bad", "topic//name", "bad..name", "ends/"):
            with self.assertRaises(ValueError):
                validate_branch_name(invalid)
        report, files = validate_bundle(self.bundle, self.project)
        body = build_pr_body(report, files)
        self.assertIn(self.base_sha, body)
        self.assertIn(self.target_sha, body)
        self.assertIn("never merged automatically", body)


    def test_rejects_add_payload_when_destination_exists_untracked(self):
        report_path = self.bundle / "upgrade-report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["staged_files"] = ["scripts/new-helper.sh"]
        report["operations"] = [{"path": "scripts/new-helper.sh", "status": "add", "action": "add"}]
        report_path.write_text(json.dumps(report), encoding="utf-8")
        (self.bundle / "scripts/new-helper.sh").write_text("new\n", encoding="utf-8")
        (self.project / "scripts/new-helper.sh").write_text("user-owned ignored candidate\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "add destination must be absent"):
            validate_bundle(self.bundle, self.project)

    def test_rejects_bundle_marked_from_dirty_template_checkout(self):
        report_path = self.bundle / "upgrade-report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["target_worktree_clean"] = False
        report_path.write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "target_worktree_clean"):
            validate_bundle(self.bundle, self.project)


    def test_publish_uses_isolated_worktree_and_keeps_primary_checkout_clean(self):
        bare = self.root / "remote.git"
        subprocess.run(["git", "init", "--bare", str(bare)], check=True, capture_output=True)
        git(
            self.project,
            "config",
            f"url.file://{bare.as_posix()}.insteadOf",
            "https://github.com/example/generated-plugin.git",
        )

        fake_bin = self.root / "fake-bin"
        fake_bin.mkdir()
        gh = fake_bin / "gh"
        gh.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "args = sys.argv[1:]\n"
            "if args[:2] == ['auth', 'status']:\n"
            "    raise SystemExit(0)\n"
            "if args[:2] == ['repo', 'view']:\n"
            "    print('example/generated-plugin')\n"
            "    raise SystemExit(0)\n"
            "if args[:2] == ['pr', 'create']:\n"
            "    print('https://github.com/example/generated-plugin/pull/123')\n"
            "    raise SystemExit(0)\n"
            "raise SystemExit(9)\n",
            encoding="utf-8",
        )
        gh.chmod(0o755)

        import os
        from unittest.mock import patch
        from open_template_upgrade_pr import publish

        report, files = validate_bundle(self.bundle, self.project)
        with patch.dict(os.environ, {"PATH": f"{fake_bin}:{os.environ['PATH']}"}):
            url = publish(
                self.project,
                self.bundle,
                report,
                files,
                "template-upgrade/1.1.0",
                "main",
                "chore: upgrade template 1.0.0 to 1.1.0",
                f"{shlex.quote(sys.executable)} -c pass",
            )

        self.assertEqual(url, "https://github.com/example/generated-plugin/pull/123")
        self.assertEqual(git(self.project, "branch", "--show-current"), "main")
        self.assertEqual(git(self.project, "status", "--porcelain"), "")
        remote_ref = subprocess.run(
            ["git", "--git-dir", str(bare), "show-ref", "--verify", "--quiet", "refs/heads/template-upgrade/1.1.0"],
            check=False,
        )
        self.assertEqual(remote_ref.returncode, 0)
        self.assertEqual((self.project / "scripts/tool.txt").read_text(encoding="utf-8"), "value=1\n")


if __name__ == "__main__":
    unittest.main()
