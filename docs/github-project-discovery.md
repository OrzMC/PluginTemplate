# GitHub Project Discovery (read-only)

This is the remote discovery companion to the local Project Registry. It only discovers repositories visible to the authenticated GitHub CLI identity; it cannot enumerate repositories the credential cannot access.

## Prerequisites

- Install GitHub CLI (gh).
- Authenticate with gh using a credential that has read access to the target organization and repository contents.
- Use an organization-scoped read-only credential. Do not use a token with write permissions for this scanner.

## Explicit visibility boundary

The visibility argument is required:

- public: only public repositories.
- private: only private repositories visible to the authenticated identity.
- all: public and private repositories visible to the authenticated identity.

The scanner does not silently include private repositories. Choosing private or all is an explicit operator action. Archived repositories are skipped unless --include-archived is supplied.

## Run

    python3 scripts/discover_github_projects.py \
      --registry ../private-project-registry.json \
      --org OrzMC \
      --visibility public

To include private repositories visible to the authenticated gh identity:

    python3 scripts/discover_github_projects.py \
      --registry ../private-project-registry.json \
      --org OrzMC \
      --visibility all \
      --format json

The scanner enumerates organization repositories through gh api, then reads only template-manifest.json. It reads project-info.json only for repositories whose template ID matches the registry. It does not clone repositories or fetch Git objects.

## Output

Each matching project includes repository URL, default branch, visibility, archived/fork flags, template version, provenance, registered status and warnings. Legacy projects remain visible with unknown provenance. New discoveries are suggestions only; the scanner does not append them to the registry file.

## Safety and limitations

- Read-only GitHub API requests only: organization repository listing and Contents API reads for two JSON files.
- No GitHub write API, clone, fetch, pull, local checkout, branch creation or project-file writes.
- Uses gh CLI authentication without printing the username or token.
- A 404 for template-manifest.json means the repository is not a candidate; 404 for project-info.json means legacy provenance.
- Other API errors are summarized without echoing raw CLI stderr, which could contain sensitive context.
- Pagination is enabled. A configurable 500-repository safety limit prevents unexpectedly large scans; increase it explicitly only after reviewing the organization scope.
- GitHub visibility is limited to repositories returned to the authenticated credential. This is not proof that every organization repository was visible.
- The output is not an authoritative current/behind decision. P5.5.3 will compare immutable source commits against pinned template releases after version governance is defined.
