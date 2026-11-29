import json
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from plan_template_upgrade import build_plan, classify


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
