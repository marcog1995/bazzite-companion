# Experimental handoff · 29 December 2026

**1.6.3-experimental.4** · Shared automation sequences and resume handling

- [x] Manager and Remote share sequence editing, device filters, activation controls, clock validation and an editable After Wake preset. The hardware wake path stays separate. Persist known physical controllers independently of receivers. Establish an event baseline on session changes and evaluate wake conditions after the six-second resume window.
- [x] Serialize execution, check ownership and permissions again at execution, prepare Gamescope output separately from KDE and wait for session readiness. Block a wake batch transition on preparation failure. Continuation requires the executing worker to survive the session change.
- [x] Restore activation flags and valid bindings without exporting credentials. Verified Standard and Streaming profiles in full and selective backup. Reset display drafts from saved state. Updated Steam title filtering and process evidence, Remote file selection, video margins and guide icons.
- [x] Two local builds matched byte for byte. The .3 inspector accepted both packages. Ruff, ShellCheck, 46 Node, 46 JavaScriptCore and ten headless Gamescope layouts passed.
- [x] Python ran 619 tests with one live PipeWire skip. WebKit passed on both hosts, including component management, guided setup, input layouts, PWA update and streaming rotation. A diagnostic expansion assertion failed once and passed on repeat. Updated the restore fixture with preview counts.
- [x] Published [v1.6.3-experimental.4](https://github.com/marcog1995/bazzite-companion/releases/tag/v1.6.3-experimental.4) from 4884658. [Branch CI](https://github.com/marcog1995/bazzite-companion/actions/runs/52490850107) and [Release](https://github.com/marcog1995/bazzite-companion/actions/runs/52490857007) passed. The public pre-release has both packages and the Manager feed selects .4. Verified both public downloads against the local bytes, GitHub digests and package checks.
  - PYZ `4b917a1da7df8598a9b46e4c422c0bd3f931ded86fcda00c8b57be1ea1980f18`
  - ZIP `d58f4f91f33736bc24c6417fd41b6fb61604094c4c598701a9ea4e73cf764cfd`
- [ ] Owner acceptance on real controllers and suspend, KDE and Gamescope transitions with audio and displays, Steam titles and covers with Manager closed, and iOS/iPadOS streaming and transfers. See [hardware checklist](.agents/hardware.md).

**1.6.3-experimental.3** · Publication retry with the corrected container checkout check.

- [x] Confirmed revision availability and preserved the .2 tag. Application sources match .2 apart from the manifest.
- [x] Local build passed both prior Manager inspectors, archive and Remote checks, 46 JavaScriptCore tests and 615 Python tests with one live PipeWire skip.
- [x] Published [v1.6.3-experimental.3](https://github.com/marcog1995/bazzite-companion/releases/tag/v1.6.3-experimental.3) at f3cfa41 on experimental. [Branch CI](https://github.com/marcog1995/bazzite-companion/actions/runs/52471274843) and [Release](https://github.com/marcog1995/bazzite-companion/actions/runs/52471278276) passed, including reproducible builds and WebKit. Confirmed one public pre-release, no draft, both assets uploaded. The Manager feed selects .3. Main and the .2 tag stayed unchanged.
- [x] Both public downloads matched the local files byte for byte and verified against GitHub SHA-256, CRCs and the package inspector. The ZIP contains the identical executable.
  - PYZ `5ebc13198c29cfc42eff51462b17185e769a4e0a51102c7c6b9825b2c7b1a2df`
  - ZIP `2e11b1d7d988d6037fe80ea478af4f022fdac037b3d703b3818e65acc2c290eb`
- [ ] Physical acceptance remains with the owner. See [hardware checklist](.agents/hardware.md).

## Previous local build · 1.6.3-experimental.2

**1.6.3-experimental.2** on experimental. The uncommitted .1 sources were preserved in 8e8890f. The personal work plan remains untracked.

- [x] Display and backup. One strict reader accepts single-output and wildcard files. A .1 backup already serialized as Automatic cannot recover the former connector. Synthetic exports with the packaged 1.6.2 and .1 readers restored in .2 with ordered Favorites. Existing rollback and protected-file checks passed.
- [x] Pairing, Quick Access, Allowed Controllers and Streaming Profile selector. Reuse mounted controls, shared symbols and physical identity, retaining linked Steam receiver exclusions.
- [x] Adapter acquisition isolates dormant peer grants with the BlueZ journal. Currently Playing uses Steam tracking and Gamescope window evidence for remapped paths. Neither change adds a monitor.
- [x] Maintenance and removal. Repeated private controller upgrades reproduced 11 bundled and 13 saved actions with 11 assignments each, unchanged saved bytes. Check service restarts and payloads, keep the full operation log, deduplicate KWin launcher removal and distinguish optional layer cleanup. Privilege, deployment, radio and cleanup exercises used fixtures only.
- [x] 615 Python tests passed with one live PipeWire skip. Ruff, ShellCheck, 46 Node and 46 JavaScriptCore tests, ten headless Gamescope keyboard layouts and seven WebKitGTK suites passed. Remote disclosure timing passed on repeat. Paired migration and simulated rotation used the local .1 package. Previous Manager accepted both new files. Archive CRCs, Remote assets, embedded launcher and Decky version matched.
- [x] Commit 7006e0a and tag v1.6.3-experimental.2 matched on origin. CI 52422922066 and Release 52422925917 failed before ShellCheck because Git rejected the container checkout owner. No release or draft was created. Scope safe.directory to the git grep command, as in the release verifier.
- [x] [CI 52423251353](https://github.com/marcog1995/bazzite-companion/actions/runs/52423251353) passed on f10ef5f. Confirmed 615 Python passes, one skip, both reproducible builds, migration and WebKit. Only workflow and coordination files differ from the tag. Both packaged Refresh previews accepted the staged Manager, backend, Remote, Decky and reader files.
- [x] Publication of .2 was blocked. [Release 52422925917](https://github.com/marcog1995/bazzite-companion/actions/runs/52422925917) attempt 2 still used the original workflow and failed the checkout ownership check. No draft or public assets. Keep the existing tag. Owner authorized .3 on 29 December.
- [ ] Owner to run [physical acceptance](.agents/hardware.md). Live PipeWire, hardware wake, session transitions, real games, live deployment and destructive removal remain open.

Local SHA-256

- PYZ `d50734f836e6488c5502a10f1b0b09811574c488dddb6907f95a905625bd2518`
- ZIP `83f2b91d7cb918ed7f827b702151607f80568b35052632d6818cefb6306e22fd`

## Previous local checkpoint · 28 December 2026

Local cumulative release **1.6.3-experimental.1** on experimental. [Archived checkpoints and unchanged issue table](.agents/archive/PLAN.md).

- [x] Built F1–F8 including Sleep Timer and KDE cursor recovery with the official experimental builder. Both files are directly in `/var/home/Mugo/Projects/`, the default destination for local releases.
- [x] Verified Manager, Remote, Decky and guide versions, archive CRCs, asset integrity, embedded PYZ equality and exclusion of collaboration files. The packaged Remote matches the rebuilt site. The previous F8 inspector accepted both artifacts. Functional code matches F8.
- [ ] Hardware acceptance remains open. No installation, tag or publication.

- `bazzite-companion-1.6.3-experimental.1.pyz` · SHA-256 `6b8f14453ea88d2e696727564fe4f5250bec67bcc7f5bd37330a7ea96d64cafd`
- `bazzite-companion-1.6.3-experimental.1.zip` · SHA-256 `2723917f2475c987d0b80ec1f7d6866abbb39b25867812d58c7d88897f4d9cc9`

## Implementation and automated evidence

Each row names the local build and its coverage. Physical acceptance is open for every applicable row in the [single checklist](.agents/hardware.md).

- [x] F1 · A1 A10 #2 · Timer state and recovery, reboot isolation, audio cycling. 26 focused checks, F1 build.
- [x] F2 · #4 #5 #6 A5 A6 · Keyboard deadlines, nine defaults, KDE conflicts, controller sync and Decky. 12 focused checks and 44 Node tests, F2 build.
- [x] F3 · A2 A3 A4 A7 · Profile exchange and references, bounds, alias rollback, PC preferences. Failure injection and round trips, F3 build.
- [x] F4 · #3 #7 #13 · Six DNS providers, HTTP grants and owned cleanup. 599 Python passes through F4, one live skip, F4 build.
- [x] F5 · #1 · Pre-suspend session, inhibitor, ordered wake and Steam invocation checks. Simulated resume matrix, F5 build.
- [x] F6 · A8 A9 #8–#12 · Cursor recovery, transfers, busy vs conflict, theme, label and pad attachment. 607 Python passes through F6, one live skip and seven WebKit suites, F6 build. CEC timing remains hardware-dependent.
- [x] F7 · Removed two-binding conversion, obsolete PYZ exceptions and development migration. Shared shell, sudoers and profile rollback routines. Split wake sockets, profile exchange, catalog refresh, shortcut tools and session teardown. 265 focused tests and F7 package pair passed.
- [x] F8 · Isolated upgrade, recovery, removal and reproducibility checks passed. Live PipeWire and physical acceptance remain open.

## Prior F8 checks · 1.6.2-experimental.1

- [x] Sleep Timer · Check the unit without a record, keep unknown details cancellable, reject uncertain replacement and recover from failed launch or metadata commit.
- [x] KDE cursor · Allow explicit restore or close after three failures against the original KWin owner. Keep repeated pointer input from scheduling new attempts.


53 targeted checks passed. The full isolated run passed 610 tests with one live PipeWire skip. Ruff, ShellCheck, 46 Node and 46 JavaScriptCore tests, ten headless Gamescope layouts and seven WebKitGTK suites passed. Unit and KWin failures used simulated services. Physical uinput and desktop checks remain open.

### Previous F8 verification

Before the two fixes, independent builds matched byte for byte. Additional WebKit checks covered quick controls, pinned PWA migration, reopening and 120 s idle.

Rebuilt tag 7a0ae44 with both published hashes. In disposable homes its updater installed core files and aliases, restored the launcher and backend after a forced ZIP failure, then applied the local PYZ. A temporary next-revision fixture also passed and rejected downgrade. The suite exercised partial and full plans, Decky, Remote, profiles, selective removal and Complete Cleanup. Privileged work, services and devices were simulated.

The installed inspector requires the three desktop JS re-exports. Keep them through this upgrade. Preserve current storage aliases and service ownership. No polling changes. The 172 wake and streaming tests used 4.04 vs 4.11 CPU seconds and 87,952 vs 87,972 KiB peak RSS before and after extraction. These fixture measurements cannot establish live streaming performance.

## Next steps

- [ ] Marco to run [physical acceptance](.agents/hardware.md) and record results. Tracker changes remain out of scope.
