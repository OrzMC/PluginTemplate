# P5.4c — generated-project end-to-end acceptance

Status: **executed — PASS** (2026-11-29, run 2, template `2edf640`). Run 1 failed only because of
pre-existing template defects D1/D2/D4/D5/D6, fixed in #39. This document is the operator runbook; the
evidence of the executed run lives outside every repository.

## Latest execution (2026-11-29)

| Item | Value |
|---|---|
| Template baseline | `2edf640` (`template.version` 1.0.0; no release tag exists, limitation recorded) |
| Base / target snapshots | `5dd16a2` (1.0.0 + test-only fixture) / `ba257ae` (1.0.1) |
| Generated project | `57e1dee` initial, `02aa696` after user edits |
| Acceptance repository | disposable private repository created for this run and **deleted by the maintainer on 2026-11-29** after the evidence was reviewed (run 1's repository was deleted the same way; its PR had been closed, never merged) |
| Upgrade PR | opened, **never merged**, head `2aded86`; 3 allowlist files, `+7/-2`; the PR and its CI logs disappeared with the repository, so this document and the matrix below are the durable record |

Result: preflight `ready`; planner `unchanged 52 / conflict 1 (merged) / add 1 / delete_candidate 1 /
update 1` with **no false `user_modified`**; staging bundle external with 3 staged files and unchanged
checkouts; dry-run bit-for-bit invariant; publish created a PR containing exactly the 3-file allowlist
(PR head blobs identical to the bundle); generated-project `CI` (build + `./gradlew clean check build`
+ its own 41 Python tests) **passes**; the project checkout stayed on `main`, clean, with no extra
worktree or branch. All 8 negative/recovery cases behaved as required (see the evidence set).

Known limitations recorded during this run (P5.4d follow-up):

- **D8** — managed globs also matched ignored build artefacts (`scripts/__pycache__/*.pyc`) that appear
  when the initializer runs from the base snapshot. Fixed by sharing `EXCLUDED_DIRS` with
  `expand_managed` in `scripts/plan_template_upgrade.py` (#40).
- **D9** — a symlinked `template-manifest.json` made `validate_manifest` treat the symlink target's
  directory as the root, producing a confusing "managed_paths patterns match no files" error instead of
  a symlink rejection. The plan now rejects a symlinked manifest explicitly (#40).
- CodeQL `Analyze Java` cannot run on the disposable private repository ("Advanced Security must be
  enabled"); that check is environment-blocked there, and does pass in `OrzMC/PluginTemplate`.
- **D10** — `scripts/smoke-paper.py` sent the literal `template` command, so a generated project (whose
  root command comes from `--command-name`) timed out in its own smoke run. Found by the M3 fresh-clone
  acceptance; the script now resolves the command and startup message from `project-info.json` and only
  falls back to the template defaults in the template repository itself.
- The Gradle `version` property is intentionally not baked in: release builds pass `-Pversion=<x.y.z>`.

## Goal and safety boundary

Prove the complete P5.1–P5.4b lifecycle against a disposable, independently generated Paper plugin repository:

1. Initialize a project from an immutable template baseline.
2. Make both user-owned and managed-file edits in the generated project.
3. Prepare a three-way upgrade from a committed target-template snapshot.
4. Verify the staging bundle is external to the project and the project checkout remains unchanged.
5. Run the publisher in dry-run mode, then explicitly publish a branch and PR.
6. Verify the PR diff, generated-project build, CI, and recovery behavior.

**Never use `OrzMC/OrzMCPlugin`, `OrzMC/RealTime`, any production checkout, or the production Minecraft server.** Use a new disposable repository (recommended: `OrzMC/PluginTemplateAcceptance`) and a disposable local Paper runtime only if the generated-project CI requires it. Do not place credentials, server properties, worlds, or EULA files in the generated repository.

The publisher never merges a PR. Human review and merge are separate operations and are not part of this acceptance.

## Preconditions

- macOS/Linux/WSL shell, Git, Python 3, JDK 25, and GitHub CLI (`gh`) installed.
- `gh auth status` succeeds for the disposable GitHub repository.
- The disposable repository has an `origin` URL that resolves to the same repository as `gh repo view`.
- The template repository is cloned locally. Keep the source checkout clean.
- Use a fresh temporary working directory. Do not reuse a previous acceptance project or bundle.

Set paths (adjust only the workspace root and GitHub owner/repository if necessary):

```bash
export WORK="$HOME/orzmc-p5-4c-acceptance"
export TEMPLATE="$WORK/PluginTemplate"
export BASE="$WORK/PluginTemplate-base"
export TARGET="$WORK/PluginTemplate-target"
export PROJECT="$WORK/PluginTemplateAcceptance"
export BUNDLE="$WORK/upgrade-bundle"
mkdir -p "$WORK"
git clone https://github.com/OrzMC/PluginTemplate.git "$TEMPLATE"
git -C "$TEMPLATE" status --short
git -C "$TEMPLATE" rev-parse HEAD
```

Record the output SHA as `target_source_commit`. Confirm the working tree is clean. The baseline commit must be the exact template commit from which the generated project's `template-manifest.json` says version `1.0.0` was initialized. If a release tag for that version exists, resolve it to a commit and record both tag and SHA. Otherwise use the exact commit used for initialization and record that limitation; do not invent a historical tag.

## A. Create the base snapshot

Create the base checkout at the exact selected baseline commit. Do not use a moving branch name as the baseline.

```bash
git clone "$TEMPLATE" "$BASE"
git -C "$BASE" checkout --detach BASE_SHA
git -C "$BASE" status --short
git -C "$BASE" rev-parse HEAD
```

Replace `BASE_SHA` with the verified 40-character commit SHA. The base checkout will receive a small, committed test-only fixture in section B before the project is generated. Do not edit the real template checkout.

## B. Prepare the fixture snapshots, then generate the project

Prepare the base snapshot before project initialization. In `$BASE`, add a harmless managed fixture file at `scripts/p5-4c-obsolete-fixture.txt` and add that exact path to `managed_paths` in `template-manifest.json`. Commit this as a test-only baseline commit. Keep `template.version` at `1.0.0`.

Then create the target snapshot from the committed base snapshot (not from a different unrelated history):

```bash
git clone "$BASE" "$TARGET"
git -C "$TARGET" status --short
git -C "$TARGET" rev-parse HEAD
```

In `$TARGET`:

- Bump `template.version` in `template-manifest.json` to `1.0.1`.
- Make a small, non-overlapping edit to a managed text file that the generated project will also edit.
- Add `scripts/p5-4c-added-fixture.txt` and add its exact path to `managed_paths`.
- Delete `scripts/p5-4c-obsolete-fixture.txt` and remove its path from `managed_paths`.
- Commit all target fixture changes. Do not add fixture-only changes to the real template repository.

Now initialize the project from the committed `$BASE` snapshot. Preview first; then explicitly apply:

```bash
python3 "$BASE/scripts/init_project.py" \\
  --output "$PROJECT" \\
  --project-name "Plugin Template Acceptance" \\
  --plugin-name PluginTemplateAcceptance \\
  --package-name com.example.acceptance \\
  --command-name acceptance \\
  --version 1.0.0 \\
  --description "Disposable P5.4c template upgrade acceptance project" \\
  --author "OrzMC Acceptance"

python3 "$BASE/scripts/init_project.py" \\
  --output "$PROJECT" \\
  --project-name "Plugin Template Acceptance" \\
  --plugin-name PluginTemplateAcceptance \\
  --package-name com.example.acceptance \\
  --command-name acceptance \\
  --version 1.0.0 \\
  --description "Disposable P5.4c template upgrade acceptance project" \\
  --author "OrzMC Acceptance" \\
  --apply
```

Initialize Git in the generated directory, commit the complete generated project, and create a new empty private or public disposable GitHub repository named `PluginTemplateAcceptance`. Add it as `origin` and push the initial branch. Do not reuse an existing project repository.

```bash
cd "$PROJECT"
git init -b main
git add .
git diff --cached --check
git commit -m "chore: generate template acceptance project v1.0.0"
git remote add origin https://github.com/OrzMC/PluginTemplateAcceptance.git
gh repo view --json nameWithOwner -q .nameWithOwner
git push -u origin main
./gradlew --no-daemon clean check build
bash scripts/inspect-jar.sh
```

Verify `template-manifest.json` has template ID `org.orzmc.paper-plugin` and version `1.0.0`. Record the generated project HEAD as `project_initial_commit`.

Next, in the generated project, make and commit these user changes:

- Change a non-managed application file or add a new application file. This must survive the upgrade unchanged.
- Make a small, non-overlapping edit to the same managed text file changed by the target snapshot, on a different line/section from the target edit.
- Add a separate user-owned file containing a unique marker such as `USER_OWNED_ACCEPTANCE_MARKER`.
- Do not modify protected paths or add credentials.

Push the user-edit commit to the disposable repository. Confirm the base, target, and project Git worktrees are clean. Record both snapshot SHAs and the user-edit project SHA. The base and target snapshots must share ancestry, and the generated project's manifest must still say `1.0.0`.

## C. Read-only environment preflight

Before planning or staging, run the P5.4c preflight:

```bash
python3 "$TEMPLATE/scripts/check_template_upgrade_acceptance.py" \\
  --base-template "$BASE" \\
  --target-template "$TARGET" \\
  --project "$PROJECT" | tee "$WORK/preflight-report.json"
```

Expected: `result: ready`; all three repositories are distinct, clean Git roots; template IDs match; the generated project version matches the base; target version differs; and the base commit is an ancestor of target. The command is read-only and exits non-zero on any failed check. It does not replace the planner or staging validations.

## D. Planner and staging acceptance

Run the read-only planner first:

```bash
python3 "$TEMPLATE/scripts/plan_template_upgrade.py" \
  --base-template "$BASE" \
  --target-template "$TARGET" \
  --project "$PROJECT" \
  --format json | tee "$WORK/planner-report.json"
```

Expected classifications: the jointly edited managed file as `conflict` (also the merge candidate — the edits are non-overlapping, so the staging step merges them), the target-added managed file as `add`, the target-removed file as `delete_candidate`, and unlisted user-owned files absent from the plan. `protected` entries only appear when a managed pattern also matches a protected pattern; the shipped manifest has no such overlap. Planner execution must not change any checkout.

Prepare an external staging bundle:

```bash
python3 "$TEMPLATE/scripts/prepare_template_upgrade.py" \
  --base-template "$BASE" \
  --target-template "$TARGET" \
  --project "$PROJECT" \
  --stage \
  --stage-dir "$BUNDLE"
```

Expected:
- Exit status 0 and a report containing immutable base/target/project commit SHAs.
- All three worktree-clean flags are true.
- The bundle is outside `$PROJECT`, and contains `upgrade-report.json` plus exactly the listed staged files.
- The user's non-overlapping edit is retained in the staged merged content.
- The target-added managed file is staged.
- The delete candidate is reported only; no deletion payload is applied.
- No project file, index, branch, or HEAD changes.

Capture before/after evidence:

```bash
git -C "$PROJECT" status --porcelain --untracked-files=all
git -C "$PROJECT" rev-parse HEAD
git -C "$BASE" status --porcelain --untracked-files=all
git -C "$TARGET" status --porcelain --untracked-files=all
find "$BUNDLE" -type f -print | sort
cat "$BUNDLE/upgrade-report.json"
```

## E. Publisher dry-run and explicit publish

First run the publisher without `--publish`:

```bash
cd "$PROJECT"
python3 "$TEMPLATE/scripts/open_template_upgrade_pr.py" \
  --project "$PROJECT" \
  --bundle "$BUNDLE" \
  --branch template-upgrade/1.0.1
```

Expected: mode is `dry-run`, it prints the intended origin/base/branch/version/file allowlist, and no branch, worktree, push, or PR is created. Verify the project HEAD and clean status are unchanged.

Only after reviewing the dry-run output and confirming `origin` points to the disposable acceptance repository, explicitly publish:

```bash
python3 "$TEMPLATE/scripts/open_template_upgrade_pr.py" \
  --project "$PROJECT" \
  --bundle "$BUNDLE" \
  --branch template-upgrade/1.0.1 \
  --publish
```

The default validation command is `./gradlew --no-daemon clean check build` (15-minute timeout). Expected: validation runs in an isolated Git worktree; only the approved staged paths are committed; a dedicated branch is pushed; a PR is opened against `main`; the original project checkout remains on its original branch/HEAD and clean. The publisher must not merge the PR.

Inspect the PR diff manually. It must contain exactly the staged allowlist; it must not contain user-owned files, secrets, server data, generated build outputs, or deletions. Wait for the disposable repository's CI to complete and record all checks. Do not merge the PR as part of this test.

## F. Negative and recovery cases

Run each negative case with a fresh generated project, fresh snapshots, and a fresh bundle. Never reuse the successful fixture's worktree.

1. **Overlapping edit conflict:** change the same lines in the managed file in both project and target. Staging preparation must exit non-zero, identify the conflicting path, and create no bundle. All project files and HEAD remain unchanged.
2. **Add-path collision:** create an untracked or ignored project file at the exact target-added managed path. Preparation must abort rather than overwrite it.
3. **Unsafe path/symlink:** introduce a symlink at a managed destination or staged payload path. The preparation/publisher must reject it.
4. **Dirty checkout:** dirty any base, target, or project checkout. Staging must reject the dirty state; no automatic stash/reset/clean is permitted.
5. **Dry-run invariance:** use a valid bundle and verify dry-run creates no local branch, worktree, remote branch, or PR.
6. **Build failure before push:** use a controlled validation command that exits non-zero. No remote branch or PR may be created; the temporary unpublished worktree/branch should be cleaned up.
7. **Push/PR uncertainty:** do not simulate this against a real project repository. Use a disposable local bare remote and fake `gh` executable (or an isolated test harness) to force push failure and PR-creation failure. If push was attempted or may have succeeded, recovery information and the remote branch/worktree must be preserved; do not blindly delete or retry.
8. **Project HEAD drift:** change the project HEAD after bundle creation. Publisher must reject the stale bundle before publishing.

## G. Evidence and pass criteria

Store evidence outside all Git repositories in `$WORK/evidence/`:

- Template repository URL, baseline tag (if any), baseline SHA, target SHA.
- Generated project repository URL, initial SHA, post-user-edit SHA.
- Base/target/project manifest copies and `upgrade-report.json`.
- Planner JSON, staging command output, publisher dry-run output.
- Published branch name, PR URL, PR head SHA, changed-file list, and CI check results.
- Before/after `git status --porcelain` and `git rev-parse HEAD` for each checkout.
- Negative-case commands, exit codes, output, and filesystem/remote-state verification.
- A final result table with PASS/FAIL/NOT RUN; never mark an unexecuted case as passed.

P5.4c passes only when the happy path and all required negative/recovery cases have reproducible evidence, the PR contains only the approved allowlist, CI succeeds, and the original generated-project checkout remains unchanged and clean. Any unexpected write, overwrite, deletion, leaked secret, or loss of recovery state is an automatic failure. Record defects as P5.4d follow-up work; do not enable automated upgrades for real projects until resolved.

## Cleanup

After evidence has been reviewed and retained, close (do not merge) the disposable acceptance PR, then delete only the disposable acceptance repository and temporary workspace if the operator explicitly chooses to do so. Preserve evidence. Never run broad `git clean`, `rm -rf`, or branch deletion commands against a non-disposable path.

Both disposable repositories from the 2026-11-29 runs were deleted this way: the PRs were closed or left unmerged, the raw evidence (preflight/planner JSON, staging report, dry-run output, PR diff, CI check lists, per-case negative logs, before/after `git status`) was retained outside every repository, and only the summaries in this document and in `docs/plugin-template/status.md` are versioned.
