# P5.5.4 Disposable multi-project Registry acceptance

## Purpose

Exercise the local Registry inventory and immutable-commit drift report together against multiple isolated projects. This is an automated acceptance fixture, not a scan or migration of any real downstream repository.

## Acceptance matrix

The test creates seven independent temporary Git repositories under a temporary workspace:

| Fixture | Initial state | Expected drift |
|---|---|---|
| CurrentPlugin | New project; source commit equals pinned target | current |
| BehindPlugin | Older template provenance | behind |
| CustomizedPlugin | Older provenance plus committed user-owned file | behind; user file preserved |
| LegacyPlugin | No provenance object | unknown |
| DirtyPlugin | Valid old provenance plus uncommitted local change | blocked |
| MismatchPlugin | Provenance version disagrees with manifest | blocked |
| DivergedPlugin | Valid provenance on divergent history | blocked |

GitHub commit comparison is mocked. No network credentials or real GitHub repositories are used by the acceptance test.

## Run

```sh
python3 -m unittest discover -s tests -p 'test_registry_multi_project_acceptance.py' -v
```

The test snapshots all non-Git project files, each repository HEAD/worktree status, and the registry JSON before and after the scan. Any mutation fails the test. Repeated source commits must share one comparison request.

## Scope and safety

- All seven projects are created under a temporary directory and removed by the test fixture.
- Registry and drift-report code run in read-only mode.
- No clone, fetch, checkout, branch, push, PR, project write, deletion, or automatic upgrade is performed.
- Existing GitHub discovery behavior remains covered by `tests/test_github_project_discovery.py`; this acceptance test validates the local multi-project pipeline and its drift classifications.
- No production project, OrzMCPlugin, RealTime, or server is accessed.
