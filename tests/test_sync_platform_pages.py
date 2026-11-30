import io
import json
import os
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sync_platform_pages import (
    ListingContent,
    default_targets,
    main,
    parse_listing,
    sync_hangar,
    sync_modrinth,
)


LONG_PAGE = (
    "Reusable, Agent-friendly Paper/Folia plugin template.\n\n"
    "- Java 25, Gradle Kotlin DSL\n"
    "- Region-safe scheduler layer\n"
)

DOC = f"""# Platform listings

| 项 | 值 |
|---|---|
| 一句话简介 | A reusable Paper and Folia plugin template. |

## 长描述（项目主页）

```markdown
{LONG_PAGE}```

## 核对记录
"""


def write_doc(temp: str, text: str = DOC) -> Path:
    path = Path(temp) / "listings.md"
    path.write_text(text, encoding="utf-8")
    return path


class ParseListingTests(unittest.TestCase):
    def test_parses_summary_and_page(self):
        with tempfile.TemporaryDirectory() as temp:
            content = parse_listing(write_doc(temp))
        self.assertEqual(content.summary, "A reusable Paper and Folia plugin template.")
        self.assertEqual(content.page, LONG_PAGE)

    def test_missing_summary_row(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                parse_listing(write_doc(temp, DOC.replace("| 一句话简介 | A reusable Paper and Folia plugin template. |", "")))

    def test_missing_page_section(self):
        with tempfile.TemporaryDirectory() as temp:
            doc = DOC.replace("## 长描述（项目主页）", "## 别的东西")
            with self.assertRaises(ValueError):
                parse_listing(write_doc(temp, doc))

    def test_rejects_suspiciously_short_page(self):
        with tempfile.TemporaryDirectory() as temp:
            doc = DOC.replace(LONG_PAGE, "too short\n")
            with self.assertRaises(ValueError):
                parse_listing(write_doc(temp, doc))


CONTENT = ListingContent(summary="A reusable Paper and Folia plugin template.", page=LONG_PAGE)


class HangarSyncTests(unittest.TestCase):
    def test_unchanged_when_page_matches(self):
        result = sync_hangar(
            "PluginTemplate", CONTENT, "token", apply=True,
            get_text=lambda url, token=None: LONG_PAGE, request_json=lambda *a: (200, None),
        )
        self.assertEqual(result["action"], "unchanged")

    def test_dry_run_reports_would_update(self):
        calls = []
        result = sync_hangar(
            "PluginTemplate", CONTENT, None, apply=False,
            get_text=lambda url, token=None: "# PluginTemplate\nWelcome\n",
            request_json=lambda *a: calls.append(a) or (200, None),
        )
        self.assertEqual(result["action"], "would-update")
        self.assertEqual(calls, [])

    def test_apply_patches_the_page(self):
        seen = {}
        calls = []

        def request_json(method, url, token, payload):
            calls.append((method, url))
            if "/authenticate" in url:
                return 200, {"token": "jwt-123"}
            seen.update({"method": method, "url": url, "token": token, "payload": payload})
            return 200, None

        result = sync_hangar(
            "PluginTemplate", CONTENT, "secret", apply=True,
            get_text=lambda url, token=None: "old", request_json=request_json,
        )
        self.assertEqual(result["action"], "updated")
        self.assertEqual(seen["method"], "PATCH")
        self.assertTrue(seen["url"].endswith("/pages/editmain/PluginTemplate"))
        self.assertEqual(seen["token"], "Bearer jwt-123")
        self.assertEqual(seen["payload"]["content"], LONG_PAGE)
        self.assertTrue(any("apiKey=secret" in url for _method, url in calls))

    def test_read_does_not_send_the_api_key(self):
        seen = {}

        def get_text(url, token=None):
            seen["token"] = token
            return "old"

        sync_hangar(
            "PluginTemplate", CONTENT, "secret", apply=False,
            get_text=get_text, request_json=lambda *a: (200, None),
        )
        self.assertIsNone(seen["token"])

    def test_failed_key_exchange_is_reported(self):
        with self.assertRaises(RuntimeError) as ctx:
            sync_hangar(
                "PluginTemplate", CONTENT, "secret", apply=True,
                get_text=lambda url, token=None: "old", request_json=lambda *a: (401, None),
            )
        self.assertIn("edit_page", str(ctx.exception))

    def test_apply_without_token_is_an_error(self):
        with self.assertRaises(RuntimeError):
            sync_hangar(
                "PluginTemplate", CONTENT, None, apply=True,
                get_text=lambda url, token=None: "old", request_json=lambda *a: (200, None),
            )

    def test_apply_surfaces_permission_failure(self):
        with self.assertRaises(RuntimeError) as ctx:
            sync_hangar(
                "PluginTemplate", CONTENT, "secret", apply=True,
                get_text=lambda url, token=None: "old", request_json=lambda *a: (403, None),
            )
        self.assertIn("edit_page", str(ctx.exception))


class ModrinthSyncTests(unittest.TestCase):
    def test_unreadable_project_is_unavailable_in_dry_run(self):
        result = sync_modrinth(
            "khS9imv8", CONTENT, None, apply=False, request_json=lambda *a: (404, None)
        )
        self.assertEqual(result["action"], "unavailable")

    def test_apply_patches_even_when_anonymous_read_fails(self):
        seen = {}

        def request_json(method, url, token, payload):
            if method == "GET":
                return 404, None
            seen.update({"method": method, "url": url, "payload": payload})
            return 200, None

        result = sync_modrinth("khS9imv8", CONTENT, "mrt", apply=True, request_json=request_json)
        self.assertEqual(result["action"], "updated")
        self.assertEqual(seen["payload"]["description"], CONTENT.summary)
        self.assertEqual(seen["payload"]["body"], CONTENT.page)

    def test_unchanged_when_both_fields_match(self):
        current = {"description": CONTENT.summary, "body": LONG_PAGE}
        result = sync_modrinth(
            "khS9imv8", CONTENT, "mrt", apply=True, request_json=lambda *a: (200, current)
        )
        self.assertEqual(result["action"], "unchanged")

    def test_apply_without_token_is_an_error(self):
        with self.assertRaises(RuntimeError):
            sync_modrinth("khS9imv8", CONTENT, None, apply=True, request_json=lambda *a: (404, None))


class ErrorAggregationTests(unittest.TestCase):
    def test_one_platform_failing_does_not_hide_the_other(self):
        import sync_platform_pages as module

        def fake_hangar(*args, **kwargs):
            raise RuntimeError("hangar needs edit_page")

        def fake_modrinth(*args, **kwargs):
            return {"platform": "modrinth", "project": "khS9imv8", "action": "updated", "detail": "ok"}

        original = (module.sync_hangar, module.sync_modrinth)
        module.sync_hangar, module.sync_modrinth = fake_hangar, fake_modrinth
        try:
            with tempfile.TemporaryDirectory() as temp:
                doc = write_doc(temp)
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    code = module.main(["--doc", str(doc), "--format", "json"])
        finally:
            module.sync_hangar, module.sync_modrinth = original
        self.assertEqual(code, 2)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["results"][0]["platform"], "modrinth")
        self.assertIn("edit_page", payload["errors"][0])


class CliTests(unittest.TestCase):
    def test_dry_run_json(self):
        with tempfile.TemporaryDirectory() as temp:
            doc = write_doc(temp)
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["--doc", str(doc), "--format", "json"])
        self.assertEqual(code, 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["mode"], "dry-run")
        self.assertEqual({item["platform"] for item in payload["results"]}, {"hangar", "modrinth"})


if __name__ == "__main__":
    unittest.main()


class TargetResolutionTests(unittest.TestCase):
    """A generated project must sync its own pages, not the template's."""

    def test_repository_variables_win(self) -> None:
        with mock.patch.dict(
            os.environ, {"HANGAR_PROJECT_ID": "OrzMC/DemoPlugin", "MODRINTH_PROJECT_ID": "abcd1234"}, clear=False
        ):
            self.assertEqual(default_targets(), ("DemoPlugin", "abcd1234"))

    def test_missing_variables_fall_back_to_the_template(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(default_targets(), ("PluginTemplate", "khS9imv8"))

    def test_bare_slug_variable_is_used_as_is(self) -> None:
        with mock.patch.dict(os.environ, {"HANGAR_PROJECT_ID": "DemoPlugin"}, clear=True):
            self.assertEqual(default_targets()[0], "DemoPlugin")
