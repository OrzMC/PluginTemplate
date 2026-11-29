# Read-only upgrade planner

The planner compares three local trees:

- Base template: exact template version recorded by the generated project.
- Target template: a newer checkout of the same template repository.
- Project: the user's generated project.

Example:

    python3 scripts/plan_template_upgrade.py \
      --base-template ../PluginTemplate-v1.0.0 \
      --target-template ../PluginTemplate-v1.1.0 \
      --project ../MyPlugin

JSON report:

    python3 scripts/plan_template_upgrade.py \
      --base-template ../PluginTemplate-v1.0.0 \
      --target-template ../PluginTemplate-v1.1.0 \
      --project ../MyPlugin \
      --format json

The planner normalizes only known initializer substitutions (package, plugin name, command, permission namespace and description) before comparing project files with the old baseline. It classifies managed files as update, add, already-current, user-modified, conflict, delete-candidate or protected.

It is strictly read-only: it does not fetch repositories, create branches, write files, apply patches, delete files or resolve conflicts. Paths absent from the managed-path allowlist remain user-owned and are not considered.

The next implementation stage is specified in [the transactional PR-only apply design](upgrade-apply-design.md). The apply engine must consume a reviewed report, use a three-way merge, stop on every conflict and open a human-reviewed PR. Automatic apply remains disabled.
