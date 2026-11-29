# P5.6.1 Multi-project planner acceptance

## Purpose

Exercise the complete local planning pipeline against disposable projects:

1. Read-only local Project Registry inventory.
2. Pinned immutable-commit drift classification.
3. Read-only multi-project three-way file planning.

The test uses a temporary template Git repository and temporary generated-project repositories. It does not contact GitHub or access real downstream projects.

## Acceptance matrix

| Project | Expected planner state |
|---|---|
| BehindPlugin | plan_ready; managed update/add entries reported |
| ConflictPlugin | plan_ready; conflicting managed path remains a reported candidate |
| CurrentPlugin | current; no planner run needed |
| DirtyPlugin | blocked; uncommitted file preserved |
| LegacyPlugin | unknown; no historical source commit inferred |
| MismatchPlugin | blocked; provenance/version mismatch |
| MissingPlugin | unknown; checkout unavailable |

Two projects share the same immutable base commit; the drift comparison is expected to be reused. The test fixtures use complete generated-project identity metadata (`package_name` and `package_path`). It snapshots every project file, Git HEAD and worktree status before and after planning.

## Run

    python3 -m unittest discover -s tests -p 'test_*.py' -v

## Safety assertions

- Template base and target snapshots are read with local git archive.
- The fake comparison API prevents network access.
- Project files, Git indexes, branches, remotes and HEADs remain unchanged.
- User-owned files and dirty worktree content are preserved.
- No staging bundle, branch, push, PR or automatic apply is produced.