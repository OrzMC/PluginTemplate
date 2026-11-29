import base64
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from discover_github_projects import GitHubCLIError, discover_projects


TEMPLATE = {
    "schema_version": 1,
    "template": {
        "id": "org.orzmc.paper-plugin",
        "version": "1.0.0",
        "source_repository": "https://github.com/OrzMC/PluginTemplate",
    },
}
PROVENANCE = {
    "template_id": "org.orzmc.paper-plugin",
    "template_version": "1.0.0",
    "source_repository": "https://github.com/OrzMC/PluginTemplate",
    "source_commit": "b" * 40,
    "project_id": "12345678-1234-4234-8234-123456789abc",
    "initialized_at": "2026-11-29T10:00:00Z",
}


def contents(data):
    return {
        "encoding": "base64",
        "content": base64.b64encode(json.dumps(data).encode("utf-8")).decode("ascii"),
    }


class GitHubProjectDiscoveryTests(unittest.TestCase):
    def registry(self, projects=None):
        return {
            "template_id": "org.orzmc.paper-plugin",
            "projects": projects or [],
        }

    def repository(self, name="OrzMC/ExamplePlugin", **overrides):
        data = {
            "full_name": name,
            "html_url": f"https://github.com/{name}",
            "default_branch": "main",
            "private": False,
            "archived": False,
            "fork": False,
        }
        data.update(overrides)
        return data

    def test_discovers_matching_project_and_marks_existing_registration(self):
        repo = self.repository()
        registered = [{"repository": "OrzMC/ExamplePlugin", "registry_project_id": None}]
        def api(endpoint, paginate=False):
            if paginate:
                self.assertIn("type=all", endpoint)
                return [[repo]]
            if endpoint.endswith("/template-manifest.json?ref=main"):
                return contents(TEMPLATE)
            if endpoint.endswith("/project-info.json?ref=main"):
                return contents({"provenance": PROVENANCE})
            raise AssertionError(endpoint)

        report = discover_projects("OrzMC", "all", self.registry(registered), api=api)
        self.assertTrue(report["read_only"])
        self.assertEqual(report["summary"]["matching_projects"], 1)
        item = report["projects"][0]
        self.assertEqual(item["status"], "ok")
        self.assertTrue(item["registered"])
        self.assertEqual(item["provenance"]["source_commit"], "b" * 40)

    def test_legacy_project_is_reported_without_inventing_provenance(self):
        repo = self.repository()
        def api(endpoint, paginate=False):
            if paginate:
                return [[repo]]
            if endpoint.endswith("/template-manifest.json?ref=main"):
                return contents(TEMPLATE)
            if endpoint.endswith("/project-info.json?ref=main"):
                raise GitHubCLIError("not found", 404)
            raise AssertionError(endpoint)

        item = discover_projects("OrzMC", "public", self.registry(), api=api)["projects"][0]
        self.assertEqual(item["status"], "legacy")
        self.assertIsNone(item["provenance"])
        self.assertIsNone(item["project_id"])

    def test_template_source_repository_is_not_discovered_as_generated_project(self):
        repo = self.repository("OrzMC/PluginTemplate")
        def api(endpoint, paginate=False):
            if paginate:
                return [[repo]]
            return contents(TEMPLATE)
        report = discover_projects("OrzMC", "public", self.registry(), api=api)
        self.assertEqual(report["projects"], [])

    def test_non_matching_template_is_skipped(self):
        repo = self.repository()
        other = {"schema_version": 1, "template": dict(TEMPLATE["template"], id="org.example.other")}
        calls = []
        def api(endpoint, paginate=False):
            calls.append(endpoint)
            if paginate:
                return [[repo]]
            return contents(other)

        report = discover_projects("OrzMC", "public", self.registry(), api=api)
        self.assertEqual(report["projects"], [])
        self.assertEqual(len(calls), 2)

    def test_archived_repositories_are_skipped_by_default(self):
        repo = self.repository(archived=True)
        def api(endpoint, paginate=False):
            if paginate:
                return [[repo]]
            raise AssertionError("archived repository should not be queried")
        report = discover_projects("OrzMC", "public", self.registry(), api=api)
        self.assertEqual(report["summary"]["archived_skipped"], 1)
        self.assertEqual(report["projects"], [])

    def test_private_visibility_is_explicit_in_repository_query(self):
        repo = self.repository(private=True)
        def api(endpoint, paginate=False):
            if paginate:
                self.assertIn("type=private", endpoint)
                return [[repo]]
            if endpoint.endswith("/template-manifest.json?ref=main"):
                return contents(TEMPLATE)
            if endpoint.endswith("/project-info.json?ref=main"):
                return contents({"provenance": PROVENANCE})
            raise AssertionError(endpoint)
        report = discover_projects("OrzMC", "private", self.registry(), api=api)
        self.assertEqual(report["visibility"], "private")
        self.assertEqual(report["summary"]["matching_projects"], 1)

    def test_manifest_api_error_is_recorded_without_aborting_scan(self):
        repo = self.repository()
        def api(endpoint, paginate=False):
            if paginate:
                return [[repo]]
            raise GitHubCLIError("forbidden", 403)
        report = discover_projects("OrzMC", "public", self.registry(), api=api)
        self.assertEqual(report["summary"]["scan_errors"], 1)
        self.assertEqual(report["scan_errors"][0]["status"], "manifest_read_error")

    def test_repository_limit_fails_closed(self):
        repos = [self.repository(f"OrzMC/Project{i}") for i in range(3)]
        def api(endpoint, paginate=False):
            return [repos] if paginate else None
        with self.assertRaisesRegex(ValueError, "above the safety limit"):
            discover_projects("OrzMC", "all", self.registry(), max_repositories=2, api=api)

    def test_project_info_provenance_mismatch_is_visible(self):
        repo = self.repository()
        wrong = dict(PROVENANCE, template_version="2.0.0")
        def api(endpoint, paginate=False):
            if paginate:
                return [[repo]]
            if endpoint.endswith("/template-manifest.json?ref=main"):
                return contents(TEMPLATE)
            if endpoint.endswith("/project-info.json?ref=main"):
                return contents({"provenance": wrong})
            raise AssertionError(endpoint)
        item = discover_projects("OrzMC", "public", self.registry(), api=api)["projects"][0]
        self.assertEqual(item["status"], "provenance_mismatch")
        self.assertTrue(item["warnings"])


if __name__ == "__main__":
    unittest.main()
