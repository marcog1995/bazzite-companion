# Experimental consolidation audit

F1–F6 are implemented locally. Continue with F7–F8 from PLAN.md and the local plan. Retain the single configuration lock, transaction receipts, alias rollback, nine keyboard defaults and HTTP device consent. Keep the wake matrix and [hardware checks](acceptance-56.md) separate. No release or tracker change.

### 1.6.2-experimental.1

Consolidate the local .3 through .6 changes and keep session colors independent of layout. See [acceptance](checklist-161.md) and PLAN.md for release evidence and remaining hardware checks. Issue status is unchanged.

### 1.6.1-experimental.6

Local Automatic Virtual Display rotation, standalone streaming colors and shared waiting state only. Follow [acceptance](checklist-161.md) and PLAN.md. No GitHub actions. Physical Apple and capture checks remain open.

### 1.6.1-experimental.5

Local session transition, streaming colors, safe area and shortcut symbols only. See [acceptance](checklist-161.md) and PLAN.md. Keep physical checks open. No issue or release operations on GitHub.

### 1.6.1-experimental.4

Local streaming geometry, mode handoff, layout recovery, quick controls and game artwork. See [acceptance](checklist-161.md) and PLAN.md. No installation, issue changes or publication.

### 1.6.1-experimental.3

Local streaming and Quick Access refinements only. See [acceptance](checklist-161.md) and PLAN.md for remaining physical checks. No publication or issue changes.

### 1.6.1-experimental.2

Published 1.6.1-experimental.2 and verified both assets and update discovery. Resume from [acceptance](checklist-161.md) and PLAN.md. Keep the existing PWA identity and five static launch destinations. No issue edits.

### 1.6.0-experimental.1

Resume from [acceptance](checklist-160.md) and PLAN.md. The public 1.6.0-experimental.1 pre-release includes the previously local .20 through .33 work. Both downloads and update discovery from .19 were verified. No GitHub Issues changes.

### 1.5.3-experimental.33 · Local refinements and release channels

Continue from [the local checklist](checklist-33.md) and PLAN.md. The transition tests use compatible fixture packages. Verify official release availability separately. No system installation or publication.

### 1.5.3-experimental.32 · Interface consistency

Resume from [the local checklist](checklist-32.md) and PLAN.md. The previous working tree is included. No remote publication or installation.

### 1.5.3-experimental.31 · Local interface and streaming checks

Continue from [the acceptance checklist](checklist-31.md) and PLAN.md. Keep the existing .30 changes. The packaged WebKit scenarios simulate video and input. Physical touch, controller and desktop acceptance remain separate.

### 1.5.3-experimental.30 · Shared launcher and controls

Resume from .agents/checklist-30.md and PLAN.md. This local build includes the in-progress .29 working tree. Shared app visibility and names, launcher layout, editors, Mini Player input, diagnostic presentation and defaults are in scope. No publication or issue change.

### 1.5.3-experimental.29 · Remote and streaming

Both launch paths used rollback file presence as a recovery test. The active bridge now distinguishes ongoing capture for app launches. A stale journal after capture still blocks requests. The release includes the existing experimental working tree. See PLAN.md for scope and evidence.

### 1.5.3-experimental.28 · Move View

The old clamp removed all travel on fitted axes. The local transform now allows empty space up to a reachable edge. See PLAN.md for keyboard and coordinate checks. Host capture and display handling are unchanged.

### 1.5.3-experimental.27 · PWA video presentation

The .26 Home Screen path played a nearly transparent second video despite skipping native PiP. A WebKitGTK canvas track reached both sinks. The .27 full viewer keeps the mirror detached. This confirms redundant rendering. The onset and physical iPad outcome remain unconfirmed. See PLAN.md for the comparison.

### 1.5.3-experimental.26 · Devices and guides

Promoted the device and manual preview to a separate local release. The .25 packages and preview remain intact. See PLAN.md for hashes and tests.

### 2026-12-27 · Local Manager preview after .25

Shared device categories and responsive guide contents. Devices and Shortcuts are separate manual topics. Check PLAN.md for the isolated preview build and tests. The .25 release files are unchanged.

### 1.5.3-experimental.25 · Interface acceptance

Continued from the local .24 tree. Shared disclosure handling now distinguishes user activation from replacement during refresh. Check PLAN.md for automated coverage and open hardware tests.

### 1.5.3-experimental.24 · Streaming Settings

Resumed the uncommitted .23 work on experimental at 9bf78ab. Completed the Streaming Settings and Streaming Profiles follow-up only. See PLAN.md for .24 evidence and remaining physical checks. The unrelated audit restart point remains unchanged.

### 1.5.3-experimental.20 · Streaming Profiles

The local milestone extends the shared display document, KScreen planner, viewing lease and recovery journal. The editor and preview perform no display writes. See PLAN.md for package hashes and test evidence. Real KWin, Sunshine, hotplug and iOS acceptance remain open. No remote branch or issue changes.

Baseline 325c0e9, clean experimental tracking origin/experimental, 1.5.3-experimental.14. No publication or version change. Historical Done labels in PLAN describe development milestones. Check the current evidence before recommending acceptance.

## Work order and coverage

- [x] 1–2. Confirm branch, collaboration rules, manifest, history, scope and isolation. Coordinator uses the session model. Issues and history assigned to gpt-6.2-sol medium. Independent PiP frontend and streaming/backend reviews assigned to two gpt-6.3-astra xhigh workers. Shared files and integration stay with the coordinator.
- [x] 3. Cross-reference the GitHub inventory with current source, comments and tests. Preserve issue state.
- [x] 4–7. Check module layering, packaging inventories, resource ownership, permissions, errors, unnecessary background work and regressions.
- [x] 8–11. Compare both navigation registries, settings, documentation and rendered browser fixtures.
- [x] 12–14. Verify viewer, PiP, peer binding, layout and audio cleanup. Rebuild before rotation tests.
- [x] 15–19. Exercise input, pairing, wake, services, updates, offline behavior, action permissions and transfer.
- [x] 20–22. Reconcile install and removal paths, guides, workflows and package reproducibility.
- [x] 23–27. Run regression checks in disposable state, record findings and remaining acceptance work.
- [x] 28–30. Local diff review, documented corrections, Italian report and acceptance matrix.
- [ ] Independent review of the integrated diff and manual acceptance on target devices.

## Resume

Check git status and diffs before continuing. Use system Python with Gio, PyCA and WebKit. Install lint and JS tooling separately. Mirror .github/workflows/ci.yml using temporary HOME, private XDG directories, Xvfb and a private D-Bus. Keep real inputs, accounts, display topology, services and release state untouched.

## Historical pause · 2026-12-26

No jobs or agents need resuming in place. All edits, including untracked collaboration files, remain in the experimental worktree. No commit, tag, publication, installation, issue change or personal Codex configuration change. Estimated audit progress 40% by scope and validation depth, independent of test pass count.

### Completed work and agent results

- 1–3. Sol medium reviewed all 27 issues (#4–30), available edits, timelines, three PRs and releases. See [issue evidence and recommendations](../issues-audit.md). Open #11, #20, #21, #25 and #26. #22 superseded. Both published .14 asset digests verified. No owner acceptance inferred.
- Collaboration instructions. Read all 282 lines in five ranges through EOF, stable hash during read. No nested instructions or overrides found. Initial three agents confirmed full reread and review. Issues agent repeated early probes in isolation. Root originally 80,238 bytes, 80,299 after preliminary edits, now 16,912. All nonblank lines accounted for during split. Retained core architecture, safety, branch and release policy. Eight linked files cover Remote, streaming, devices, interfaces, installation, desktop, parity and verification. Updated obsolete wake and navigation wording. Added size and link checks in test_project_rules. Topics require explicit reading. No fresh default Codex session test yet.
- Astra xhigh streaming backend changed remote_streaming and tests for lease peer checks, capture idle checks, recovery, explicit monitor isolation, audio ownership, private diagnostics and setup wording. 115 targeted tests passed before integration. Astra xhigh PiP changed app.js and rotation tests for listener lifetimes, overlapping requests, mirror replacement, scoped exit and Mini Player input teardown. Simulated WebKit passed.
- Astra high independent critical review found legacy isolation, incorrect Stop success, audio status and bridge error disclosure gaps. Coordinator addressed them in app.js, remote_server, remote_streaming and tests, added a 30-second background audio retry interval, and enforced HTTP integration filtering after listener selection in remote_access. Targeted HTTP tests passed. Re-review latest changes pending.
- Sol high display agent edited both editors, shared display-layout.js and Remote smoke for missing values and scale precision (#13–14). Focused Remote display assertions passed before guide failure. Agent reached usage limit before final handoff. Preserve edits and review them. Coordinator added Manager round-trip checks and CEC operation gating, probe diagnostics and catalog tests (#20–21). Updated streaming setup labels (#23), contextual navigation and guide index. Moved controller mappings to Desktop Manager under Shortcuts, separated Devices & Wake, moved developer checks into CONTRIBUTING, revised Remote and PiP guides.

### Test checkpoint

- Temporary logs and helper scripts under /tmp/bc-review.iT0lWbNk if retained. Use system Python, private HOME/XDG and isolated Xvfb/D-Bus. First venv discovery had two missing-Gio errors. System Python rerun with python3 -B -m unittest discover -s tests -v ran 518, 516 passed, 1 live PipeWire skip, 1 broken guide anchor failure. Initial missing streaming mock fixed and targeted HTTP/bridge probes passed.
- Ruff, remote/build.py, remote/tests/jsc_model.py (36), Node npm test (36), two build_release.py --experimental builds with separate output directories and byte comparison passed at checkpoint. Isolated headless gamescope_text_smoke.py passed it us gb fr de es ru gr us:intl us:dvorak.
- Earlier WebKit Manager, components, guided setup, Remote smoke, input layout and update passed before later edits. Latest packaged rotation with verified v1.5.0 fixture, simulated PiP, Manager smoke and guided setup exited 0. Remote smoke after guide split failed on outdated topic count. Count changed to 15, remaining references below still pending. No final all-green run.

### 2026-12-26 · Packaged and offline guide checkpoint

- [x] Corrected the README contributor anchor. The offline Manager renders contributor-only references as text. Remote now resolves Devices & Wake and Shortcuts independently, including their icons and legacy aliases. The shared Virtual Pad instructions point to Remote Input.
- [x] Rebuilt Remote. Verified 15 unique IDs against the Markdown headings, identical offline text and Virtual Pad instructions in exactly Shortcuts and Remote Input. Passed the packaged manual test in tests.test_manager_settings.ManagerSettingsTests (test_pyz_contains_versioned_manual_without_collaboration_docs), focused Ruff and the complete remote/tests/webkit_smoke.py suite including contextual links and legacy aliases.
- Isolated non-root system Python, private HOME/XDG, X11 and D-Bus. Moved an initial assertion from a Quick Access label to the actual Devices & Wake page. Default Xvfb timed out on viewport sizing. CI geometry 4480x2560x24 passed unchanged size assertions. Portal, accessibility and GDK warnings remain in /tmp/bc-guides.2xSiiCEW/smoke3.log if retained. No full regression rerun or hardware acceptance in this phase.

### 2026-12-26 · Display editors and CEC checkpoint

- [x] #13–14. Reviewed both drafts and the shared layout renderer. Remote now uses one coordinate pair for preview and saving, preserves omitted fields, distinguishes explicit false and independent mirroring, and disables invalid mirror sources. WebKit exercised 1.333333 → 133.3333%, unavailable custom mode retention, disabling and restoring a draft, keyboard movement, omitted values and saved coordinates. Manager still uses detected modes plus saved values, Remote also allows free text.
- [x] #20–21. Removed divergent toolkit command paths. A commented dgpu setting no longer enables actions. Standalone commands no longer depend on loading a display profile. Explicit refresh bypasses the 30-second cache. Failed USB discovery and service errors are distinct from missing hardware. Verified both panels, isolated HTTPS scopes, mocked adapter replacement, six command argument lists and a saved mute routine across disable/re-enable with capture idle and execution mocked.
- Evidence under /tmp/bc-display.ArMIUvi0 if retained. Rebuilt Remote, ran full Remote and Manager WebKit smoke (Xvfb 4480x2560x24, private D-Bus, non-root temporary HOME/XDG), focused Ruff and 48 Python tests (config backup, Manager settings, layers, HTTP, selected Remote and layout cases). Both browsers exited 0 with desktop portal and accessibility warnings. The final Python run followed the service helper extraction. Fixture corrections made configuration scopes explicit and isolated the routine's idle check.
- Open acceptance. No TV, adapter, live service or physical display changes. Verify actual Bazzite state reporting, remote-control delivery and controller/keyboard bindings on hardware. In 15–19 test external CEC changes against Remote catalog refresh and saved shortcuts. `remote_sync.catalog_stamp()` tracks files, not hardware state. The fast probe skips USB-only discovery without a warm full snapshot. Panel rescan and command checks do not prove automatic catalog propagation.

### 2026-12-26 · Sections 4–7 checkpoint

- Architecture and inventory. AST scan of 60 root Python modules and 390 local dependency edges, including function imports. No cycle. Removed a nonexistent private_state reference from the module map. All 114 canonical destinations unique and present among 160 PYZ members. No collaboration files. Added tests for complete root modules, unique destinations and shared paths. Staged the shared backend only in a temporary home. All 58 registry resources matched payload bytes, all 76 staged files were user-owned regular files without group/world write, and Remote, automation and core imported from staging.
- Boundaries. The launcher, Decky installer, reset and selective removal tools stay in the PYZ. Lazy imports of decky_installer and reset_tool in install_selected, manager_install and manager_state are not available in a standalone shared backend. Keep installation and full Manager dashboard operations in the extracted payload. Verify actual maintenance entry points in 20–22. Direct source imports lack the packaged toolkit casing, so probes used extracted builds as the source launcher does.
- Ownership and errors. ConfigurationChanges now drops obsolete directory watches, reconciles after directory changes or overflow, and uses poll. A separate fd 1050 check observed displays.json and stopped cleanly. Manager releases its listening socket even when watcher close fails. Remote releases peer capacity on close errors, runs the remaining shutdown callbacks after failures and closes the watcher on media initialization failure. HTTP failures use private logging instead of default traceback output. Tested scoped access, peer limits, listener cleanup, private logging and partial-component behavior.
- Performance. Five alternating runs per extracted PYZ with netlink disabled, 100 serial writes to displays.json per run and a condition wait after each write. Baseline 1,100 inotify_add_watch calls (1,111 on first file creation), now zero. Median of run medians 45.4 → 22.2 µs. Individual p95 values varied up to 151.2 and 181 µs respectively, so no tail latency claim. After 20 directory recreations the watch table grew from 8 to 28 before and stayed at 8 after. No idle re-registration over 0.5 s, no net fd growth or remaining worker after close cycles. This measures the local watcher, not total desktop CPU or battery impact.
- Verification. Non-root private HOME/XDG, 34 targeted Python checks passed, focused Ruff and diff checks passed, Manager WebKit smoke passed under Xvfb with private D-Bus including packaged File Transfer. Desktop portal and accessibility warnings. Python tests rerun after final Remote close-error handling. Temporary evidence in /tmp/bc-lifecycle.exOpB2Qa (unit, manager, bench.py, repeats). No real service, device or installation changes. Full regression remains scheduled for 23–27.

### 2026-12-26 · 8–11 · Navigation and settings

- Verified the Manager manual targets and 13 focused Python checks. Rebuilt Remote and passed WebKit smoke after correcting legacy section selection and menu draft tracking.
- Manager inventory covers 10 pages, 19 tabs and 29 guide references. Theme, maximization and release checks save separately from the desktop group. That group includes startup, minimized login, close to tray, compact tray, alerts, six event categories and five metrics. Quick Panel order, hidden panels and seven button choices now deduplicate on read, preserve an empty selection and reject malformed list entries on save.
- Remote has ten page destinations and two dialogs. Checked selected PC and pairing, appearance and start page, navigation and hidden pins, sync, backup and reference, wake, host, aliases and profiles. Notifications and integrations depend on secure connection and permission. Dashboard and Settings remain essential. The global start page retains unavailable choices with Dashboard fallback. Controller availability is shared between menu and tabs. A failing fixture exposed ignored selection attributes. Buttons now expose pressed state and #wake / #devices open the intended view.
- Evidence for this and following phases under /tmp/bc-final.jVkAix45 if retained. Native tray placement, system theme events and real mobile install prompts still require device verification.

### 2026-12-26 · 12–14 · Streaming and recovery

- Passed 101 focused Python cases and packaged WebKit rotation with the pinned 1.5.0 migration fixture. A failed bridge stop now still attempts to stop managed Sunshine, propagates failure and defers desktop restoration.
- Rechecked peer and connection binding on refresh, stop and input, idle checks, ownership of the audio default, restoration journals, mirror replacement and scoped PiP exit. Rotation covered simulated PiP denial, replacement and Mini Player expand. The stop fault test ran after this browser build. Repeat rotation with the final package.
- Real Safari and iOS PiP, physical output restoration, audio routing and end-to-end live capture remain unverified. Keep #25 open.

### 2026-12-26 · 15–19 · Device and service behavior

- 288 isolated tests ran with one live PipeWire skip. Two CEC stamp and two keyboard rollback checks, both 36-case JS suites and the Remote WebKit smoke passed after the confirmation test waited for the pending UI update.
- Retain the saving Remote device and recheck permissions, confirm disruptive reactivation, collect eligible controller reconnects across the window even without automatic switching, anchor delays at one start and cancel pending steps on sleep. Restore keyboard intent after terminal launch failure and propagate observed CEC operations into catalog revisions.
- #26 needs dedicated higher-reasoning review of transition arbitration, Game Mode suspend and legacy ownerless profiles. Existing ownership cannot be inferred. Physical reconnects and external CEC changes still need observation. Logs under /tmp/bc-final.jVkAix45.

### 2026-12-26 · 20–22 · Installation and release verification

- 60 installation, Decky, channel, workflow and security tests passed. Checked update digest continuity, rollback retention, selective dependency blocking, uninstall preservation and the publish job dependency on verification. All 104 local links across 23 public Markdown files resolved. External destinations were outside this check.
- Two experimental builds matched byte for byte. PYZ SHA-256 f8b822ed29e06187eeed9feb3b6a4151be4f08323328e1fae6bef99f39db3f91 and ZIP 1544d4d78dcd6d3864a8e03dcf9718cac14fb5d48202e713e063306cacf5883e. Current and previous ZIPs each contained their exact PYZ. CRCs passed and coordination files were absent. No live maintenance or publication.

### 2026-12-26 · 23–27 · Isolated regression matrix

- Ruff and Remote build passed. Python ran 530 tests, 529 passed and one live PipeWire test skipped. JavaScriptCore and Node passed 36 each. Headless Gamescope passed all ten layouts. All seven WebKitGTK suites passed. The five project rules tests passed again after coordination changes.
- Non-root, private HOME and XDG, Xvfb 4480x2560x24 and private D-Bus. Used the pinned 1.5.0 ZIP and its matching PYZ for update and rotation with the verified candidate. Logs and exit codes in /tmp/bc-final.jVkAix45/ci if retained. Desktop portal, AT-SPI and audio warnings limit live coverage. The virtual pad hardware smoke requires an isolated uinput host.

### 2026-12-26 · 28–30 · Local review and handoff

- Self-review only, following the no-subagent instruction. Earlier scoped reviews do not cover the integrated tree. Checked 54 tracked changes and ten untracked coordination files for conflict markers, parsed all 25 changed Python files and inspected changed diagnostics, error handling, invitation scopes and wake dispatch. The logged Manager GET path must match a registered route and excludes the query. No additional product edits after the two verified builds.
- Updated the five open tracker entries and the wake ownership rule. The Italian report and manual matrix are saved locally in ~/Documents/Bazzite-Companion-audit-2026-12-26.md outside the repository. No version change, publication, installation, issue update or commit.
- Acceptance requires a separate reviewer and real systems. Check #11 physical pointer release and uinput, #20–21 CEC state changes and saved bindings, #25 native PiP and restoration, #26 USB and Bluetooth reconnects, exclusions and transition count. Also verify PipeWire volume and mute, desktop integration, touch, real network and certificate lifecycle, and installation, rollback, Decky and removal on a disposable Bazzite host.

### 2026-12-26 · Subsequent authorized publication

Published 1.5.3-experimental.15 from 66de194 after the audit. See [release verification](PLAN.md#2026-12-26--153-experimental15) for both workflows and public asset hashes. Earlier build hashes refer to the audit candidate. Hardware acceptance and #26 remain open.

### 2026-12-26 · Local .19 rebuild

The local packages in `~/Projects` include Select Audio, Select Display and the pending DualSense changes. See [PLAN.md](PLAN.md) for local digests, test results and outstanding hardware checks. The published .19 assets are unchanged. Keep the existing DualSense edits intact when resuming work. The #19 entry records the new action and automation coverage.

### Exact restart point

Prioritize a dedicated higher-reasoning session for #26. Trace session-changing steps and managed switching together, require at most one transition per cycle and cover suspend originating in Game Mode. Decide how to reconfirm legacy ownerless profiles and obsolete non-controller selections without guessing ownership. Then obtain independent review and record the manual matrix results. Preserve the local worktree and do not repeat completed checks unless affected by new changes.
