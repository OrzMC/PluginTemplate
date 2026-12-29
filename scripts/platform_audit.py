#!/usr/bin/env python3
"""Audit the Hangar and Modrinth project pages against docs/platform-listings.md.

Read-only. Hangar's project metadata is public, so the check needs no credentials.
Modrinth hides projects that are still drafts or under review: that is reported as
`unavailable`, never as "aligned".

Exit codes: 0 = aligned (or only unavailable platforms), 1 = drift, 2 = the audit
itself could not run (network / unreadable document).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

HANGAR_API = "https://hangar.papermc.io/api/v1"
MODRINTH_API = "https://api.modrinth.com/v2"
USER_AGENT = "OrzMC/PluginTemplate platform-audit"
DOC_DEFAULT = Path(__file__).resolve().parents[1] / "docs/platform-listings.md"

FIELDS = (
    "名称",
    "一句话简介",
    "Hangar 分类",
    "Hangar 关键词",
    "Modrinth 分类",
    "许可证",
    "源码",
    "问题追踪",
)


def fetch_json(url: str, timeout: int = 25) -> tuple[int, dict | None]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return error.code, None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        raise RuntimeError(f"could not read {url}: {error}") from error


def fetch_text(url: str, timeout: int = 25) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return ""
        raise RuntimeError(f"could not read {url}: {error}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise RuntimeError(f"could not read {url}: {error}") from error


def strip_markdown(value: str) -> str:
    value = value.strip()
    value = re.sub(r"^`|`$", "", value)
    value = re.sub(r"^<(.*)>$", r"\1", value)
    return value.strip()


def expected_from_doc(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    values: dict[str, str] = {}
    for name in FIELDS:
        match = re.search(rf"^\|\s*{re.escape(name)}\s*\|\s*(.*?)\s*\|\s*$", text, flags=re.MULTILINE)
        if match:
            values[name] = strip_markdown(match.group(1))
    missing = [name for name in FIELDS if not values.get(name)]
    if missing:
        raise RuntimeError(f"platform-listings.md is missing: {', '.join(missing)}")
    return values


def split_list(value: str) -> list[str]:
    return [item.strip().strip("`") for item in value.split(",") if item.strip()]


def audit_hangar(slug: str, expected: dict[str, str], fetch=fetch_json, fetch_page=fetch_text) -> tuple[list[str], list[str]]:
    """Return (failures, notes) for the Hangar project page."""
    failures: list[str] = []
    notes: list[str] = []
    status, project = fetch(f"{HANGAR_API}/projects/{slug}")
    if status == 404 or project is None:
        return [f"hangar: could not read project '{slug}' (HTTP {status})"], notes

    settings = project.get("settings") or {}
    name = project.get("name") or ""
    category = project.get("category") or ""
    description = project.get("description") or ""
    license_type = ((settings.get("license") or {}).get("type") or "")
    keywords = settings.get("keywords") or []
    links = ((settings.get("links") or [{}])[0].get("links") or [])
    platforms = sorted((project.get("supportedPlatforms") or {}).keys())
    tags = settings.get("tags") or []

    if name != expected["名称"]:
        failures.append(f"hangar name is {name!r}, expected {expected['名称']!r}")
    if category != expected["Hangar 分类"]:
        failures.append(f"hangar category is {category!r}, expected {expected['Hangar 分类']!r} (web-only field)")
    if license_type.upper() != expected["许可证"].upper():
        failures.append(f"hangar license is {license_type!r}, expected {expected['许可证']!r} (web-only field)")
    if description != expected["一句话简介"]:
        failures.append(
            "hangar summary differs from the doc (web-only field):\n"
            f"    actual  : {description!r}\n    expected: {expected['一句话简介']!r}"
        )
    expected_keywords = [item.lower() for item in split_list(expected["Hangar 关键词"])]
    actual_keywords = [str(item).lower() for item in keywords]
    if actual_keywords != expected_keywords:
        failures.append(f"hangar keywords are {actual_keywords}, expected {expected_keywords} (web-only field)")
    link_targets = {str(item.get("url") or "") for item in links if isinstance(item, dict)}
    for key in ("源码", "问题追踪"):
        if expected[key] not in link_targets:
            failures.append(f"hangar links are missing {expected[key]} (web-only field)")
    if "PAPER" not in platforms:
        failures.append(f"hangar platforms are {platforms}, expected PAPER")
    avatar = project.get("avatarUrl") or ""
    if not avatar:
        failures.append("hangar project icon is missing (Settings -> Icon); upload a separately verified, platform-eligible icon")
    else:
        notes.append(f"hangar icon: {avatar}")

    if "SUPPORTS_FOLIA" not in tags:
        notes.append("hangar project tag SUPPORTS_FOLIA is not enabled")
    else:
        notes.append("hangar project tag SUPPORTS_FOLIA is enabled")

    page = fetch_page(f"{HANGAR_API}/pages/main/{slug}")
    if len(page.strip()) < 200:
        failures.append("hangar main page is empty or too short; paste the long description from platform-listings.md")
    else:
        notes.append(f"hangar main page: {len(page.strip())} chars")

    versions_status, versions = fetch(f"{HANGAR_API}/projects/{slug}/versions")
    if versions_status != 200 or not versions:
        notes.append(f"hangar versions: cannot read (HTTP {versions_status})")
    else:
        rows = versions.get("result") or []
        if not rows:
            failures.append("hangar has no published versions")
        for version in rows:
            channel = (version.get("channel") or {}).get("name")
            deps = (version.get("platformDependencies") or {}).get("PAPER") or []
            if channel != "Release":
                failures.append(f"hangar version {version.get('name')!r} is on channel {channel!r}, expected 'Release'")
            if "26.3" not in deps:
                failures.append(f"hangar version {version.get('name')!r} PAPER versions are {deps}, expected 26.3")
        if rows and not failures:
            notes.append(f"hangar versions: {', '.join(str(v.get('name')) for v in rows)} on channel Release / PAPER 26.3")
    return failures, notes


def audit_modrinth(project_id: str, expected: dict[str, str], fetch=fetch_json) -> tuple[list[str], list[str]]:
    """Return (failures, notes). A hidden/under-review project is 'unavailable', not a failure."""
    failures: list[str] = []
    notes: list[str] = []
    status, project = fetch(f"{MODRINTH_API}/project/{project_id}")
    if status == 404:
        notes.append(
            "modrinth: project is not publicly readable (draft / under review / token-only); "
            "re-run the audit after the project is approved"
        )
        return failures, notes
    if status != 200 or project is None:
        return [f"modrinth: could not read project '{project_id}' (HTTP {status})"], notes

    loaders = [str(item).lower() for item in (project.get("loaders") or [])]
    game_versions = [str(item) for item in (project.get("game_versions") or [])]
    categories = [str(item).lower() for item in (project.get("categories") or [])]
    license_id = (project.get("license") or {}).get("id") or ""
    description = project.get("description") or ""
    source = project.get("source_url") or ""
    issues = project.get("issues_url") or ""

    for loader in ("paper", "folia"):
        if loader not in loaders:
            failures.append(f"modrinth loaders are {loaders}, expected paper and folia")
            break
    if "26.3" not in game_versions:
        failures.append(f"modrinth game versions are {game_versions}, expected 26.3")
    if license_id.upper() != expected["许可证"].upper():
        failures.append(f"modrinth license is {license_id!r}, expected {expected['许可证']!r}")
    if description != expected["一句话简介"]:
        failures.append(
            "modrinth description differs from the doc:\n"
            f"    actual  : {description!r}\n    expected: {expected['一句话简介']!r}"
        )
    expected_categories = [item.lower() for item in split_list(expected["Modrinth 分类"])]
    if categories and sorted(categories) != sorted(expected_categories):
        failures.append(f"modrinth categories are {categories}, expected {expected_categories}")
    if expected["源码"] not in (source, project.get("source_url") or ""):
        failures.append(f"modrinth source link is {source!r}, expected {expected['源码']!r}")
    if issues and expected["问题追踪"] not in issues:
        failures.append(f"modrinth issues link is {issues!r}, expected {expected['问题追踪']!r}")
    icon = project.get("icon_url") or ""
    if not icon:
        failures.append("modrinth project icon is missing; upload a separately verified, platform-eligible icon in the project settings")
    else:
        notes.append(f"modrinth icon: {icon}")
    if not failures:
        notes.append("modrinth: loaders, game version, license, description, links and icon match the doc")
    return failures, notes


def audit(
    doc: Path,
    hangar_slug: str,
    modrinth_id: str,
    *,
    hangar_fetch=fetch_json,
    hangar_page_fetch=fetch_text,
    modrinth_fetch=fetch_json,
) -> dict:
    expected = expected_from_doc(doc)
    hangar_failures, hangar_notes = audit_hangar(hangar_slug, expected, fetch=hangar_fetch, fetch_page=hangar_page_fetch)
    modrinth_failures, modrinth_notes = audit_modrinth(modrinth_id, expected, fetch=modrinth_fetch)
    failures = hangar_failures + modrinth_failures
    return {
        "expected": expected,
        "hangar": {"slug": hangar_slug, "failures": hangar_failures, "notes": hangar_notes},
        "modrinth": {"id": modrinth_id, "failures": modrinth_failures, "notes": modrinth_notes},
        "aligned": not failures,
    }


def default_targets() -> tuple[str, str]:
    """Return (hangar slug, modrinth id) from the repository variables, else the template's."""
    hangar = os.environ.get("HANGAR_PROJECT_ID", "").strip()
    slug = hangar.rsplit("/", 1)[-1] if hangar else "PluginTemplate"
    modrinth = os.environ.get("MODRINTH_PROJECT_ID", "").strip() or "khS9imv8"
    return slug, modrinth


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--doc", type=Path, default=DOC_DEFAULT, help="canonical platform listings document")
    default_slug, default_id = default_targets()
    parser.add_argument("--hangar-slug", default=default_slug)
    parser.add_argument("--modrinth-id", default=default_id)
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)

    try:
        report = audit(args.doc, args.hangar_slug, args.modrinth_id)
    except (OSError, RuntimeError) as error:
        print(f"platform audit: error: {error}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Hangar  ({report['hangar']['slug']})")
        for note in report["hangar"]["notes"]:
            print(f"  info  {note}")
        for failure in report["hangar"]["failures"]:
            print(f"  FAIL  {failure}")
        print(f"Modrinth ({report['modrinth']['id']})")
        for note in report["modrinth"]["notes"]:
            print(f"  info  {note}")
        for failure in report["modrinth"]["failures"]:
            print(f"  FAIL  {failure}")
        print()
        print("aligned" if report["aligned"] else "drift detected")
    return 0 if report["aligned"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
