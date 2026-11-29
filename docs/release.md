# Release workflow

## Build and publish behavior

The `v*` tag workflow builds and inspects the plugin JAR once, computes its SHA-256 checksum, and publishes that exact artifact to Hangar, Modrinth, and GitHub Releases. Manual Actions runs are build-only. Pull requests and branch pushes never publish.

The Gradle publishing integrations are pinned:

- Hangar: `io.papermc.hangar-publish-plugin` 0.1.4.
- Modrinth: `com.modrinth.minotaur` 2.10.0.

The Hangar integration publishes the Paper platform version `26.3`. Hangar's Folia compatibility indicator is a project-level `Supports Folia` tag and must be enabled in the Hangar project settings by the maintainer after Folia support is approved. Modrinth version metadata explicitly targets game version `26.3` and loaders `paper` and `folia`.

## Required GitHub configuration

Repository/environment **variables** (non-secret):

- `HANGAR_PROJECT_ID` — exact Hangar project slug/namespace.
- `MODRINTH_PROJECT_ID` — Modrinth project ID or slug.

Repository/environment **secrets**:

- `HANGAR_API_TOKEN` — Hangar API key with `create_version` permission.
- `MODRINTH_TOKEN` — Modrinth token with `CREATE_VERSION` permission.

The maintainer must create both marketplace projects, configure these values, verify the project metadata and Hangar's `Supports Folia` project tag, and keep tokens out of tracked files. The workflow runs [`scripts/validate_marketplace_config.py`](../scripts/validate_marketplace_config.py) before either marketplace upload and fails closed if any setting is absent or blank. Its subprocess regression tests cover both the missing/blank failure path and the complete-configuration success path; test credentials are never echoed.

## Release sequence

1. Confirm the target commit is on `main`; CI, CodeQL, Paper 26.3 and Folia 26.3 acceptance are green.
2. Confirm the Hangar and Modrinth projects exist and their identifiers, platform metadata and release channels are correct.
3. Create and push an annotated semantic version tag, for example:

       git tag -a v1.0.0 -m "Release v1.0.0"
       git push origin v1.0.0

4. The workflow resolves the version from the tag, runs `clean check build`, inspects the JAR and computes SHA-256.
5. The Hangar and Modrinth Gradle tasks upload the same `plugin-paper:jar` output used by the GitHub Release.
6. The GitHub Release is created or updated with that JAR and its checksum.
7. Verify the published version and downloaded artifact checksum on all three destinations.

## Safety and recovery

- Only pushed stable semantic-version tags (`vX.Y.Z`) publish; prerelease/snapshot tags are rejected.
- Manual workflow runs are build-only; PR and branch workflows do not receive marketplace secrets.
- No API tokens or signing keys are stored in tracked files or printed to logs.
- A partial remote publication can occur if one marketplace accepts an upload and a later destination rejects it. Do not blindly rerun a partially successful tag. Inspect the remote version first and reconcile it before retrying; marketplace APIs may reject duplicate version numbers.
- Marketplace publication is not deployment: no production server is modified.

## References

- [PaperMC Hangar auto-publishing](https://docs.papermc.io/misc/hangar-publishing/)
- [Hangar publish plugin](https://github.com/HangarMC/hangar-publish-plugin)
- [Modrinth Minotaur](https://github.com/modrinth/minotaur)
