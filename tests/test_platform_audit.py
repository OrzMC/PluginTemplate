import json
import tempfile
import os
import unittest
from unittest import mock
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from platform_audit import audit, audit_hangar, audit_modrinth, expected_from_doc


DOC = """# Platform listings

| 项 | 值 |
|---|---|
| 名称 | `PluginTemplate` |
| 一句话简介 | Reusable Paper and Folia plugin template. |
| Hangar 分类 | `dev_tools` |
| Hangar 关键词 | `template, paper, folia` |
| Modrinth 分类 | `library, utility` |
| 许可证 | MIT |
| 源码 | <https://github.com/OrzMC/PluginTemplate> |
| 问题追踪 | <https://github.com/OrzMC/PluginTemplate/issues> |
"""

EXPECTED = {
    "名称": "PluginTemplate",
    "一句话简介": "Reusable Paper and Folia plugin template.",
    "Hangar 分类": "dev_tools",
    "Hangar 关键词": "template, paper, folia",
    "Modrinth 分类": "library, utility",
    "许可证": "MIT",
    "源码": "https://github.com/OrzMC/PluginTemplate",
    "问题追踪": "https://github.com/OrzMC/PluginTemplate/issues",
}


def hangar_project(**overrides):
    project = {
        "name": "PluginTemplate",
        "category": "dev_tools",
        "description": "Reusable Paper and Folia plugin template.",
        "settings": {
            "license": {"type": "MIT"},
            "keywords": ["template", "paper", "folia"],
            "links": [{"links": [
                {"url": "https://github.com/OrzMC/PluginTemplate"},
                {"url": "https://github.com/OrzMC/PluginTemplate/issues"},
            ]}],
            "tags": ["SUPPORTS_FOLIA"],
        },
        "supportedPlatforms": {"PAPER": ["26.3"]},
        "avatarUrl": "https://hangarcdn.papermc.io/avatars/project/7932.webp?v=1",
    }
    project.update(overrides)
    return project


def fake_fetch(dataset):
    def fetch(url):
        for needle, payload in dataset.items():
            if needle in url:
                return payload
        return 404, None
    return fetch


class PlatformAuditDocTests(unittest.TestCase):
    def test_reads_expected_values(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "listings.md"
            path.write_text(DOC, encoding="utf-8")
            self.assertEqual(expected_from_doc(path), EXPECTED)

    def test_missing_field_is_an_error(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "listings.md"
            path.write_text(DOC.replace("| 许可证 | MIT |\n", ""), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                expected_from_doc(path)


class HangarAuditTests(unittest.TestCase):
    def test_aligned_project_passes(self):
        fetch = fake_fetch({
            "/projects/PluginTemplate/versions": (200, {"result": [
                {"name": "0.0.1", "channel": {"name": "Release"}, "platformDependencies": {"PAPER": ["26.3"]}},
            ]}),
            "/projects/PluginTemplate": (200, hangar_project()),
        })
        failures, notes = audit_hangar(
            "PluginTemplate", EXPECTED, fetch=fetch, fetch_page=lambda url: "x" * 300
        )
        self.assertEqual(failures, [])
        self.assertTrue(any("SUPPORTS_FOLIA" in note for note in notes))

    def test_drift_is_reported_per_field(self):
        drifted = hangar_project(
            category="misc",
            description="placeholder summary",
            settings={
                "license": {"type": "Unspecified"},
                "keywords": [],
                "links": [],
                "tags": [],
            },
        )
        fetch = fake_fetch({
            "/projects/PluginTemplate/versions": (200, {"result": []}),
            "/projects/PluginTemplate": (200, drifted),
        })
        failures, _ = audit_hangar(
            "PluginTemplate", EXPECTED, fetch=fetch, fetch_page=lambda url: ""
        )
        joined = " | ".join(failures)
        for needle in ("category", "license", "summary differs", "keywords", "links", "main page", "no published versions"):
            self.assertIn(needle, joined)

    def test_non_release_channel_and_wrong_platform_fail(self):
        fetch = fake_fetch({
            "/projects/PluginTemplate/versions": (200, {"result": [
                {"name": "0.0.1", "channel": {"name": "Snapshot"}, "platformDependencies": {"PAPER": ["26.2"]}},
            ]}),
            "/projects/PluginTemplate": (200, hangar_project()),
        })
        failures, _ = audit_hangar(
            "PluginTemplate", EXPECTED, fetch=fetch, fetch_page=lambda url: "x" * 300
        )
        joined = " | ".join(failures)
        self.assertIn("channel 'Snapshot'", joined)
        self.assertIn("expected 26.3", joined)

    def test_missing_hangar_icon_is_reported(self):
        project = hangar_project(avatarUrl=None)
        fetch = fake_fetch({
            "/projects/PluginTemplate/versions": (200, {"result": []}),
            "/projects/PluginTemplate": (200, project),
        })
        failures, _ = audit_hangar(
            "PluginTemplate", EXPECTED, fetch=fetch, fetch_page=lambda url: "x" * 300
        )
        self.assertTrue(any("icon is missing" in failure for failure in failures))
        self.assertTrue(any("platform-eligible icon" in failure for failure in failures))
        self.assertFalse(any("assets/branding/icon.png" in failure for failure in failures))

    def test_missing_project_is_reported(self):
        failures, _ = audit_hangar("Nope", EXPECTED, fetch=fake_fetch({}), fetch_page=lambda url: "")
        self.assertTrue(failures and "could not read project" in failures[0])


class ModrinthAuditTests(unittest.TestCase):
    def test_under_review_project_is_not_a_failure(self):
        failures, notes = audit_modrinth("khS9imv8", EXPECTED, fetch=fake_fetch({}))
        self.assertEqual(failures, [])
        self.assertTrue(any("not publicly readable" in note for note in notes))

    def test_aligned_project_passes(self):
        project = {
            "loaders": ["paper", "folia"],
            "game_versions": ["26.3"],
            "categories": ["library", "utility"],
            "license": {"id": "MIT"},
            "description": EXPECTED["一句话简介"],
            "source_url": EXPECTED["源码"],
            "issues_url": EXPECTED["问题追踪"],
            "icon_url": "https://cdn.modrinth.com/data/khS9imv8/icon.png",
        }
        failures, notes = audit_modrinth("khS9imv8", EXPECTED, fetch=fake_fetch({"project/khS9imv8": (200, project)}))
        self.assertEqual(failures, [])
        self.assertTrue(notes)

    def test_missing_modrinth_icon_is_reported(self):
        project = {
            "loaders": ["paper", "folia"],
            "game_versions": ["26.3"],
            "categories": ["library", "utility"],
            "license": {"id": "MIT"},
            "description": EXPECTED["一句话简介"],
            "source_url": EXPECTED["源码"],
            "issues_url": EXPECTED["问题追踪"],
            "icon_url": "",
        }
        failures, _ = audit_modrinth("khS9imv8", EXPECTED, fetch=fake_fetch({"project/khS9imv8": (200, project)}))
        self.assertTrue(any("icon is missing" in failure for failure in failures))
        self.assertTrue(any("platform-eligible icon" in failure for failure in failures))
        self.assertFalse(any("assets/branding/icon.png" in failure for failure in failures))

    def test_drift_is_reported(self):
        project = {
            "loaders": ["paper"],
            "game_versions": ["26.2"],
            "categories": ["management"],
            "license": {"id": "GPL-3.0"},
            "description": "something else",
            "source_url": "https://example.invalid",
            "issues_url": "",
        }
        failures, _ = audit_modrinth("khS9imv8", EXPECTED, fetch=fake_fetch({"project/khS9imv8": (200, project)}))
        joined = " | ".join(failures)
        for needle in ("loaders", "game versions", "license", "description differs", "categories", "source link"):
            self.assertIn(needle, joined)


class AuditAggregateTests(unittest.TestCase):
    def test_aggregate_reports_alignment_only_when_both_are_known_good(self):
        with tempfile.TemporaryDirectory() as temp:
            doc = Path(temp) / "listings.md"
            doc.write_text(DOC, encoding="utf-8")
            fetch = fake_fetch({
                "/projects/PluginTemplate/versions": (200, {"result": [
                    {"name": "0.0.1", "channel": {"name": "Release"}, "platformDependencies": {"PAPER": ["26.3"]}},
                ]}),
                "/projects/PluginTemplate": (200, hangar_project()),
            })
            report = audit(
                doc, "PluginTemplate", "khS9imv8",
                hangar_fetch=fetch, hangar_page_fetch=lambda url: "x" * 300, modrinth_fetch=fake_fetch({}),
            )
            self.assertTrue(report["aligned"])
            self.assertIn("not publicly readable", report["modrinth"]["notes"][0])
            self.assertEqual(json.dumps(report["expected"]) is not None, True)


if __name__ == "__main__":
    unittest.main()


class AuditTargetTests(unittest.TestCase):
    """The audit must look at the running project's listings, not the template's."""

    def test_repository_variables_win(self) -> None:
        from platform_audit import default_targets

        with mock.patch.dict(
            os.environ, {"HANGAR_PROJECT_ID": "OrzMC/DemoPlugin", "MODRINTH_PROJECT_ID": "abcd1234"}, clear=False
        ):
            self.assertEqual(default_targets(), ("DemoPlugin", "abcd1234"))

    def test_missing_variables_fall_back_to_the_template(self) -> None:
        from platform_audit import default_targets

        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(default_targets(), ("PluginTemplate", "khS9imv8"))
