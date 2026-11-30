# Project initializer

scripts/init_project.py creates an independent plugin project from this repository.

## Safety contract

- Dry-run is the default. It prints the exact text-file edits and Java package-directory moves without creating output.
- --apply is required to write files.
- The output directory must not exist and must be outside the source repository.
- Existing output is never overwritten.
- Creation is staged in a temporary sibling directory and moved into place only after all transformations succeed.
- .git, Gradle caches/build outputs, IDE state, virtual environments and dependency directories are excluded.
- The generated project includes project-info.json with project identity, semantic version, description, author and MIT license metadata. Its provenance object records template ID/version/repository, the exact source Git commit, a generated project UUID and UTC initialization time.
- Apply requires the source template to be a clean Git checkout with a committed HEAD and a valid template-manifest.json; dirty or archive-based source directories are rejected rather than recording an inaccurate commit.
- Provenance is stored in project-info.json, not the template-managed template-manifest.json, so project-specific UUIDs and timestamps cannot create false three-way merge conflicts.
- The initializer does not initialize Git, publish releases, access secrets or connect to a Minecraft server.

## Example

Preview:

    python3 scripts/init_project.py \
      --output ../ExamplePlugin \
      --project-name "Example Plugin" \
      --plugin-name ExamplePlugin \
      --package-name com.example.plugin \
      --command-name example \
      --version 1.2.3 \
      --description "Example Paper plugin" \
      --author "Example Authors"

Create only after reviewing the preview:

    python3 scripts/init_project.py \
      --output ../ExamplePlugin \
      --project-name "Example Plugin" \
      --plugin-name ExamplePlugin \
      --package-name com.example.plugin \
      --command-name example \
      --apply

Then validate the generated project:

    cd ../ExamplePlugin
    ./gradlew --no-daemon clean check build
    bash scripts/inspect-jar.sh

## Current identity transformations

- Gradle root project name, artifact basename and initial version
- plugin.yml plugin name and CI JAR lookup patterns
- Java package declarations and matching src/main/java / src/test/java directory trees
- Brigadier root command literal and `/template` documentation references (whole tokens only; `template-upgrade/...` branch names are never rewritten)
- Permission-node namespace
- README identity and the human project title used in default plugin messages
- JAR inspection path expectations

The artifact version is **not** hardcoded into the generated project: `build.gradle.kts` reads the Gradle `version` property and falls back to `0.1.0-SNAPSHOT`, so release builds pass `-Pversion=<x.y.z>`. The initializer only replaces the explicit `version = "0.1.0-SNAPSHOT"` literal when a template file contains it.

The Java entry-point class remains TemplatePlugin and the registrar remains TemplateCommandRegistrar; these are implementation type names, not deployment identity. Renaming types can be a later explicit option, rather than an implicit side effect.

The initializer is intentionally conservative: it performs explicit known-token replacements, not a broad replacement of every occurrence of the word template.

## First release in a generated project

The generated project keeps the template's release pipeline, so only project-specific data needs replacing:

1. **Marketplace identity** — rewrite [`platform-listings.md`](platform-listings.md) (name, one-liner, links, category,
   platform versions) and drop the template's 核对记录 rows. Publishing and page sync read the **repository variables**
   `HANGAR_PROJECT_ID` (namespace/slug, e.g. `OrzMC/DemoPlugin`) and `MODRINTH_PROJECT_ID`, so the generated project never
   writes the template's pages.
2. **Credentials** — add repository secrets `HANGAR_API_TOKEN` (`create_version` + `edit_page`) and `MODRINTH_TOKEN`
   (`CREATE_VERSION` + `WRITE_PROJECT`); `HANGAR_PROJECT_ID` / `MODRINTH_PROJECT_ID` as variables.
3. **Release notes** — `CHANGELOG.md` ships with the template's history; replace it with your own `## [x.y.z]` sections.
   Tagging fails closed without a section for that version.
4. **Version** — the tag is authoritative (`-Pversion=<tag>`); `template-manifest.json`'s `template.version` tracks the
   template baseline for upgrade planning, not your plugin version.
5. **Housekeeping** — the entry classes stay `TemplatePlugin` / `TemplateCommandRegistrar` (implementation names, see above);
   rename them in one commit if you want project-specific names.
