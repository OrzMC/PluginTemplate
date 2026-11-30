# Roadmap

**Current released baseline: v1.0.1** (2026-11-30). The original v1.0.0 scope and hard stop are defined in [PluginTemplate v1.0.0 Release Plan](v1.0.0-release-plan.md); that release gate is complete. Paper 26.3 + Folia 26.3 support and tag-driven GitHub Releases, Hangar, and Modrinth publishing are implemented. Post-v1.0.1 work is maintenance-only unless a concrete defect or explicit scope decision justifies more.

## P1 — Minimal baseline

- [x] Java 25, Gradle Kotlin DSL, multi-module structure
- [x] Core lifecycle contract and rollback-capable module manager
- [x] Traditional plugin.yml and minimal Brigadier command
- [x] JUnit lifecycle tests and CI workflow
- [x] Gradle Wrapper 9.9.2 and clean build verification
- [x] Paper 26.3 real-server runtime acceptance ([procedure and evidence](real-server-acceptance.md))

## P2 — Runtime

P2.0 design: [runtime design](p2-runtime-design.md). Paper/Folia scheduler support and the same-JAR dual-platform acceptance are complete; see [Folia compatibility audit](folia-compatibility-audit.md) and [Folia acceptance](folia-acceptance.md).

- [x] P2.1 Module-owned ResourceScope, reverse cleanup, startup rollback and shutdown isolation
- [x] P2.2 Typed config, validation and schema migration
- [x] P2.3 Listener ownership, permissions and reload command
- [x] P2.4 Paper scheduler abstraction, task lifecycle and ResourceScope cancellation
- [x] P2.5 Paper/Folia region-aware scheduler adapter: global, region, entity and async one-shot operations; module-owned cancellation; async config reload and context-safe sender reply (PR #56 merged as `f7a7856`; CI #46263737110 and CodeQL #46263737149 passed)
- [x] P2.6 Folia thread-safety audit and regression validation (source scan, MockBukkit tests, live Global/Region/Entity/Async/retirement/cross-region harness, and the interactive player sender-context run all passed; command blocks are disabled by Folia itself, so that case is N/A; see [audit](folia-compatibility-audit.md))
- [x] P2.7 Folia 26.3 full runtime acceptance (live harness + interactive player reply after a cross-region move; **final gate: the same release JAR ran on Paper 26.3 build 263 and Folia 26.3 build 30 with identical SHA-256 and `folia_test_metadata_injected: false`**; see [procedure](folia-acceptance.md))
- [x] `folia-supported: true` declared in the real plugin descriptor (PR #70) after P2.5–P2.7 passed and the same-JAR dual-platform gate was green

## P3 — Quality and security

- [x] Paper 26.3 MockBukkit integration tests and EULA-gated isolated Paper smoke
- [x] Daily latest-STABLE Paper 26.3 compatibility workflow
- [x] CodeQL Java/Kotlin analysis
- [x] Dependabot and dependency submission workflows
- [ ] Verify repository Dependency Graph, Dependabot alerts/security updates, Secret Scanning and Push Protection ([security guide](security.md))
- [x] Add isolated Folia 26.3 smoke and live scheduler harness to CI/nightly runtime matrix (CI #46266576646)

## P4 — Initialization and publishing

- [x] Safe parameterized project initializer with dry-run default
- [x] GitHub Release tag workflow with JAR inspection and SHA-256
- [x] Configure Hangar Publish Plugin 0.1.4 for Paper 26.3; Hangar's `Supports Folia` project tag is a maintainer-side setting (PR #62)
- [x] Configure Modrinth Minotaur 2.10.0 for Paper + Folia 26.3 loaders (PR #62)
- [x] Tag-driven workflow publishes the same `plugin-paper:jar` to Hangar, Modrinth and GitHub Releases; only stable `vX.Y.Z` tags publish
- [x] Validate required project variables/tokens fail closed; executable subprocess tests verify missing/blank settings reject and complete settings pass without echoing values (PR #64; CI #46268852947; CodeQL #46268852948)
- [x] Configure real marketplace project IDs/secrets and verify live Hangar + Modrinth uploads with matching version and JAR SHA-256 (v1.0.0; v1.0.1 published through the same release workflow; Modrinth public visibility remains subject to review)

## P5 — Safe evolution

- [x] P5.1 Template ownership manifest, protected-path rules and manifest validator
- [x] P5.1–P5.4 Safe evolution: read-only planner, generated-project rehearsal, transactional staging/publisher and real-project acceptance
- [x] P5.5.1 Generated project provenance
- [x] P5.5.2 Read-only Project Registry and explicit-scope GitHub discovery
- [x] P5.5.3 Read-only pinned version drift report
- [x] P5.5.4 Disposable multi-project Registry acceptance (PR #49)
- [x] P5.6 Read-only multi-project upgrade planning (PR #51)
- [x] P5.6.1 Disposable seven-project planner acceptance (PR #54; CI and CodeQL passed; merged as `07154a36ca22e4cbe06977a17b9df2bbb2c0d36d`)

P5 is closed. Do not add further Registry/planner capabilities unless an acceptance test exposes a concrete defect.

## v1.0.0 release gate (completed)

- [x] Paper 26.3 + Folia 26.3 compatibility verified on isolated servers (same JAR, SHA-256 `db452ceb…`; see [folia-acceptance.md](folia-acceptance.md))
- [x] Fresh project initialization and independent-agent handoff verified (see [M3 acceptance](acceptance/m3-v1-quality.md))
- [x] Full tests, build, JAR inspection, CodeQL and security settings pass
- [x] GitHub Releases + Hangar + Modrinth live tag publishing verified with identical artifact checksum (`v0.0.1`, SHA-256 `4f19045f…`; project pages, icon and metadata audited aligned)
- [x] Parent `OrzMC/OrzMC` `tools/PluginTemplate` submodule pointer synchronized to the accepted `v1.0.0` commit
- [x] Final docs and HANDOFF reconciled; publish `v1.0.0` (run 46386858433; GitHub Release / Hangar / Modrinth share `8160d4f8…`; see [M3 acceptance](acceptance/m3-v1-quality.md#6-v100-发版已完成))

## Maintenance mode after v1.0.1

Only bug fixes, dependency/security updates, and compatibility updates within Paper/Folia are in scope. New platforms, automatic upgrade merging, production deployment automation, multi-template catalogs, and SDK/Build Logic extraction are out of scope.
