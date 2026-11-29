# Roadmap

## P1 — Minimal baseline

- [x] Java 25, Gradle Kotlin DSL, multi-module structure
- [x] Core lifecycle contract and rollback-capable module manager
- [x] Traditional plugin.yml and minimal Brigadier command
- [x] JUnit lifecycle tests and CI workflow
- [x] Add Gradle Wrapper 9.9.2 and verify clean build in GitHub Actions
- [x] Verify plugin startup and command on a real Paper 26.3 server ([acceptance procedure](real-server-acceptance.md), [record](real-server-acceptance.md#final-verdict))
- [x] Confirm repository LICENSE with maintainer (MIT; merged to main)

## P2 — Runtime

P2.0 架构设计见 [docs/p2-runtime-design.md](p2-runtime-design.md)。建议顺序：资源所有权/生命周期 → 类型化配置 → Listener 与命令 → Paper Scheduler →（有独立证据后）Folia。

- [x] P2.1 Module-owned ResourceScope、逆序清理、启动回滚和关闭异常隔离（PR #4；CI Run #41）
- [x] P2.2 Typed config、校验和 schema v0→v1 migration（PR #6；CI Run #45）
- [x] P2.3 Listener ownership、permission nodes 和 /template reload（PR #8；CI Run #49）
- [x] P2.4 Paper main-thread/async one-shot scheduler、TaskHandle 状态机和 ResourceScope 取消（PR #9；CI Run #53）
- [ ] P2.5 Folia global/region/entity/async adapters and real smoke tests
- [ ] Only then consider folia-supported: true

## P3 — Quality

- [x] Paper 26.3 MockBukkit integration tests for Listener ownership and Paper YAML config store round-trip/backup/atomic replacement; skipped tests fail the build and JUnit XML/HTML reports are retained (PR #17 and PR #25; Paper API test runtime pinned to MockBukkit's matching build)
- [x] Real Paper smoke runner + EULA-gated GitHub Actions job; real Paper smoke runs passed repeatedly (CI Runs #61–#65 and later CI runs)
- [x] Daily latest-STABLE Paper 26.3 workflow implemented and first scheduled execution verified on 2026-11-28 (Run #46136136828; Paper 26.3 build 263; Java 25; isolated smoke and evidence upload successful) ([nightly workflow](../.github/workflows/nightly-paper.yml), [operations](nightly-paper.md))
- [x] At least 19 successful real Paper smoke runs; startup timeout, command-response timeout, EULA denial and forced process cleanup covered by regression tests (PR #14/#15)
- [x] Add advanced CodeQL Java/Kotlin analysis workflow with manual Gradle build, PR/main/weekly triggers and fork-safe SARIF upload (PR #24, first PR scan successful)
- [ ] Enable repository-level Dependency graph, then rerun Dependency Submission; Run #45968683137 generated the Gradle snapshot successfully but GitHub rejected submission because Dependency graph is disabled. Also verify Dependabot alerts/security updates, Secret scanning and push protection settings ([security guide](security.md)); automated dependency submission and weekly version updates are implemented in PR #19

## P4 — Initialization and release

- [x] Parameterized project/package/command initializer with dry-run/apply safety, Python regression tests, generated-project Gradle build and JAR inspection; CI Run #46226258726 (build + Paper smoke) and CodeQL Run #46226258735 passed (scripts/init_project.py, docs/initializer.md)
- [ ] GitHub Release; optional Hangar/Modrinth publish

## P5 — Safe evolution

- [x] P5.1 Template ownership manifest, protected-path rules, user-owned-by-default policy, three-way-merge-only upgrade contract and manifest validator; no automatic file writes (`template-manifest.json`, `scripts/validate_template_manifest.py`, `docs/template-upgrades.md`)
- [x] P5.1–P5.4 safe evolution: ownership manifest, read-only planner, generated-project rehearsal, transactional staging/publisher and real-project acceptance (PRs #32–#41)
- [x] P5.5.1 generated project provenance: exact source commit, template identity/version/repository, project UUID and UTC initialization time in project-info.json; clean-source enforcement and legacy compatibility (docs/project-provenance.md)
- [x] P5.5.2 read-only Project Registry: explicit local registration and safe workspace inventory plus authenticated GitHub discovery with explicit public/private/all visibility; provenance, legacy/mismatch and Git state reporting; no repo writes, clones or fetches (PR #43/#44, scripts/scan_project_registry.py, scripts/discover_github_projects.py, docs/project-registry.md)
- [x] P5.5.3 read-only version drift report: validate a pinned target commit and compare each project's immutable source_commit ancestry; classify current/behind/unknown/blocked; dirty/inconsistent projects are blocked; no upgrades are initiated (PR #46, scripts/template_drift_report.py, docs/template-drift-report.md)
- [x] P5.5.4 disposable multi-project Registry acceptance: end-to-end local scan + fake GitHub discovery + pinned drift report across current/behind/legacy/dirty/mismatch/missing/archive/template-source cases; verifies no project writes (PR #49; CI #46258467795, CodeQL #46258467678; scripts/accept_project_registry.py, docs/acceptance/p5-5-4-registry.md)
- [x] P5.6 read-only multi-project upgrade planning: join local Registry, pinned drift report and three-way file planner; validate template origin/provenance/checkout state; use local immutable Git archives only; report current/plan_ready/blocked/unknown without writes or network (PR #51, scripts/plan_registered_projects.py, docs/multi-project-upgrade-planning.md)
- [ ] P5.6.1 disposable multi-project planner acceptance: run Registry → drift → planner across current/behind/conflict/dirty/legacy/mismatch/missing-checkout projects; verify shared base comparison reuse and byte-for-byte project/worktree immutability (tests/test_multi_project_planner_acceptance.py, docs/acceptance/p5-6-1-multi-project-planner.md)

No business code from RealTime or OrzMCPlugin is included. No SDK/Build Logic split or Folia support claim in P1–P2.
