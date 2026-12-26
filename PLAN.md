# Bazzite Companion Experimental

Read `AGENTS.md` first. Its section 0 explains the 1.5.0 layout and the decisions that must stay. This file records the state of the work, the evidence and the open checks. The complete plan up to 1.4.9 is in [`archive/PLAN-1.4.9-and-earlier.md`](archive/PLAN-1.4.9-and-earlier.md).

**How to continue:** start from this version of the repository. Do not merge files from an earlier checkout over it. If a branch still contains `sources/ui.html` or the 5,500-line `sources/manager.py`, port its change by hand into the new files (see [Port older work](#port-older-work)).

## 2026-12-26 · 1.5.3-experimental.16

- [x] **Displays Layout preview reliability (Fase 1):** Fixed blank preview on page re-entry, aligned `screens-profiles` in `live_updates.js`, added `screensLoadEpoch` and detect-error isolation, added SVG `viewBox`/scale/mirror guards in `remote/public/display-layout.js`, lightweight `console.debug` diagnostics, and explicit `#displayLayoutFallback` states. Verified via `jsc_model.py` (37/37) and `webkit_manager_smoke.py`.
- [x] **Navigation & layout consistency (Fase 2):** Replaced Manager **Apps & Automation** dropdown with horizontal `.subtabs` (`App Launcher`, `Routines`, `Scheduled Actions`, `Automations`) and scoped `navigation.js` subtab selectors to `.subtabs[data-subtab-bar] [role=tab]`. Moved **Paired devices** above collapsible `#remotePairDevice` opened by **+ Pair New Device**. Added baseline-aware `#screenDraftBadge` and `#screenApply` highlight plus improved `.display-page-actions` spacing in **Displays**.
- [x] **UX polish & readability (Fase 3):** Made Dashboard **Recent file activity** collapsible/compact when empty, added `#dashboardCheckUpdates`, balanced `.summary-card` padding, added **All** / **Connected only** / **Wake enabled** filters in **Devices & Wake**, extended **Aliases & SSH** search auto-expansion to `#sshCatalog` groups, enabled `flex-wrap` on `#referenceSelection`, and increased vertical spacing inside `#installWizard`.
- [x] Local verification passed: `python3 remote/build.py`, `jsc_model.py` (37/37), Python rule/layer/security/HTTP tests (26/26), `webkit_manager_smoke.py`, `webkit_components_management.py`, `webkit_remote_guided_setup.py`, and `remote/tests/webkit_smoke.py` (`ruff` and `npm` unavailable in local environment).
- [x] Published [1.5.3-experimental.16](https://github.com/marcog1995/bazzite-companion/releases/tag/v1.5.3-experimental.16) as a pre-release (`isPrerelease: true`, `isDraft: false`). Verified `experimental` and tag at `ce6c788029edcd3fea9464e15406293c73c85ec9`. [Branch CI](https://github.com/marcog1995/bazzite-companion/actions/runs/51961341085) and [Release](https://github.com/marcog1995/bazzite-companion/actions/runs/51961344817) passed (including Ruff, Node.js, JavaScriptCore, Python suite, reproducible double build and headless WebKitGTK suites).
- [x] Both public downloads matched the local reproducible builds and GitHub sizes and SHA-256 digests: PYZ (`1584073` bytes) `f16ef9a5a2fa3f8d19cd577f53f4780810eb1c77963cb3f84356acda8fabd0cf` and ZIP (`1682247` bytes) `6db42189a1c0b8912fa4d07df6fc28418d2bcc31c2c631a3668f21213a113703`. Latest Stable selection preserved.

## 2026-12-26 · 1.5.3-experimental.15

- [x] Prepared the authorized Experimental pre-release from the consolidation worktree. Ruff, 29 release and project tests and two byte-identical builds passed locally. Hardware and #26 acceptance remain open as described below.
- [x] Published [1.5.3-experimental.15](https://github.com/marcog1995/bazzite-companion/releases/tag/v1.5.3-experimental.15) as a pre-release. Verified experimental and tag at 66de1944a73059f245a8ed60dd846f168b7a603e. [Branch CI](https://github.com/marcog1995/bazzite-companion/actions/runs/51952876490) and [Release](https://github.com/marcog1995/bazzite-companion/actions/runs/51952878976) passed.
- [x] Both public downloads matched the local builds and GitHub sizes and SHA-256 digests. PYZ b74e5edd70e21e20f635f5ff091fd1f44658a690f63ddd9d342f4558ed0e98c4 and ZIP 41ead70a8bd3545a47fe41d8dd8d156f56b98bd49b0911c7399f5aaa803c0dca. Verified CRCs, enclosed launcher, manifest, excluded coordination files and Manager Experimental feed selection. No Latest Stable release before or after publication.

## 2026-12-26 · Consolidation audit

- [x] Reviewed baseline and started isolated regression tests. Follow the [audit checklist](.agents/audit.md) for assignments, decisions and pending acceptance.
- [x] Split the 80,238-byte root instructions into a 16,912-byte core and eight topic files. Reviewed all 27 issues and recorded focused streaming, pairing, CEC, editor and guide changes.
- [x] Repaired the packaged manual anchor and Remote topic routing. The rebuilt offline guide, targeted PYZ test, focused Ruff and full Remote WebKit smoke passed. See the [guide checkpoint](.agents/audit.md#2026-12-26--packaged-and-offline-guide-checkpoint).
- [x] Checked display draft round trips and shared CEC execution. Both WebKit smoke suites, 48 focused Python tests and targeted Ruff passed. See the [display checkpoint](.agents/audit.md#2026-12-26--display-editors-and-cec-checkpoint).
- [x] Completed [4–7, architecture and lifecycle](.agents/audit.md#2026-12-26--sections-47-checkpoint). Verified the shared inventory, bounded directory watch tracking and improved HTTP cleanup. 34 targeted Python tests, Manager WebKit and focused Ruff passed. See the checkpoint for benchmark limits.
- [x] 8–11. Navigation and settings. Verified the Manager manual targets and 13 focused Python checks. Rebuilt Remote and passed WebKit smoke after correcting legacy section selection and menu draft tracking.
- [x] 12–14. Streaming and recovery. Passed 101 Python tests and simulated WebKit rotation. Both managed stops are attempted on bridge failure.
- [x] 15–19. Device and service behavior. 288 isolated tests ran with one live PipeWire skip. Two CEC stamp and two keyboard rollback checks, both 36-case JS suites and the Remote WebKit smoke passed after the confirmation test waited for the pending UI update.
- [x] 20–22. Installation and release verification. 60 installation, Decky, channel, workflow and security tests passed. Checked update digest continuity, rollback retention, selective dependency blocking, uninstall preservation and the publish job dependency on verification. All 104 local links across 23 public Markdown files resolved. External destinations were outside this check.
- [x] 23–27. Isolated regression matrix. Ruff and Remote build passed. Python ran 530 tests, 529 passed and one live PipeWire test skipped. JavaScriptCore and Node passed 36 each. Headless Gamescope passed all ten layouts. All seven WebKitGTK suites passed. The five project rules tests passed again after coordination changes.
- [x] 28–30. Local self-review and Italian acceptance matrix delivered. No independent reviewer in this session. Updated the five open tracker entries and shared wake rules.
- [ ] Resume at the [audit checkpoint](.agents/audit.md#exact-restart-point) with dedicated #26 transition and migration review. Independent integration review and live acceptance remain pending.

## GitHub Issues Tracker (`marcog1995/bazzite-companion`)

Current version: `1.5.3-experimental.16` (next target bump: **`1.5.3-experimental.17`**).

See [current verification evidence for all 27 issues](.agents/issues-audit.md). The table records historical implementation milestones. Open issues #11, #20, #21, #25 and #26 await owner review. The lifecycle checks cover shared infrastructure and do not change issue acceptance.

| Issue | Area | Title | Status | Commit / Notes |
| --- | --- | --- | --- | --- |
| `#4` | Manager | Pairing permissions (9) & 3×3 responsive layout | Done | `9e0a362` (HTTPS-only `integrations`, HTTP safeguards intact) |
| `#5` | Manager | Remove expired pairing QR & credentials | Done | `9e0a362` (canvas reset `0×0`, explicit regenerate button) |
| `#6` | Manager | Fix keyboard modifier layout (`Ctrl`/`Alt`/`Shift`) | Done | Fixed `.field :is(input:not([type=checkbox]):not([type=radio]), ...)` width cascade & `.field .modifier-row` alignment in `base.css`/`components.css` |
| `#7` | Remote | Prevent unintended Remote app zoom | Done | `9e0a362` (`user-scalable=no`, `touch-action`, 16px inputs) |
| `#8` | Remote | Fix landscape action search with keyboard open | Done | Removed conflicting 3-col landscape media query, added keyboard-aware `visualViewport`/`virtualKeyboard` sizing (`.search-compact`, `.search-keyboard-open`, scroll lock) |
| `#9` | Streaming | Persist Function Bar / Quick Menu selection | Done | `9e0a362` (session-scoped `preferredInterface`) |
| `#10` | Input | Correct standalone two-finger scroll direction | Done | `9e0a362` (`currentY - twoFingerY` matching streaming) |
| `#11` | Input | Fix virtual gamepad analog pointer control | Hardware pending | **Audit 2026-12-26.** Check physical reversal, release and drift in Desktop and Game Mode. Wired `createAnalogPointerLoop` (`analogPointerStep`) into Virtual Pad Pointer Mode (Controller Mode preserved), added uinput `absfuzz`/`absflat`, eliminated per-frame `busctl` stalls in `KdeCursorVisibility.hide()` |
| `#12` | Input | Manage KDE cursor visibility during gameplay | Done | `KdeCursorVisibility` via KWin D-Bus `hidecursor` (cached per burst, runtime-only, ownership-safe, disabled in Gamescope) |
| `#13` | Display | Unify Manager & Remote display editors | Done | WebKit checked draft retention and omitted fields. Remote coordinates now follow preview movement. Mode entry differs between editors. |
| `#14` | Display | Use percentages for display scale | Done | `9e0a362` (UI-only `%` conversion, exact float factors). WebKit verified 133.3333% in both editors. |
| `#15` | Display | Support native display replication | Done | Added `mirror` & `vrr` to `remote_sync.OUTPUT_FIELDS`, Remote `validateConfig()`, `remote_layout.profile_plan()`, `display_profiles.py` (`vrrpolicy` & live capture), and `display-layout.js` visual mirror representation |
| `#16` | Display | Support VRR / Adaptive Sync | Done | `vrrPolicy` detection, `vrrpolicy` opcode, synchronized Manager & Remote sync |
| `#17` | Display | Configure default Game Mode display | Done | `OUTPUT_CONNECTOR=<output>,*` + dedicated `Game Mode Display` tab in Manager and synchronized panel in Remote (`/bcm/v1/gamemode-display`) |
| `#18` | Display | Live Game Mode display switching | Documented | Verified `gamescope`/`gamescopectl` expose no reversible live connector swap; honestly communicated in Manager and Remote |
| `#19` | Display | Shared Select Display action Desktop/Game Mode | Done | Fixed `connected_displays(game=True)` DRM `output` population and `'selected'` key; unified Desktop/Game Mode prompt and result notices |
| `#20` | Display | Integrate native Bazzite HDMI-CEC settings | Hardware pending | **Audit 2026-12-26.** Operation-specific availability and discovery errors covered locally. Verify external changes on real hardware. Dedicated `HDMI-CEC` tab under Manager `Displays` + Remote panel (`/bcm/v1/hdmi-cec`), real Bazzite `CEC_MODE` (`native`/`dgpu`), `steamosctl` settings, device discovery, dynamic physical address |
| `#21` | Display | Integrate HDMI-CEC actions & automations | Integration pending | **Audit 2026-12-26.** Unified command path and observed operation revisions checked. Test bindings and routines across disable and re-enable on a compatible TV. Registered `CecPowerOn`/`CecStandby`/`CecActiveSource`/`CecVolumeUp`/`CecVolumeDown`/`CecMute` in registry + `ssh_command_catalog()`, dynamically gated without deleting saved mappings |
| `#22` | Release | Validate and deliver Experimental patch | Superseded | See issue audit for publication history |
| `#23` | Streaming | Unify pairing & hide internal Sunshine auth | Done | `9e0a362` (exact ready message, PIN wording removed) |
| `#24` | Remote | App Launcher Quick Control & Actions rename | Done | Added `'app-launcher'` to `model.js` `quickAccess()` allowlist, fixed `quickPicker` `h.companion(pc,'automation',...)` binding |
| `#25` | Streaming | PiP & in-app mini player | Device testing pending | **Audit 2026-12-26.** Mini Player and simulated PiP tested. Verify native browser lifecycle and layout restoration on devices. Persistent `#streaming-host` outside `#view` (zero iframe reload, removes `html.streaming-active` on minimize), live video mini-player with Expand + Close only, top-level `#streaming-pip-video` mirror + `mediaSession` `enterpictureinpicture` + `visibilitychange` PiP + lease keepalive + Virtual Display lock while minimized |
| `#26` | Wake | Redesign Devices & Wake + unified automations | Review pending | **Audit 2026-12-26.** Controller-only collection, saving-device authority, revocation and cancellation covered locally. Review session transitions and legacy profiles before acceptance. Manager & Remote `Devices & Wake` parity (6 categories, 7 Device Types, `Wake from Sleep` / `After Wake` / `Advanced`), Remote `Shortcuts` consolidation (with JSON/PDF export, Virtual Pad removed from page), renamed UI `Automations`, shared `Wake Automations` editor with 5 triggers + Advanced Options + deterministic resume cycle. Guide routing verified in WebKit. Wake automation parity still under review. |
| `#27` | Remote | Add Sleep Timer to Remote Quick Controls | Done | Added `'sleep-timer'` to `quickAccess()` allowlist, `powerControlsAvailable` gating, Suspend/Shut down selector, live picker refresh & Manager sync |
| `#28` | Remote | Distinguish File Transfer & Clipboard icons | Done | Replaced `file-transfer` SVG with document + bidirectional arrows (Clipboard unchanged), fixed Dashboard incoming files icon |
| `#29` | Manager | Redesign Quick Panel as customizable dashboard | Done | Fixed all 7 API mismatches, redesigned Quick Panel with customizable/reorderable/persistent panels (System Status, Quick Access [App Launcher, Sleep Timer, QR, Files, Settings], Favorites, Displays, Controllers, Remote), Edit Panels & Reset, auto-hide uninstalled components |
| `#30` | Manager | Fix System Default theme detection on KDE Plasma | Done | Added `detect_system_color_scheme()` (XDG Portal / KDE impl / gsettings / `kdeglobals` luminance / GTK ini), synced GTK4 `Gtk.InterfaceColorScheme` + GTK3 popup + live D-Bus `SettingChanged` updates without restart |

- [x] **Follow-up polish (post-`1.5.3-experimental.13`):** Restored genuinely distinct **Touchscreen** (`Trackpad` first & default, `Direct Pointer`, `Point and Drag`, `Local Cursor`) and **Physical Mouse & Trackpad** (`Absolute Pointer`, `Relative Mouse`, `Local Cursor`) modes in `remote/public/ui.js`; hardened Safari WebRTC `MediaStream` Picture-in-Picture with the `WebKit Bug 262479` `video.controls` presentation-controller initialization workaround in `remote/public/app.js` and documented iOS/iPadOS Home Screen PWA PiP limitations (`WebKit Bug 303885` / `rdar://121964774`, Safari tab vs draggable in-app Mini Player) across `documentation/remote_app.md` (embedded Guide) and `documentation/remote_streaming.md`; overhauled Virtual Gamepad pointer usability (`#11`) with touch-down origin centering + dynamic thumb leash, refined dual-zone progressive stick curve (`0.52*f² + 0.48*f`), zero-hysteresis `uinput` gamepad axes + native `/dev/uinput` `VirtualPointer` relative mouse in `sources/remote_input.py` (plus non-Gamescope `loginctl` skip in `GamepadRouting.refresh()`), and a shared `createGamepadPointerController()` (`Pointer` pill + `Hold View 0.6s` toggle, `LB` 0.35× precision / `RB` 1.75× boost, `A`/`RT` click & drag, `B`/`LT` right-click, `X` middle-click, D-pad/dual-stick scroll) across both Remote Streaming and standalone Virtual Pad.
- [x] **Published [`v1.5.3-experimental.13`](https://github.com/marcog1995/bazzite-companion/releases/tag/v1.5.3-experimental.13)** (pre-release) from `7d6eacb` via [Release run `51915213543`](https://github.com/marcog1995/bazzite-companion/actions/runs/51915213543) (superseding `v1.5.3-experimental.12`, which was blocked only by the `Other Devices` heading assertion in `webkit_manager_smoke.py`). Both public downloads verified against GitHub SHA-256 digests: PYZ `8fb16b342efafc15f3a02ebc6517e633792a3b73c9f75ce9059644bb93dd4253`, ZIP `0f5ae2fd15270c0b0465d4a639e01aa60723dc9bc12fd674ba840cb54e032886`.
- [x] **Follow-up polish (post-`1.5.3-experimental.11`):** Separated `Uncategorized` from explicit `Other Devices` across `wake_on_controller.py`, Manager (`controllers.html`/`controllers.js`), and Remote (`ui.js`) so uncategorized non-controllers stay collapsed under `Uncategorized` (`Automatic (Uncategorized)`) and excluded from Wake Settings/Wake Automations, while manually assigned `Other Device` appears in its own `Other Devices` group and is eligible for Wake Settings and Wake Automations; streamlined Remote Streaming **Touchscreen** options to **Trackpad** (first & default) and **Direct Pointer**; removed `navigator.mediaSession.metadata` / `playbackState = 'playing'` so iOS Dynamic Island never spawns `-10s`/`+10s` audio controls, switched `startNativePipGesture()` to try the live visible stream `<video>` (with video+audio tracks) first on iOS Safari before falling back to the mirror/draggable in-app Mini Player, and skipped native PiP immediately in iOS standalone Home Screen PWAs where Apple WebKit disables system PiP.
- [x] **Published [`v1.5.3-experimental.11`](https://github.com/marcog1995/bazzite-companion/releases/tag/v1.5.3-experimental.11)** (pre-release) from `f144fc5` via [Release run `51912526193`](https://github.com/marcog1995/bazzite-companion/actions/runs/51912526193). Both public downloads verified against GitHub SHA-256 digests: PYZ `678d142d24b8ca704bcbe7b41cd949ac221aae6ea0d1b86fe326609c855be38b`, ZIP `aa758ee2332af6abca4e05aebbdc2ed418c1c2b37b45a15e3ffb7afefec439f0`.
- [x] **Follow-up polish (post-`1.5.3-experimental.10`):** Stopped auto-categorizing non-controller peripherals by name in `wake_on_controller.categorize_device()` so only manual classification moves devices out of `Other Devices` (and immediately unlocks them in `Wake Settings`), removed redundant `(Not a Controller)` suffixes from Manager & Remote Device Type selectors and fixed `Automatic (...)` labels; removed the duplicate `Manage All Automations` button in Manager `Wake Settings`, made saved Wake Automations collapsible (`<details class="automation-entry-details">`), replaced the broken action filter with a shared `actionPicker()` helper (live match count + explicit selection update) in both `Wake Automations` and `Apps & Automation`, and generalized Wake Automation `When` triggers and target pickers from `controller` to `device` backed by `wake_on_controller.wake_device_sources()` (categorized devices only); enforced `applyViewerModes()` on viewer iframe load, video metadata/playing, and watch ticks so Trackpad (`mouseRelative`) is always applied on new devices; fixed Safari async `webkitSetPresentationMode('picture-in-picture')` transition, added `navigator.mediaSession.playbackState = 'playing'` + `MediaMetadata` and mirror-first ordering for auto-PiP on swipe-home, and made the in-app Mini Player draggable via pointer capture with viewport clamping.
- [x] **Follow-up polish (post-`1.5.3-experimental.8`):** Fixed `change_device()` in `wake_on_controller.py` and Manager/Remote `Wake Settings` filters so any manually classified device (Mouse, Keyboard, Wireless Receiver, Audio Device, Controller, Other Device) appears in `Wake from Sleep` and can toggle hardware wake; moved per-controller `Game Mode after Wake` switches cleanly under `Switch to Game Mode after Wake` (`#wakeAllowedControllersBox`) with proper spacing and 3-column `Wake from Sleep` table; fixed Remote `Download PDF Reference` dialog borders/checkbox spacing (`check()` + rounded card styling), `.action-category` inner padding for `Apps & Automation`, and renamed `JSON…` to `Export Configuration`; upgraded `startNativePipGesture()` to invoke `webkitSetPresentationMode('picture-in-picture')` / `requestPictureInPicture()` synchronously inside the user tap gesture across Android, Desktop, and Safari with in-app mini-player fallback; guarded Quick Panel 15 s refresh timer to `mode === 'mini'` only.

## 2026-12-25 · Post-1.5.3-experimental.6 Fixes (Performance, Remote Shortcuts/Devices, PiP, Unified Pad, Wake & Quick Panel)

- [x] **Manager & Remote performance:** Added 30s TTL cache + fast `/dev/cec*` short-circuit (`cec_quick_state()`) in `sources/manager_displays.py`, wired into `manager_actions.visible_target()` and `manager_catalog.ssh_command_catalog()`, and hoisted `component_state.read()` out of the catalog loop in `remote_integrations.registry()` — eliminating the multi-second `cec-client`/`steamosctl` subprocess storm when opening Shortcuts, Automations, Wake Automations, or Quick Panel.
- [x] **BC Remote `Devices & Wake` & `Shortcuts`:** Fixed `NameError: query` in `sources/remote_server.py` `GET /bcm/v1/devices-wake` (which caused `"The endpoint did not return Remote API v1 JSON."`) and avoided duplicate error banners; fixed `exportProfile`/`importProfile` to send `'controllers'`/`'keyboard'` instead of individual controller kinds; compacted JSON/PDF actions into a collapsible `Import, Export & PDF` bar; added a modal PDF section picker (`Steam`, `Xbox`, `PlayStation`, `Nintendo`, `Keyboard`, `SSH`) passing an array of sections so generated PDFs are populated instead of blank.
- [x] **BC Remote Streaming PiP, Expand header & Unified Virtual Gamepad:** Restored `.streaming-immersive` when expanding from the in-app mini-player so the BC Remote header no longer clips the top of the stream; cleared unsupported seek/pause `mediaSession` handlers so iOS Dynamic Island does not display `-10s`/`+10s` audio controls without video, and triggered native PiP (`webkitSetPresentationMode('picture-in-picture')` / `requestPictureInPicture()`) directly from the Picture-in-Picture tap gesture with in-app mini-player fallback; removed the manual `Controller Mode / Pointer Mode` toggle button from Virtual Gamepad and refined the unified dual-zone progressive stick curve (`dead: 7`, smooth inner precision zone for pointer/aiming + full outer deflection) shared across standalone and streaming.
- [x] **Manager `Apps & Automation` sidebar page:** Separated `Apps & Automation` into its own dedicated page (`sources/ui/pages/automation.html`, 10 sidebar pages total) under the `Automation` group alongside `Actions` and `Shortcuts`.
- [x] **Devices & Wake (all peripherals + UI cleanup):** Unlocked hardware wake (`Enable wake`) for any explicitly classified peripheral (`Mouse`, `Keyboard`, `Wireless Receiver`, `Audio Device`, `Controller`) in `wake_on_controller.py`, Manager, and Remote while keeping `Game Mode after Wake` scoped to controllers; removed the redundant `Allowed Controllers for Game Mode switch` box (eliminating duplicate switches and border overlap); added `Manage All Automations` link to `Apps & Automation`; replaced the broken `⚠` glyph (`▲`) in `companion.js` with `(confirmation required)`.
- [x] **Quick Panel customization & layout:** Added per-button `Quick Access` customization (`quickAccess` persisted in `quick-panel.json`), fixed header links (`Quick Access` → `Customize`, `Controllers` → `Devices & Wake`, `Remote` → `Connections`), and fixed bottom card clipping (`min-height: 0`, `flex-shrink: 0`, bottom padding, scrollable edit drawer).

## 2026-12-25 · Compact Tray Quick Panel & GitHub Issues Pass 1

- [x] **Issues `#4`, `#5`, `#6`, `#23` (Wave 1):** Exposed all 9 pairing permissions (keeping `integrations` HTTPS-only and `SENSITIVE_SCOPES` off on Local HTTP) in a balanced 3×3 grid; cleanly removed expired QR/link/code with explicit **Generate new pairing** button; fixed Keyboard modifier (`Ctrl`, `Alt`, `Shift`) layout and separated `Enabled`; replaced Sunshine pairing copy with `"Remote Streaming is ready. Open Remote Streaming on your paired device and select Start Streaming."`
- [x] **Issues `#7`, `#8`, `#9`, `#10`, `#14`, `#24` (partial), `#13` (partial):** Added Remote global zoom guards and iOS input font floor; compact single-row landscape action search; session-scoped `preferredInterface` persistence in `streaming-controls.js`; fixed inverted two-finger scroll in standalone Remote Input; converted Remote display scale to percentage selector (preserving exact float factors) and split `Position` into synced `X`/`Y` inputs; renamed Remote **Actions** to **Actions and Automation**.
- [x] **Issues `#6`, `#8`, `#11`, `#13`, `#15`, `#17`–`#21`, `#24`–`#30` (Pass 2 — deep implementation & Manager/Remote parity):**
  - `#25` Persistent `#streaming-host` outside `#view` (live mini-player with Expand + Close only, no iframe detach/reload, immediate UI unlock on minimize, top-level `#streaming-pip-video` track mirror + `mediaSession` `enterpictureinpicture` + `visibilitychange` fallback + Virtual Display resize lock while minimized/in PiP + lease keepalive).
  - `#29` Redesigned customizable Manager Quick Panel (`quick-panel.json`, `/api/manager/quick-panel`, 6 toggleable/reorderable panels with Edit Panels & Reset, fixed all 7 broken API routes, auto-hide uninstalled components, skipped duplicate full-Manager boot in `mode=mini`).
  - `#24` & `#27` Wired `'app-launcher'` and `'sleep-timer'` into Remote `model.js` `quickAccess()` allowlist, fixed App Launcher `h.companion` request, added Suspend/Shut down selector & live timer refresh in Sleep Timer picker, backward-compatible backend `action` parameter.
  - `#8` Fixed landscape phone action search with keyboard open via `visualViewport` + `navigator.virtualKeyboard.boundingRect`, `.search-compact` / `.search-keyboard-open`, removed conflicting 3-col landscape media query.
  - `#11` Added Controller Mode / Pointer Mode toggle in Virtual Pad using `createAnalogPointerLoop` (`dead:10`, `maxSpeed:680`, `curve:2.3`), set uinput `absfuzz=16`/`absflat=1280`, eliminated per-frame `busctl` stalls in `KdeCursorVisibility.hide()`.
  - `#13` & `#15` Added `mirror` and `vrr` to `remote_sync.OUTPUT_FIELDS`, `remote_layout.profile_plan()`, `display_profiles.py` (`vrrpolicy` + live capture), Remote `validateConfig()` and `display-layout.js` visual replication; fixed Manager Profile tools CSS Grid row; Remote Display Profile Save now scrolls to top with live sync completion/error feedback.
  - `#17`–`#21` Split Manager `Displays` into `Display Profiles`, `Game Mode Display` and `HDMI-CEC` tabs with synchronized Remote panels (`/bcm/v1/gamemode-display`, `/bcm/v1/hdmi-cec`), fixed `connected_displays(game=True)` connector names, upgraded HDMI-CEC to native Bazzite `CEC_MODE` (`native`/`dgpu`), `steamosctl` settings, device discovery, dynamic physical address, and 6 gated `Cec*` actions; verified `gamescope`/`gamescopectl` expose no reversible live display swap (`#18`).
  - `#26` Unified Remote `Shortcuts` page (with JSON/PDF export, `#controllers`/`#keyboard` deep links, Virtual Pad removed from page), full Remote `Devices & Wake` parity (`/bcm/v1/devices-wake`, `/bcm/v1/device-action`), 6 collapsible device categories, 7 Device Type options, renamed UI `Automations`, shared `Wake Automations` editor (5 triggers + Advanced Options + callback-injected resume cycle preserving zero module cycles).
  - `#30`, `#28`, `#6` Added `detect_system_color_scheme()` (XDG Portal / KDE impl / gsettings / `kdeglobals` luminance / GTK `settings.ini`) synced with GTK4 `Gtk.InterfaceColorScheme` + GTK3 popup + live D-Bus `SettingChanged`; distinct File Transfer icon (Clipboard unchanged); fixed `.field` checkbox width cascade for Keyboard modifiers.
- [x] **Automated verification (Pass 2):** passed all **505 / 505** Python unit tests (`unittest discover`), **35 / 35** JavaScriptCore Remote model tests (`jsc_model.py`), all **7 / 7** WebKitGTK suites under `xvfb-run` (`webkit_manager_smoke.py`, `webkit_components_management.py`, `webkit_remote_guided_setup.py`, `remote/tests/webkit_smoke.py`, `remote/tests/webkit_update_smoke.py`, `remote/tests/webkit_streaming_rotation.py`, `remote/tests/webkit_input_layout.py`), and byte-identical reproducible double-build (`build_release.py --experimental`, PYZ SHA-256 `6f3964e5d6fd1fc815f8de6aba25dcb7381b90750be6e36afce16849c9811d00`, ZIP SHA-256 `9153bce3f47b4bab31c4fd9d0a5158b9289b2fa4bf4c1bb02148b6b176d0edc4`).
- [ ] **Real hardware & phone acceptance (Pass 2):** verify on Bazzite KDE PC + physical phone/tablet: native system PiP & mini-player across Android Chrome / iOS Safari / PWA, landscape keyboard search on physical phone, Virtual Pad Pointer Mode feel in Desktop & games, real multi-monitor replication & VRR apply, real HDMI-CEC adapter/TV commands, Game Mode default display switch on next session, real wake automation cycles across suspend/resume, and KDE Plasma dark/light System Default live switching.

- [x] Add `compactTray` desktop preference (default `True`, keeping `autostart=False` opt-in) in `desktop_tools.py` and the **System tray and startup** settings UI in `remote/public/companion.js`.
- [x] Add loopback `/?token=...&mode=mini` serving in `manager_http.py` and `POST /api/window/expand` + `POST /api/window/compact` in `manager_routes.py`.
- [x] Add native Qt6 (`PySide6`/`PyQt6`) `QSystemTrayIcon`, context menu, `closeToTray`, `--login`/`minimized` lazy WebView startup, and compact `380×540` Quick Panel popup in `manager_window.py`, with GTK4 parity and `_launch_dedicated_window` fallback for Bazzite 45 KDE.
- [x] Add compact UI sources (`sources/ui/pages/mini.html`, `sources/ui/styles/mini.css`, `sources/ui/scripts/mini.js`) wired into `sources/ui/index.html` reusing existing theme variables and API routes.
- [x] Add unit tests in `tests/test_manager_settings.py` and `tests/test_manager_http.py`, and update `documentation/desktop.md`.
- [x] Refactor Quick Panel to a single-window, single-WebView architecture in `manager_window.py` (GTK4 & Qt6) with in-place `setManagerMode('mini' | 'full', page)` switching, GTK4/WebKitGTK 2.54 Wayland view reattachment after `hide()`, a `Quick Panel` toggle button in `#mainNav`, and silent `BrokenPipeError` / `ConnectionResetError` handling in `manager_http.py`.
- [ ] **Bazzite PC:** verify single dock icon, opaque rendering across hide/show and expand/compact cycles, Display Profiles, Favorite Actions, and Controller batteries on KDE Plasma Wayland.

## 2026-12-24 · 1.5.2 Experimental

- [x] Remove Reset Appearance and its click handler from Manager Settings. Keep the saved appearance fields and individual controls. Update the desktop guide and the Manager browser check.
- [x] Local Ruff, Manager WebKitGTK and the 499-case Python suite passed, with the live PipeWire fixture skipped. Both repeated package builds matched byte for byte. The previous Experimental package accepts the new version in update preview.
- [x] Publish [`v1.5.2-experimental.1`](https://github.com/marcog1995/bazzite-companion/releases/tag/v1.5.2-experimental.1) from `b9017ea`. [Branch CI](https://github.com/marcog1995/bazzite-companion/actions/runs/51555863804) and the [tagged release workflow](https://github.com/marcog1995/bazzite-companion/actions/runs/51555871582) passed. Both public packages match the locally built bytes and GitHub digests.
- [x] Confirm that Manager `1.5.1-experimental.2` detects and stages the public update through its authenticated loopback API and requires installation consent.
- [ ] **Bazzite PC:** install the release from the Manager and check that the saved theme and Start maximized preference survive the restart.

## 2026-12-24 · Channel separation and release automation

- [x] Audit the canonical GitHub repository and both branch refs. `main` is the default branch. The historical `v1.5.0` pre-release contains Stable metadata and remains at `b7c8b50`. Its tag workflow built both assets. CI at that commit failed in streaming rotation, and the complete follow-up CI passed at `65fd4da`.
- [x] Use `vX.Y.Z-experimental.N` on Experimental and `vX.Y.Z` on Stable. Generate package and runtime metadata from the source release manifest.
- [x] Reuse CI on the tag commit, test migration from the pinned 1.5.0 bundle and promote a release only after both tested assets match GitHub’s digests.
- [x] Stage downloads in the Manager with channel, version, size and digest checks. Confirm through the existing installer and use its installation lock and rollback. Require explicit confirmation for the legacy Experimental switch.
- [x] Local Fedora 43 fixtures passed Ruff, 35 Remote model cases in both Node.js and JavaScriptCore, all seven WebKitGTK suites, and all 499 Python tests with a private PipeWire sink and the PyCA dependency. Both channels produced byte-identical PYZ and ZIP outputs across repeated builds.
- [x] Verify the migration plan using the actual 1.4.9 PYZ and the published 1.5.0 PYZ. Both require explicit consent. The historical 1.4.9 validator still accepts the newly built Stable PYZ and ZIP.
- [x] The first tag was blocked before publication by Git’s checkout ownership check in the Fedora runner. The workflow now scopes its Git trust exception to the checkout path for each invocation. The original tag stays in place without a release. [Blocked release run](https://github.com/marcog1995/bazzite-companion/actions/runs/51550463737)
- [x] Publish [`v1.5.1-experimental.2`](https://github.com/marcog1995/bazzite-companion/releases/tag/v1.5.1-experimental.2) as a pre-release from commit `f31df8945e13a6c9e477bbeb645799df73255455`. The branch CI and tagged release both passed. The tagged job ran 499 Python tests with only the live PipeWire fixture skipped, both JavaScript engines and all seven WebKitGTK suites. [Branch CI](https://github.com/marcog1995/bazzite-companion/actions/runs/51550879738) · [Tagged release](https://github.com/marcog1995/bazzite-companion/actions/runs/51550962574)
- [x] Download both public assets and match GitHub’s SHA-256 values and the local Fedora builds. The PYZ digest is `5bdabb622436ff0e9f69621f41bd3c46b78faf6b4f497da41710cab52fdf7c7e`. The ZIP digest is `8b262301a5941363552f101290b93e350e935cfd6ca00c9e7d465e208d85ff87`. Both report Experimental internally and contain the same Manager payload. GitHub’s Latest Stable selection remains `v1.1.0`.
- [x] Confirm that the prior Experimental Manager detects and stages the public release through its authenticated loopback API and requires installation consent. Verify Remote migration and streaming rotation between Experimental revisions 1 and 2 in a single browser profile. Rebuilding the historical 1.5.0 commit matches both original published assets byte for byte.
- [ ] **Bazzite PC:** verify the explicit switch from an installed 1.4.9 or 1.5.0, then apply a same-channel Manager download. Check services, settings, Decky and a paired phone before and after the update.

## 2026-12-23 · 1.5.0 Structure, release security and usability

Starting point: the 1.4.9 sources. The work follows a full review of code, interface, documentation and packaging. Behavior and saved data stay compatible unless an item says otherwise.

### Structure

- [x] Split `sources/manager.py` (5,511 lines) into an entry point and 20 `manager_*` modules. A syntax-tree comparison confirmed that every moved function was unchanged at the time of the move, except `controller_config_lock`, `run_test_action` and `Handler`.
- [x] Split `sources/ui.html` into `sources/ui/` (frame, 10 page files, 3 style files, 26 scripts). `ui_build.py` joins them. The first joined page was byte-identical to the old file. The PYZ still contains one `ui.html`, so older Managers accept the package.
- [x] Remove the import cycle of 23 modules. Add `config_transaction.py` and `streaming_provider.py`. Inject the last upward dependencies as arguments.
- [x] Replace the route chains with tables: `GET_ROUTES`, `POST_ROUTES` and `REMOTE_OPERATIONS` in `manager_routes.py`, and `ROUTE_SCOPES` in `remote_server.py`.
- [x] Reduce the most complex functions. Measured cyclomatic complexity: `wake_on_controller._detect` 192 → 38, `remote_server.dispatch` 93 → 43, `remote_streaming.Sessions.begin` 134 → 105.
- [x] Put one statement on each line in all Python files (formatting only, identical syntax trees). Remove unused variables and imports. Add `pyproject.toml` with the Ruff rules.

### Security and privacy

- [x] Compare a selected update file with the SHA-256 that GitHub publishes for the release, and show the result before the installation. It needs no key and no manual step. A first design with a maintainer key was removed before publication because the owner does not want to manage keys.
- [x] Build reproducible packages. Two builds of equal sources with the same Python and ImageMagick versions have the same SHA-256.
- [x] Start new Local HTTP pairings without clipboard, custom actions, streaming, file transfer and Remote Input. The backend also requires `unencryptedConfirmed`. Ask before enabling one of them for a device paired over HTTP. Existing pairings keep their permissions.
- [x] Run `bcm-keyboard-hotkeys.service` as the desktop user with the `input` group. It ran as root before.
- [x] Open the external browser with a one-time code and an HttpOnly cookie. The session token no longer appears in the process list.
- [x] Limit Remote to 12 simultaneous requests per address and 2 long polls per device (24 and 12 in total).

### Fixes and usability

- [x] Fix the uninstall failure on an unreadable link in the applications folder (`release_manager.launcher_artifacts`).
- [x] Keep all pages in the sidebar and mark missing components. Show **Install Application** on the Dashboard until the Manager is installed.
- [x] Add the daily GitHub version check with an opt-out. It downloads nothing.
- [x] Add the private log `companion.log` (types and code lines only) and include it in the Support Bundle.
- [x] Fix the clipped controller rows at 900 × 680, unnamed fields in the display editor, clipboard buttons and address wrapping in Remote, and notice colors.

### Documentation, tests and repository

- [x] Add `documentation/quick_start.md`, pictures with sample data, `LICENSE` (MIT, as in the two existing component licenses), `SECURITY.md` and `CONTRIBUTING.md`. Update the affected guides.
- [x] Add tests for module layers, project rules, release checks and the local API. CI now runs Ruff, all seven WebKitGTK suites and a double build. Add a workflow that prepares a draft release from a tag.
- [x] Remove the PYZ from the repository tree. Packages belong in GitHub Releases.
- [x] Archive the old plan.

### Evidence

- [x] Pass 489 Python tests (one skipped: no PipeWire runtime), the JavaScriptCore model checks and all seven WebKitGTK suites: Remote smoke, Remote update, input layout, streaming rotation, Manager, components and Guided Setup. The Manager suite failed on a 3-pixel overflow in this environment with 1.4.9 and passes now.
- [x] Pass an axe-core WCAG 2.2 AA check of 10 Manager and 9 Remote screens in the light theme and the Manager in the dark theme, with no violation. This check used Chrome and is not part of CI.
- [x] Inspect the 1.5.0 PYZ and ZIP with the 1.4.9 `release_manager.py`. It accepts both. A real update of an installed 1.4.9 is still open.
- [x] Build twice with the same result. PYZ SHA-256 `f88ef9b0d77d64c31c186f29d0fc823e65f9bcdd7b9c4a9c543a8e061dbcf64d`. A build with another ImageMagick or Python version gives another value.

These checks ran in an isolated Linux container with fixtures. No Bazzite PC, controller, phone, GPU, Sunshine host or Decky installation took part.

### Open for 1.5.0

- [ ] **Bazzite PC:** update an installed 1.4.9 to 1.5.0. Check that settings, pairings and services survive.
- [ ] **Bazzite PC:** check that keyboard shortcuts work with the service that runs as the desktop user, after an update and after a reboot. This is the change with the highest hardware risk. If it fails, check the `input` group and `/dev/input` permissions first. Do not return to root without a recorded reason.
- [ ] **Bazzite PC:** repeat Wake on Controller, one stream and Decky, because their modules moved.
- [x] The first GitHub release is public. The channel issue and its corrective release are tracked above.
- [ ] **Maintainer:** confirm the MIT license with both authors.
- [x] The first tagged workflow built its packages and the follow-up CI verified the build-order fix.
- [ ] **Code:** reduce `config_backup._validate_document` (133), `reset_tool.apply` (113), `remote_streaming.Sessions.begin` (105) and `wake_on_controller._device_row` (75). Add tests around them first.
- [ ] **Code:** add type annotations and docstrings when you touch a module. Coverage in the new modules is uneven.

## Port older work

Use this when a branch, an agent or a patch was based on 1.4.9 or earlier.

1. Do not copy the old file over the new one. Look at the change only: `git diff <old-base> <old-branch> -- sources/manager.py sources/ui.html`.
2. Find each function in its new module: `grep -n "def NAME" sources/*.py`. Find interface code by element ID or function name: `grep -rn "NAME" sources/ui`.
3. In moved code, shared names have a prefix. `HOME` is now `core.HOME`. A function of another module is `manager_state.response_state()`.
4. A new API path becomes a handler and a row in `manager_routes.py`.
5. Tests patch the owner module, for example `manager_core.HOME`, not `manager.HOME`. Load the backend with `tests/manager_fixture.py`.
6. Run `python3 -m unittest discover -s tests`. `test_module_layers.py` and `test_project_rules.py` report a return to the old layout.

## Current scope

- Keep the Manager, Decky and Remote on one version with the shared package and launcher identity.
- Keep one Remote backend with independent Local HTTP, Local HTTPS and Tailscale HTTPS listeners.
- Keep the PWA manifest identity, installed paths, unit names, pairings and saved settings compatible across releases. The older **BCM** and `bcm-` names remain only for this reason.
- Keep display, audio, DNS and wake recovery records until recovery is verified.
- `experimental` coordinates Marco G. (`marcog1995`) and Alberto (`AlbiB97`). The canonical repository is `marcog1995/bazzite-companion`.

## Open hardware acceptance

These groups summarize every open check from the archived plan. The archive has the details per version.

- [ ] **Installation:** clean install, update, repair, selective removal, both removal modes and a real rpm-ostree reboot on a disposable Bazzite installation. Check Decky Quick Access and a second plugin after each removal.
- [ ] **Desktop:** Manager pages in light, dark and system themes, high-DPI scaling, tray icon, autostart and notification clicks in KDE.
- [ ] **Phones and tablets:** iPhone, iPad and Android in the browser and as an installed app: rotation, safe areas, native keyboard, clipboard, downloads, push notifications, offline start and app updates.
- [ ] **Streaming:** Sunshine capture in KDE and Game Mode with audio, input, 60 fps pacing and repeated teardown. AMD VAAPI and its software fallback, NVIDIA, Intel, multi-GPU, HEVC, AV1 and HDR.
- [ ] **Displays:** restoration of the original refresh rate and signal, Virtual Display, monitor isolation, HDR, VRR, mixed monitors, suspend, reboot and hotplug.
- [ ] **Input:** Virtual Pad with Steam menus and real games, Remote Input beside physical devices, Direct Pointer, keyboard layouts and dead keys.
- [ ] **Controllers:** wake with DualShock 4, DualSense, Xbox, Steam Controller Puck and several receivers. Long suspend, moved ports and shared hubs. Batteries, charging and DualSense headphone output.
- [ ] **Network:** certificate issuance and renewal with each DNS provider, IP address changes, Tailscale, Wi-Fi loss, Ethernet wake with a real Magic Packet, and Windows Chrome over Local HTTP.
- [ ] **Automation:** app launch, routines and controller triggers from a paired phone, Apple Shortcuts, Tasker and the sleep timer.
