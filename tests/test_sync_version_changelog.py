from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "sync_version_changelog.py"
SPEC = importlib.util.spec_from_file_location("sync_version_changelog", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)

NOTES = "- 支持 Folia 26.3 的区域调度，任务在关闭时回收。\n"


def fake_api(versions, patch_status=200):
    calls = []

    def request_json(method, url, token, payload):
        calls.append((method, url, token, payload))
        if method == "GET":
            return 200, versions
        return patch_status, None

    return request_json, calls


class ModrinthChangelogTests(unittest.TestCase):
    def test_dry_run_reports_the_pending_update(self) -> None:
        request_json, calls = fake_api([{"id": "abc", "version_number": "1.0.0", "changelog": ""}])
        result = module.sync_modrinth("khS9imv8", "1.0.0", NOTES, "token", apply=False, request_json=request_json)
        self.assertEqual(result["action"], "would update")
        self.assertEqual([call[0] for call in calls], ["GET"])

    def test_apply_patches_the_version_changelog(self) -> None:
        request_json, calls = fake_api([{"id": "abc", "version_number": "1.0.0", "changelog": ""}])
        result = module.sync_modrinth("khS9imv8", "1.0.0", NOTES, "token", apply=True, request_json=request_json)
        self.assertEqual(result["action"], "updated")
        method, url, token, payload = calls[-1]
        self.assertEqual(method, "PATCH")
        self.assertTrue(url.endswith("/version/abc"))
        self.assertEqual(token, "token")
        self.assertEqual(payload, {"changelog": NOTES})

    def test_matching_content_is_idempotent(self) -> None:
        request_json, calls = fake_api([{"id": "abc", "version_number": "1.0.0", "changelog": NOTES}])
        result = module.sync_modrinth("khS9imv8", "1.0.0", NOTES, "token", apply=True, request_json=request_json)
        self.assertEqual(result["action"], "unchanged")
        self.assertEqual(len(calls), 1)

    def test_direct_version_id_skips_the_listing(self) -> None:
        request_json, calls = fake_api([])
        result = module.sync_modrinth(
            "khS9imv8", "1.0.0", NOTES, "token", apply=True, version_id="YtOsCTk5", request_json=request_json
        )
        self.assertEqual(result["action"], "updated YtOsCTk5")
        self.assertEqual([call[0] for call in calls], ["PATCH"])
        self.assertTrue(calls[0][1].endswith("/version/YtOsCTk5"))

    def test_missing_version_is_an_error(self) -> None:
        request_json, _ = fake_api([{"id": "abc", "version_number": "0.9.0", "changelog": ""}])
        with self.assertRaises(RuntimeError):
            module.sync_modrinth("khS9imv8", "1.0.0", NOTES, "token", apply=True, request_json=request_json)

    def test_apply_without_token_fails_instead_of_silently_skipping(self) -> None:
        request_json, _ = fake_api([{"id": "abc", "version_number": "1.0.0", "changelog": ""}])
        with self.assertRaises(RuntimeError):
            module.sync_modrinth("khS9imv8", "1.0.0", NOTES, None, apply=True, request_json=request_json)


class PendingModeTests(unittest.TestCase):
    def test_404_is_pending_when_tolerated(self) -> None:
        import contextlib, io  # noqa: PLC0415

        def request_json(method, url, token, payload):
            return 404, None

        original = module.http_request_json
        module.http_request_json = request_json
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = module.main(
                    ["--version", "1.0.0", "--apply", "--tolerate-unavailable",
                     "--modrinth-token", "token", "--modrinth-version-id", "YtOsCTk5"]
                )
        finally:
            module.http_request_json = original
        self.assertEqual(code, 0)

    def test_404_still_fails_without_the_flag(self) -> None:
        import contextlib, io  # noqa: PLC0415

        def request_json(method, url, token, payload):
            return 404, None

        original = module.http_request_json
        module.http_request_json = request_json
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = module.main(
                    ["--version", "1.0.0", "--apply", "--modrinth-token", "token", "--modrinth-version-id", "YtOsCTk5"]
                )
        finally:
            module.http_request_json = original
        self.assertEqual(code, 2)


class HangarTests(unittest.TestCase):
    def test_hangar_reports_a_manual_step_with_the_url(self) -> None:
        result = module.report_hangar("PluginTemplate", "1.0.0")
        self.assertEqual(result["action"], "manual")
        self.assertIn("hangar.papermc.io/PluginTemplate/versions/1.0.0", result["detail"])


class WorkflowTests(unittest.TestCase):
    def test_pages_workflow_exposes_the_backfill_input(self) -> None:
        workflow = (ROOT / ".github/workflows/marketplace-pages.yml").read_text(encoding="utf-8")
        self.assertIn("version_changelog:", workflow)
        self.assertIn("scripts/sync_version_changelog.py", workflow)
        self.assertIn("${{ inputs.apply && '--apply' || '' }}", workflow)


if __name__ == "__main__":
    unittest.main()
