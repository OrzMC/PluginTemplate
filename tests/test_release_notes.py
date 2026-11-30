from __future__ import annotations

import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "release_notes.py"
SPEC = importlib.util.spec_from_file_location("release_notes", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
release_notes = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release_notes)

CHANGELOG = """# Changelog

## [Unreleased]

## [1.2.0] - 2026-12-01

### 新增

- 支持 Folia 26.3 的区域调度，任务在关闭时回收。

## [1.1.0] - 2026-11-01

### 修复

- 只设置 `JAVA_HOME` 时 `inspect-jar.sh` 找不到 `jar` 的问题已修好。

[Unreleased]: https://example.invalid/compare/v1.2.0...HEAD
[1.2.0]: https://example.invalid/compare/v1.1.0...v1.2.0
[1.1.0]: https://example.invalid/releases/tag/v1.1.0
"""


class SectionTests(unittest.TestCase):
    def test_returns_only_the_requested_version(self) -> None:
        body = release_notes.section("1.1.0", CHANGELOG)
        self.assertIn("inspect-jar.sh", body)
        self.assertNotIn("区域调度", body)
        self.assertNotIn("example.invalid", body, "link definitions must not leak into the notes")

    def test_unknown_version_lists_available_sections(self) -> None:
        with self.assertRaises(release_notes.ReleaseNotesError) as context:
            release_notes.section("9.9.9", CHANGELOG)
        self.assertIn("1.2.0", str(context.exception))
        self.assertIn("1.1.0", str(context.exception))

    def test_empty_section_is_rejected(self) -> None:
        text = "## [1.0.0] - 2026-01-01\n\n## [0.9.0] - 2025-12-01\n\n- older change that is long enough to pass\n"
        with self.assertRaises(release_notes.ReleaseNotesError):
            release_notes.section("1.0.0", text)

    def test_section_without_bullets_is_rejected(self) -> None:
        text = "## [1.0.0] - 2026-01-01\n\n这是很长的一段描述，但没有任何清单条目，用户看不出发生了什么变化。\n"
        with self.assertRaises(release_notes.ReleaseNotesError):
            release_notes.section("1.0.0", text)


class RepositoryChangelogTests(unittest.TestCase):
    def test_this_repository_documents_its_manifest_version(self) -> None:
        version = release_notes.manifest_version()
        notes = release_notes.notes_for(version)
        self.assertGreater(len(notes), 100)
        self.assertIn("\n- ", "\n" + notes)

    def test_cli_writes_the_section_to_a_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "notes.md"
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = release_notes.main(["--version", "1.0.0", "--output", str(output)])
            self.assertEqual(code, 0)
            written = output.read_text(encoding="utf-8")
            self.assertIn("###", written)

    def test_cli_fails_for_a_missing_version(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(release_notes.main(["--version", "0.0.0"]), 2)

    def test_check_mode_uses_the_manifest_version(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(release_notes.main(["--check"]), 0)


class WorkflowWiringTests(unittest.TestCase):
    """The same notes text has to reach every destination users read."""

    def setUp(self) -> None:
        self.workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        self.build = (ROOT / "plugin-paper/build.gradle.kts").read_text(encoding="utf-8")

    def test_release_workflow_extracts_notes_before_publishing(self) -> None:
        self.assertIn("scripts/release_notes.py --version", self.workflow)
        self.assertLess(
            self.workflow.index("Extract release notes"),
            self.workflow.index("Publish Hangar and Modrinth"),
        )

    def test_notes_are_passed_to_both_publishers(self) -> None:
        self.assertIn('"-PreleaseNotesFile=${{ steps.notes.outputs.file }}"', self.workflow)
        self.assertIn("changelog.set(releaseNotes)", self.build)
        self.assertEqual(self.build.count("changelog.set(releaseNotes)"), 2, "Hangar and Modrinth both need it")

    def test_github_release_uses_the_changelog_instead_of_generated_notes(self) -> None:
        self.assertIn('--notes-file "${{ steps.notes.outputs.file }}"', self.workflow)
        self.assertNotIn("--generate-notes", self.workflow)

    def test_overview_pages_are_synced_and_verified(self) -> None:
        self.assertIn("Sync project overview pages from docs/platform-listings.md", self.workflow)
        self.assertIn("Verify project overview pages match the docs", self.workflow)
        sync_section = self.workflow[self.workflow.index("Sync project overview pages") :]
        self.assertNotIn("continue-on-error", sync_section.split("Publish summary")[0])


if __name__ == "__main__":
    unittest.main()
