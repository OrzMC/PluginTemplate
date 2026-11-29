# Release workflow

The repository builds a release JAR and publishes a GitHub Release only when a version tag matching v* is pushed.

## Manual build (does not publish)

Use Actions → Release → Run workflow and enter a semantic version such as 1.2.3. The workflow builds and verifies the JAR, writes a SHA-256 checksum, and uploads both as a 30-day artifact. It does not create a release.

## Publish a GitHub Release

1. Confirm the target commit is on main and CI/CodeQL are green.
2. Ensure the project version is the intended release version.
3. Create and push an annotated tag:

       git tag -a v1.2.3 -m "Release v1.2.3"
       git push origin v1.2.3

4. The workflow runs clean check build with Gradle property version=1.2.3, inspects the plugin JAR, generates a SHA-256 checksum, and creates a GitHub Release with generated release notes and both assets.

The release workflow requires the repository Actions setting to permit workflows and the automatically provided GITHUB_TOKEN to have contents: write. No personal access token or third-party publishing credential is required.

## Scope and safety

- Only pushed v* tags publish a release. Manual workflow runs are build-only.
- The tag determines the release version; the build does not mutate source files or commit version changes.
- GitHub Release assets are the plugin JAR and its SHA-256 checksum.
- Hangar and Modrinth publishing are intentionally not included. Add those only after the project owner supplies the relevant project IDs and configures dedicated repository secrets/environments.
- Never commit API tokens or signing keys.
