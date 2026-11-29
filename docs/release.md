# Release workflow

## Current behavior

The `v*` tag workflow builds and verifies a release JAR, writes a SHA-256 checksum, and creates a GitHub Release. Manual Actions runs are build-only and do not publish.

## v1.0.0 publishing contract

The v1.0.0 target extends the tag-driven release path to **GitHub Releases, Hangar, and Modrinth**:

- One version tag determines the version for all destinations.
- Build and inspect the plugin JAR once, then publish the exact same JAR and checksum.
- Hangar and Modrinth publishing must not run on pull requests, branch pushes, or manual build-only workflow runs.
- No continuous snapshot publishing is enabled by default.
- Missing project IDs or publishing tokens must fail closed; credentials must never be committed or printed.

## Required configuration

The release implementation will use:

- `HANGAR_API_TOKEN` — GitHub Actions repository or environment secret with Hangar version-creation permission.
- `MODRINTH_TOKEN` — GitHub Actions repository or environment secret with Modrinth `CREATE_VERSION` permission.
- A Hangar project ID/namespace and a Modrinth project ID or slug, stored as non-secret Gradle/project configuration.
- Explicit Minecraft version, server platform/loader, release channel, environment and changelog metadata.

The maintainer must create the marketplace projects and configure their identifiers and tokens before the live v1.0.0 publish test. Never use placeholder project IDs for a real release.

## Release sequence

1. Confirm the target commit is on `main`; CI, CodeQL, Paper 26.3 and Folia 26.3 acceptance are green.
2. Confirm the marketplace metadata and credentials are configured.
3. Create and push an annotated semantic version tag, for example:

       git tag -a v1.0.0 -m "Release v1.0.0"
       git push origin v1.0.0

4. The release workflow resolves the version from the tag, runs `clean check build`, inspects the JAR and computes SHA-256.
5. The same verified JAR is published to GitHub Releases, Hangar and Modrinth.
6. Verify each platform reports the same version and the uploaded JAR checksum matches the build artifact.

## Safety

- Only pushed `v*` tags publish.
- Manual workflow runs are build-only.
- Pull-request CI has no marketplace publishing permissions or secrets.
- No API tokens or signing keys are stored in tracked files.
- Never publish a development build to a stable/release channel.
- Marketplace publication is not deployment: no production server is modified.

## References

- [PaperMC Hangar auto-publishing](https://docs.papermc.io/misc/hangar-publishing/)
- [Modrinth create-version API](https://docs.modrinth.com/api/operations/createversion/)
- [Modrinth Minotaur Gradle plugin](https://github.com/modrinth/minotaur)
