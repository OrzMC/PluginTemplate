#!/usr/bin/env python3
"""Safely instantiate a new Paper plugin from this repository.

Dry-run is the default. Pass --apply to create a new output directory.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

EXCLUDED_DIRS = {
    ".git", ".gradle", ".idea", ".vscode", "__pycache__", ".venv",
    "build", "out", "node_modules", "dist",
}
REPLACEMENTS = (
    ("OrzMCPluginTemplate", "{plugin_name}"),
    ("orzmc-plugin-template", "{project_slug}"),
    ("cn.orzmc.template", "{package_name}"),
    ("cn/orzmc/template", "{package_path}"),
    ("orzmc.template", "{permission_prefix}"),
    ('Commands.literal("template")', 'Commands.literal("{command_name}")'),
    ("/template", "/{command_name}"),
    ("OrzMC PluginTemplate", "{plugin_name}"),
    ("description: \"A reusable Paper plugin template\"", "description: {description_yaml}"),
    ("Reusable Agent-friendly Paper plugin template.", "{description}"),
    ('version = "0.1.0-SNAPSHOT"', 'version = "{project_version}"'),
    ("OrzMC contributors", "{author}"),
)

def project_slug(value: str) -> str:
    value = value.strip().lower().replace("_", "-").replace(" ", "-")
    value = re.sub(r"[^a-z0-9-]+", "-", value)
    value = re.sub(r"-+", "-", value).strip("-")
    if not value or not re.match(r"^[a-z0-9]", value):
        raise ValueError("project name must produce a non-empty lowercase slug")
    return value

def validate(args: argparse.Namespace) -> dict[str, str]:
    slug = project_slug(args.project_name)
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", args.plugin_name):
        raise ValueError("plugin name must match [A-Za-z][A-Za-z0-9_.-]*")
    if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", args.package_name):
        raise ValueError("package name must be a dotted lowercase Java package")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", args.command_name):
        raise ValueError("command must be 1-32 lowercase letters, digits, '_' or '-'")
    permission = args.permission_prefix or slug.replace("-", ".")
    if not re.fullmatch(r"[a-z0-9_-]+(\.[a-z0-9_-]+)*", permission):
        raise ValueError("permission prefix must be lowercase dot-separated segments")
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", args.version):
        raise ValueError("version must be semantic version, e.g. 1.2.3 or 1.2.3-SNAPSHOT")
    if not args.description.strip() or len(args.description) > 256 or "\n" in args.description:
        raise ValueError("description must be 1-256 characters on one line")
    if not args.author.strip() or len(args.author) > 100 or "\n" in args.author:
        raise ValueError("author must be 1-100 characters on one line")
    return {
        "project_slug": slug,
        "plugin_name": args.plugin_name,
        "package_name": args.package_name,
        "package_path": args.package_name.replace(".", "/"),
        "command_name": args.command_name,
        "permission_prefix": permission,
        "project_version": args.version,
        "description": args.description,
        "description_yaml": json.dumps(args.description, ensure_ascii=False),
        "author": args.author,
        "license": args.license,
    }

def iter_files(root: Path):
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS)
        for name in sorted(files):
            path = Path(current) / name
            if path.is_symlink():
                continue
            yield path

def transformed_text(path: Path, values: dict[str, str]) -> str | None:
    try:
        content = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None
    for old, new in REPLACEMENTS:
        content = content.replace(old, new.format(**values))
    return content

def package_moves(root: Path, package_name: str) -> list[tuple[Path, Path]]:
    target = Path(*package_name.split("."))
    moves = []
    for source in root.glob("*/src/*/java/cn/orzmc/template"):
        destination = source.parents[2] / target
        if source.exists() and source != destination:
            moves.append((source, destination))
    return moves

def plan(source: Path, values: dict[str, str]) -> tuple[list[Path], list[tuple[Path, Path]]]:
    files = list(iter_files(source))
    changed = []
    for path in files:
        text = transformed_text(path, values)
        if text is not None and text != path.read_text(encoding="utf-8"):
            changed.append(path.relative_to(source))
    moves = package_moves(source, values["package_name"])
    return changed, [(a.relative_to(source), b.relative_to(source)) for a, b in moves]

def instantiate(source: Path, output: Path, values: dict[str, str]) -> None:
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output.name}.init-", dir=output.parent))
    try:
        payload = staging / "project"
        shutil.copytree(
            source, payload,
            ignore=shutil.ignore_patterns(*EXCLUDED_DIRS),
            symlinks=False,
        )
        for path in list(iter_files(payload)):
            content = transformed_text(path, values)
            if content is not None:
                path.write_text(content, encoding="utf-8", newline="\n")

        for old, new in package_moves(payload, values["package_name"]):
            new.parent.mkdir(parents=True, exist_ok=True)
            if new.exists():
                raise FileExistsError(f"package destination already exists: {new}")
            old.rename(new)
            parent = old.parent
            java_root = old.parents[2]
            while parent != java_root and parent.exists():
                try:
                    parent.rmdir()
                except OSError:
                    break
                parent = parent.parent

        (payload / "project-info.json").write_text(
            json.dumps(values, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        payload.rename(output)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    else:
        shutil.rmtree(staging, ignore_errors=True)

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--project-name", required=True, help="Human project name; converted to a lowercase slug")
    parser.add_argument("--plugin-name", required=True, help="plugin.yml name")
    parser.add_argument("--package-name", required=True, help="Java package, e.g. com.example.myplugin")
    parser.add_argument("--command-name", required=True, help="Root Brigadier command, without slash")
    parser.add_argument("--permission-prefix", help="Permission namespace; defaults to project slug with dots")
    parser.add_argument("--version", default="0.1.0-SNAPSHOT", help="Initial project version (semantic version)")
    parser.add_argument("--description", default="A reusable Paper plugin.", help="One-line plugin description")
    parser.add_argument("--author", default="Project contributors", help="Copyright holder / project author")
    parser.add_argument("--license", choices=["MIT"], default="MIT", help="License identifier; current template ships MIT only")
    parser.add_argument("--apply", action="store_true", help="Actually create the project; without this flag only preview")
    args = parser.parse_args(argv)

    try:
        source = args.source.resolve(strict=True)
        output = args.output.resolve()
        if not source.is_dir():
            raise ValueError("source must be a directory")
        if output == source or source in output.parents:
            raise ValueError("output must be outside the source repository")
        values = validate(args)
        changed, moves = plan(source, values)
        print(f"Mode: {'APPLY' if args.apply else 'DRY-RUN'}")
        print(f"Output: {output}")
        print(f"Identity: {json.dumps(values, ensure_ascii=False, sort_keys=True)}")
        print(f"Text files to transform: {len(changed)}")
        for path in changed:
            print(f"  edit  {path}")
        print(f"Java package directories to move: {len(moves)}")
        for old, new in moves:
            print(f"  move  {old} -> {new}")
        if not args.apply:
            print("Preview only; pass --apply to create the project.")
            return 0
        instantiate(source, output, values)
        print(f"Created project: {output}")
        print("Next: cd into the project, review project-info.json, then run ./gradlew clean check build.")
        return 0
    except (OSError, ValueError) as exc:
        print(f"initializer: error: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
