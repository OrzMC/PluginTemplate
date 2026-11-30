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

## Release content requirements

A version is not shippable until users can read **what changed** and **what the project is**:

- **Version notes** live in [`CHANGELOG.md`](../CHANGELOG.md) as a `## [x.y.z]` section written for users
  (what changed, and what they must do when upgrading). The tag workflow extracts exactly that section
  with `scripts/release_notes.py` and fails closed when it is missing or empty, so GitHub Release notes,
  the Hangar version changelog and the Modrinth version changelog always carry the same text.
  `python3 scripts/release_notes.py --check` runs in CI against `template-manifest.json`'s version.
- **Project overview** (one-liner + long description) lives in [`platform-listings.md`](platform-listings.md)
  and is written to the Hangar main page and the Modrinth project body on every tag; the release also
  re-reads both pages afterwards and fails when they still differ from the document.
- Published versions can be backfilled: `python3 scripts/sync_version_changelog.py --version 1.0.0 --apply`
  (or `gh workflow run marketplace-pages.yml -f apply=true -f version_changelog=1.0.0`). Two platform limits were
  verified on 1.0.0: **Hangar** has no API to edit a published version (405 on every version write route), so the
  script prints the text to paste in the web UI; **Modrinth** answers 404 to `GET`/`PATCH` on a project under review
  (even with the token, even for a known version ID), so the changelog can only be backfilled after approval.
  Retrying is a manual decision (`--tolerate-unavailable` keeps a review-blocked run green); earlier versions are not
  backfilled retroactively - the next release carries its notes automatically.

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
8. The same tag run extracts the version section from `CHANGELOG.md` **before** building (missing notes stop the
   release), then publishes that text as the GitHub Release body, the Hangar version changelog and the Modrinth
   version changelog.
9. The tag run re-syncs the Hangar main page and the Modrinth description/body from
   [`platform-listings.md`](platform-listings.md) and re-reads both pages to prove the sync landed; unlike earlier
   releases this step is **not** `continue-on-error` — a publish without the refreshed overview is a failed release.
   Run it on demand with `gh workflow run marketplace-pages.yml -f apply=true`; the tokens need `edit_page` (Hangar)
   and `WRITE_PROJECT` (Modrinth) on top of the publish scopes.

## Release v1.0.2 (2026-11-30)

Security-only release: seven transitive dependencies pinned to their first patched versions. Tag `v1.0.2` on `f849102`,
run `46431663399` green. A build-only dry run (`gh workflow run release.yml -f version=1.0.2`, run `46431417584`)
was green first and left no tag or release behind.

| Destination | Result |
|---|---|
| Release notes | extracted from the `[1.0.2]` section of `CHANGELOG.md` before the build |
| GitHub Release | `OrzMCPluginTemplate-1.0.2.jar` 35,998 B, `sha256:82ad8d16…` |
| Hangar | version 1.0.2, `Release` channel, published to `OrzMC/PluginTemplate/versions/1.0.2` |
| Modrinth | version ID `k5OzD03m` on project `khS9imv8` |
| Overview pages | sync step re-read both pages afterwards (both `unchanged`, 891 chars) |

No behaviour change: the overrides are compile/test-time only and the Hangar HTTP client lives on the build
classpath, so nothing new ships inside the plugin JAR.

## Release v1.0.1 (2026-11-30)

First release that carries user-facing notes and refreshes the project overview automatically. Tag `v1.0.1` on `1843e49`,
run `46393573037` green:

| Destination | Result |
|---|---|
| Release notes | extracted from `CHANGELOG.md` (870 chars) before the build |
| GitHub Release | `OrzMCPluginTemplate-1.0.1.jar` 35,998 B, `sha256:832ba077…` |
| Hangar | version 1.0.1, `Release` channel, changelog **869 chars**, file SHA-256 identical to GitHub |
| Modrinth | version `rsqJ1Pca` uploaded with the same changelog |
| Overview pages | Hangar main page and Modrinth description/body synced and re-read afterwards (both `unchanged`, 891 chars) |

## Acceptance release v0.0.1 (2026-11-30)

First real three-destination publication, executed end to end to validate the marketplace path:

- Tag: `v0.0.1` (annotated) on `9155ef3`, which already declares `folia-supported: true` after the same-JAR dual-platform gate.
- Workflow run: [46346047024](https://github.com/OrzMC/PluginTemplate/actions/runs/46346047024) — `Resolve release version`,
  `Build and verify release JAR`, `Validate marketplace configuration`, `Publish Hangar and Modrinth`, `Publish GitHub Release`
  all succeeded (no partial publication).
- Artifact: `OrzMCPluginTemplate-0.0.1.jar`, 35,998 bytes,
  SHA-256 `4f19045f16dd7c5de7271d12f4ee4b1271940b70d9c6f7f0a38fd0f164703a2e`.
- GitHub Release `v0.0.1`: JAR + `.sha256`; the downloaded JAR hash matches the recorded checksum.
- Hangar: version `0.0.1` on channel `Release`, platform `PAPER` 26.3, `reviewState: reviewed`, file
  `OrzMCPluginTemplate-0.0.1.jar` with the same SHA-256 as the GitHub asset.
- Modrinth: version `0.0.1` uploaded as version ID `KJwvrmID` to project `khS9imv8` (log:
  `Successfully uploaded version 0.0.1 to khS9imv8`). The project is **not yet publicly resolvable** through the
  unauthenticated API (`/v2/project/khS9imv8` returns 404), which matches a project that is still in review/unlisted;
  the maintainer needs to submit it for public listing before outside users can find it.

Hangar's project-level `Supports Folia` tag is intentional governance, not something the publication sets: enable it only
once Folia support is announced, and remember that removing it later is a manual web action.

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
