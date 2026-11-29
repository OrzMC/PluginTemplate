# Multi-project read-only upgrade planning

P5.6 connects the Registry, immutable-commit drift report and existing three-way planner. It computes a per-project file classification without staging, merging, creating PRs or writing to any project.

## Inputs

- Local discovery report from scripts/scan_project_registry.py. Each project must have a registered checkout path.
- Drift report from scripts/template_drift_report.py, using one pinned target commit.
- Workspace root containing those local project checkouts.
- Local PluginTemplate Git checkout containing both the recorded base commits and pinned target commit. Its origin must match the drift report target repository.

## Run

    python3 scripts/plan_registered_projects.py \
      --discovery-report ../local-registry.json \
      --drift-report ../template-drift.json \
      --workspace-root ../projects \
      --template-repository-path ../PluginTemplate \
      --format json

The tool extracts committed template snapshots with git archive into a temporary directory. Missing historical base commits remain unknown; it does not fetch them. It verifies that project checkout HEAD and cleanliness have not changed since the local Registry scan.

## Per-project states

- current: source commit already equals the pinned target.
- plan_ready: the existing read-only three-way planner successfully classified managed files.
- blocked: dirty/changed checkout, inconsistent provenance, invalid project metadata or planner rejection.
- unknown: missing legacy provenance, missing local checkout, or unavailable historical source commit.

plan_ready is not a merge-success claim. A planner entry classified conflict is a three-way merge candidate; the P5.4 staging step must still prove whether the actual text merge is clean. No project is staged by this tool.

## Safety

- No network requests; no Git fetch/pull.
- Uses git archive to read immutable commits already present in the local template repository.
- Temporary base/target snapshots are removed automatically.
- No project file, Git index, branch, remote or registry is written.
- No staging bundle, PR or automatic apply is produced.
- Target commit is pinned and checked against the target manifest/version.
