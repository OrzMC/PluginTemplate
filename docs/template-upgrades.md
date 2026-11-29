# Template ownership and safe upgrades

The root template manifest defines which files are eligible for a future template upgrade. It does not authorize an upgrade or write files by itself.

## Ownership model

- Default ownership is user-owned. A path not explicitly listed in managed_paths is never modified by an automated template upgrade.
- managed_paths are template-maintained infrastructure/framework paths. They are candidates for a three-way merge only, never blind replacement.
- protected_paths are always excluded, even if a future manifest accidentally lists them as managed.
- On any merge conflict, stop and report the path and conflict. Do not choose the template side automatically.
- Never force-push, delete user files, reset a project, or write credentials/configuration into a generated project.

## Required future upgrade algorithm

1. Read the generated project's template identity and installed template version.
2. Resolve the exact old template baseline and target template version from Git history/tags.
3. Compute a three-way merge: old baseline (base), generated project (ours), new template (theirs).
4. Limit candidates to explicitly managed paths. Leave all other paths untouched.
5. Exclude protected paths and secret-bearing files before reading or diffing them.
6. If any conflict occurs, stop the entire upgrade and produce a report; do not partially apply.
7. Apply clean results only on a dedicated branch, run the generated project's full CI and disposable Paper smoke, then open a PR for human review.
8. Never merge the PR automatically.

## Manifest validation

Run:

    python3 scripts/validate_template_manifest.py
    python3 -m unittest discover -s tests -p 'test_*.py' -v

The manifest is copied into generated projects. The initializer's package-path substitution updates managed Java path patterns to the project's package namespace.

## Out of scope

This stage validates the ownership contract only. It does not yet fetch remote template versions, calculate three-way diffs, or modify generated projects. Those capabilities must be implemented and tested separately.
