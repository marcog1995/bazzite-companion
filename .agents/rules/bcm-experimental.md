# Branch workflow

Confirm the remote and target ref against https://github.com/marcog1995/bazzite-companion. Review status and preserve staged, unstaged and new files. Work from the current sources on a case-sensitive Linux filesystem. Use a separate worktree for integration. Keep main separate from experimental.

Only update shared branches, trackers or releases on explicit request. Follow [Contributing](../../CONTRIBUTING.md#publish-a-release). Verify the local packages before pushing, compare the remote commit with the requested branch and publish only the corresponding tag. Keep historical tags. For CI-only retries compare application sources with the previous tag except the manifest. Verify the workflow, both public downloads and GitHub digests. Preserve Latest Stable for experimental releases. Never commit packages or local backups.
