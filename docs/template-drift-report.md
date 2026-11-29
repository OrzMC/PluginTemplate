# Template Version Drift Report

P5.5.3 compares each project's immutable initialization source commit against one explicitly pinned template target. It produces a report only; it does not plan or apply file changes.

## Inputs

- A JSON discovery report from scripts/scan_project_registry.py or scripts/discover_github_projects.py.
- The template repository as owner/name.
- A semantic target version.
- A full 40-character target commit SHA.

The target commit must contain a template-manifest.json whose template ID, version and source repository match the supplied target. Branch names and floating tags are rejected as target identifiers.

## Run

    python3 scripts/template_drift_report.py \
      --discovery-report ../project-discovery.json \
      --template-repository OrzMC/PluginTemplate \
      --target-version 1.2.0 \
      --target-commit <full-40-character-commit-sha> \
      --format json

The example version and SHA are placeholders; use a real immutable commit from the intended template release.

## Statuses

- current: project source commit equals the pinned target commit, or GitHub confirms identical history.
- behind: source commit is an ancestor of target; target contains additional template commits.
- blocked: local checkout is dirty, metadata is inconsistent, source repository differs, project history is newer than target, or histories diverged.
- unknown: legacy/missing provenance or GitHub cannot verify the source commit comparison.

The report also includes semantic-version relation and GitHub ahead/behind commit counts. Commit ancestry is authoritative for drift; the version string is descriptive and does not authorize an upgrade.

## Read-only guarantees

- Reads the discovery report and makes GitHub API GET requests only.
- Does not clone, fetch, pull, checkout, create branches, create PRs or write any project/registry file.
- Does not clean dirty worktrees; dirty local projects are classified blocked.
- Uses a fixed target commit SHA and validates its manifest before comparing projects.
- Caches comparisons for duplicate source commits and enforces a configurable API-comparison safety limit.
- A missing or unverifiable source commit remains unknown; it is never replaced with the current template main SHA.

This report does not claim that a behind project can be safely upgraded. Upgrade eligibility still requires the P5.4 planner/staging/publisher chain and the separate P5.5.4 multi-project acceptance.
