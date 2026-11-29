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

The transactional apply safety contract is specified in [upgrade-apply-design.md](upgrade-apply-design.md). P5.4a provides local-only three-way merge and external staging; it does not modify the generated project or publish branches. Run `python3 scripts/prepare_template_upgrade.py --help` for its interface. Remote worktree/push/PR creation remains disabled until P5.4b. Automatic merge remains disabled.
