# Repository security and dependency hygiene

## Automated dependency inventory

`.github/workflows/dependency-submission.yml` submits a Gradle dependency graph on every push to `main` and supports manual dispatch. It uses the official Gradle dependency-submission action with the repository's JDK 25 toolchain and `contents: write` permission.

The dependency graph powers GitHub's dependency inventory and Dependabot vulnerability alerts. The workflow is intentionally separate from build/test CI so a missing repository security setting does not block plugin builds.

## Dependency update automation

`.github/dependabot.yml` checks the Gradle dependency declarations and GitHub Actions references weekly. Dependabot opens bounded update PRs (maximum five open PRs per ecosystem). Review update PRs through the normal build, unit-test, and real Paper smoke gates.

## Dependency security overrides

Transitive dependencies of the provided APIs can lag behind published security fixes. Two explicit override
points pin the first patched release for every open advisory, so a template build never resolves a version
known to be vulnerable:

| Where | Module | Forced version | Why it is there |
|---|---|---|---|
| `build.gradle.kts` (`subprojects`) | `com.google.guava:guava` | `33.7.2-jre` | Transitive of `paper-api` |
| `build.gradle.kts` (`subprojects`) | `org.apache.logging.log4j:log4j-api` | `2.26.1` | Transitive of `paper-api` |
| `build.gradle.kts` (`subprojects`) | `org.codehaus.plexus:plexus-utils` | `3.6.1` | Transitive of `paper-api` via the Maven resolver |
| `build.gradle.kts` (`subprojects`) | `org.apache.commons:commons-lang3` | `3.18.0` | Transitive of `mockbukkit` / `paper-api` via `maven-artifact` |
| `plugin-paper/build.gradle.kts` (`buildscript`) | `org.apache.httpcomponents.client5:httpclient5` | `5.6.3` | Pulled in by `io.papermc.hangar-publish-plugin` |
| `plugin-paper/build.gradle.kts` (`buildscript`) | `org.apache.httpcomponents.core5:httpcore5` | `5.4.3` | Transitive of `httpclient5` |
| `plugin-paper/build.gradle.kts` (`buildscript`) | `org.apache.httpcomponents.core5:httpcore5-h2` | `5.4.3` | Transitive of `httpclient5` |

These overrides are compile/test/build-time only. Paper supplies the runtime copies of the `paper-api`
transitives, and the HTTP client versions exist only on the publishing plugin's build classpath, so nothing
here changes what a user's server loads. Remove an override once the upstream declaration already resolves
at or above the patched version.

## CodeQL static analysis

`.github/workflows/codeql.yml` runs advanced CodeQL analysis for Java/Kotlin on pushes to `main`, pull requests targeting `main`, weekly on Monday at 11:30 Beijing time, and manual dispatch.

The workflow uses CodeQL Action v4, JDK 25, Gradle's configured wrapper and a manual build. It disables Gradle's build cache and reruns tasks so CodeQL observes the Java compiler invocations instead of restoring compiled classes from cache. Building between CodeQL initialization and analysis improves Java extraction accuracy for this Gradle project. Fork pull requests still run CodeQL queries, but the `analyze` action sets `upload: never` because their `GITHUB_TOKEN` is read-only. Trusted same-repository PRs, main pushes and scheduled runs upload SARIF normally.

**Do not enable CodeQL default setup at the same time as this advanced workflow.** GitHub treats default and advanced setup as alternative configuration modes. If default setup is already enabled, review it under Settings → Security → Advanced Security before relying on this workflow; choose one mode and disable the other.

The workflow requires the repository to permit GitHub Actions and the `security-events: write` permission. CodeQL results appear under Security → Code scanning after the first successful upload. A successful build alone does not mean CodeQL analysis or SARIF upload succeeded.

## Secret scanning tiers: free vs paid

This project deliberately uses **free-tier features only**. For public repositories Secret scanning and Push
protection are free and enabled. The following are part of the paid product **GitHub Secret Protection** and
are intentionally **not** enabled:

- Validity checks (`secret_scanning_validity_checks`)
- Non-provider / generic patterns (`secret_scanning_non_provider_patterns`)
- Extended metadata checks and AI-detected generic secrets
- Organization-level security configurations that manage the above (they require
  `advanced_security: enabled`, which is the paid GitHub Advanced Security switch)

Do not try to enable them through the repository API or the settings UI: `repos/update` no longer accepts
`secret_scanning_validity_checks` at all, repository-level writes for `secret_scanning_non_provider_patterns`
are silently ignored (HTTP 200, value unchanged), and the code security configuration endpoint rejects any
configuration whose `advanced_security` is `disabled` while Secret Protection features are `enabled`.

## Required repository settings

The GitHub connector used for repository changes cannot enable repository security settings. A repository administrator must verify these once in **Settings → Security & analysis**:

1. Enable **Dependency graph**.
2. Enable **Dependabot alerts**.
3. Enable **Dependabot security updates**.
4. Enable **Secret scanning** and alerts, and **Push protection** if the repository plan exposes them.
5. Do **not** enable validity checks, generic patterns or organization security configurations: they require the
   paid GitHub Secret Protection / Advanced Security entitlement (see "Secret scanning tiers" above).
6. Confirm CodeQL is configured in exactly one mode: the advanced workflow in this repository or GitHub's
   default setup, not both.

GitHub documents secret scanning as free for public repositories. Dependency graph and Dependabot alerts are not necessarily enabled by default for public repositories; the dependency submission workflow requires the dependency graph feature to be enabled before it can populate the graph.

## Security policy

See [SECURITY.md](../SECURITY.md) for private vulnerability reporting guidance. Do not place tokens, API keys, production configuration, or private server addresses in the template repository or its CI logs.

## Scope and limitations

- Dependency submission runs on trusted pushes to `main` and manual dispatch; it does not grant write permissions to untrusted fork pull-request workflows.
- Dependabot version updates and security alerts are not proof that dependencies are vulnerability-free. Review alerts and update PRs.
- GitHub secret scanning covers supported secret patterns; it does not replace review of logs, configs, or manual secret hygiene.
- The normal build/test CI continues to use read-only permissions. Dependency submission and CodeQL use separate workflows with narrowly scoped write permissions.
