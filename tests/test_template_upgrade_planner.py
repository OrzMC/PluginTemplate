import argparse
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from plan_template_upgrade import build_plan, classify
from init_project import instantiate, validate


PROTECTED = [
    ".git/**", "**/.env", "**/.env.*", "**/*.jks", "**/*.keystore",
    "**/secrets/**", "**/server.properties", "**/eula.txt", "**/world/**",
]

def manifest(version: str) -> dict:
    return {
        "schema_version": 1,
        "template": {
            "id": "org.example.paper-plugin",
            "version": version,
            "source_repository": "https://github.com/example/template",
        },
        "upgrade_policy": {
            "default_ownership": "user",
            "managed_update_strategy": "three_way_merge_only",
            "on_conflict": "stop_and_report",
            "never_force_overwrite": True,
            "managed_paths": [
                "template-manifest.json",
                "settings.gradle.kts",
                "cn/orzmc/template/A.java",
                "server.properties",
            ],
            "protected_paths": PROTECTED,
        },
    }

class UpgradePlannerTests(unittest.TestCase):
    def write_root(self, root: Path, version: str, settings: str, java: str):
        (root / "cn/orzmc/template").mkdir(parents=True)
        (root / "cn/orzmc/template/A.java").write_text(java, encoding="utf-8")
        (root / "settings.gradle.kts").write_text(settings, encoding="utf-8")
        (root / "server.properties").write_text("server-secret=true", encoding="utf-8")
        (root / "template-manifest.json").write_text(json.dumps(manifest(version)), encoding="utf-8")

    def write_project(self, root: Path, settings: str, java: str):
        (root / "com/example/plugin").mkdir(parents=True)
        (root / "com/example/plugin/A.java").write_text(java, encoding="utf-8")
        (root / "settings.gradle.kts").write_text(settings, encoding="utf-8")
        (root / "server.properties").write_text("server-secret=true", encoding="utf-8")
        data = manifest("1.0.0")
        data["upgrade_policy"]["managed_paths"] = [
            p.replace("cn/orzmc/template", "com/example/plugin")
            for p in data["upgrade_policy"]["managed_paths"]
        ]
        (root / "template-manifest.json").write_text(json.dumps(data), encoding="utf-8")
        (root / "project-info.json").write_text(json.dumps({
            "package_name": "com.example.plugin",
            "package_path": "com/example/plugin",
            "plugin_name": "ExamplePlugin",
            "project_slug": "example-plugin",
            "command_name": "example",
            "permission_prefix": "example.plugin",
            "description": "Example plugin description.",
            "author": "Example Authors",
        }), encoding="utf-8")

    def test_classifies_clean_update_and_conflict(self):
        self.assertEqual(classify("base", "target", "base"), "update")
        self.assertEqual(classify("base", "target", "target"), "already_current")
        self.assertEqual(classify("base", "target", "user-edit"), "conflict")

    def test_plan_is_read_only_and_normalizes_generated_package(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base, target, project = root / "base", root / "target", root / "project"
            base.mkdir(); target.mkdir(); project.mkdir()
            self.write_root(base, "1.0.0", "rootProject.name = 'old'\n",
                            "package cn.orzmc.template; class A {}\n")
            self.write_root(target, "1.1.0", "rootProject.name = 'new'\n",
                            "package cn.orzmc.template; class A { int value = 1; }\n")
            self.write_project(project, "rootProject.name = 'old'\n",
                               "package com.example.plugin; class A {}\n")
            before = (project / "settings.gradle.kts").read_text()
            result = build_plan(base, target, project)
            statuses = {entry["path"]: entry["status"] for entry in result["entries"]}
            self.assertEqual(statuses["settings.gradle.kts"], "update")
            self.assertEqual(statuses["com/example/plugin/A.java"], "update")
            self.assertEqual(statuses["server.properties"], "protected")
            self.assertFalse(result["writes_performed"])
            self.assertEqual((project / "settings.gradle.kts").read_text(), before)

    def test_user_edit_becomes_conflict(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base, target, project = root / "base", root / "target", root / "project"
            base.mkdir(); target.mkdir(); project.mkdir()
            self.write_root(base, "1.0.0", "old\n", "package cn.orzmc.template; class A {}\n")
            self.write_root(target, "1.1.0", "new\n", "package cn.orzmc.template; class A { int value = 1; }\n")
            self.write_project(project, "user custom\n", "package com.example.plugin; class A {}\n")
            result = build_plan(base, target, project)
            statuses = {entry["path"]: entry["status"] for entry in result["entries"]}
            self.assertEqual(statuses["settings.gradle.kts"], "conflict")


    def test_real_generated_project_upgrade_fixture(self):
        source_root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base, target, project = root / "base", root / "target", root / "project"
            ignore = shutil.ignore_patterns(".git", ".gradle", "build", "__pycache__")
            shutil.copytree(source_root, base, ignore=ignore)

            base_manifest_path = base / "template-manifest.json"
            base_manifest = json.loads(base_manifest_path.read_text(encoding="utf-8"))
            base_manifest["upgrade_policy"]["managed_paths"].append("server.properties")
            base_manifest_path.write_text(json.dumps(base_manifest, indent=2) + "\n", encoding="utf-8")
            (base / "server.properties").write_text("test-only=true\n", encoding="utf-8")
            (base / "scripts/obsolete-helper.sh").write_text("#!/bin/sh\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q", str(base)], check=True)
            subprocess.run(["git", "-C", str(base), "config", "user.name", "Upgrade Fixture"], check=True)
            subprocess.run(["git", "-C", str(base), "config", "user.email", "upgrade-fixture@example.invalid"], check=True)
            subprocess.run(["git", "-C", str(base), "add", "."], check=True)
            subprocess.run(["git", "-C", str(base), "commit", "-qm", "base template fixture"], check=True)
            shutil.copytree(base, target, ignore=ignore)

            target_manifest_path = target / "template-manifest.json"
            target_manifest = json.loads(target_manifest_path.read_text(encoding="utf-8"))
            target_manifest["template"]["version"] = "1.1.0"
            target_manifest_path.write_text(json.dumps(target_manifest, indent=2) + "\n", encoding="utf-8")
            (target / "server.properties").write_text("test-only=true\n", encoding="utf-8")
            (target / "scripts/obsolete-helper.sh").unlink()
            (target / "scripts/new-helper.sh").write_text("#!/bin/sh\necho new\n", encoding="utf-8")
            settings = target / "settings.gradle.kts"
            settings.write_text(
                settings.read_text(encoding="utf-8").replace(
                    'rootProject.name = "orzmc-plugin-template"',
                    'rootProject.name = "orzmc-plugin-template-next"',
                ),
                encoding="utf-8",
            )
            java_file = target / "plugin-core/src/main/java/cn/orzmc/template/core/lifecycle/ResourceScope.java"
            java_file.write_text(
                java_file.read_text(encoding="utf-8") + "\n// template update fixture\n",
                encoding="utf-8",
            )

            args = argparse.Namespace(
                project_name="Example Plugin",
                plugin_name="ExamplePlugin",
                package_name="com.example.plugin",
                command_name="example",
                permission_prefix=None,
                version="1.2.3",
                description="Example Paper plugin",
                author="Example Authors",
                license="MIT",
            )
            instantiate(base, project, validate(args))
            (project / "custom-feature.txt").write_text("owned by project\n", encoding="utf-8")
            before_settings = (project / "settings.gradle.kts").read_text(encoding="utf-8")

            result = build_plan(base, target, project)
            statuses = {entry["path"]: entry["status"] for entry in result["entries"]}
            self.assertEqual(statuses["settings.gradle.kts"], "update")
            self.assertEqual(
                statuses["plugin-core/src/main/java/com/example/plugin/core/lifecycle/ResourceScope.java"],
                "update",
            )
            self.assertEqual(statuses["scripts/new-helper.sh"], "add")
            self.assertEqual(statuses["scripts/obsolete-helper.sh"], "delete_candidate")
            self.assertEqual(statuses["server.properties"], "protected")
            self.assertNotIn("custom-feature.txt", statuses)
            self.assertFalse(result["writes_performed"])
            self.assertEqual((project / "settings.gradle.kts").read_text(encoding="utf-8"), before_settings)
            self.assertTrue((project / "scripts/obsolete-helper.sh").exists())

            conflict_project = root / "project-conflict"
            shutil.copytree(project, conflict_project)
            (conflict_project / "settings.gradle.kts").write_text("rootProject.name = 'custom'\n", encoding="utf-8")
            conflict_result = build_plan(base, target, conflict_project)
            conflict_statuses = {entry["path"]: entry["status"] for entry in conflict_result["entries"]}
            self.assertEqual(conflict_statuses["settings.gradle.kts"], "conflict")

    def test_ignored_build_artifacts_are_never_planned(self):
        """Regression for P5.4c D8: running the initializer from the base snapshot
        creates ``scripts/__pycache__``; managed globs such as ``scripts/**`` must
        not turn bytecode caches into plan entries."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base, target, project = root / "base", root / "target", root / "project"
            for path in (base, target, project):
                path.mkdir()
            self.write_root(base, "1.0.0", "same\n", "package cn.orzmc.template; class A {}\n")
            self.write_root(target, "1.1.0", "same\n", "package cn.orzmc.template; class A {}\n")
            self.write_project(project, "same\n", "package com.example.plugin; class A {}\n")
            for path in (base, target, project):
                cache = path / "scripts/__pycache__"
                cache.mkdir(parents=True)
                (cache / "init_project.cpython-315.pyc").write_bytes(b"\x00binary")
            result = build_plan(base, target, project)
            planned = {entry["path"] for entry in result["entries"]}
            self.assertFalse([path for path in planned if "__pycache__" in path])
            self.assertFalse(any(path.endswith(".pyc") for path in planned))

    def test_symlinked_manifest_is_rejected(self):
        """Regression for P5.4c D9: resolving a symlinked manifest would treat the
        symlink target's directory as the project root."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base, target, project = root / "base", root / "target", root / "project"
            for path in (base, target, project):
                path.mkdir()
            self.write_root(base, "1.0.0", "same\n", "package cn.orzmc.template; class A {}\n")
            self.write_root(target, "1.1.0", "same\n", "package cn.orzmc.template; class A {}\n")
            self.write_project(project, "same\n", "package com.example.plugin; class A {}\n")
            elsewhere = root / "elsewhere.json"
            elsewhere.write_text(json.dumps(manifest("1.0.0")), encoding="utf-8")
            (project / "template-manifest.json").unlink()
            (project / "template-manifest.json").symlink_to(elsewhere)
            with self.assertRaises(ValueError):
                build_plan(base, target, project)

    def test_rejects_project_based_on_wrong_template_version(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base, target, project = root / "base", root / "target", root / "project"
            base.mkdir(); target.mkdir(); project.mkdir()
            self.write_root(base, "1.0.0", "same\n", "package cn.orzmc.template; class A {}\n")
            self.write_root(target, "1.1.0", "same\n", "package cn.orzmc.template; class A {}\n")
            self.write_project(project, "same\n", "package com.example.plugin; class A {}\n")
            data = manifest("0.9.0")
            data["upgrade_policy"]["managed_paths"] = [
                p.replace("cn/orzmc/template", "com/example/plugin")
                for p in data["upgrade_policy"]["managed_paths"]
            ]
            (project / "template-manifest.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must match base"):
                build_plan(base, target, project)

if __name__ == "__main__":
    unittest.main()
