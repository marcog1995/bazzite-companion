# Quick Panel, themes, PiP, displays, CEC, shortcuts and device parity

### 1.5.3-experimental.33

Keep the Quick Panel icon slot fixed at 16 pixels. Check all nine Quick Access items and multiline session favorites at 380 × 540.


### 1.5.3-experimental.32 · Interface consistency

Use bcmCompanion.paths, actionGroups and actionIcon across hosts. Keep display inventory refresh separate from Apply and profile capture. Read the actual sleep action from the same deadline and unit across clients.

### 1.5.3-experimental.30 · Shared launcher and controls

Both quick launchers use the same search, scope, type and status controls. Keep quick mode launch-only. Verify the nine Quick Panel choices at 380 × 540 and check drag versus tap on the hidden Mini Player.

### 1.5.3-experimental.29 · Remote and streaming

Both quick App Launcher dialogs use the shared launch-only option. Keep the full editor in Apps & Automation. Use the video aspect ratio inside the visible safe area. Hide and show keep the lease and iframe. Release the secondary Home Screen track on hide or expand.

### 1.5.3-experimental.27 · PWA video presentation

In an Apple standalone PWA the top-level mirror belongs to the in-app Mini Player. Keep it hidden and detached while expanded. Preserve the native PiP path elsewhere and test replacement, denial, expansion and teardown.

### 1.5.3-experimental.25 · Interface acceptance

Use the shared profile list, proportional SVG and balanced field grid on both hosts. Read-only maps omit interaction hints. Keep the primary and mirror indicators.

### 1.5.3-experimental.24 · Streaming Settings

Manager and Remote share display-layout.js. Keep captured positions, scale and orientation JSON-compatible even with sparse inventories. Inherit physical primary and retain explicit virtual primary choices. The pencil and compact preview must use the same selected snapshot.

### 1.5.3-experimental.20 · Streaming Profiles

Share the simulated virtual output, anchor controls, editor dialog and read-only SVG renderer in remote/public/display-layout.js. Standard and Streaming occupy the same Display Profiles tab. Only Standard feeds Apply, Quick Panel and automation targets. Preserve the existing Game Mode and CEC owners when changing collapsed summaries.

### Quick Panel, PiP, Displays/CEC and Devices & Wake parity

Persist Manager Quick Panel visibility and panel order in `quick-panel.json` via `manager_preferences.quick_panel_layout()` / `/api/manager/quick-panel`, hide panels for uninstalled components automatically, and keep Quick Panel actions wired to the live Manager routes without duplicating the full Manager boot loop in `mode=mini`. Detect KDE Plasma System Default dark/light preference through `detect_system_color_scheme()` (XDG Portal, KDE implementation portal, gsettings, `kdeglobals` RGB luminance, GTK `settings.ini`), synchronize GTK4 `Gtk.InterfaceColorScheme` and GTK3 popup dark preference on startup and live D-Bus `SettingChanged` signals. Keep the Remote streaming stage in a persistent `#streaming-host` outside `#view` so navigating or minimizing into the live mini-player never detaches the stream iframe, release `html.streaming-active` while minimized, lock Virtual Display resizes while minimized or in PiP, mirror live tracks onto the top-level `#streaming-pip-video` element for native PiP, and keep the mini-player overlay limited to Expand, Hide or Show Mini Player and Stop Streaming. Include `mirror` and `vrr` across `remote_sync.OUTPUT_FIELDS`, `remote_layout.profile_plan()`, `display_profiles.py` (`vrrpolicy`) and Remote `validateConfig()`, and scroll Remote Displays to the top with live save/sync/error feedback after saving a display profile. Keep `Game Mode Display` and native Bazzite `HDMI-CEC` (`CEC_MODE=native|dgpu`, `steamosctl`, dynamic physical address, and the six gated `Cec*` actions) as dedicated tabs under Manager Displays with synchronized Remote panels (`/bcm/v1/gamemode-display`, `/bcm/v1/hdmi-cec`). Consolidate Remote controller and keyboard bindings under `Shortcuts` (preserving `#controllers`/`#keyboard` deep links) and mirror Manager `Devices & Wake` in Remote (`/bcm/v1/devices-wake`, `/bcm/v1/device-action`) with seven device categories including Uncategorized, seven Device Type options and shared `Wake Automations` injected into `wake_on_controller.run_wake_switch()` by callback so the module layer order remains acyclic.
