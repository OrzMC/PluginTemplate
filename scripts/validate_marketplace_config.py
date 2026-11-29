#!/usr/bin/env python3
"""Fail-closed validation for tag-triggered marketplace publication configuration."""

import os
import sys

REQUIRED_SETTINGS = (
    "HANGAR_API_TOKEN",
    "HANGAR_PROJECT_ID",
    "MODRINTH_TOKEN",
    "MODRINTH_PROJECT_ID",
)


def main() -> int:
    missing = [
        name for name in REQUIRED_SETTINGS
        if not os.environ.get(name, "").strip()
    ]
    if missing:
        print(
            "::error::Required marketplace settings are missing: " + ", ".join(missing),
            file=sys.stderr,
        )
        return 1

    # Never echo setting values: two of these values are credentials.
    print("Marketplace project identifiers and credentials are present.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
