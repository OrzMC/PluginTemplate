#!/usr/bin/env python3
"""Validate the template ownership manifest without modifying the project."""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path

REQUIRED_PROTECTED = {
    ".git/**", "**/.env", "**/.env.*", "**/*.jks", "**/*.keystore",
    "**/secrets/**", "**/server.properties", "**/eula.txt", "**/world/**",
}

def validate_pattern(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} entries must be non-empty strings")
    path = Path(value)
    if path.is_absolute() or "\\" in value or ".." in path.parts:
        raise ValueError(f"unsafe path pattern in {field}: {value}")
    if value.startswith("/") or value.endswith("/"):
        raise ValueError(f"path pattern must be relative and file-oriented: {value}")
    return value

def validate_manifest(manifest_path: Path) -> dict:
    root = manifest_path.resolve().parent
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1:
        raise ValueError("schema_version must be 1")

    template = data.get("template")
    if not isinstance(template, dict):
        raise ValueError("template must be an object")
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]+", str(template.get("id", ""))):
        raise ValueError("template.id must be a reverse-DNS style identifier")
    if not re.fullmatch(r"\d+\.\d+\.\d+", str(template.get("version", ""))):
        raise ValueError("template.version must be semantic version x.y.z")
    if not str(template.get("source_repository", "")).startswith("https://github.com/"):
        raise ValueError("template.source_repository must be an HTTPS GitHub URL")

    policy = data.get("upgrade_policy")
    if not isinstance(policy, dict):
        raise ValueError("upgrade_policy must be an object")
    if policy.get("default_ownership") != "user":
        raise ValueError("default_ownership must be user")
    if policy.get("managed_update_strategy") != "three_way_merge_only":
        raise ValueError("managed_update_strategy must be three_way_merge_only")
    if policy.get("on_conflict") != "stop_and_report":
        raise ValueError("on_conflict must be stop_and_report")
    if policy.get("never_force_overwrite") is not True:
        raise ValueError("never_force_overwrite must be true")

    managed = policy.get("managed_paths")
    protected = policy.get("protected_paths")
    if not isinstance(managed, list) or not managed:
        raise ValueError("managed_paths must be a non-empty array")
    if not isinstance(protected, list) or not protected:
        raise ValueError("protected_paths must be a non-empty array")
    managed = [validate_pattern(x, "managed_paths") for x in managed]
    protected = [validate_pattern(x, "protected_paths") for x in protected]
    if len(set(managed)) != len(managed):
        raise ValueError("managed_paths contains duplicates")
    if len(set(protected)) != len(protected):
        raise ValueError("protected_paths contains duplicates")
    missing = sorted(REQUIRED_PROTECTED - set(protected))
    if missing:
        raise ValueError("protected_paths is missing mandatory patterns: " + ", ".join(missing))

    unmatched = []
    for pattern in managed:
        matches = list(root.glob(pattern))
        if not matches:
            unmatched.append(pattern)
        for match in matches:
            try:
                match.resolve().relative_to(root)
            except ValueError as exc:
                raise ValueError(f"managed path escapes project root: {pattern}") from exc
    if unmatched:
        raise ValueError("managed_paths patterns match no files: " + ", ".join(unmatched))

    # A protected pattern must never be listed verbatim as template-managed.
    overlap = set(managed) & set(protected)
    if overlap:
        raise ValueError("paths cannot be both managed and protected: " + ", ".join(sorted(overlap)))
    return data

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path(__file__).resolve().parents[1] / "template-manifest.json")
    args = parser.parse_args(argv)
    try:
        data = validate_manifest(args.manifest.resolve(strict=True))
        policy = data["upgrade_policy"]
        print(
            "Template manifest valid: "
            f"{data['template']['id']}@{data['template']['version']}; "
            f"{len(policy['managed_paths'])} managed patterns; "
            f"{len(policy['protected_paths'])} protected patterns; "
            "user-owned by default."
        )
        return 0
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"template manifest: error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
