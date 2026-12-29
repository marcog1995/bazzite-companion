---
trigger: always_on
description: Shared collaboration workflow for Bazzite Companion experimental branches.
---

# Bazzite Companion Experimental Branch — Shared AI Collaboration Rule

1. Read the root `AGENTS.md` and `PLAN.md` before editing. Start with `AGENTS.md` section 1: version 1.5.0 changed the file layout, and its **Do not undo** table is binding. They define scope, branch policy, architecture and verification.
2. Update both documents when a significant change affects their contents. Record completed work, evidence and open checks in the plan at each milestone.
3. Keep these coordination files on experimental branches and outside package builds. Confirm the canonical remote and the user's publication instructions before transferring work to a shared branch.
4. Use a case-sensitive Linux worktree, English repository text and local package backups outside Git.
5. Do not commit PYZ or ZIP packages. Push a matching `vX.Y.Z-experimental.N` tag only after an explicit release request. The workflow publishes both verified assets as a pre-release. Verify the run and public downloads. Keep local copies outside Git.
6. Exercise a partial component selection alongside Install All. Check that the installer, updater and cleanup stages carry the same registry, and verify authenticated File Transfer with Clipboard absent.
7. Edit the current files in place. Never restore a whole file from an earlier version, an old package or a cached copy.

## Maintenance

For normal local releases on Marco’s PC, write both files directly to `/var/home/Mugo/Projects/` with `python3 build_release.py --experimental --pyz-dir /var/home/Mugo/Projects/ --zip-dir /var/home/Mugo/Projects/`. Keep build staging temporary. Never assume a local installation is requested. Check the preceding installed PYZ with installed_versions() before changing SHARED_BACKEND. Follow the eight interface rules and run both WebKit hosts for shared UI changes. Maintain the issue table only when authorized.
