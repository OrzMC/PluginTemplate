import fnmatch
import json
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import template_identity
from plan_template_upgrade import expand_managed


PROJECT_INFO = {
    "project_slug": "plugin-template-acceptance",
    "plugin_name": "PluginTemplateAcceptance",
    "package_name": "com.example.acceptance",
    "package_path": "com/example/acceptance",
    "command_name": "acceptance",
    "permission_prefix": "plugin.template.acceptance",
    "project_title": "Plugin Template Acceptance",
    "project_version": "1.0.0",
    "description": "Disposable template acceptance project",
    "description_yaml": '"Disposable template acceptance project"',
    "author": "OrzMC Acceptance",
    "license": "MIT",
}

ROOT = Path(__file__).resolve().parents[1]


def managed_files(root: Path) -> list[str]:
    manifest = json.loads((root / "template-manifest.json").read_text(encoding="utf-8"))
    return sorted(expand_managed(root, manifest["upgrade_policy"]["managed_paths"]))


class IdentitySymmetryTests(unittest.TestCase):
    """The planner can only classify correctly if restore(render(text)) == text."""

    def test_render_and_restore_are_symmetric_for_every_managed_file(self):
        paths = managed_files(ROOT)
        self.assertGreater(len(paths), 20)
        mismatched = []
        for relative in paths:
            source = ROOT / relative
            try:
                original = source.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            generated = template_identity.render(original, PROJECT_INFO)
            if template_identity.restore(generated, PROJECT_INFO) != original:
                mismatched.append(relative)
        self.assertEqual(mismatched, [])

    def test_render_rewrites_identity_tokens(self):
        generated = template_identity.render(
            'rootProject.name = "orzmc-plugin-template"\n'
            'package cn.orzmc.template.paper;\n'
            'var node = "orzmc.template.admin";\n'
            'var command = Commands.literal("template");\n'
            "run `/template reload` for help.\n",
            PROJECT_INFO,
        )
        self.assertIn('rootProject.name = "plugin-template-acceptance"', generated)
        self.assertIn("package com.example.acceptance.paper;", generated)
        self.assertIn('"plugin.template.acceptance.admin"', generated)
        self.assertIn('Commands.literal("acceptance")', generated)
        self.assertIn("`/acceptance reload`", generated)
        self.assertEqual(template_identity.restore(generated, PROJECT_INFO), (
            'rootProject.name = "orzmc-plugin-template"\n'
            'package cn.orzmc.template.paper;\n'
            'var node = "orzmc.template.admin";\n'
            'var command = Commands.literal("template");\n'
            "run `/template reload` for help.\n"
        ))

    def test_command_rewrite_respects_token_boundaries(self):
        text = (
            '"refs/heads/template-upgrade/1.1.0"\n'
            "branch template-upgrade/1.1.0 stays untouched\n"
            "assistant/template tooling stays untouched\n"
        )
        rendered = template_identity.render(text, PROJECT_INFO)
        self.assertEqual(rendered, text)
        self.assertEqual(template_identity.restore(rendered, PROJECT_INFO), text)

    def test_restore_tolerates_project_info_without_optional_keys(self):
        legacy = {
            "plugin_name": "PluginTemplateAcceptance",
            "package_name": "com.example.acceptance",
            "package_path": "com/example/acceptance",
            "command_name": "acceptance",
        }
        self.assertEqual(
            template_identity.restore("package com.example.acceptance;", legacy),
            "package cn.orzmc.template;",
        )
        self.assertEqual(template_identity.restore('description: "anything"', legacy), 'description: "anything"')

    def test_protected_paths_are_never_managed(self):
        manifest = json.loads((ROOT / "template-manifest.json").read_text(encoding="utf-8"))
        policy = manifest["upgrade_policy"]
        for managed in policy["managed_paths"]:
            for protected in policy["protected_paths"]:
                self.assertFalse(
                    fnmatch.fnmatchcase(managed, protected),
                    f"{managed} must not be covered by protected pattern {protected}",
                )


if __name__ == "__main__":
    unittest.main()
