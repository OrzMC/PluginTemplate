# PR-only template upgrade apply design

Status: normative safety contract for P5.4. P5.4a implements local-only merge/staging; P5.4b remains a separate remote-publishing increment.

## Goal

Turn a reviewed read-only plan into a candidate change on a dedicated branch and a human-reviewed pull request. The generated project's working branch and working tree must remain unchanged.

## Inputs and provenance

The apply command accepts three explicit local directories:

- **Base template**: exact template version recorded in the generated project's `template-manifest.json`.
- **Target template**: a newer checkout from the same template repository.
- **Project**: the generated Git repository.

Before doing any work, validate all three manifests, template IDs, version chain, project package metadata, and the current Git repository root. Never infer a base version from a floating branch or fetch an unpinned moving ref. A later remote resolver may fetch a tag/commit, but it must resolve and record an immutable commit SHA before planning.

## Eligibility rules

Only files selected by the base/target manifest's managed-path allowlist are candidates. User-owned paths are never read for merge or written. Protected paths are excluded even if a manifest is accidentally broadened.

- `update`: eligible for a three-way content merge.
- `add`: eligible only when the project destination does not exist.
- `already_current`: no operation.
- `user_modified`, `user_deleted`: preserve as-is.
- `delete_candidate`: report only; never delete in this phase.
- `protected`: skip without opening or hashing project content.
- `conflict`: abort the entire run before creating a branch or writing files.

For updates, the merge inputs are the old template baseline, the generated project version, and the target template version. Known initializer substitutions (package, plugin identity, command, permission prefix and project metadata) must be rendered consistently on both template sides before the merge. Do not normalize away arbitrary project edits. Binary files may be copied only when the project bytes exactly match the rendered base or target; otherwise abort.

## Transaction and isolation

1. Run the read-only planner and collect all entries.
2. Prepare every eligible result in a temporary staging directory outside the project checkout.
3. If any merge conflict, unsafe path, symlink, unsupported binary change, or validation error occurs, discard staging and stop. No branch, commit, or PR is created.
4. Require a clean project worktree and a known base branch. Do not stash, reset, clean, or modify user changes.
5. Create a uniquely named branch from the current HEAD using a separate Git worktree. Never checkout the new branch in the user's primary worktree.
6. Write only the prepared managed-file results into that isolated worktree. Do not apply deletion candidates.
7. Run the generated project's configured validation command in the isolated worktree. The initial default is `./gradlew --no-daemon clean check build`; Paper runtime smoke remains a GitHub Actions responsibility and must retain the repository's EULA gate.
8. Commit the candidate, push the branch, and open a PR against the original base branch. If push or PR creation fails, report the branch/worktree location and cleanup instructions; do not silently delete a pushed branch.
9. Leave the PR open. No auto-merge, force-push, branch protection changes, or production-server operations.

## Hard safety invariants

- No write to the user's primary working tree.
- No direct update to the default branch.
- No automatic deletion.
- No conflict resolution strategy that prefers either side.
- No force push or reset.
- No credentials in files, logs, artifacts, or PR body.
- No automatic PR merge.
- No production server access.
- The apply command must require an explicit `--apply`; default mode is report-only.
- The branch and PR must include source/target template versions and immutable source commit identifiers in their description.

## Required test matrix

Unit and integration tests must cover clean update, safe text merge, overlapping conflict, add-only-if-absent, existing destination rejection, binary unchanged/copy/conflict, package path mapping, project-owned file preservation, protected paths, deletion candidate preservation, dirty worktree rejection, branch isolation, failed validation cleanup, PR creation failure reporting, and no-merge behavior.

The first implementation must prove the core merge/staging transaction with local temporary Git repositories before enabling remote push/PR operations. Remote publishing remains an explicit opt-in.

## Rollout

P5.4 is split into two independently reviewable increments:

1. **P5.4a**: deterministic merge engine, safe path handling, all-or-nothing staging, and local temporary-Git integration tests. No remote writes.
2. **P5.4b**: isolated Git worktree, validation, push, and PR creation behind explicit opt-in. CI validates the project; humans review and merge.

This split prevents a first implementation from combining an unproven merge engine with remote side effects.

## P5.4a implementation contract

The local helper is `scripts/prepare_template_upgrade.py`. It reuses the read-only planner, then attempts line-level three-way merges for files classified as `update` or file-level `conflict`. A publishable staging bundle requires the base template, target template, and generated project to be clean Git worktrees; their immutable HEAD revisions and cleanliness flags are recorded in the report. This allows non-overlapping project edits to survive. Any overlapping merge conflict, unsafe path, symlink, missing merge destination, or unsupported binary divergence aborts the whole preparation. Target-side deletions are always skipped and reported; no project file is deleted.

Default execution is report-only. `--stage --stage-dir <new-path>` writes only a patch bundle and JSON report to a new directory outside the generated project. The project checkout is never written. The helper does not create Git branches, push, invoke GitHub, or open PRs; those effects are reserved for P5.4b.


## P5.4b local PR publisher

The explicit PR publisher is `scripts/open_template_upgrade_pr.py`. It validates the staging report, exact project HEAD, template identity/version, immutable base/target Git commits, clean Git snapshots for all three inputs, and the staged-file allowlist. Merge destinations must be tracked regular files; add destinations must be absent from the project, including ignored/untracked files. It requires a clean generated-project repository and requires the checked-out branch to be the intended PR base.

Preview first:

    python3 scripts/open_template_upgrade_pr.py \
      --project . \
      --bundle ../upgrade-bundle \
      --branch template-upgrade/1.1.0

Only after reviewing the preview, publish explicitly:

    python3 scripts/open_template_upgrade_pr.py \
      --project . \
      --bundle ../upgrade-bundle \
      --branch template-upgrade/1.1.0 \
      --publish

With `--publish`, the tool verifies GitHub CLI authentication and that `origin` matches the selected GitHub repository, creates a separate temporary Git worktree, applies only the staged files, runs `./gradlew --no-daemon clean check build` (15-minute timeout), commits and pushes the branch, then opens a PR. It never checks out the branch in the primary worktree and never merges the PR. A successful PR leaves the remote branch intact while cleaning up the temporary local worktree and local branch. If push or PR creation has an uncertain outcome, it preserves recovery information rather than deleting state.
