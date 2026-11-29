import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from template_drift_report import (
    GitHubCLIError,
    build_drift_report,
    validate_discovery_report,
    validate_target,
)


TEMPLATE_REPOSITORY = "OrzMC/PluginTemplate"
TEMPLATE_URL = "https://github.com/OrzMC/PluginTemplate"
TEMPLATE_ID = "org.orzmc.paper-plugin"
TARGET_COMMIT = "c" * 40
SOURCE_COMMIT = "b" * 40
PROJECT_ID = "12345678-1234-4234-8234-123456789abc"


def target_manifest(version="1.2.0", template_id=TEMPLATE_ID, repository=TEMPLATE_URL):
    return {
        "schema_version": 1,
        "template": {
            "id": template_id,
            "version": version,
            "source_repository": repository,
        },
    }


def project(status="ok", source_commit=SOURCE_COMMIT, source_version="1.0.0",
            provenance_repository=TEMPLATE_URL, dirty=False):
    return {
        "repository": "OrzMC/ExamplePlugin",
        "registered": True,
        "status": status,
        "template": {
            "id": TEMPLATE_ID,
            "version": source_version,
            "source_repository": TEMPLATE_URL,
        },
        "provenance": {
            "template_id": TEMPLATE_ID,
            "template_version": source_version,
            "source_repository": provenance_repository,
            "source_commit": source_commit,
            "project_id": PROJECT_ID,
            "initialized_at": "2026-11-29T10:00:00Z",
        },
        "project_id": PROJECT_ID,
        "git": {"is_repository": True, "root_matches_checkout": True, "clean": not dirty},
    }


def discovery(projects):
    return validate_discovery_report({
        "schema_version": 1,
        "template_id": TEMPLATE_ID,
        "projects": projects,
    })


def contents(data):
    import base64
    import json
    return {
        "encoding": "base64",
        "content": base64.b64encode(json.dumps(data).encode("utf-8")).decode("ascii"),
    }


class TemplateDriftReportTests(unittest.TestCase):
    def target(self, api, version="1.2.0", commit=TARGET_COMMIT):
        return validate_target(TEMPLATE_REPOSITORY, version, commit, TEMPLATE_ID, api=api)

    def test_target_commit_must_be_full_sha_and_manifest_version_must_match(self):
        with self.assertRaisesRegex(ValueError, "full 40-character"):
            validate_target(TEMPLATE_REPOSITORY, "1.2.0", "short", TEMPLATE_ID, api=Mock())
        def wrong_version(endpoint, paginate=False):
            return contents(target_manifest("9.9.9"))
        with self.assertRaisesRegex(ValueError, "does not match"):
            validate_target(TEMPLATE_REPOSITORY, "1.2.0", TARGET_COMMIT, TEMPLATE_ID, api=wrong_version)

    def test_current_is_exact_commit_match_without_compare_api_call(self):
        calls = []
        def api(endpoint, paginate=False):
            calls.append(endpoint)
            if "template-manifest.json" in endpoint:
                return contents(target_manifest())
            raise AssertionError(endpoint)
        target = self.target(api)
        item = project(source_commit=TARGET_COMMIT, source_version="1.2.0")
        report = build_drift_report(discovery([item]), target, api=api)
        self.assertEqual(report["projects"][0]["status"], "current")
        self.assertEqual(report["summary"]["unique_commit_comparisons"], 0)
        self.assertEqual(len(calls), 1)

    def test_behind_project_is_detected_by_commit_ancestry(self):
        target = {"repository": TEMPLATE_REPOSITORY, "template_id": TEMPLATE_ID,
                  "version": "1.2.0", "commit": TARGET_COMMIT}
        def api(endpoint, paginate=False):
            self.assertIn(f"{SOURCE_COMMIT}...{TARGET_COMMIT}", endpoint)
            return {"status": "ahead", "ahead_by": 7, "behind_by": 0}
        report = build_drift_report(discovery([project()]), target, api=api)
        item = report["projects"][0]
        self.assertEqual(item["status"], "behind")
        self.assertEqual(item["ahead_by"], 7)
        self.assertEqual(item["version_relation"], "older")

    def test_project_ahead_of_target_is_blocked(self):
        target = {"repository": TEMPLATE_REPOSITORY, "template_id": TEMPLATE_ID,
                  "version": "1.0.0", "commit": TARGET_COMMIT}
        def api(endpoint, paginate=False):
            return {"status": "behind", "ahead_by": 0, "behind_by": 3}
        item = build_drift_report(discovery([project(source_version="1.2.0")]), target, api=api)["projects"][0]
        self.assertEqual(item["status"], "blocked")
        self.assertIn("newer", item["reason"])

    def test_diverged_history_is_blocked(self):
        target = {"repository": TEMPLATE_REPOSITORY, "template_id": TEMPLATE_ID,
                  "version": "1.2.0", "commit": TARGET_COMMIT}
        def api(endpoint, paginate=False):
            return {"status": "diverged", "ahead_by": 4, "behind_by": 2}
        item = build_drift_report(discovery([project()]), target, api=api)["projects"][0]
        self.assertEqual(item["status"], "blocked")
        self.assertIn("diverged", item["reason"])

    def test_legacy_project_is_unknown_without_compare_call(self):
        target = {"repository": TEMPLATE_REPOSITORY, "template_id": TEMPLATE_ID,
                  "version": "1.2.0", "commit": TARGET_COMMIT}
        calls = []
        def api(endpoint, paginate=False):
            calls.append(endpoint)
            raise AssertionError("legacy project must not be compared")
        item = build_drift_report(discovery([project(status="legacy")]), target, api=api)["projects"][0]
        self.assertEqual(item["status"], "unknown")
        self.assertEqual(calls, [])

    def test_dirty_local_project_is_blocked_without_mutation(self):
        target = {"repository": TEMPLATE_REPOSITORY, "template_id": TEMPLATE_ID,
                  "version": "1.2.0", "commit": TARGET_COMMIT}
        item = build_drift_report(discovery([project(dirty=True)]), target)["projects"][0]
        self.assertEqual(item["status"], "blocked")
        self.assertIn("dirty", item["reason"])

    def test_different_source_repository_is_blocked(self):
        target = {"repository": TEMPLATE_REPOSITORY, "template_id": TEMPLATE_ID,
                  "version": "1.2.0", "commit": TARGET_COMMIT}
        item = build_drift_report(
            discovery([project(provenance_repository="https://github.com/Other/Template")]),
            target,
        )["projects"][0]
        self.assertEqual(item["status"], "blocked")

    def test_compare_api_failure_is_unknown(self):
        target = {"repository": TEMPLATE_REPOSITORY, "template_id": TEMPLATE_ID,
                  "version": "1.2.0", "commit": TARGET_COMMIT}
        def api(endpoint, paginate=False):
            raise GitHubCLIError("not found", 404)
        item = build_drift_report(discovery([project()]), target, api=api)["projects"][0]
        self.assertEqual(item["status"], "unknown")

    def test_duplicate_source_commits_share_one_comparison(self):
        target = {"repository": TEMPLATE_REPOSITORY, "template_id": TEMPLATE_ID,
                  "version": "1.2.0", "commit": TARGET_COMMIT}
        calls = []
        def api(endpoint, paginate=False):
            calls.append(endpoint)
            return {"status": "ahead", "ahead_by": 7, "behind_by": 0}
        report = build_drift_report(discovery([project(), project()]), target, api=api)
        self.assertEqual(report["summary"]["unique_commit_comparisons"], 1)
        self.assertEqual(len(calls), 1)

    def test_comparison_limit_is_checked_before_exceeding_api_budget(self):
        target = {"repository": TEMPLATE_REPOSITORY, "template_id": TEMPLATE_ID,
                  "version": "1.2.0", "commit": TARGET_COMMIT}
        calls = []
        def api(endpoint, paginate=False):
            calls.append(endpoint)
            return {"status": "ahead", "ahead_by": 7, "behind_by": 0}
        projects = [project(), project(source_commit="d" * 40)]
        with self.assertRaisesRegex(ValueError, "safety limit 1"):
            build_drift_report(discovery(projects), target, max_comparisons=1, api=api)
        self.assertEqual(len(calls), 1)

    def test_invalid_provenance_is_blocked(self):
        target = {"repository": TEMPLATE_REPOSITORY, "template_id": TEMPLATE_ID,
                  "version": "1.2.0", "commit": TARGET_COMMIT}
        bad = project()
        bad["provenance"]["source_commit"] = "bad"
        item = build_drift_report(discovery([bad]), target)["projects"][0]
        self.assertEqual(item["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
