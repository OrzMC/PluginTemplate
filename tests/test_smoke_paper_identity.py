from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "smoke-paper.py"
SPEC = importlib.util.spec_from_file_location("smoke_paper_identity", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
smoke_paper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(smoke_paper)


class ResolveIdentityTests(unittest.TestCase):
    """The smoke run must use the generated project's command, not the template's."""

    def test_template_checkout_keeps_template_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(
                smoke_paper.resolve_identity(Path(temporary)),
                ("template", "OrzMC PluginTemplate is running."),
            )

    def test_generated_project_reads_command_and_title(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "project-info.json").write_text(
                json.dumps({"command_name": "demo", "project_title": "OrzMC Demo Plugin"}),
                encoding="utf-8",
            )
            self.assertEqual(
                smoke_paper.resolve_identity(root),
                ("demo", "OrzMC Demo Plugin is running."),
            )

    def test_missing_fields_fall_back_per_value(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "project-info.json").write_text(json.dumps({"command_name": "demo"}), encoding="utf-8")
            self.assertEqual(
                smoke_paper.resolve_identity(root),
                ("demo", smoke_paper.TEMPLATE_RUNNING_MESSAGE),
            )

    def test_unreadable_project_info_keeps_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "project-info.json").write_text("{not json", encoding="utf-8")
            self.assertEqual(
                smoke_paper.resolve_identity(root),
                ("template", smoke_paper.TEMPLATE_RUNNING_MESSAGE),
            )

    def test_script_has_no_hardcoded_template_command(self) -> None:
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn('send_command(process, log_path, "template"', source)
        self.assertIn("resolve_identity()", source)


if __name__ == "__main__":
    unittest.main()
