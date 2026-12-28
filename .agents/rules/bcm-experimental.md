---
trigger: always_on
description: Shared collaboration workflow for Bazzite Companion experimental branches.
---

# Bazzite Companion Experimental Branch — Shared AI Collaboration Rule

1. Read the root `AGENTS.md` and `PLAN.md` before editing. Start with `AGENTS.md` section 0: version 1.5.0 changed the file layout, and its **Do not undo** table is binding. They define scope, branch policy, architecture and verification.
2. Update both documents when a significant change affects their contents. Record completed work, evidence and open checks in the plan at each milestone.
3. Keep these coordination files on experimental branches and outside package builds. Confirm the canonical remote and the user's publication instructions before transferring work to a shared branch.
4. Use a case-sensitive Linux worktree, English repository text and local package backups outside Git.
5. Do not commit PYZ or ZIP packages. Push a matching `vX.Y.Z-experimental.N` tag only after an explicit release request. The workflow publishes both verified assets as a pre-release. Verify the run and public downloads. Keep local copies outside Git.
6. Exercise a partial component selection alongside Install All. Check that the installer, updater and cleanup stages carry the same registry, and verify authenticated File Transfer with Clipboard absent.
7. Edit the current files in place. Never restore a whole file from an earlier version, an old package or a cached copy.

## Local Bazzite 45 PC Workflow (Persistent Handoff)

These observations describe Alberto’s machine. Check the current worktree, host and manifest before using them. Never assume a local installation or an update was requested.

- **Workspace:** `/var/home/Albus/bsm-workspace/bazzite-shortcuts-manager` (`btrfs`, branch `experimental`).
- **Build packages outside Git:** `python3 build_release.py --experimental --pyz-dir .. --zip-dir ..` (outputs to `/var/home/Albus/bsm-workspace/`).
- **Local update method:** open Konsole with `konsole --hold` running `python3 /var/home/Albus/bsm-workspace/bazzite-companion-<version>.pyz --update` so the user enters `sudo` password and presses Enter.
- **Version status:** Experimental milestone `1.6.2-experimental.1` (published). Next same-base revision is **`1.6.2-experimental.2`** (bump only when the user requests it, updating `sources/release.json` and `changelog.md`).
- Apply the eight interface acceptance rules in .agents/interfaces.md and run both WebKit hosts for shared UI changes.
- **Packaging invariant:** avoid adding new `.py` files to `SHARED_BACKEND` without verifying `release_manager.installed_versions()` compatibility against previously installed `.pyz` files (that check rejects an older installed `.pyz` if a new module is required in `SHARED_BACKEND`).
- **Host capabilities verified:** AMD Polaris GPU, GTK `4.24.1` + WebKitGTK `2.54.2`, `GtkLayerShell` (GTK3 popup supported), `kscreen-doctor` (supports native `mirror` and fractional scaling), `cec-ctl`/`cec-client`/`cecd.service` (masked, no `/dev/cec*` attached), `gamescope-session-plus` and `steamos-session-select`.
- **Cross-chat continuity:** always check and update the **GitHub Issues Tracker** table in `PLAN.md` at the end of every milestone.
