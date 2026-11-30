#!/usr/bin/env python3
"""Sync the Hangar main page and the Modrinth project description from docs/platform-listings.md.

Dry-run is the default. Pass ``--apply`` to write (release workflow does this, with
``continue-on-error`` so a marketplace hiccup never fails a release).

Sources (single source of truth, parsed from the document):

* one-liner  -> ``| 一句话简介 | ... |`` table row
* long page  -> the ```markdown fenced block under "## 长描述（项目主页）"

Hangar writes need an API key with ``edit_page``; Modrinth writes need a token with
``WRITE_PROJECT``. Missing credentials abort the run instead of silently skipping.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

HANGAR_API = "https://hangar.papermc.io/api/v1"
MODRINTH_API = "https://api.modrinth.com/v2"
USER_AGENT = "OrzMC/PluginTemplate page-sync"
# Generated projects have their own marketplaces. The release workflow sets these
# repository variables for the publishers, so reuse them here instead of defaulting
# to the template's own project (which would write the template's pages, or now
# fail the release closed).
DEFAULT_HANGAR_SLUG = "PluginTemplate"
DEFAULT_MODRINTH_ID = "khS9imv8"


def default_targets() -> tuple[str, str]:
    """Return (hangar slug, modrinth id) from the environment, falling back to the template."""
    hangar = os.environ.get("HANGAR_PROJECT_ID", "").strip()
    slug = hangar.rsplit("/", 1)[-1] if hangar else DEFAULT_HANGAR_SLUG
    modrinth = os.environ.get("MODRINTH_PROJECT_ID", "").strip() or DEFAULT_MODRINTH_ID
    return slug, modrinth
DOC_DEFAULT = Path(__file__).resolve().parents[1] / "docs/platform-listings.md"


@dataclass(frozen=True)
class ListingContent:
    summary: str
    page: str


def parse_listing(doc: Path) -> ListingContent:
    text = doc.read_text(encoding="utf-8")
    match = re.search(r"^\|\s*一句话简介\s*\|\s*(.*?)\s*\|\s*$", text, flags=re.MULTILINE)
    if not match:
        raise ValueError("platform-listings.md has no 一句话简介 row")
    summary = match.group(1).strip()
    section = re.search(r"^##\s*长描述（项目主页）\s*$(.*?)(?=^##\s)", text, flags=re.MULTILINE | re.DOTALL)
    if not section:
        raise ValueError("platform-listings.md has no 长描述（项目主页） section")
    fenced = re.search(r"```markdown\n(.*?)\n```", section.group(1), flags=re.DOTALL)
    if not fenced:
        raise ValueError("the 长描述 section has no ```markdown block")
    page = fenced.group(1).strip() + "\n"
    if len(page) < 80:
        raise ValueError("the synced page content looks too short to be the long description")
    return ListingContent(summary=summary, page=page)


# --- HTTP helpers (overridable in tests) -------------------------------------------------


def http_request_json(method: str, url: str, token: str | None, payload: dict | None) -> tuple[int, dict | None]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = token
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8", errors="replace")
            return response.status, (json.loads(body) if body.strip().startswith(("{", "[")) else None)
    except urllib.error.HTTPError as error:
        return error.code, None
    except (urllib.error.URLError, TimeoutError) as error:
        raise RuntimeError(f"{method} {url} failed: {error}") from error


def http_get_text(url: str, token: str | None = None) -> str:
    headers = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = token
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return ""
        raise RuntimeError(f"GET {url} failed: {error}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise RuntimeError(f"GET {url} failed: {error}") from error


def hangar_session_token(api_key: str, *, request_json=http_request_json) -> str:
    """Exchange a Hangar API key for the short-lived JWT the page endpoints require.

    Hangar does not accept the API key directly as an Authorization header: a rejected
    header turns even public routes into 401s, and writes need ``Authorization: Bearer <jwt>``.
    See OrzMC/RealTime ``scripts/hangar-page.sh`` for the same flow.
    """
    query = urllib.parse.urlencode({"apiKey": api_key})
    status, payload = request_json("POST", f"{HANGAR_API}/authenticate?{query}", None, None)
    if status != 200 or not isinstance(payload, dict) or not payload.get("token"):
        raise RuntimeError(
            f"Hangar API key exchange failed (HTTP {status}); create the key with the edit_page scope"
        )
    return str(payload["token"])


# --- platform operations -----------------------------------------------------------------


def sync_hangar(
    slug: str,
    content: ListingContent,
    token: str | None,
    *,
    apply: bool,
    get_text=http_get_text,
    request_json=http_request_json,
) -> dict:
    result = {"platform": "hangar", "project": slug, "action": "unchanged", "detail": None}
    # The page read is public; sending an API key here makes Hangar answer 401 when the key
    # lacks page scopes, so read anonymously and only authenticate the write.
    current = get_text(f"{HANGAR_API}/pages/main/{slug}").strip()
    if current == content.page.strip():
        result["detail"] = f"main page already matches ({len(current)} chars)"
        return result
    if not apply:
        result["action"] = "would-update"
        result["detail"] = f"main page differs (current {len(current)} chars, expected {len(content.page.strip())} chars)"
        return result
    if not token:
        raise RuntimeError("HANGAR_API_TOKEN is required to write the Hangar main page (scope: edit_page)")
    jwt = hangar_session_token(token, request_json=request_json)
    status, _ = request_json(
        "PATCH",
        f"{HANGAR_API}/pages/editmain/{slug}",
        f"Bearer {jwt}",
        {"content": content.page},
    )
    if status not in (200, 204):
        hint = " (HTTP 401/403 means the API key lacks the edit_page scope)" if status in (401, 403) else ""
        raise RuntimeError(f"Hangar page update failed with HTTP {status}{hint}")
    result["action"] = "updated"
    result["detail"] = "main page synced from docs/platform-listings.md"
    return result


def sync_modrinth(
    project_id: str,
    content: ListingContent,
    token: str | None,
    *,
    apply: bool,
    request_json=http_request_json,
) -> dict:
    result = {"platform": "modrinth", "project": project_id, "action": "unchanged", "detail": None}
    status, current = request_json("GET", f"{MODRINTH_API}/project/{project_id}", token, None)
    if status == 404 or current is None:
        if not apply:
            result["action"] = "unavailable"
            result["detail"] = "project is not readable (draft / under review); cannot compare in dry-run"
            return result
        current = {}
    current_summary = (current or {}).get("description") or ""
    current_body = (current or {}).get("body") or ""
    if current_summary == content.summary and current_body.strip() == content.page.strip():
        result["detail"] = "description and body already match"
        return result
    if not apply:
        result["action"] = "would-update"
        result["detail"] = (
            f"summary match={current_summary == content.summary}, body match={current_body.strip() == content.page.strip()}"
        )
        return result
    if not token:
        raise RuntimeError("MODRINTH_TOKEN is required to write the Modrinth project (scope: WRITE_PROJECT)")
    status, _ = request_json(
        "PATCH",
        f"{MODRINTH_API}/project/{project_id}",
        token,
        {"description": content.summary, "body": content.page},
    )
    if status not in (200, 204):
        hint = " (HTTP 401/403 means the token lacks the WRITE_PROJECT scope)" if status in (401, 403) else ""
        raise RuntimeError(f"Modrinth project update failed with HTTP {status}{hint}")
    result["action"] = "updated"
    result["detail"] = "description and body synced from docs/platform-listings.md"
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--doc", type=Path, default=DOC_DEFAULT)
    default_slug, default_id = default_targets()
    parser.add_argument("--hangar-slug", default=default_slug)
    parser.add_argument("--modrinth-id", default=default_id)
    parser.add_argument("--hangar-token", default=None, help="defaults to $HANGAR_API_TOKEN")
    parser.add_argument("--modrinth-token", default=None, help="defaults to $MODRINTH_TOKEN")
    parser.add_argument("--apply", action="store_true", help="write the changes (default: dry-run)")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)

    hangar_token = args.hangar_token or os.environ.get("HANGAR_API_TOKEN")
    modrinth_token = args.modrinth_token or os.environ.get("MODRINTH_TOKEN")

    try:
        content = parse_listing(args.doc)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"platform page sync: error: {error}", file=sys.stderr)
        return 2

    # Attempt every platform so a missing scope on one never hides the result of the other.
    results: list[dict] = []
    errors: list[str] = []
    for operation in (
        lambda: sync_hangar(args.hangar_slug, content, hangar_token, apply=args.apply),
        lambda: sync_modrinth(args.modrinth_id, content, modrinth_token, apply=args.apply),
    ):
        try:
            results.append(operation())
        except (OSError, RuntimeError) as error:
            errors.append(str(error))

    if args.format == "json":
        print(json.dumps(
            {"mode": "apply" if args.apply else "dry-run", "results": results, "errors": errors},
            ensure_ascii=False,
            indent=2,
        ))
    else:
        print(f"mode: {'apply' if args.apply else 'dry-run'}")
        for item in results:
            print(f"{item['platform']:9} {item['project']}: {item['action']} — {item['detail']}")
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
    return 2 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
