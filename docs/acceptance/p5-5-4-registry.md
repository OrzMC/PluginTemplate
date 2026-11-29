# P5.5.4 Disposable multi-project Registry acceptance

## Purpose

Verify the local Registry scanner, GitHub discovery and immutable-commit drift report together against disposable projects. The harness runs entirely in a temporary directory and uses a fake GitHub CLI; it does not contact GitHub or access real downstream repositories.

## Run locally

    python3 scripts/accept_project_registry.py

The harness creates five temporary local Git repositories plus one missing-checkout entry, then simulates an organization containing:
- the template source repository (must not be mistaken for a generated project);
- a current generated project;
- a behind generated project;
- a legacy generated project without provenance;
- a different-template repository;
- an archived repository.

It runs the actual command-line tools, validates current/behind/unknown classifications and verifies that dirty worktrees remain unchanged.

## Acceptance matrix

| Scenario | Expected result |
|---|---|
| Local project with complete provenance | Identified |
| Local legacy project | Legacy; source commit remains unknown |
| Local dirty checkout | Dirty reported; no cleanup |
| Different template ID | Template mismatch |
| Missing checkout | Missing checkout |
| GitHub template source repository | Excluded from generated-project candidates |
| GitHub repository from another template | Excluded |
| Archived GitHub repository | Skipped by default |
| Remote project at pinned target commit | Current |
| Remote project with ancestor source commit | Behind |
| Remote legacy project | Unknown |
| All scanners | Read-only; no project writes |

The harness is included in the Python test suite and runs in CI. It uses no credentials, network requests or production repositories.

## Execution evidence

- CI Run #46258467795: build, full Python suite (including this acceptance test), generated sample plugin build/JAR inspection and isolated Paper smoke all passed.
- CodeQL Run #46258467678: success.
- The CI acceptance test asserts all matrix checks and returns PASS; all temporary repositories are removed when the process exits.
