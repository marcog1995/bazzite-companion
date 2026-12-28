# Bazzite Companion Experimental Collaboration and Branch Guidelines

> **Living document rule.** Read this file and `PLAN.md` before editing. Resume consolidation from [.agents/audit.md](.agents/audit.md). Every significant change that affects these documents must update both in the same milestone. Update the plan's checkboxes, status log, technical decisions, test results and next steps.
>
> **Release rule.** Keep `AGENTS.md`, `PLAN.md` and `.agents/` on collaboration branches and out of packages and the public stable branch.

## 0. Read first: the 1.5.0 structure (handoff)

Version 1.5.0 changed the structure of the repository. **If you worked on 1.4.9 or earlier, your memory of the file layout is out of date.** Read this section before you edit. Work from the current files, never from a cached copy, an old branch or an old PYZ.

### 0.1 Do not undo these decisions

| Do not | Do this instead | Checked by |
| --- | --- | --- |
| Recreate `sources/ui.html` | Edit the files in `sources/ui/`. `ui_build.py` joins them. Only the package contains a file named `ui.html` | `tests/test_project_rules.py` |
| Add functions, routes or HTML to `sources/manager.py` | Edit the `sources/manager_*.py` module that owns the feature. `manager.py` is only the entry point | `tests/test_project_rules.py` |
| Import `manager` from another module, or hide an import inside a function to escape a cycle | Import the owner module. Move shared code to a lower layer | `tests/test_module_layers.py` |
| Add `if path == '/api/...'` chains | Add a handler and one row to the tables in `manager_routes.py` | Review |
| Select every permission for a new Local HTTP pairing, or drop `unencryptedConfirmed` | Keep `SENSITIVE_SCOPES` off on HTTP and ask for confirmation | `tests/test_project_rules.py`, `tests/test_release_security.py`, WebKit |
| Run `bcm-keyboard-hotkeys.service` as root | Keep `User=@USERNAME@` with `SupplementaryGroups=input` | `tests/test_project_rules.py` |
| Hide menu pages whose component is missing | Keep them visible with the `.locked` style. They open Install & Updates | `tests/webkit_manager_smoke.py` |
| Commit a PYZ or ZIP | Publish packages as GitHub Releases. `.gitignore` excludes them | `.gitignore` |
| Write archive members with the current time | Use `fixed_entry()` in `build_release.py` so equal sources give equal bytes | CI builds twice |
| Put the browser token in a command line or URL | Use `browser_url()` and its one-time code in `manager_http.py` | `tests/test_manager_http.py` |
| Add signing keys or translations | See 0.4 and 0.5. The owner decided against both | Review |
| Log exception messages, typed text or addresses | Use `bcm_log.record()`. It stores types and code lines only | `tests/test_release_security.py` |
| Paste an old version of a whole file over the current one | Apply a small edit to the current file and run the tests | Review |

If a rule here must change, change the rule, its test and `PLAN.md` in the same commit.

### 0.2 Backend module map

`manager.py` had 5,511 lines. It is now an entry point of about 165 lines. Functions moved without changes to their behavior. To find one, run `grep -n "def NAME" sources/*.py`.

| Module | Owns |
| --- | --- |
| `manager.py` | `serve`, command line, the `MODULES` list |
| `manager_core.py` | Paths, host probes, service status, locks, toolkit modules (`SCREENS`, `ALIASES`, `CONTROLLER`). **Lowest layer: it never imports another `manager_*` module** |
| `manager_http.py`, `manager_routes.py` | Loopback server, session token, one-time browser link; `GET_ROUTES`, `POST_ROUTES`, `REMOTE_OPERATIONS` |
| `manager_window.py` | GTK WebKit, Qt and browser windows, tray |
| `manager_state.py` | Dashboard state, reboot reconciliation, restart notice |
| `manager_components.py`, `manager_install.py`, `manager_jobs.py` | Inventory and activation; install, remove, cleanup; Konsole jobs |
| `manager_updates.py` | Package staging, Manager update and restart |
| `manager_actions.py`, `manager_catalog.py` | Custom actions and targets; aliases, SSH catalog, favorites, running actions |
| `manager_controllers.py`, `manager_keyboard.py`, `manager_profiles.py`, `manager_reference.py` | Mappings and synchronization; hotkeys; import, export and defaults; reference sheets and PDF |
| `manager_displays.py`, `manager_wake.py`, `manager_files.py`, `manager_remote.py` | Display profiles; wake, sleep timer, controller audio; File Transfer; Remote connections |
| `manager_diagnostics.py`, `manager_preferences.py` | Checks, Support Bundle, bug report; desktop preferences |

Keep direct Select Audio and Select Display in `manager_displays.py` and share the device fields in `companion.js`. Resolve saved device keys against fresh inventories before applying any requested changes. Keep display profiles separate. Normalize the old Remote `microphone` shortcut to `audio-output` in quickAccess(), preserving order and deduplicating on read. Keep input selection in Select Audio. Preserve the Manager Quick Panel keys `select-audio` and `select-display`. Controller audio configuration stays in Devices & Wake. Quick Panel reads utilization from the same PC Status `rows` as Dashboard. Check all nine Quick Access choices together at 380 × 540. Use `quickControlDialog()` for Quick Panel tools. Keep page links separate. Let the WebView handle Escape so it closes the active dialog first.

For 1.6.1-experimental.1 keep the neutral touch slot alive during streaming overlays. Preserve activation on keyboard release. Header Search alone requests text focus on entry. Keep document gesture prevention independent of video transforms, and transient App Launcher services out of game triggers. See [acceptance](.agents/checklist-161.md).

For the published [1.6.0-experimental.1](https://github.com/marcog1995/bazzite-companion/releases/tag/v1.6.0-experimental.1) see [acceptance](.agents/checklist-160.md). Share device_sources and conditionFields across connection and resume triggers. Preserve legacy controller filters, sound card IDs and owner grants. Keep the six-second resume window separate from ordinary events. Channel switches require switchCompatibility 2 because older readers can silently ignore typed wake filters. Run startup checks in the primary window process and refresh stale tray results.

For local 1.5.3-experimental.33 see [.agents/checklist-33.md](.agents/checklist-33.md). Keep startup checks on one background job per Manager process. Read cached results on window creation. Require the installed source version, an explicit switch target, verified GitHub digest and compatible configuration reader for channel changes. Increment switchCompatibility if the configuration, component or Remote transition contract becomes incompatible. Keep Remote Wake on the same locked device path as Manager with desktop prompts disabled.

For local 1.5.3-experimental.32 see [the acceptance checklist](.agents/checklist-32.md). Keep shared symbols and action presentation in companion.js, including the paths used by remote/build.py. Keep startup checks subordinate to GitHub permission. Exercise the minimized login and foreground paths with a shared release cache.

For local 1.5.3-experimental.31, see [.agents/checklist-31.md](.agents/checklist-31.md). Share the native select pointer guard in companion.js. Keep initial dialog focus on a non-editable heading. Warn before recording and alongside Keybind. Preserve session action IDs when updating Quick Panel labels. Keep the connection cover tied to video readiness, log access local and explicit, and the tucked player position independent of the expanded preview.

For 1.5.3-experimental.30, follow [.agents/checklist-30.md](.agents/checklist-30.md). Keep saved app records shared and online. Separate display labels from reviewed action IDs and preserve the original device delegation. Use bcmCompanion.ask for Manager confirmations. Use the launch-only mode of companion.js in both quick pickers. Keep the four tabs and registration in Apps & Automation. Check recovery in automation.launch_app for direct and saved launches. Leave the unrelated routine and selector guards intact. Keep desktop mode requirements in pc_status.launch.

Use the streaming controls shield to release held inputs and pause controller forwarding during overlays. Keep the Mini Player on the same lease and detach the Apple standalone mirror while hidden. Never save a temporary collision adjustment to the Floating Button position.

Keep Move View local to the streaming viewer. Allow dragging beyond all edges at Fit and while zoomed. Preserve the chosen transform across keyboard changes and constrain the rendered picture to retain a reachable patch in the visible safe area. See [.agents/streaming.md](.agents/streaming.md).

For Apple Home Screen playback, attach the extra video track only during Mini Player use. Keep presentation diagnostics scoped to a visible statistics view and its viewer lifetime. Never infer smooth motion from decoded FPS or count missing callbacks as dropped frames. Preserve static-scene adaptation and validate actual motion and input latency on physical devices.

For Streaming Profiles (local 1.5.3-experimental.24), keep the optional `streamingProfiles` map alongside `profiles` in displays.json. The toolkit validates both. Only `profiles` feeds desktop targets. Manager and Remote use `remote/public/display-layout.js` for the simulated screen and relative anchor. Remote stores mode and selected ID locally per pairing. `remote_layout.streaming_plan` validates live geometry before creation and after video proof. Preserve the journal's original snapshot throughout resize and cleanup.

Keep Streaming Settings on the mounted form. Reset details at actual sheet transitions and show Display on standalone entry. Restore the applied selection after building the options. Keep temporary snapshots and their source IDs separate from saved profiles. Only explicit commands may change the live layout. Confirm the PC copy before Save & Apply and retain the independent Apply and Restart path. Follow the regression contract in [.agents/streaming.md](.agents/streaming.md).

For HDMI-CEC, `manager_displays.py` owns the capability snapshot and settings. The toolkit's `display_profiles.py` shares mode and service detection, USB discovery, physical address parsing and command execution between the Manager and standalone actions.

New shared modules outside the Manager:

| Module | Owns | Moved from |
| --- | --- | --- |
| `config_transaction.py` | Journal, receipts, snapshot, rollback and recovery of saved settings. It registers `manager_core.transaction_recovery` | `manager.py`, `config_backup.py` |
| `streaming_provider.py` | Sunshine detection, its paths, verified downloads, the pinned bridge and Sunshine assets | `remote_streaming.py`, `host_dependencies.py` |
| `release_feed.py` | Daily version checks, package provenance and verified GitHub downloads | New |
| `bcm_log.py` | Private error log | New |

Changed interfaces: `config_backup` functions no longer take a `bcm` argument. `host_dependencies.remove()` requires `tailscale_in_use=`. `manager_catalog.run_test_action()` and `run_typed_action()` take `registered=`. `remote_access` no longer imports `remote_integrations`. `remote_server.dispatch` uses `ROUTE_SCOPES` and one method per area. `wake_on_controller._detect` and `remote_streaming.Sessions.begin` are split into helpers.

Layer order, low to high: standard library → `bcm_paths`, `components` → feature modules (`remote_*`, `wake_*`, `host_dependencies`, …) → `manager_core` → `config_transaction` → other `manager_*` → `manager_routes` → `manager_http` → `manager`. The backend had an import cycle of 23 modules. It now has none.

**Add a backend module:** create the file, add it to `canonical_pyz_paths.json`, and add it to `MANAGER_MODULES` or `SHARED_BACKEND` in `components.py`. The tests fail if one list is missing it.

### 0.3 Manager page sources

- `sources/ui/index.html` contains the page frame and the include markers. `sources/ui/pages/` has one file per page. `sources/ui/styles/` has `base.css`, `components.css` and `responsive.css`. `sources/ui/scripts/` has one file per feature.
- The scripts are classic scripts that share one scope. Their order in `index.html` matters. Do not add `import` or `export`. Do not declare the same name twice.
- `ui_build.assemble()` returns the page. `manager_http.render_web_page()` uses it for source runs, and the build stores the result in the PYZ.
- Tests load the page with `ui_build.assemble()` and the backend with `tests/manager_fixture.py`.
- `notify(message, kind)`: `false` is success, `true` is failure, `'notice'` is a blocked or incomplete request.

### Required interface acceptance

Every Manager and Remote change must meet the eight rules in [.agents/interfaces.md](.agents/interfaces.md). Reset transient UI on real entry, honor explicit destinations, reveal user-opened content, report confirmed results, retain failed edits, avoid text autofocus, preserve state on refresh and use responsive shared components. Keep user preferences independent. Extend the shared WebKit scenarios in `tests/ui_interactions.js` and the relevant application tests. Run both hosts for changes to shared scripts or styles.

Keep Devices & Wake in `documentation/devices.md` and controller mappings, keyboard shortcuts and printable references in `documentation/shortcuts.md`. Match their Guide buttons, guide groups, release source paths and installed documentation. Preserve internal controller IDs. Test category and card geometry at both narrow and wide Manager widths.

### 0.4 Language

The product is in English only. The owner does not want translations. Do not add a language setting or locale files.

### 0.5 Releases

1. Set the version and channel in `sources/release.json` and add the matching section in `changelog.md`. The build stamps the Manager, Remote and Decky metadata from the manifest.
2. With explicit release authorization, push the verified branch and then the matching tag. Use `vX.Y.Z-experimental.N` on `experimental` and `vX.Y.Z` on `main`. Increment the Experimental revision for the same base version. Keep historical tags in place.
3. The tag workflow verifies the tagged commit using the reusable CI workflow and publishes only the exact PYZ and ZIP built and tested in that run. It verifies both GitHub asset digests before publishing. Experimental is a pre-release and preserves GitHub’s Latest Stable selection.
4. Manager downloads require the GitHub digest and matching channel and embedded version. Manual local-file installs show provenance for review and support test builds on the same channel. GitHub provides the asset hashes and the project has no signing keys or checksum file.
5. Follow the workflow, verify the release and both public downloads, and record the results in `PLAN.md`. See [Contributing](CONTRIBUTING.md#publish-a-release).

## 1. Repository & Branch Policy

- Canonical repository: `https://github.com/marcog1995/bazzite-companion`.
- `experimental` coordinates Alberto (`AlbiB97`) and Marco G. (`marcog1995`). The stable worktree tracks `main`. Confirm the remote URL and target ref before fetching or publishing. The repository may have other remotes.
- Review status, preserve uncommitted changes and use a separate worktree for an integration. Keep commits scoped to product work or coordination. Publish or update shared branches only when the user requests it.
- Public releases use the repository's verified stable workflow. Keep local ZIP archives and package backups outside Git. Build on a native case-sensitive filesystem so mixed-case assets and integrity checks work.

## 2. Active Work Partition & Architecture

| Area | Shared implementation |
| --- | --- |
| Manager, Decky and inputs (Mugo) | `sources/manager.py` is the native entry point. The `manager_*` modules own the behavior and `sources/ui/` holds the page (section 0). Controller, SSH, hotkeys and actions use the matching `sources/bcm-components/` toolkit modules. The Decky plugin lives in `sources/decky/` and uses the installed Manager backend. |
| Web app and pairing (shared) | `remote/public/` is the responsive browser/PWA frontend. `remote_server.py` owns the HTTP API, static files and same-origin viewer routes. `remote_access.py` owns listener settings, QR pairing, device scopes and revocation. `remote_sync.py` owns shared revisions, synchronization and configuration watches. Manager owns its local watcher. Remote listeners share the application watcher until the application closes. `file_transfer.py` owns the private queue, streamed file staging and receive folder. |
| Networking, DNS and Wake-on-LAN (AlbiB97) | Keep connection checks in `remote_access.py`, tailnet activation and Serve ownership in `remote_tailscale.py`, provider record updates in `remote_dns.py`, and DNS-01 setup and renewal in `remote_acme.py`. `wake_on_lan.py` manages wired Ethernet wake through NetworkManager. `wake_on_controller.py` manages a separate controller wake path. |
| Streaming and display recovery (Mugo) | `remote_streaming.py` owns the pinned Sunshine/Moonlight bridge, capture, WebRTC signaling/media policy and scoped viewing lease. `remote_layout.py` and `display_discovery.py` share KDE display handling and a durable journal. The viewer, native keyboard and audio modules live in `remote/public/`. |
| Packaging and installation (shared) | `canonical_pyz_paths.json`, `build_release.py` and `release_manager.py` define packaged assets and integrity rules. `components.py` shares identifiers, required scripts and Bazzite Companion dependencies. `install_selected.py` and the toolkit installer own installation and rollback. `update_install.py`, `selective_uninstall.py`, `reset_tool.py` and `host_dependencies.py` own coordinated updates and cleanup. |

The Manager's ten grouped sidebar pages and their internal tabs are defined once in the navigation registry in `sources/ui/scripts/navigation.js`, with the shared visual design system (page headers, `.subtabs` tab lists, summary cards, semantic badges, compact details, keycaps, search fields, empty states and confirmation dialogs). Keep one dismissible operation log above the native views.

Prefer self-contained modules with a small handler in `manager_routes.py`. Reuse the existing actions, services, profiles, display backend, installer and sync model. Update Decky, PWA and package validation with changes to shared resources. Track user-configured external dependencies separately from those installed by the Manager. Test the updater with the modules staged by the Manager. Keep rollback data in its private temporary transaction directory.

## 3. Mandatory Technical & Security Invariants

1. **English and Linux runtime.** Keep code, comments, UI, errors, docs and Git commit messages in English. Use Python's standard library and existing Bazzite tools. Build assets locally and preserve license notices and pinned verified third-party archives.

3. **Pairing and data.** Use random one-time QR/link invitations and hashed per-device tokens. Bind invitations to their endpoint. Preserve HTTP/HTTPS scope separation, revocation and per-device streaming permission. Bind the viewer cookie and lease to the originating connection and peer. Store credentials and journals atomically with private permissions. Exclude credentials, photos, typed text, clipboard content and pairing links from logs, backups and debugging traces. Use structured subprocess argument lists.

39. **Test isolation.** Run the suite with a temporary HOME and private XDG paths. Patch module-level configuration paths alongside HOME in removal tests. A mocked manifest must never overwrite the desktop user's component registry.

## Identity and owned resources

The project and Decky plugin are **Bazzite Companion** (BC). Use **Manager** for the PC application and **Remote** for the web application. Validate only the selected update file and preserve its ZIP or PYZ format while staging. Keep the existing desktop ID, installed paths, Decky folder, ownership markers, protocol names and PWA storage identifiers stable. Use the release-specific Decky and package checks in the shared inspector. Keep all components on one version. Write for current users and reserve history for the changelog.

Derive Remote menu visibility and Quick Access from one permission-filtered registry. Menu preferences never grant or revoke access. Use one stick response for the local test and virtual input. Keep physical mappings independent. For shared wake profiles, retain the saving Remote device and recheck its permissions before each step. Collect eligible controller reconnections for the full six-second window even when automatic session switching is off. Route permanent media failure through normal teardown and distinguish network quality from rendering performance.

The active units are `bcm-remote.service`, `bcm-controller-steam.service`, `bcm-controller-gamepads.service`, `bcm-keyboard-hotkeys.service` and optional shared `bcm-ydotoold.service`. Managed streaming uses transient `bcm-remote-streaming.service` and `bcm-remote-sunshine.service`; Remote Input uses a short-lived transient user worker only while an authenticated control session is open. The Sleep timer uses transient user unit `bcm-sleep-timer.service` with a stored private deadline and the selected built-in Suspend or Shut down action. Bluetooth DualSense and DualSense Edge headphone output uses transient user unit `bcm-controller-bt-audio.service` with private `controller-bt-audio.json` state and managed `bcm_dualsense_bt_<mac>` PipeWire sinks. Keep system services and vendor identifiers under their owners. Bazzite Companion has no installed systemd timer. Its running Remote service handles certificate checks and display recovery.

Build and verify the experimental archive before publishing `experimental`. Do not commit packages. The build writes the PYZ to the checkout, where `.gitignore` excludes it, and the ZIP outside the checkout. Let the release workflow attach both packages and verify GitHub’s SHA-256 values. After the push, compare the remote branch commit with the local one. Synchronize and test `main` separately when authorized. Keep experimental coordination files outside the stable tree, and publish tags or GitHub Releases only when the user asks.

## Required reading by task

Read [the collaboration workflow](.agents/rules/bcm-experimental.md) and [verification checklist](.agents/verification.md) before editing. The following files are binding parts of section 3. Read each applicable file from disk before touching its scope, including tests and documentation. Follow every matching row for changes across components. For full audits read all rows. Recheck the list when scope expands. Pass these instructions to each delegated agent. Relative links start at the repository root here. Linked files require explicit reading.

| Scope | Required file |
| --- | --- |
| Listeners, pairing, TLS, DNS, ACME, integrations, push, PWA updates and offline sync | [remote](.agents/remote.md) |
| Streaming, display transactions, capture, recovery, geometry, floating controls and clipboard | [streaming](.agents/streaming.md) |
| Remote Input, Gamescope, keyboards, gamepads, controller wake, audio and hardware acceptance | [devices](.agents/devices.md) |
| Manager and Remote UI, permissions, navigation, guides, status, settings and media | [interfaces](.agents/interfaces.md) |
| Components, Ethernet wake, installation, Decky, cleanup, service state and File Transfer | [installation](.agents/installation.md) |
| Desktop integration, tray, Steam, apps, actions and automation | [desktop](.agents/desktop.md) |
| Quick Panel, themes, PiP, displays, CEC, shortcuts and device parity | [parity](.agents/parity.md) |
| Verification checklist and package compatibility | [verification](.agents/verification.md) |
