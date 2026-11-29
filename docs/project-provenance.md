# Generated project provenance

## Data contract

The initializer appends a provenance object to the existing project-info.json. Existing top-level identity fields remain unchanged.

```json
{
  "provenance": {
    "template_id": "org.orzmc.paper-plugin",
    "template_version": "1.0.0",
    "source_repository": "https://github.com/OrzMC/PluginTemplate",
    "source_commit": "40-character immutable Git commit SHA",
    "project_id": "UUID generated once at initialization",
    "initialized_at": "UTC RFC 3339 timestamp"
  }
}
```

The example values are illustrative. The initializer writes the actual template manifest values and the exact Git HEAD from which it copied the files.

## Guarantees

- source_commit identifies the exact committed template snapshot used by the initializer. A moving branch name or version string alone is not accepted as a substitute.
- The source must be a clean Git worktree. Modified, staged or untracked files cause initialization to fail before the output directory is created.
- The source manifest must be a regular file and provide template ID, semantic version and HTTPS GitHub source repository.
- project_id is a UUID generated once per project. It is not a repository name and does not change when the repository is renamed or transferred.
- initialized_at is UTC and is informational; it is not used to order or authorize upgrades.
- No credentials, tokens, machine paths or server details are recorded.
- The provenance object is kept in project-info.json, which is project metadata rather than a template-managed upgrade path. The shared template-manifest.json remains identical to the source template.

## Backward compatibility

Existing generated projects with the older project-info.json shape remain valid. Consumers must treat a missing provenance object or missing individual fields as unknown, not fabricate values from repository names or current template HEAD.

The Registry introduced in P5.5.2 will read:
1. template-manifest.json for the installed template identity/version and upgrade policy;
2. project-info.json.provenance for project identity and immutable source origin.

Legacy projects without provenance remain discoverable by template identity/version, but their original base commit is unknown until explicitly reconciled by an operator. They must not be automatically assigned the latest template commit.
