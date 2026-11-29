# Read-only Project Registry

P5.5.2 introduces an explicit, local-first inventory. It does not search GitHub, fetch repositories, modify projects, create branches or initiate upgrades. Remote discovery is provided by the separate [GitHub discovery command](github-project-discovery.md), which requires explicit organization and visibility arguments.

## Registry input

Keep the real registry outside the template repository (it contains the maintainer's project list and local checkout layout). Start from the example at docs/examples/project-registry.json.

- schema_version: currently 1.
- template_id: the one template this registry inventories.
- projects: explicitly registered repositories.
- repository: GitHub owner/name, used as the stable repository identity.
- checkout: relative POSIX path under the workspace root. Absolute paths, backslashes, dot segments and symlinked path components are rejected.
- project_id: optional UUID for manually reconciling a legacy project. It is not inferred from a repository name.

## Run

    python3 scripts/scan_project_registry.py \
      --registry ../private-project-registry.json \
      --workspace-root ../projects

Human-readable output is the default. Use JSON for automation:

    python3 scripts/scan_project_registry.py \
      --registry ../private-project-registry.json \
      --workspace-root ../projects \
      --format json

Example workspace layout:

    projects/
      OrzMC/
        ExamplePlugin/
          template-manifest.json
          project-info.json
          .git/

The local scanner reads template-manifest.json, project-info.json and Git metadata. For remote discovery of repositories visible to the authenticated GitHub CLI identity, use scripts/discover_github_projects.py; it does not clone or write repositories. It reports template identity/version, provenance, project UUID, current HEAD and whether the checkout is clean. It never prints changed file paths, only a dirty-entry count.

## Status meanings

- ok: template identity matches and provenance is complete and consistent.
- legacy: project has no provenance object or no project-info.json; source commit remains unknown.
- provenance_incomplete / provenance_invalid: provenance exists but is incomplete or malformed.
- provenance_mismatch: provenance disagrees with template-manifest.json or the registry's optional project_id.
- template_mismatch: project was generated from another template ID.
- missing_checkout / invalid_checkout / unsafe_checkout_path: local checkout cannot be safely inspected.
- manifest_missing / manifest_invalid / project_info_invalid: metadata cannot be trusted.
- not_git_repository / git_root_mismatch: checkout is not a normal Git repository root.

A dirty Git worktree does not block inventory. It is reported as dirty and left untouched.

## Read-only guarantees

- No Git fetch/pull, GitHub API calls, checkout, stash, reset, clean, file writes or project metadata updates.
- Registry and workspace inputs are only read.
- Missing/legacy provenance is reported as unknown; the scanner never substitutes the current template main SHA.
- Project UUID is read from provenance when valid; an optional registry UUID is a manual reconciliation value, and disagreement is surfaced rather than silently resolved.
- The scanner does not classify projects as current/behind or decide upgrade eligibility. That is P5.5.3.

## Backward compatibility

Projects created before P5.5.1 remain discoverable through template-manifest.json. Without a provenance object their source commit is unknown; they require explicit operator reconciliation before any three-way upgrade planning.
