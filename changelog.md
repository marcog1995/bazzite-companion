# Release notes

## 1.6.7-experimental.4

### Experimental pre-release · 2027-01-02

- Use Remote Microphone over HTTPS with a paired device, standalone or while streaming. Restore the previous input without changing the PC output.
- Keep saved application permissions and disabled states across upgrades. Simplify shared controls, integration permissions, device diagnostics and display mode selection.
- Distinguish driver observations from network preferences and copy wired network details for an external Wake-on-LAN sender.
- Review disruptive manual actions and open Steam license prompts through Remote Input or Streaming. Power Off After Downloads starts the shared countdown after confirmed queue success. A detected new download cancels it. Disconnection does not.
- Check packaged JavaScript modules and require a working WebKit Dashboard before release.

## 1.6.7-experimental.3-antigravity.4

### Experimental pre-release · 2027-01-02

- **Critical Remote PWA bootstrap fix**: Remove a stray closing parenthesis in `remote/src/ui/shortcut-tools.js` line 69 that caused a `SyntaxError` in built `ui.js` and left Remote stuck on `Opening saved information…`. Verified in WebKit6 with zero JS console errors and full transition to `Dashboard`.
- **Keyboard legacy name migration**: Apply the existing idempotent `manager_controllers.normalize_legacy_binding_name` helper in `manager_keyboard.get_hotkeys()` so legacy `Switch to Plasma` defaults on Desktop Mode actions display as `Switch to Desktop Mode` while preserving custom user names and IDs.
- **Automations & Scheduled Actions card layout**: Restructure `.sequence-row` into `.sequence-row-head` (`Toggle | Name & description | Preview / Edit / Delete`) and full-width `.sequence-row-body` (`Automation details`, results, `Recent runs`), so body disclosures use the full card width.
- **Editor `Enabled` toggle**: Show the `Enabled` switch when creating a new Automation or Scheduled Action, omit it when editing an existing one, and preserve existing `enabled` state in `automation_config.checked()` when omitted so concurrent card toggles are never overwritten.
- **Refresh placement & Scheduled Actions editor**: Move `Refresh` from the `.subtabs` row into each operational toolbar (hidden while editing). Give **Scheduled Actions** the same `.rule-section` card layout used by **Automations**.
- **Shortcuts & Guide icon**: Restore compact green `Enabled` / gray `Disabled` text in closed shortcut headers across Manager and Remote, constrain `Hold Time (ms)` label/input proportions, compact PDF toolbar buttons, replace Manager's contextual `Guide` text button with the exact open-book SVG icon from the sidebar/Remote, replace sequence step `Remove` with a trash icon, and align multiline `.step-detail > summary` chevrons to the first line.

## 1.6.7-experimental.3-antigravity.3

### Experimental pre-release · 2027-01-02

- **App Launcher — remove Enable/Disable**: Completely remove Enable/Disable from **App Launcher** in both Manager and Remote UI (no toggle or checkbox). Saved apps remain directly launchable when available while preserving the `Unavailable` state, and existing saved `launch` entries are normalized to `enabled: True` in `automation_config.py` / `automation.py`. Enable/Disable toggles remain in **Routines**, **Scheduled Actions**, **Automations**, and **Shortcuts**.
- **Responsive fixes**: Constrain native `Date` and `Time` inputs (`-webkit-appearance: none; max-width: 100%; min-width: 0`) so Scheduled Actions never overflow horizontally on iOS WebKit; remove the artificial `45dvh` height cap on full-page App Launcher lists; keep Quick Control App Launcher `Saved` and `All Applications` rows at the same compact single-line height; stack `Name` and `Action` vertically on smartphones in Remote Shortcuts.
- **Universal dropdown dividers**: Extend subtle hairline dividers (`.bcm-combo-option + .bcm-combo-option`) to all custom selectors across Manager and Remote without inflating row height.
- **Progress bars & sliders**: Fix black endcap artifacts on `<progress>` bars globally (Steam Status + Dashboard CPU/GPU/RAM/VRAM metrics) with clean rounded purple tracks/fills, and align all `input[type=range]` sliders to BC Remote's purple accent (`var(--accent)`).
- **Button & editor polish**: Simplify verbose buttons to existing icons (`Close` → `×`, `Refresh` → sync, `Edit Layout` / `Edit Quick Access` → pencil, Remote Shortcut `Delete` → trash, `Download PDF` → download icon + `PDF`), add `role="switch"` to `Enabled` in sequence and Remote shortcut editors while keeping labels where helpful, and compact `Execution details` inside `Sequence Preview` using `.step-detail`.

## 1.6.7-experimental.3-antigravity.2

### Experimental pre-release · 2027-01-02

- **PWA update chain fix**: Align experimental subtag ranking (`mic-test` < `antigravity`) in `remote/public/sw.js` (`compareRelease`) and `remote/public/app-update.js` (`accepts`) with `sources/release_manager.py`, and handle unranked legacy `bcm-update-version` queries so already-open `mic-test.2` tabs reload seamlessly into `antigravity.2` without clearing data or re-pairing.
- **SVG icon rendering fix**: Fix `compact()` in `remote/public/companion.js` to mount DOM `Node` glyphs via `replaceChildren()` instead of coercing `SVGSVGElement` objects to `[object SVGSVGElement]`.
- **App Launcher layout restored**: Restore readable card widths (`minmax(8rem, 1fr)`) with compact icon-only controls while keeping **Recent runs** removed from App Launcher UI and preserving the **Quick Control App Launcher** star button.
- **Reuse System Settings toggle**: Remove the custom `.bcm-switch` / `.bcm-switch-wrap` styles and promote the existing System Settings `input[type=checkbox][role=switch]` component (`2.4rem × 1.35rem`, green active / gray inactive) to shared styles, reused across Automations, Routines, Scheduled Actions, Startup & Wake, Controller Mappings, and Keyboard Shortcuts.
- **Startup & Wake toolbar**: Move `Manage All Automations` inside the unified `.wake-toolbar` alongside `Add automation`, `Game Mode Switch`, and `Refresh`.
- **Remote Connections & Guides**: Keep the 3 connection cards horizontal with `#remoteAdvanced .grid2` using a spacious 2-column desktop grid (1 column narrow), and widen `.guide-body` editorial content to `min(100%, 74rem)`.
- **Steam Status**: Fix `Pause all` vs `Resume all` when all queued downloads are paused, and remove redundant custom `.steam-compact-btn` CSS.
- **Shortcuts**: Replace `Enabled` checkboxes with the shared System Settings toggle, hide redundant `Enabled` badges on Keyboard shortcuts when enabled, and compact Delete/Remove buttons with the existing trash SVG icon.

## 1.6.7-experimental.3-antigravity.1

### Experimental pre-release · 2027-01-02

- **Remote header**: Replace the text `Guide` button with the exact open-book icon from Manager and fix `.masthead` / `.brand` responsive sizing so the Remote Microphone indicator fits comfortably on iPhone portrait screens with zero horizontal overflow across all mic states.
- **Edit Function Bar**: Split **Expandable group** options into a bold group title and muted description with subtle row dividers inside the open menu, show only the short group name (e.g. `Quick Controls`) when closed, and fix modal/row sizing so **Add Group** stays visible with no horizontal modal scroll.
- **Horizontal overflow prevention**: Enforce `min-width: 0; max-width: 100%` on shared flex/grid containers, selectors, and dialogs across Manager and Remote while preserving intentional horizontal scrolls (subtabs, guide tables, Function Bar items, Move View).
- **Unified disclosure chevrons**: Convert disclosure `summary::before` indicators from absolute positioning to dedicated flex-flow markers in shared styles so chevrons stay aligned and never overlap titles or multiline text across Manager and Remote.
- **Compact icon buttons & toggles**: Add shared vector icons (`close`, `edit`, `trash`, `download`, `pause`, `copy`, `guide`, `star`, `star-filled`), replace Enable/Disable text buttons with compact green/gray accessible toggle switches while keeping `Blocked`/`Unavailable`/`Error` distinct, and compact **Steam Status** controls (`Pause`, `Resume`, `Pause all`, `Resume all`, `Open Steam`).
- **App Launcher**: Remove **Recent runs** from the App Launcher UI only (preserving backend history/logs and Recent runs in Routines, Schedules, and Automations) and add a save/unsave star button directly in the **Quick Control App Launcher**.
- **Manager layouts**: Keep **Remote Connections** cards side by side when opening `Certificate & DNS setup` or `Advanced settings` (moved into a full-width panel below the grid), make **Dashboard** card heights independent (`align-items: start`), unify **Guides** editorial width (`96ch`) while hiding the redundant desktop `Guide index` toggle, and compact the **Startup & Wake** toolbar.
- **Version ordering**: Explicitly rank experimental subtags (`mic-test` < `antigravity`) so `1.6.7-experimental.3-antigravity.1` sorts cleanly after `1.6.7-experimental.3-mic-test.2` and before `1.6.7-experimental.4`.

## 1.6.7-experimental.3-mic-test.2

### Experimental pre-release · 2027-01-02

- Automatically select **BC Remote Mic** as the PC's default input when Remote Microphone starts (reusing Bazzite Companion's existing `select_microphone` backend with bounded retries and verification) and restore the previous input on stop only if it is still available and the user has not switched manually.
- Fix intermittent dual audio output when stopping Remote Microphone during streaming by strictly removing all default output-sink reads/writes from `VirtualMicSession`.
- Rename the exposed PipeWire microphone description from `Bazzite Companion Remote Microphone` to **BC Remote Mic** while keeping the internal node name (`bcm_remote_mic`) stable.
- Add automatic client-side capture recovery on `devicechange`, track `ended`/`mute`, `AudioContext` interruption, `audioSession` state changes and callback stall watchdog (silent audio never triggers recovery) to recover after AirPods/Bluetooth disconnection without restarting the session or streaming.
- Replace the overlapping global banner with a compact interactive microphone indicator and popover inside the main BC Remote header (hidden automatically during fullscreen streaming).
- Refine the **Remote Microphone** Quick Control dialog with a compact `×` close button, semantic statuses (`Microphone inactive`, `Connecting…`, `Microphone active`, `Muted`, `Reconnecting…`, `Microphone unavailable`), contextual controls and a shorter automatic-routing note.

## 1.6.7-experimental.3-mic-test.1

### Experimental pre-release · 2027-01-02

- Add shared **Remote Microphone** backend (`sources/remote_mic.py`) using authenticated WebSocket (`bcm-remote-mic-v1`), Opus decoding via `libopus.so.0` (with PCM16 fallback) and a non-virtual PipeWire `pw-loopback` source (`Bazzite Companion Remote Microphone`) visible directly in KDE Plasma without changing default audio devices.
- Add the sensitive `remote-mic` paired-device permission in Manager (existing devices keep their current permissions unchanged).
- Add **Remote Microphone** as a standalone Quick Control and Quick Access entry with Start/Stop, Mute/Unmute, compact live level bar, automatic OS microphone selection and a global active banner across Remote pages.
- Integrate the same shared microphone session into the Streaming Quick Menu and configurable Function Bar (`mic`) with automatic teardown only when started exclusively for the stream.

## 1.6.7-experimental.3

### Experimental pre-release · 2027-01-02

- Use consistent expandable headings and compact, separate cards for saved apps, sequences, Steam games, devices and transfers in Manager and Remote.
- Keep Recent runs below the application name and controls. Show action targets, technical labels and results separately. Compact the automation toolbar and filter on phones.
- Let Desktop & Appearance fill the window. Open Profile Audio Output on entry and respect a manual collapse during profile updates.
- Improve long labels, reading width, preview focus, preset scrolling and Power Timer presentation in Quick Controls.

## 1.6.7-experimental.2

### Experimental pre-release · 2027-01-02

- Send confirmed Quit Game requests through Quit active game in Manager and Remote. Open Steam Controls from both floating menus and the Quick Controls group.
- Share compact scrolling navigation pills, themed focus and lighter nested backdrops. Keep Dashboard controls mounted through missing samples and distinguish Steam overall progress from transfer bytes.
- Add Steam Downloads to desktop and browser notifications. Combine final game and queue completion and report identified license prompts.
- Group editable Automation Presets by purpose and keep existing saved rules. Power Off After Downloads remains unavailable pending safety checks.

## 1.6.7-experimental.1

### Experimental pre-release · 2027-01-01

- Rebuild Cancel Installation from native Steam download evidence. Protect updates, identify pending license prompts and label destinations by Steam library.
- Share the Quit active game command, refresh after verified exit and keep errors below responsive game rows.
- Combine game and download information in Steam Status. Keep Remote panel preferences and choose Manager dashboard panels in Desktop Settings.
- Ignore absent disabled outputs in Standard profiles. Retain explicit device wake exclusions and distinguish saved settings from hardware state.
- Anchor Floating Controls menus to the visible streaming area. Find live keyboard, clipboard and mute commands under Floating Controls.
- Keep download-triggered power actions blocked pending hardware acceptance.

## 1.6.7-experimental

### Experimental pre-release · 2027-01-01

- Include Steam Integration with the optional BC Decky plugin alongside Controller Mappings. Use native SteamClient events for library and download state.
- Start consecutive installations without restarting Steam. Recognize completed installation dialogs, pauses and queue changes. Confirm a fresh Steam library choice for each game.
- Launch Steam from Actions or the Steam page. Browse owned and shared games with vertical covers and follow download progress in Manager and Remote.
- Preselect all available permissions for new pairings. Review grants before creating a code. Existing devices keep their permissions and Local HTTP retains its sensitive-access warning.
- Add download events, conditions, queue actions and editable presets. Grant Remote viewing, download control, installation and removal individually.
- Keep automatic power actions after downloads unavailable. Live acceptance of the packaged plugin in both sessions and on a paired device remains pending.
- Select a Power Timer duration and press Start. Manager and Remote share the countdown. Automatic cancellation respects timer ownership.
- Search grouped actions and shortcuts without changing the selection. Keep saved aliases and custom names when switching to Desktop Mode.
- Keep Close visible while scrolling through Sequence Preview. Confirm deletion of saved items and clear Unsaved changes when edits are reversed.
- Improve touch menus, device status badges and Startup and Wake delay descriptions. Group Remote pages with separators and place Steam after File Transfer.

## 1.6.6-experimental

### Experimental pre-release · 2027-01-01

- Surface systemd switch rejections, retry busy sessions and check Steam readiness separately. Observe startup devices for ten seconds and confirm Screen Lock through logind.
- Create editable automation presets, including the Devices & Wake Game Mode switch. Search events, conditions and shortcut actions. Check audio defaults separately from availability.
- Add explicit mute and unmute commands, volume steps, notifications and desktop opening requests. Opening PC paths from Remote requires a separate HTTPS grant.
- Set Power Timer for 1–1440 minutes and use it in sequences. Automatic starts preserve an existing timer.
- Keep cached automation, routine and schedule drafts on paired Remote devices for synchronization. Live commands require a connection.
- Browse installed Steam titles and reported download phases with a separate Remote viewing permission. Manifest data can lag. Queue control and automatic power actions after downloads are unavailable.
- Hardware acceptance remains pending for startup, resume, session switches, live Steam operations and notification delivery.

## 1.6.5-experimental.7

### Experimental pre-release · 2026-12-31

- Create Standard display profiles in Remote from a fresh KDE capture or start manually, including offline.
- Confirm the profile name before replacing its layout. Keep the description, audio settings and references in shortcuts, routines and saved actions.
- Try a new or edited layout on the PC without saving or syncing the draft. Save or discard changes separately. Update the PC and Remote together to try unsaved layouts.

## 1.6.5-experimental.6

### Experimental pre-release · 2026-12-31

- Create a Standard display profile in Manager from the current KDE layout or start with an empty layout.
- Confirm the selected profile name before replacing its layout. Keep its description, audio settings, shortcuts, saved actions and automation references. Cancelling or failing to detect a layout leaves the profile intact.
- Review changes before saving or discarding them. Use Apply This Layout to try a new or edited layout without saving any profiles. Only Save Profiles makes the edits permanent.
- Preview saved and unsaved sequences in Manager and Remote. Inspect conditions, alternate branches, timing, failure policies, retries and nested routines without executing them.
- Bind Quit Game to verified Steam process instances or a unique App Launcher game service and wait for exit.
- Let a confirmed different audio default select Else after reconnection checks. Keep idle rules editable while the provider is offline.
- Report streaming blocks in Recent runs and return specific validation messages to paired devices. Preserve optional failures in saved actions.
- Allow matching preparation-free Wake switches to proceed on early evidence. Keep the full device observation window and coordinate potentially conflicting requests.
- Separate automation configuration, execution and wake coordination. Share sequence guidance across clients and compress the source icon losslessly.

## 1.6.5-experimental.4

### Experimental pre-release · 2026-12-31

- Resolve Bluetooth playback by card and port as PipeWire rebuilds its outputs. Keep the negotiated codec or activate an available profile for the requested port. Recheck the default and route before moving playback.
- Give Automatic output selection on Desktop Mode entry up to ten seconds for audio recovery. Recent runs reports missing routes, profiles and pending sinks. A device that never returns to PipeWire may still need reconnection.
- Keep the latest five runs per automation across Manager and Remote, including failures and skips. The first read trims older local history permanently and preserves the retained diagnostics.
- Also includes the local experimental revisions since the previous public build, with Else branches, per-action failure and retry controls, earlier positive Wake responses and deferred HDMI selection.

## 1.6.5-experimental.3

### Experimental pre-release · 2026-12-31

- Add optional Else actions for confirmed false conditions in Manager and Remote. Preserve both branches and per-action settings in backups.
- Add Automatic, Off and Custom retries to verified device selectors. Report recovered attempts, deferred work, branch and timings in Recent runs.
- Start eligible Wake rules on confirmed evidence and defer compatible retries until a dependency completes. Keep six seconds for slow reconnects and absence checks.
- Hide redundant system output aliases and clarify selections that only set the default device.

## 1.6.5-experimental.2

### Experimental pre-release · 2026-12-31

- Show system output names alongside the active audio port in Select Audio. Allow selecting a live system output even when its driver reports no usable port.
- Hide unused card ports in automation choices while preserving saved targets. A system output cannot replace a requested physical port.

## 1.6.5-experimental.1

### Experimental pre-release · 2026-12-31

- Keep inactive audio ports identifiable across profile changes. Verify the selected default and port before reporting success.
- Choose Required or Continue on failure per action in Manager and Remote. Backups preserve the policy and Recent runs reports partial completion. Retry unavailable optional audio immediately after a successful adjacent session switch.
- Use the Apps & Automation Quick Access icon in the Remote menu.

## 1.6.5-experimental

### Experimental pre-release · 2026-12-31

- Open Apps & Automation directly in Remote. Existing launcher pins and the App Launcher quick control remain available. Dashboard links to pairing when no PCs are saved.
- Change all nine applicable permissions after pairing. Review and recover entries with a missing Remote grant, then enable them separately.
- Hide devices without deleting their classification or rules. Backups preserve device preferences without granting hardware wake.
- Include routable virtual sound devices, keep reviewed selectors available offline and distinguish display connection from Desktop activation.
- Use Quit Active Game from Currently Playing. Save first, as this can force termination.
- Improve resume evidence for Steam Controller receiver slots. Physical wake, HDMI standby, streaming audio and Game Mode still need testing on the target hardware.

Earlier Managers require a numbered experimental suffix. Download and run this PYZ directly to upgrade. Keep your configuration and refresh Remote after updating the PC.

## 1.6.4-experimental.4

### Experimental pre-release · 2026-12-30

- Let Copy to Device follow clipboard ownership changes through temporary clears, non-text selections and Klipper restoration. Use XFixes selection events when available to recognize repeated text.
- Group events and conditions with distinct headings in Manager and Remote. Show selected devices, subgroup logic, action order and execution settings in the shared automation editor.
- Clarify when Startup & Wake checks the session mode. Existing rules keep their original evaluation order.

Hardware acceptance is pending.

## 1.6.4-experimental.3

### Experimental pre-release · 2026-12-30

- Allow repeated clipboard reads during live typing in web fields on Plasma. The temporary selection stays sensitive so Klipper can skip typed fragments and restore the previous item.
- Give late clipboard requests a short grace period without delaying the next keystroke when reads finish during Ctrl+V.
- Keep the streaming keyboard open on iOS when reopening it quickly from the Quick Menu.
- Restore Safe Area and custom video margins when the streaming connection dialog closes.

## 1.6.4-experimental.2

### Experimental pre-release · 2026-12-30

Full hardware acceptance is pending.

- Resolve reviewed audio and display targets at their own steps. Keep offline references editable and show availability warnings in Check sequence.
- Continue after an optional routine's conditions fail to match. Record separate outcomes and coordinate successful Startup & Wake preparations before one session switch.
- Group events in Manager and Remote. Distinguish device transitions from startup and wake detection and show blocked Remote delegations.
- Use Plasma Wayland idle notifications and detect exported Flatpak application instances.
- Clarify physical and virtual streaming layouts, mask network addresses in Support Bundles and bound Remote connection reuse for successful GET requests.
- Remove unused local handlers and redundant device and installation helpers.

## 1.6.4-experimental.1

### Experimental pre-release · 2026-12-30

Full hardware acceptance is pending.

- Include the post-1.6.3-experimental.5 Currently Playing fix for Desktop and Game Mode. Request a normal close from a verified game window with Quit Game.
- Combine optional Match All and Match Any conditions in shared sequences. Check live state after delays and distinguish skipped runs from failures.
- Watch display connections, verified layouts, identifiable applications, idle and lock state, network, power, batteries and Remote subscriptions. Keep Startup & Wake on the existing boot and resume detection path.
- Retain device names and use stable display identity across sessions. Keep preview and information commands in manual Actions.
- Compact Remote automation details and Quick Control launchers, and sort game and application choices naturally.

## 1.6.3-experimental.5

### Experimental release · 2026-12-30

- Share Startup & Wake rules with Automations. Check sequences before running them, reuse routines and review scheduled runs from either interface.
- Search actions and open Devices & Wake from Quick Panel. Keep keyboard and display drafts separate and restore saved profile references and activation states.
- Improve remembered controller identity, HDMI-CEC discovery, shortcut validation and Decky picker navigation.
- Protect Remote permissions, file cleanup and recovery during stream replacement. Release stuck input and handle concurrent clipboard changes.
- Reduce repeated device and status checks. Separate hardware probes, transports, layout planning and dependency tracking, remove obsolete code and refresh the offline guides.

## 1.6.3-experimental.4

### Experimental release · 2026-12-29

- Edit ordered action sequences in shared automations, schedules and After Wake rules. Configure Game Mode switching with an editable preset.
- Restore saved activation states and Standard and Streaming display profiles. Discard unsaved display edits when leaving the page.
- Separate desktop display selection from the next Gamescope output and improve Remote controls.

## 1.6.3-experimental.3

### Experimental release · 2026-12-29

- Publish the 1.6.3 fixes with the corrected CI checkout check. Application behavior is unchanged from the local experimental.2 build.
- Save and restore Game Mode display preferences from earlier single-connector files. Keep ordered action favorites when restoring settings.
- Enable Bluetooth controller wake individually and select the Steam Controller instead of its receiver for automatic Game Mode switching.
- Recognize tracked Gamescope games across remapped paths. Simplify guided pairing, align File Transfer icons and improve the Streaming Profiles selector.
- Distinguish Refresh from Update, verify installed components and clarify removal previews and optional dependency cleanup.

## 1.6.3-experimental.2

### Experimental release · 2026-12-29

- Read earlier single-connector Game Mode settings when saving or restoring a backup. Keep unrelated environment entries protected.
- Isolate dormant Bluetooth controller grants when enabling adapter wake for one controller. Keep receivers out of Allowed Controllers.
- Recognize tracked Gamescope games across remapped runtime paths and Steam shortcuts without desktop entries.
- Simplify guided pairing, reuse the File Transfer icon and center the Streaming Profile base layout selection.
- Distinguish Refresh from Update, identify bundled and saved controller counts and verify installed files and service restarts.
- Group removal previews by effect and list shared Sunshine permission launchers once.


## 1.6.3-experimental.1

### Experimental release · 2026-12-28

- Detect a running Sleep Timer even if its settings file is missing. Keep cancellation and cleanup available without showing details from a failed replacement.
- Retry restoring the KDE cursor on an explicit request or session close after a temporary KWin outage.
- Preserve edited Bash startup entries during removal. Use the same rollback code for controller imports and configuration changes.
- Retire the two-shortcut keyboard format and the legacy development channel migration. Use the regular channel switch for compatible installations.
- Keep the virtual controller attached while editing its layout. Clear download progress when a transfer ends. Explain when another Remote action is running and distinguish configuration conflicts.
- Use the selected theme after Manager closes and link the display profile description to its label.
- Match wake rules against the session before suspend and finish them before requesting Game Mode. Recheck the Gamescope unit when restarting Steam. Distinguish launch requests from completed actions.
- Redact credentials for every DNS provider in Support Bundles. Confirm sensitive permissions added to Local HTTP devices. Remove the managed Game Mode output override during Complete Cleanup.
- Share profile exchange across Remote settings and shortcuts. Protect display references and roll back failed alias changes. Include Quick Panel and the Game Mode connector in PC backups. Allow 100 characters for controller names and 300 for display descriptions.
- Edit Hold Time for keyboard shortcuts on the PC or in Remote. Keep the last valid shortcuts while running and save controller synchronization even with Remote disabled.
- Keep Sleep Timer cancellation available when service status is uncertain. Pause the countdown during suspend and stop the timer before disabling Power or removing BC. Move eligible playback streams when cycling audio outputs.

## 1.6.2-experimental.1

### Experimental release · 2026-12-28

- Keep Remote dark on the viewing device from startup through Mini Player, navigation, reconnections, session switches and display restoration. Restore the selected theme on exit. Improve contrast for connection logs, notifications and the top safe area.
- Resume a suspended stream after reopening Remote. Authorized devices share the remaining time and can restore the displays. Only the original viewer can resume.
- Reconnect in both directions between Desktop Mode and Game Mode with separate saved quality settings. Wait for capture shutdown, stable destination checks and desktop display recovery. Retry temporary startup failures.
- Wait two seconds for a stable direction before rotating an Automatic Virtual Display. Resume playback as soon as video is ready. Keep keyboard and panel space separate from Match Device, preview orientation and preserve fixed dimensions.
- Use live outputs for Keep Current Layout and handle mirrored displays without a reported automatic VRR policy. Preserve the original recovery snapshot through layout changes.
- Add distinct Start Streaming and File Transfer Menu shortcuts. Send files from Quick Controls or Floating Controls to the PC receive folder and track transfer activity.
- Group Floating Controls settings, place Reset View beside Move View and open Actions on favorites with search across available actions. Keep idle controls hidden on refresh and dismiss Quick Menu when toggling Gamepad.
- Limit Currently Playing to running games. Improve detection of App Launcher and non-Steam games and find artwork in nested Steam caches with a controller fallback.

## 1.6.1-experimental.2

### Experimental release · 2026-12-28

- Add optional App Launcher, Favorite Actions and Select Audio controls alongside Gamepad. Keep the virtual controller attached across menus and signal when to release for Keyboard.
- Keep the viewer dark, give backgrounded streams a limited reconnection window and guard document zoom independently of Move View.
- Improve Steam and App Launcher detection, focus Search on request and show results for supported read-only actions.
- Refresh Sleep Timer from the PC, show its deadline across Remote and update the guides, keyboard symbol and Android launcher artwork.

## 1.6.0-experimental.1

### Experimental release · 2026-12-28

- Filter device connections and After Wake reconnections by device type and persistent source in Manager and Remote. Existing controller and audio rules retain their scope.
- Match peripheral icons to their classifications, separate component cards and group startup preferences. Remote features starts expanded.
- Show hardware wake permissions in Remote and identify changes that require local authorization before submitting them.
- Refresh release information on startup and when reopening a stale tray window. Keep published Experimental and Stable results separate.

## 1.5.3-experimental.33

### Local experimental release · 2026-12-27

- Fix Remote wake requests and keyboard holds. Show one connection and session indicator and shorten streaming settings.
- Compact device cards, align Quick Panel controls and arrange apps, editors and desktop settings responsively.
- Check GitHub once per enabled startup. Preview and confirm compatible channel changes in Manager & Updates.

## 1.5.3-experimental.32

### Local experimental release · 2026-12-27

- Share icons and local application thumbnails across Manager, Remote and both launchers. Compact Settings, SSH commands and device controls.
- Choose whether Manager checks the current release channel on startup. Keep manual checks and file verification separate.
- Choose Suspend or Shut down in Run Actions and show the actual timer action across clients. Refresh connected displays from Actions.

## 1.5.3-experimental.31

### Local experimental release · 2026-12-27

- Keep keyboard focus inside controls, separate device cards and compact File Transfer, Settings and Quick Panel buttons. Warn about Linux TTY and KDE shortcuts beside Keybind.
- Open Select Display from Display Actions. Distinguish Remote icons and start the gamepad editor with tools folded.
- Align Function Bar buttons, cover connection progress until video is ready and position the hidden Mini Player independently.

## 1.5.3-experimental.30

### Local experimental release · 2026-12-27

- Share saved apps and readable action names across Manager, Remote and Quick Panel. Filter Saved or All Applications and launch from compact lists.
- Move the hidden Mini Player, edit controls over the gamepad surface and preview Function Bar keys with the live spacing.
- Use themed confirmations, open relevant device and diagnostic groups and refresh display status on entry. Separate streaming diagnostics from connection errors.

## 1.5.3-experimental.29

### Local experimental release · 2026-12-27

- App Launcher accepts desktop and Steam launch requests while the streaming bridge is active. Pending recovery still blocks launch after capture stops. Search saved and installed apps together and check launch status.
- Quick Access opens a launch-only picker. Select Audio combines playback and microphone choices and replaces the separate Microphone pin. Select Display distinguishes desktop switching from the next Game Mode default.
- Remote keeps notices dismissible, protects overlay interactions and uses clearer Function Bar groups and display estimates. The Mini Player follows the video shape and can be hidden without ending the session.
- Gamepad appearance controls are separate from layout editing. Selected controls stay visible at low opacity.

## 1.5.3-experimental.28

### Local experimental release · 2026-12-27

- Remote Streaming lets you drag the desktop past any edge in Move View, even at 100%. Lift a bottom field above the device keyboard, leave Move View and type without losing your position or zoom.
- Pan limits keep a piece of the picture reachable within the visible safe area. Reset View restores centered Fit. Physical Display and Virtual Display share the same local controls.

## 1.5.3-experimental.27

### Local experimental release · 2026-12-27

- Remote on the Apple Home Screen uses one video player during ordinary viewing. The second player receives the live track only while the in-app Mini Player is open. Expanding it releases the extra video output.
- Statistics now separate received, decoded and presented frames. Compare average and P95 frame intervals with media timestamps, buffer delay, decode time, freezes and drops. A dash marks unavailable measurements.
- The viewer skips pan and zoom recalculation for unrelated DOM updates. Stream quality, adaptive delivery for stationary scenes and capture settings are unchanged. Motion and latency on physical iPads still need verification.

## 1.5.3-experimental.26

### Local experimental release · 2026-12-27

- Manager gives Controllers the same header and focus indicator as other device categories. Wide windows show device cards side by side within an expanded category.
- Devices & Wake and Shortcuts now have separate guides. The Guide button opens the relevant section for hardware, controller mappings, keyboard shortcuts or PDF exports.
- The contents list fills the article width and keeps keyboard focus clear of nearby links.

## 1.5.3-experimental.25

### Local experimental release · 2026-12-26

- Manager and Remote reopen pages on their default sections. Explicit links still select their targets. User-opened panels scroll into view without focusing text fields.
- Streaming Profiles now use aligned controls, a responsive editor and proportional read-only previews. Operation feedback keeps failed edits available for correction.

## 1.5.3-experimental.24

### Local experimental release · 2026-12-26

- Streaming Settings reopen with the applied layout selected and all expandable panels closed. The pencil opens the selected layout without focusing the name field. Temporary edits retain their source profile.
- Save & Apply confirms the saved profile on the PC before applying it, including when automatic sync is off. Live application rejects stale saved layouts.

## 1.5.3-experimental.23

### Local experimental release · 2026-12-26

- **Fixed editor autofocus / automatic mobile keyboard:** Focused the non-editable `.sp-header` when opening the Streaming Profile editor instead of the profile name `<input>`, so mobile keyboards open only on explicit user interaction.
- **Eliminated involuntary background reconnections:** Prevented `Sessions.refresh()` from duplicating a `realign` already returned by `Sessions.update_layout()` (`realignFromLayout`), paused `resizeVirtual()` while a modal `<dialog>`, input focus or layout apply is active, stopped `draw()` from dispatching viewport events while settings or dialogs are open, and preserved local dropdown choices during active streaming instead of overwriting or persisting unapplied drafts.
- **Separated Display Settings and Streaming Profile controls:** Grouped the Display tab into two independent `.streaming-group` sections: **Display Settings** with the original **Apply and Restart** button (for Display Area, resolution, refresh rate and scale only) and **Streaming Profile** with **Apply Layout** (enabled only when a valid layout or same-ID profile-content change is pending, with persistent progress/error status). Removed the temporary unified `Apply`/`Reset` pair.
- **Unified editor live actions & visual polish:** Restored **Cancel**, **Apply temporarily**, and **Save & Apply** in the sticky responsive `.sp-footer` (with loading labels and clear error recovery), all sharing the single `applyLiveStreamingLayout()` → `POST /bcm/v1/streaming-layout` path. Tightened `.sp-map` and `.sp-map-compact` vertical height and improved portrait button layout.

## 1.5.3-experimental.22

### Local experimental release · 2026-12-26

- **Fixed live Streaming Profile API v1 calls:** Corrected Remote's live layout request to use the `streaming-layout` Remote API v1 route (`POST /bcm/v1/streaming-layout`) with a 45 s timeout and structured JSON body instead of the invalid `/api/streaming/layout` path that returned HTTP 404 (`"This endpoint needs a Manager with Remote API v1."`). Enabled specific `ValueError` message forwarding for `streaming-layout` in `remote_server.py`.
- **Smart hot-apply vs capture realignment:** Added `_needs_stream_realign()` in `sources/remote_layout.py` so live layout changes skip unnecessary stream restarts/reconnections whenever the virtual display origin, mode, scale, rotation and total logical/physical desktop bounds stay unchanged. Keeps `record['original']` untouched and rolls back on failure.
- **Simplified Streaming Profile editor:** Removed **Save & Apply** and moved editor buttons into a sticky responsive footer (`.sp-footer`, mobile portrait safe-area friendly) containing only **Cancel**, **Apply temporarily** (active Virtual Display stream only; does not overwrite saved profiles) and **Save** (saves without auto-applying).
- **Unified Display tab controls:** Replaced separate **Apply layout** and **Apply and Restart** buttons in **Remote Streaming → Display** with a single **Apply** and **Reset** pair, enabled only when display settings or layout changes are pending. **Reset** discards unapplied edits cleanly without affecting the original physical desktop; combined layout + settings changes apply in one flow without double realignment.

## 1.5.3-experimental.21

### Local experimental release · 2026-12-26

- **Streaming Profiles UI alignment:** Reorganized **Streaming Profiles** in both Manager and Remote to match **Standard Display Profiles** with a clearly separated **Base layout** creation section (**Current physical layout** or a Standard profile, paired with **New Profile**), saved profile cards showing primary, active physical screen and anchor summaries, visible **Edit**, **Duplicate** and **Delete** controls, and compact collapsible read-only **Layout preview** panels. Existing Safe Area dialog rules and layout editing controls are preserved.
- **Streaming Profiles default primary display:** New streaming profiles now inherit the primary display from the chosen **Base layout** instead of automatically making **Virtual Display** primary. If the original primary is disabled, mirrored or unavailable, the first active physical screen becomes primary; **Virtual Display** is used automatically only when no active physical display remains, and can always be selected explicitly. Existing saved profiles keep their explicit primary choices during editing, duplication and application.
- **DualSense / DualSense Edge Bluetooth audio output:** Refined Bluetooth audio to output-only (**Auto**, **3.5 mm Jack**, **Built-in Speaker**) and pinned `parec` to the managed DualSense monitor source (`node.dont-move`, `node.dont-reconnect`, `stream.dont-move`) so switching system output to PC speakers never routes speaker audio to the controller. Bluetooth microphone input is deferred until the kernel `hid-playstation` driver ignores `0x31` mic reports (`tag 0x02`).

## 1.5.3-experimental.20

### Local experimental release · 2026-12-26

- Prepare Streaming Profiles from the current desktop or a copy of a Standard profile in Manager and Remote. Drag the temporary screen to an edge and choose its primary status. Desktop actions continue to use Standard profiles.
- Remote remembers **Keep Current Layout**, **Turn Off** or **Custom Layout** per paired PC on each device. The previous checkbox migrates automatically. Open the compact display settings, area and layout previews independently.
- Custom Layout checks monitor identities, modes and anchor geometry on KDE Plasma Wayland. It waits for verified virtual video before switching physical screens and retains the original recovery snapshot through rotations. Real KWin, Sunshine and iOS acceptance remains pending.
- Includes the local Quick Panel, Select Audio and Select Display changes described below.

## 1.5.3-experimental.19

### Local rebuild · 2026-12-26

- **Quick Panel** opens App Launcher, Sleep Timer, Select Audio and Select Display in matching windows. Close or press Esc to return without shifting the dashboard.
- **Manager layout** groups the device selectors, Sleep Timer and registered commands alongside the action form on wide screens. Quick Panel uses evenly spaced shortcuts and shows available CPU, GPU, memory and storage percentages. File Transfer stays hidden when removed from Quick Access.
- **Select Audio** replaces Audio Output in Remote Quick Access. Manager and Remote show current playback and recording devices in one window. Choose either or both and leave the other on **Keep unchanged**. Existing shortcuts still work.
- **Select Display** in Manager activates one physical screen on Desktop or saves the default for the next Game Mode start. Saved display profiles remain separate.
- **Run Actions and Quick Panel** in Manager offer both selectors. Pin either under **Edit → Quick Access**. In routines, scheduled actions and automations, choose devices when saving the step. An unavailable or ambiguous target stops the sequence.
- **DualSense and DualSense Edge Bluetooth audio** settings in Manager and Remote let you choose the speaker or headphone jack, use the built-in or headset microphone and sync the physical mute button and LED. Verification on physical controllers is still pending.

### Published changes

- **Virtual Gamepad Relative Touch Origin & analog stick response:** Anchor the relative `(0, 0)` origin at the `pointerdown` coordinates in both `touchPad()` and `calibrate()` so touching anywhere inside a stick area (even near the rim) emits strictly `(0, 0)`, snaps the visual knob to the clamped touch origin inside the ring, computes `pointermove` purely from relative CSS-pixel deltas without leash drift, and immediately zeros output and resets the knob to resting center on release (`pointerup` / `pointercancel` / `lostpointercapture` / `touchend` / `touchcancel`). Soften progressive curve exponents to `1.25` (Game Mode) and `1.35` (Desktop Mode) with true Scaled Radial Deadzone (`0%` starts immediately), explicitly set `absfuzz = 0` and `absflat = 0` in `VirtualPad.descriptor()` (`sources/remote_input.py`), and preserve exact sub-pixel remainders in `#remote-touchpad` (`motionX -= dx; motionY -= dy;`).
- **Function Bar `Input` group icon:** Replace the duplicate controller icon on the `Input` command group with the distinct `pointer` cursor icon (inheriting active theme tokens via `stroke="currentColor"`), keeping the controller icon exclusively for **Virtual Gamepad**.

## 1.5.3-experimental.18

- **Function Bar icons & Shortcuts popover:** Use a distinct `keycap` icon for the **Keyboard** command group (reserving the full keyboard icon for the virtual keyboard toggle), a `command` (`⌘`) icon for the **Shortcuts** group, keep the four-corners `fullscreen` icon for **View**, and replace the clipboard-like `Ctrl+Shift+Esc` (`task-manager`) icon with an `activity` pulse icon. Fix the duplicated `Alt+F4Alt+F4` label in the **Shortcuts** popover so iconless list items render only their label.
- **Virtual Pad analog stick tuning:** Synchronize **Remote Input** and **Streaming Overlay** through the shared `touchPad()` component and align `padContextMode()` for `wayland`, `x11`, and `desktop` sessions. Lower the central dead zone to `4%` with an explicit Scaled Radial Deadzone remapping `[deadzone, 1.0]` smoothly onto `[0.0, 1.0]`, soften progressive response exponents (`1.35` Game Mode, `1.48` Desktop Mode), and keep zero-inertia release (`pointerup` / `touchend` / `touchcancel`) including in calibration.
- **Default shortcuts parity & Audio Cycle hold time:** Increase default **Cycle audio output** (`AudioCycle`) hold time from `180` ms to `500` ms across Steam, DualSense, DualShock 4, Xbox, and portable defaults. Align default keyboard shortcuts (`hotkeys.json`, `HOTKEY_DEFAULT`, `DEFAULT_BINDINGS`) with all 9 non-clipboard controller system and utility shortcuts (`AudioCycle`, `SteamQuitGame`, `SteamRefresh`, `SteamRestart`, `GamescopeRestart`, `PlasmaDesktop`, `PowerSuspend`, `PowerReboot`, `PowerOff`).

## 1.5.3-experimental.17

- **iOS & streaming visual reliability:** Keep `html`, `body`, the streaming stage, iframe, and `<video>` synchronized to the active theme background (`--bg`) across connecting, reconnecting, and app resume (including early bootstrap styling in `stream.html`), eliminating white flashes on iOS Safari/PWA. Automatically hide interactive overlays (**Virtual Gamepad** and **Function Bar**) while connecting or reconnecting while keeping the floating menu toggle accessible for Settings/Disconnect, and pad the connection modal above the status toast. Replace the native `Section` dropdown in **Streaming Settings** with horizontal scrollable pill tabs.
- **Virtual Gamepad cleanup & analog stick physics:** Remove the `Pointer` / `Pointer: On` button and hidden Pointer Mode toggle from both **Remote Input** and **Remote Streaming**, sharing one unified `touchPad()` mounting path and per-PC configuration. Calibrate a `10%` default central dead zone, replace the mixed stick curve and drifting touch leash with a fixed-center non-linear progressive curve (`2.2` in Game Mode, `2.65` transparently in Desktop Mode) with rigid circular radius clamping and immediate zero-inertia recentering on `pointerup` / `touchend` / `touchcancel`.
- **Function Bar expandable command groups:** Support both single commands and expandable command groups (**Functions (F1–F12)**, **Navigation**, **Clipboard**, **Shortcuts**, **Keyboard**, **Modifiers**, **View**, **Input**, **Streaming**) via theme-consistent anchored popovers with portrait/landscape clamping, `keepOpen` repeated taps for Navigation/Modifiers, and hold-to-lock/hold-to-repeat inside popovers. Update **Edit Function Bar** with distinct **Single command** and **Expandable group** pickers plus **Group** badges.
- **UX polish & layout consistency:** Hide the duplicate `System volume` slider in **Media Controls** when **Quick Access** and **Media Controls** sit side-by-side in a two-column Dashboard layout; adapt **Edit Quick Access** to a 2-column grid in landscape; replace the Remote `Tools` dropdown in **Apps & Automation** with horizontal pill tabs; resolve or filter unresolved Steam placeholder titles (`appid_XXXXXX`) via `installdir`/`shortcuts.vdf`; switch `.alias-fields` to 1 compact column on narrow portrait screens; mark already-added items disabled as `(Added)` in **Edit Quick Menu** and **Edit Function Bar**.
- **Remote Guide & documentation review:** Move **Virtual Pad** documentation strictly under **Remote Input** (updating `virtual-pad` guide routing and removing build-time injection into `Shortcuts`), remove all obsolete `Pointer` button references, and document the updated **Function Bar** groups and analog stick behavior across `documentation/remote_app.md`, `documentation/remote_streaming.md`, and `documentation/remote_input.md`.

## 1.5.3-experimental.16

- **Displays Layout preview reliability:** Fix the intermittent empty preview when re-entering Displays or switching tabs during async refreshes. Match `screens-profiles` in live updates, isolate transient `kscreen-doctor` detection failures from saved profiles, guard against invalid scale/dimensions, `0×0` SVG `viewBox`, and circular mirror references, add lightweight `console.debug` diagnostics, and show explicit fallback messages instead of a blank box.
- **Navigation and layout consistency:** Replace the `Tools` dropdown in Manager **Apps & Automation** with keyboard-accessible horizontal tabs (keeping the compact selector on mobile Remote). Move the **Paired devices** list above a collapsible **Pair Device** panel opened via **+ Pair New Device** in **Remote → Paired Devices**. Add a baseline-aware **Unsaved changes** badge and **Apply this layout** highlight in **Displays**, plus improved spacing in the bottom output toolbar.
- **UX polish and readability:** Make Dashboard **Recent file activity** collapsible and compact when empty, add a quick **Check for Updates** button in the Manager card, and rebalance summary card padding. Add **All**, **Connected only**, and **Wake enabled** filters in **Devices & Wake**. Extend smart search auto-expansion to additional SSH groups in **Actions → Aliases & SSH**. Allow **Reference & PDF** export checkboxes to wrap cleanly on narrow windows and increase vertical spacing in the **Manage Components** / **Repair components** modal.

## 1.5.3-experimental.15

- Keep Remote Streaming active while navigating with the Mini Player. Improve Picture-in-Picture recovery, session checks and cleanup of managed streaming, audio and displays.
- Preserve custom display settings when editing profiles. Match HDMI-CEC actions to the available hardware and tools, and distinguish discovery errors from missing devices.
- Collect controller reconnections for six seconds after Desktop Mode resumes, even when automatic Game Mode switching is off. Recheck the saving Remote device’s permissions and cancel pending steps on the next suspend.
- Fix Remote shortcuts, navigation drafts, Quick Panel preferences and offline guide links. Restore keyboard preferences if the maintenance terminal cannot open.
- Reduce repeated configuration monitoring work and improve connection cleanup and HTTP pairing checks.

**Testing notes** — Native mobile Picture-in-Picture, physical controller wake and HDMI-CEC still need device testing. Review older shared wake profiles before use. Avoid combining automatic Game Mode switching with a wake action that also changes sessions until coordination between the two is verified.

## 1.5.3-experimental.14

- **Touchscreen & Physical Mouse modes:** Restore all distinct Touchscreen (**Trackpad** first and default, **Direct Pointer**, **Point and Drag**, **Local Cursor**) and Physical Mouse & Trackpad (**Absolute Pointer**, **Relative Mouse**, **Local Cursor**) input modes while omitting redundant duplicates.
- **Gamepad pointer control overhaul (`#11`):** Add touch-down origin centering with a dynamic thumb leash and refined dual-zone progressive stick curve (`0.52·f² + 0.48·f`) so virtual sticks respond immediately on reversal without jump or overshoot; remove kernel `uinput` `absfuzz`/`absflat` hysteresis and skip periodic `loginctl` probes on Desktop Mode; add a zero-inertia **Gamepad Pointer Mode** (**Pointer** pill or hold **View** for 0.6 s, with `LB` 0.35× precision, `RB` 1.75× boost, `A`/`RT` click & drag, `B`/`LT` right-click, `X` middle-click and D-pad/dual-stick scrolling) across both Remote Streaming and standalone Virtual Pad, backed by a native `/dev/uinput` `VirtualPointer` relative mouse device.
- **Safari WebRTC PiP hardening & iOS PWA documentation:** Apply the `WebKit Bug 262479` `video.controls` presentation-controller initialization workaround for live `MediaStream` Picture-in-Picture on Safari, and document Picture-in-Picture, the draggable in-app Mini Player, and iOS/iPadOS Home Screen PWA WebKit limitations (`WebKit Bug 303885`) in the Remote streaming and embedded app guides.

## 1.5.3-experimental.13

- Align `tests/webkit_manager_smoke.py` with the renamed **Uncategorized** section summary under **Devices & Wake**.

## 1.5.3-experimental.12

- **Separate `Uncategorized` from `Other Devices`:** Keep unclassified non-controller peripherals in a collapsed **Uncategorized** section (`Automatic (Uncategorized)`) excluded from **Wake Settings** and **Wake Automations**, while making manually assigned **Other Device** its own **Other Devices** category eligible for both **Wake Settings** and **Wake Automations**.
- **Streamlined Remote Streaming Touchscreen options:** Place **Trackpad** (`mouseRelative`) first and default in the Touchscreen selector, followed by **Direct Pointer**, removing redundant legacy options from the dropdown while preserving saved preferences.
- **iOS Picture-in-Picture & Dynamic Island fix:** Remove `mediaSession.metadata`/`playbackState` so iOS Dynamic Island no longer shows audio-only `-10s`/`+10s` controls; prefer the live visible stream `<video>` (with video and audio tracks) first for Safari iOS WebRTC PiP, and fall back immediately to the draggable in-app Mini Player in iOS standalone Home Screen PWAs.

## 1.5.3-experimental.11

- **Manual peripheral categorization & clean Device Type labels:** Stop auto-categorizing non-controller peripherals by name in `wake_on_controller.categorize_device()` so only manual classification moves devices out of **Other Devices** (and unlocks them in **Wake Settings**); remove redundant `(Not a Controller)` suffixes from Manager and Remote **Device Type** menus and fix `Automatic (...)` hints.
- **Wake Automations & Apps & Automation polish:** Remove the duplicate **Manage all automations** button in Manager **Wake Settings**, make saved Wake Automations collapsible, replace the broken action search with a shared live-filtering `actionPicker()` in both **Wake Automations** and **Apps & Automation**, and generalize Wake Automation `When` triggers and target pickers from `controller` to `device` using categorized devices (`wake_device_sources()`).
- **Remote Streaming Trackpad default, PiP & draggable Mini Player:** Apply `applyViewerModes()` on iframe load, video metadata/playing, and watch ticks so **Trackpad** (`mouseRelative`) is consistently active by default on newly paired devices; handle Safari's asynchronous `webkitSetPresentationMode('picture-in-picture')` transition, register `mediaSession` playback metadata/state and mirror-first ordering for auto-PiP on swipe-home, and make the in-app Mini Player draggable with viewport clamping.

## 1.5.3-experimental.10

- Align `tests/webkit_manager_smoke.py` with the new **Wake from Sleep** behavior so manually classified non-controller peripherals (e.g. `Keyboard`) are verified to appear in **Wake from Sleep** while remaining excluded from controller battery listings.

## 1.5.3-experimental.9

- **Devices & Wake for all classified peripherals & clean After Wake layout:** Remove the remaining controller-only guard in `wake_on_controller.change_device()` and Manager/Remote wake filters so any device manually assigned a type (Mouse, Keyboard, Wireless Receiver, Audio Device, Controller, Other Device) appears in **Wake from Sleep** and can toggle hardware wake; move per-controller **Game Mode after Wake** switches cleanly under **Switch to Game Mode after Wake** (`#wakeAllowedControllersBox`) with proper spacing and a 3-column **Wake from Sleep** table.
- **Automations action picker cleanup:** Exclude duplicate SSH alias entries from the **Automations**, **Routines**, **Schedules**, and **Wake Automations** action dropdowns while preserving execution of any previously saved alias-based automations.
- **Remote UI polish & Export Configuration label:** Fix spacing and rounded dark dialog styling on **Download PDF Reference** checkboxes, add inner padding to **Apps & Automation** cards, and rename the **JSON…** button to **Export Configuration** (with **Export / Import Configuration** modal).
- **Cross-platform Picture-in-Picture & resource hygiene:** Invoke `webkitSetPresentationMode('picture-in-picture')` / `requestPictureInPicture()` synchronously inside the user tap gesture across Safari, Android Chrome, and Desktop browsers with seamless in-app mini-player fallback; guard the Quick Panel 15 s refresh timer strictly to `mode === 'mini'` so full-Manager and hidden tray states perform zero background polling.

## 1.5.3-experimental.8

- Compact **Shortcuts** import/export controls into a single-row **JSON…** + **Download PDF…** toolbar with modal dialogs (preserving `<main>` shortcut editor structure for automated WebKitGTK checks).

## 1.5.3-experimental.7

- **Manager & Remote performance:** Cache HDMI-CEC capability probing (`cec_quick_state()` with 30 s TTL and `/dev/cec*` fast path) and avoid repeated `component_state.json` reads in `remote_integrations.registry()`, eliminating multi-second stalls when opening **Shortcuts**, **Apps & Automation**, **Wake Automations**, and **Quick Panel**.
- **Remote Devices & Wake and Shortcuts export/PDF:** Fix missing query parsing in `GET /bcm/v1/devices-wake` (preventing non-JSON 500 responses and duplicate error banners), fix **Export JSON** / **Import JSON** section identifiers (`controllers` / `keyboard`), compact JSON/PDF tools into a collapsible **Import, Export & PDF** bar, and add a modal PDF section picker (Steam, Xbox, PlayStation, Nintendo, Keyboard, SSH) passing an array of sections so generated PDFs render all chosen shortcuts.
- **Streaming PiP, Expand header & unified Virtual Gamepad:** Restore `.streaming-immersive` when expanding from the in-app mini-player so the BC Remote header no longer clips the top of the stream; clear unsupported seek/pause `mediaSession` handlers (preventing audio-only `-10s`/`+10s` Dynamic Island controls on iOS) and trigger native Picture-in-Picture directly from the Picture-in-Picture button gesture with in-app mini-player fallback; remove the manual **Controller Mode / Pointer Mode** toggle from Virtual Gamepad and refine the unified dual-zone progressive stick curve (`dead: 7`, fine inner precision + full outer travel) across standalone and streaming.
- **Dedicated `Apps & Automation` sidebar page:** Move **Apps & Automation** out of **Actions** into its own sidebar page under **Automation** (`Actions`, `Apps & Automation`, `Shortcuts`).
- **Devices & Wake for all classified peripherals & UI cleanup:** Allow hardware wake (`Enable wake`) on any explicitly classified peripheral (Mouse, Keyboard, Wireless Receiver, Audio Device, Controller) across Manager and Remote while keeping **Game Mode after Wake** scoped to controllers; remove the duplicate `Allowed Controllers for Game Mode switch` box (eliminating duplicate toggles and border overlap), add a **Manage All Automations** link, and replace the broken `⚠` glyph in action lists with `(confirmation required)`.
- **Quick Panel customization & layout:** Add per-button **Quick Access** customization (including **Apps & Automation** and **Shortcuts**, saved in `quick-panel.json`), fix panel header links (`Quick Access` → **Customize**, `Controllers` → **Devices & Wake**, `Remote` → **Connections**), and fix bottom card clipping.

## 1.5.3-experimental.6

- **Streaming Picture-in-Picture & live mini player (`#25`):** Mount `#streaming-stage` in a persistent `#streaming-host` outside `#view` so navigating Remote or minimizing never detaches the stream iframe. Release `html.streaming-active` on minimize so the UI remains immediately usable, render a live 16:9 mini-player with **Expand** and **Close** controls, mirror live tracks onto top-level `#streaming-pip-video` with `mediaSession` (`enterpictureinpicture`) and `visibilitychange` PiP support, keep the viewing lease alive and lock Virtual Display resizes while minimized or in PiP.
- **Customizable Manager Quick Panel (`#29`):** Fix all Quick Panel API route mismatches, avoid duplicating full-Manager startup in `mode=mini`, and redesign Quick Panel as a customizable, reorderable, persistent dashboard (`quick-panel.json` via `/api/manager/quick-panel`) with **Edit Panels**, **Reset Default**, and automatic hiding for uninstalled components.
- **Remote Quick Controls (`#24`, `#27`), landscape action search (`#8`), and File Transfer icon (`#28`):** Allowlist `app-launcher` and `sleep-timer` in `quickAccess()`, wire the App Launcher picker and live Sleep Timer picker with optional Suspend/Shut down selector, replace the conflicting 3-column landscape search layout with `visualViewport`/`virtualKeyboard`-aware compact sizing, and give File Transfer a distinct document + bidirectional-arrows icon while keeping Clipboard unchanged.
- **Virtual gamepad analog pointer (`#11`):** Add a **Controller Mode / Pointer Mode** toggle in Virtual Pad driven by a framerate-independent `createAnalogPointerLoop` (`dead: 10`, `maxSpeed: 680`, `curve: 2.3`, instant stop and reversal), add `absfuzz`/`absflat` on `/dev/uinput` axes, and eliminate per-frame `busctl` stalls in `KdeCursorVisibility.hide()`.
- **Display profiles, replication, VRR & Remote save feedback (`#13`, `#15`):** Include `mirror` and `vrr` across `remote_sync.OUTPUT_FIELDS`, `remote_layout.profile_plan()`, `display_profiles.py` (`vrrpolicy` and live capture), Remote `validateConfig()` and `display-layout.js`. Align Manager **Profile tools** across the full width, and scroll Remote **Displays** to the top after saving a display profile with live synchronization and error feedback.
- **Game Mode Display & native Bazzite HDMI-CEC (`#17`–`#21`):** Split Manager **Displays** into dedicated **Display Profiles**, **Game Mode Display** and **HDMI-CEC** tabs with synchronized Remote panels (`/bcm/v1/gamemode-display`, `/bcm/v1/hdmi-cec`). Fix `connected_displays(game=True)` connector names, document Gamescope's lack of non-destructive live display switching (`#18`), integrate native Bazzite `CEC_MODE` (`native`/`dgpu`), `steamosctl` settings, device discovery and dynamic physical address probing, and register all six gated `Cec*` actions (`PowerOn`, `Standby`, `ActiveSource`, `VolumeUp`, `VolumeDown`, `Mute`).
- **Devices & Wake redesign, Remote parity & unified Automations (`#26`):** Consolidate Remote controller and keyboard bindings into a unified **Shortcuts** page (preserving `#controllers`/`#keyboard` deep links, inline JSON/PDF export, Virtual Pad removed from the page), add full Remote **Devices & Wake** parity (`/bcm/v1/devices-wake`, `/bcm/v1/device-action`) with 6 collapsible device categories and 7 **Device Type** options, rename `Automatic Profiles` to **Automations**, and share **Wake Automations** (5 triggers + Advanced Options) across Manager and Remote via callback injection.
- **KDE Plasma System Default theme (`#30`) & keyboard modifiers (`#6`):** Add `detect_system_color_scheme()` (XDG Portal, KDE impl portal, `gsettings`, `kdeglobals` luminance, GTK `settings.ini`) synced with GTK4 `Gtk.InterfaceColorScheme`, GTK3 popup dark preference and live D-Bus `SettingChanged` updates, and fix `.field` checkbox width overrides on keyboard shortcut modifiers.

## 1.5.3-experimental.5

- Fix `Set.prototype.filter` `TypeError` in Remote `displayEditor()` (`[...names].filter(...)`) that crashed **Displays → New profile** before rendering `.layout-output` (`remote/public/ui.js`).
- Restore WCAG-compliant viewport zooming in `remote/public/index.html` by removing `user-scalable=no` (keeping `touch-action: manipulation` and the 16 px input font floor to prevent unintended zoom).
- Align `remote/tests/webkit_smoke.py` and `tests/webkit_manager_smoke.py` assertions with the intentional `#10` scroll direction, `#4` HTTPS-only `remoteIntegrations`, `#23` unified pairing copy, and `#26` **Devices & Wake** / **Quick Panel** navigation.

## 1.5.3-experimental.4

- Fix undefined `set_gamemode_display` reference in `manager_displays.select_display()` (use `save_gamemode_display`) so Ruff CI checks pass cleanly and publish the verified Experimental release assets.

## 1.5.3-experimental.3

- Remove unused `QEvent` imports in `manager_window.py` and trim trailing blank lines (`automation.py`, `desktop_tools.py`, `remote_streaming.py`) to satisfy Ruff CI checks and allow automated Experimental release publication.

## 1.5.3-experimental.2

- Add framerate-independent `analogPointerStep()` with dead zone, progressive curve, speed cap and instant stop/reversal in the Virtual Gamepad, and prevent deferred motion frames from racing after stops or reversals (`#11`).
- Add runtime-scoped KDE Wayland automatic cursor visibility via KWin's `hidecursor` D-Bus effect (verified supported on Bazzite 45; leaves user-loaded state untouched, disabled in Gamescope, restores on pointer/keyboard/close) (`#12`).
- Unify `Select Display` across Desktop Mode and Game Mode, preserving live KDE switching and safely updating `OUTPUT_CONNECTOR` for the next Game Mode start (`#19`).
- Register `CecPowerOn`, `CecStandby` and `CecActiveSource` actions under **Displays** with a direct `display-profiles cec` CLI dispatcher independent of the Manager, gated non-destructively when HDMI-CEC is disabled (`#21`).
- Add a unified **Minimize** streaming command with a persistent in-app mini player (**Expand** and **Close** only) and automatic native Picture-in-Picture transition on `visibilitychange` (`#25`).
- Begin **Devices & Wake** redesign: rename Manager sidebar navigation (`Devices` / `Wake Settings`), add the 5 exact **Wake from Sleep** triggers with `evaluate_wake_trigger()`, and add ordered `DEVICE_CATEGORIES` / `categorize_device()` helpers (`#26` foundation).

## 1.5.3-experimental.1

- Add **App Launcher** (`#24`) and **Sleep Timer** (`#27`) dialogs directly to Remote Quick Controls, reusing the existing automation and Sleep Timer backends.
- Add native KDE display replication (**Replica of** / `kscreen-doctor` `mirror`) and **VRR / Adaptive Sync** (`vrrPolicy`) detection, validation and controls across Manager and Remote (`#15`, `#16`), plus Manager **Profile tools** layout polish (`#13`).
- Add a **Game Mode Display** panel (`OUTPUT_CONNECTOR` via `~/.config/environment.d/90-bcm-gamemode-display.conf`) with honest live-switching capability notes (`#17`, `#18`).
- Add a native Bazzite **HDMI-CEC** status, diagnostics and control panel (`cecd.service`, `/dev/cec*`, `cec-ctl`) with honest hardware-unavailable / masked states (`#20`, `#21`).
- Record persistent local Bazzite 45 workflow notes in `.agents/rules/bcm-experimental.md`.

## 1.5.2-experimental.2

- Add the compact tray Quick Panel with Wayland `GtkLayerShell` anchoring and native Qt6 system tray support (`#compactTray`), plus a **Quick Panel** toggle in the sidebar.
- Expose all 9 pairing permissions in a responsive 3×3 grid, keeping **Manage external integrations** HTTPS-only and unencrypted Local HTTP safeguards intact (`#4`).
- Cleanly remove expired pairing QR codes, links and codes with an explicit **Generate new pairing** action (`#5`).
- Fix Keyboard shortcut modifier (`Ctrl`, `Alt`, `Shift`) layout and separate the **Enabled** control (`#6`).
- Prevent unintended Remote application zoom (`#7`), improve compact landscape action search (`#8`), persist the session-scoped Function Bar / Quick Menu choice (`#9`), and align standalone Remote Input two-finger scrolling with streaming (`#10`).
- Use percentages for Remote display scale while preserving exact internal factors and add separate synced `X`/`Y` coordinate inputs (`#13`, `#14`).
- Unify user-facing pairing messaging and hide internal Sunshine authentication wording (`#23`), and rename Remote **Actions** to **Actions and Automation** (`#24`).

## 1.5.2-experimental.1

- Remove **Reset Appearance** from Manager Settings. Theme and **Start maximized** remain individually configurable.

## 1.5.1-experimental.2

- Check, download and review same-channel updates directly in the Manager. Verify GitHub’s SHA-256, the embedded release identity and the package contents before installation.
- Give Experimental builds their own numbered revisions, package names and GitHub pre-releases. Stable releases use their own tags and update feed.
- Publish both reproducible packages automatically after the tagged commit passes all checks. Verify browser migration from the published 1.5.0 package.
- Offer an explicit route from legacy 1.4.9 and 1.5.0 development installations to Experimental. Keep saved data and Remote pairings through the update.

## 1.5.0

- Compare a selected update file with the one published on GitHub and show the result and SHA-256 before installing it.
- Show new GitHub releases on the Dashboard. The daily check sends no information about the PC and can be turned off in Settings.
- Start new Local HTTP pairings without clipboard, custom actions, streaming, file transfer and Remote Input. Ask for confirmation before enabling them on an unencrypted connection. Existing pairings keep their permissions.
- Keep every page in the sidebar and mark the ones that need a component. Select one to open Install & Updates. Show **Install Application** on the Dashboard until the Manager is installed.
- Run the keyboard shortcut service as the desktop user. It no longer runs as root.
- Record unexpected errors in a private local log without messages, typed text or addresses, and include it in the Support Bundle.
- Fix an uninstall failure when a link in the applications folder cannot be read, labels in the display editor for screen readers, clipped controller rows, clipboard buttons on phones and PC addresses that broke inside the port number.
- Open the Manager in an external browser with a one-time link and limit concurrent requests per device.
- Add a quick start guide for the phone, controller shortcuts and streaming.

## 1.4.9

- Align Guided Setup summary titles and status badges, keep details readable at narrow widths and enlarged UI scales, and simplify the completion buttons.

## 1.4.8

- Add optional Remote Guided Setup in the Manager with connection selection, Sunshine configuration, device pairing and a live summary. Offer it after guided installation, resume outstanding steps after reboot or updates, and provide dismissible Dashboard reminders based on saved choices and actual configuration.

## 1.4.7

- Route standalone Virtual Pad navigation through Steam keyboard controls when Gamescope reports Steam menu focus over a game. Center the gameplay controller and release held navigation keys on route changes. Live Steam menu isolation depends on the compositor and Steam input handling.
- Normalize both virtual sticks against their rendered size with a shared calibration response. Full sensitivity travel reaches the visible edge at every size, with earlier saturation at higher sensitivity.
- Refresh the gamepad and layout controls in open Remote Input after graphical session changes and backend reconnection.
- Use Enabled, Disabled and Unchanged selectors for Remote display profiles, retain draft layout values, and improve mobile mode fields.
- Restrict Manager autostart to KDE Desktop sessions, support late tray registration and prevent duplicate login activation from opening a window. Respect saved startup preferences.
- Restore Direct Pointer input on the actual streaming video surface and use Trackpad for new and reset configurations. Preserve saved touchscreen modes.

## 1.4.6

- Fix Virtual Display startup after KDE physical layout changes by recognizing KWin's saved temporary-screen topology and restoring the freshly verified physical layout before capture. Preserve external display edits and clear obsolete recovery records without replaying outdated settings.

## 1.4.5

- Add Virtual Display scale from 50–300% with presets and logical desktop resolution. Apply scale changes through an explicit restart and retain the applied scale through automatic rotation.
- Add Direct Pointer touchscreen gestures with a configurable edge-aware pointer offset. Preserve existing touch and mouse modes and show their gesture reference in Mouse & Touch.

## 1.4.4

- Open standalone Remote Streaming on Display when entering the configuration page or returning from a stream. Keep section navigation independent of saved settings.
- Treat live Display Area edits as pending until Apply and Restart, including independent portrait and landscape margins. Keep the applied geometry through rotation, automatic capture replacement and settings dismissal.
- Simplify Copy and Paste labels in standalone Remote Input clipboard menus while retaining the existing icons and clipboard actions.

## 1.4.3

- Refine standalone Remote Input with clear gamepad, edit, Stop and mouse icons, a compact connection indicator, balanced portrait controls and a dedicated landscape control grid.
- Keep BC Keyboard and Device Keyboard directly accessible. Use one compact BC Keyboard category selector, more visible keys, and an adaptive native keyboard layout that preserves usable touchpad and pointer controls above the keyboard.
- Unify optional component installation, repair and selective removal under Manage Components. Show current installation status, clear selections when changing operation, review removal dependencies and report the refreshed result while keeping first-run installation and Cleanup & Restore separate.

## 1.4.2

- Correct streaming viewport placement when system bars return after rotating a phone in an installed web app. Keep the document's layout in flow, restore unexpected root scroll, and calculate the viewer's local geometry from viewport dimensions instead of a scrolled measurement element. This keeps Match Device sizing, safe and custom margins, the full picture and floating-control hit targets aligned.
- Simplify streaming settings by removing the temporary geometry recorder and its dedicated connection section. Keep Statistics and Retry video available under Video & Quality.

## 1.4.1

- Derive the streaming picture, interactive overlays and Match Device estimate from the current viewport. Apply Full Screen, Safe Area and independent portrait and landscape Custom margins once, including after rotations and fullscreen changes.
- Resolve fullscreen geometry before requesting a virtual output, avoid replacements for identical aligned modes, and realign after physical monitor isolation only when the captured output position or desktop bounds can change. Retain the verified video and display recovery safeguards.
- Compact Remote pages, forms and editors on short landscape screens while retaining touch targets. Make standalone Remote Input fit the available viewport with a flexible touchpad and accessible icon controls.
- Rename the playback panel to Media Controls and retain existing Dashboard layout preferences. Keep separate BC Keyboard and Device Keyboard buttons in Remote Input. Add Copy and Paste menus for PC clipboard shortcuts and scoped cross-device text exchange.

## 1.4.0

- Restore the live viewer after repeated portrait and landscape rotations, browser resizing and fullscreen transitions. Reconcile delayed viewport measurements, keep video centered and return floating controls to the usable safe area at their saved orientation-specific positions.
- Keep standalone Virtual Pad QAM execution in the authorized Remote handler and retain the virtual controller during transient desktop-session observations. Improve detection of games running in Game Mode using verified Gamescope window, Steam metadata and process evidence.
- Include the Manager installation wizard, component health and dependency review, shared desktop notifications, tray preferences and portable configuration restoration developed in 1.3.3–1.3.5.
- Include live Dashboard hardware and game status, direct audio and display controls, saved app actions, routines and scheduled or event-triggered automation, and the guided HTTPS and integration setup improvements from those milestones.
- Include Virtual Display for KDE Plasma Wayland, independent host and stream quality settings, verified capture recovery, persistent floating control layouts, client zoom and pan, scoped clipboard operations and the shared virtual gamepad. See the 1.3.5, 1.3.4 and 1.3.3 entries for the individual development milestones.

## 1.3.5

- Guide first installation through component selection, dependency review, progress and completion. Show installed component states and group maintenance and removal operations separately. Track cancelled external terminal operations and preserve active package transactions.
- Reveal user-created or expanded Manager content, balance Dashboard utilization and telemetry, and improve shared Steam game identification and local artwork lookup.
- Assign missing action aliases automatically while retaining existing names. Simplify application navigation labels in Quick Access and offer direct physical display selection alongside saved profiles with verified recovery safeguards.
- Route virtual gamepad QAM through Steam keyboard shortcuts instead of synthetic controller Guide+A input in both authorized contexts. Keep floating editor zoom protection active before streaming.

- Organize Quick Access into section menus, action categories and dedicated controls while retaining saved Dashboard order and all interactive tools. Use a shared virtual pad layout including the Game Mode QAM control and separate Home and Quick Access input.
- Add a default floating interface, edge-aware automatic Function Bar orientation, independent command libraries and five-second control hiding that stays isolated from gamepad input. Keep Statistics visible until toggled and show Reset View only when the view changes.
- Preserve video geometry when the software keyboard opens, improve the editor previews, prevent unintended form-focus zoom and distinguish touchscreen, pointing-device and cursor settings.
- Respect the pinned viewer's 2160-pixel height limit in Match Device, report failed connection attempts and verify requested virtual output refresh rates independently from streaming FPS.

- Separate persistent pre-stream configuration from the nine-section live streaming settings. Separate physical or virtual output sizing from video resolution, FPS and bitrate, preserve the current physical configuration by default, and support controlled viewer recovery and generation-scoped cleanup.
- Unify the circular floating button, expandable circular Quick Menu and compact Function Bar. Use anchored clipboard menus, bounded previews and single-tap Virtual Gamepad visibility. Save command order, modifier state interactions, appearance and orientation-specific positions through the existing device preference system.
- Isolate gamepad touch input and browser selection, preserve keyboard focus during toolbar interactions and use bounded local zoom and view panning. Verify newly copied PC selections for Copy to Device and preserve plain text when pasting device content.
- Use decoded frame progress and actual WebRTC measurements for connection warnings. Preserve display recovery data when exact restoration remains pending.

- Preserve Dashboard regions, focus and scroll during sync, keep hardware monitoring independent, and save Quick Access preferences atomically.
- Add direct Quick Access selectors for playback output, microphone and display profile, and microphone selection in Audio.
- Display game artwork using private Blob URLs, move notification preferences under This device and report push delivery outcomes. Add a default start page and contextual guide navigation.
- Add phone clipboard Paste in Remote Input, identify the virtual controller as BC, support the Steam Game Mode Quick Access chord and improve safe-area spacing.

- Check automatic HTTPS certificate support before opening the setup form and resume private DNS setup drafts after restart. Simplify connection controls, copy pairing codes directly, expand Sunshine service controls by default and clarify Apple Shortcuts authorization.

- Deduplicate Steam launch targets, launch KDE applications through the desktop user service manager, and save apps and routines as actions in one step.
- Compact the shared automation editors, offer specific known controllers, and detect live controller connection changes. Preserve registered action identities through reviewed edits, display aliases and remove generated assignments when their source is deleted.

- Match the Manager window and actionable desktop notifications to the KDE launcher. Close clean operation logs after 20 seconds and group desktop settings with appearance.
- Compact PC Status and share faster visible samples. Recognize verified Proton game processes in Currently Playing.
- Combine application, KDE and component installation. Prepare dependencies before restoring settings, regenerate managed automation scripts and resume saved services and connections where credentials allow.

- Virtual Display optionally isolates the temporary screen after video is confirmed on KDE Plasma Wayland. Follow the settled usable viewer area and orientation with Match Device, reinitialize managed capture for new modes and verify decoded video dimensions while retaining the viewing lease and recovery journal.

## 1.3.4

- Stream a temporary SDR screen with Virtual Display on KDE Plasma Wayland using managed Sunshine. Keep physical displays active and preserve Game Mode behavior.
- Fit the virtual screen to the viewer with Adaptive Streaming or use the selected resolution. Limit frame rate to the mode reported by KWin.
- Verify the capture target and reuse the streaming lease and display recovery journal. Include the per-PC choice in Remote backups.

## 1.3.3

- Open a notification through normal Remote startup and initialize File Transfer after connection. Remove a download from the queue only after confirmation.
- Read wide tables as labeled cards on small screens. Set up Apple Shortcuts and Tasker with guided copy steps and an optional API reference.
- Choose desktop alerts, login startup and tray behavior in Settings. Review PC Status and detected Steam games on Dashboard or enable them in Remote.
- Find apps and games, save launch actions, build routines and run actions on schedules or observed transitions. Delegate management separately for each Remote device.
- Include desktop, Dashboard and automation preferences in the appropriate backups. Restored automation stays disabled for review.

## 1.3.2

- Choose encrypted notifications per HTTPS device for controller batteries, transfers, Sleep Timer, PC startup, session changes and Remote connection failures.
- Open Remote Streaming, Remote Input, Virtual Pad, Clipboard and Actions from supported Android launchers.
- Authorize selected actions for Apple Shortcuts, Tasker and other HTTPS clients. Test, rotate and revoke independent credentials in Manager or on a delegated device.

## 1.3.1

- Keep the player selector closed after selecting a source or Automatic.
- Share live System Volume across Now Playing, Actions → Audio and an optional full row in Quick Access. Preview the order before saving.
- Add Now Playing to the Remote Dashboard. Choose a player, control playback, seek and adjust application volume when supported.
- Correct Haruna volume scaling and show labeled system volume when application volume is unavailable. Preserve slider edits during synchronization.
- Reorder and hide Dashboard panels together in Edit layout. Now Playing appears only for live, controllable sessions.
- Check capture processes and current display timings during streaming recovery. Reduce redundant layout changes and distinguish KDE verification from physical signal stability.

## 1.3.0

- Check for active streaming before partial Remote repairs and updates. Pause maintenance if the service status cannot be verified.
- Keep Remote out of updates when only its input or streaming tools remain. Show the full set of required modules in the update preview.
- Preserve Bluetooth controller audio when removing Remote. Correct the power command authorization instructions.
- Include System Features automatically in new installations and updates. Choose only optional interfaces and input methods. Repair missing resources without reinstalling healthy modules.
- Keep unselected components, paused services and independently installed packages intact. Check Tailscale and automatic certificate tools when their connections need them.
- Correct restart notices after package removal, restoration and reboot. Distinguish pending changes from active capabilities.
- Open each Manager page on its default available tab and give guide text the full article width.
- Group enabled Quick Access shortcuts first and fill the available Dashboard space. Preserve unrelated edits when another window changes the PC record during a navigation or layout save.

## 1.2.14

- Move Controller Mappings to Shortcuts. Search mappings and actions, keep save controls in reach and edit displays alongside the preview on wide screens.
- Consolidate Dashboard health and Remote status, move inventories to Diagnostics and distinguish absent features from failed dependencies.
- Group wireless controllers with their verified receivers and retain independent wake settings.
- Compact Remote actions, battery readings and sync details. Improve touch controls, file progress and Settings organization.

- Use the responsive alias editor layout for selectable offline aliases. Open Sleep Timer from Remote search and Favorites.
- Detect wireless Steam Controllers through live Puck reports and show their reported charge and connection state.
- Require xclip for Game Mode and X11 clipboard reads. Show pending capabilities and verified active services in the restart notice.
- Install Lego on demand for automatic Local HTTPS and retain non-secret setup fields across restarts.

## 1.2.13

- Fix Complete Cleanup and privileged helper execution under isolated Python (`python3 -I`) by staging sibling modules (`controller_bt_audio.py`) everywhere cleanup and suspend-scan helpers run, bootstrapping helper script paths, retaining recovery records on partial failures and exposing direct retry from the Manager UI.
- Automatically resolve and stage every package required by each selected component from one centralized dependency registry (including `xclip`, `wl-clipboard` and `playerctl` for **Complete System Features** and `lego` and **Sunshine** for **Remote**) without optional package menus, while consolidating `rpm-ostree` install and override-reset transactions across booted and pending deployments and preserving unrelated staged changes and externally installed packages.
- Add consistent seven-state dependency reporting across Dashboard, Install & Updates and Diagnostics, a prominent live-deployment reboot banner with confirmed **Restart Now** and **Restart Later** options, and automatic post-reboot dependency verification and owned-service activation.
- Refine Manager expandable sections with one shared persistence helper: manually opened or closed sections and unsaved edits stay intact during same-page background refreshes, while leaving a page or switching tabs resets nested device details, action categories, advanced settings and diagnostic categories to their intended defaults. Profile Audio Output, Audio Configuration inside opened device details and failed or warning Diagnostic categories keep their expanded defaults.
- Show only currently connected classified controllers in Remote **Controller batteries**, with custom names, real percentage or **Battery level unavailable**, and charging status when reliably reported. Drop readings immediately on disconnect or PC disconnect/reconnect, remove the Remote unassociated fallback, exclude wireless receivers and non-controller devices, and refresh connection, battery, charging and rename changes through the existing change feed.
- Separate a Steam Controller wireless USB receiver from the physical Steam Controller. The receiver row keeps independent Wake on Controller configuration, while the Steam Controller is reported connected only when Linux exposes its live input or battery, with real battery/charging state from Linux `power_supply` or the private Steam reader runtime state, shared rename and classification in Manager and Remote, and honest unavailable battery handling.

## 1.2.12

- Fix `rpm-ostree` dependency management across booted and next deployments (distinguishing installed, missing, pending-install, pending-removal, not-required and optional-available states universally across Dashboard, Diagnostics, Install & Updates, repair, feature activation and Complete Cleanup): cancel pending removals individually without discarding unrelated staged changes, skip packages already pending installation, restore `lego` when Local HTTPS certificate automation requires it, make `xclip` an optional fallback when Wayland clipboard tools are available, and show clear reboot notices.
- Fix the **Remote Streaming** Game Mode Adaptive Streaming HTTP 500 regression by leaving `Automatic` encoder selection to Sunshine instead of forcing a probed hardware encoder, waiting for fresh Sunshine startup logs and GameStream HTTPS readiness, stopping services cleanly on startup errors, and replacing generic HTTP 500 messages with sanitized, logged actionable diagnostics.
- Clarify **Remote → Streaming → Sunshine Service Management** across all five service states (`Configure & Pair Sunshine`, `Pair Sunshine Automatically`, `Verify Sunshine Setup`, `Sunshine Unavailable`, `Retry Sunshine Setup`), explaining automatic managed Sunshine pairing and clearly separating it from Bazzite Companion Remote device pairing.
- Rebuild **Controllers → Devices** as stacked two-area cards with a compact horizontal header and a full-width expandable **Device details** area below it, for both detected controllers and **Other Devices**, so expanding details never compresses or misaligns the header.
- Move controller renaming into **Devices** as a compact pencil button beside each device name, remove the redundant control from **Wake on Controller**, and share custom names across **Devices**, **Wake on Controller**, Manager battery information and Remote. Renaming preserves stable IDs, classification, wake settings, audio settings and mappings and synchronizes to paired Remote clients through the existing change feed.
- Organize **Device details** with **Audio Configuration** first and expanded by default inside opened details, followed by compact collapsed **Technical Device Info** (including the original hardware name), **Adapter Info** and **Classification Details**. Remove duplicated header information, keep individual device details collapsed by default and preserve manual expansion state across refreshes.
- Associate controller batteries with their detected device identity and show capacity, charging/discharging state and a **Low battery** indicator directly in each detected controller header using the custom name when set. Remove the generic Manager batteries panel unless an unassociated reading exists, and display the same authoritative controller names, classifications and batteries per connected controller in Remote with live synchronization, unavailable-battery states, unassociated fallback rows and exclusion of non-controller devices or wireless receivers.
- Tighten the **Wake on Controller** table spacing and alignment, keep **Verify Wake**, **Retry Wake Setup**, **Restore Previous Setting** and **Remove Device** inside device details, and keep controller audio status only in **Devices → Device details**.
- Start every built-in and custom action category in **Actions → Aliases & SSH** collapsed by default, preserve manual expansion across navigation and refreshes, reveal search matches without overwriting saved expansion choices and restore them when search is cleared, compact the alias rows into a consistent horizontal arrangement with separate saved and pending alias indicators, move full commands and internal action IDs into expandable technical details, and keep the saving controls in a sticky bar.
- Update Manager and Remote guides, tests and collaboration notes for the Controller and Aliases layout corrections while keeping the nine-page navigation, both themes and existing display, streaming, wake, pairing and controller audio behavior unchanged.

## 1.2.11

- Add **System Management → Diagnostics → Report a Bug** with a compact form, live Markdown preview, clipboard copy, allowlisted GitHub issue opening and reused sanitized Support Bundle export (now also including `bcm-controller-bt-audio.service` logs), plus structured GitHub issue templates.

## 1.2.10

- Add **Bluetooth Controller Audio Output** for Sony DualSense and DualSense Edge 3.5 mm headphone playback through a clean-room hidraw audio protocol, live Opus encoding, and a managed PipeWire sink with volume, mute, silence gating, default-output preservation and automatic teardown. Bluetooth DualShock 4 remains USB-only. Integrate Bluetooth hotplug reconciliation with the controller reader, add transient `bcm-controller-bt-audio.service` cleanup across uninstall and updates, host dependency reporting, UI notes for available and unavailable states, and documentation. Automated tests cover protocol packets, libopus encoding, discovery and prerequisites, PipeWire sink behavior, silence gating and service reconciliation; physical Bluetooth headphone playback remains to be verified.

## 1.2.9

- Fix the Manager Guides reader by scoping sidebar navigation styles to the main navigation, rendering a compact collapsible in-article table of contents, and keeping long guides, tables, headings and code blocks fully readable and scrollable.
- Rebuild Diagnostics as a single-column stack of compact expandable categories with accurate status counts for failed, warning, passed, disabled, unavailable, unsupported, not checked and not needed checks. Failures and warnings open by default, successful categories stay collapsed, pending host checks are clearly marked **Not checked** before **Run Checks**, and duplicated status labels are removed.
- Load **Actions → Aliases & SSH** directly on a fresh Manager start without waiting for another page, keep action categories expanded by default, and preserve unsaved alias edits across repeated internal tab switches.
- Simplify **Controllers → Devices** to one aligned **Device details** disclosure per device containing **Audio Configuration**, **Technical Device Info**, **Adapter Info** and **Classification Details** subsections, with classification selectors aligned across mixed devices.
- Standardize all nine page headers and the five consolidated page tabs so titles, descriptions, contextual Guide buttons and tabs follow one hierarchy without duplicated inner page headings.
- Remember expandable section state by stable key across navigation and live refreshes. **Displays → Profile Audio Output** and other compact primary sections start expanded while advanced configuration, detailed hardware diagnostics, raw logs, individual item editors, permissions, device details, maintenance operations and successful checks start collapsed.

## 1.2.8

- Reorganize the Manager sidebar into nine grouped pages driven by one navigation registry, with consolidated internal tabs, remembered tab routing, legacy hash aliases and unsaved-edits guards.
- Simplify Dashboard with eight summary cards, top warnings for required dependencies and connection issues, and expandable service and system dependency details.
- Split Remote into **Connections**, **Paired Devices**, **Wake-on-LAN** and **Streaming** tabs; integrate Local HTTPS certificate/DNS setup and advanced settings into the connection card, compact paired-device permission rows, and group Streaming into System Compatibility, Streaming Configuration and Sunshine Service Management.
- Make the Displays layout preview the selectable hero view with a synchronized monitor bar, single-monitor editing, disabled and rotated display handling, and expandable Profile Audio Output.
- Arrange Controllers into **Devices**, **Wake on Controller** and **Mappings** tabs with compact device rows, stable-ID disambiguation, inline batteries, collapsed Other Devices, expandable audio and technical details, a compact wake table with collapsible Advanced Wake Settings, and a two-column Mappings editor with a sticky saved preview.
- Refine Actions into **Run Actions**, **Custom Actions** and **Aliases & SSH** with primary ordinary execution, compact Sleep Timer status, expandable Run Registered Command, one Add Action method workflow, alias search and categorized SSH copy controls.
- Rebuild Shortcuts with compact keycap keyboard rows, an in-row Record Shortcut recorder that validates modifiers and conflicts without running actions, and separated Reference & PDF export sections with independent single-section previews.
- Improve File Transfer with a responsive Send and Receive layout, full-width transfers and activity, drag-and-drop browser uploads staged privately, expandable Storage Settings and new-install `Downloads/Bazzite Companion` defaults.
- Group System Management into **Install & Updates**, **Settings** and **Diagnostics** tabs with a combined Manager Installation & Updates card, collapsed Cleanup & Restore details, feature switches, configuration backup and categorized diagnostics.
- Improve Guides with grouped topics, highlighted search results, readable article width and an automatic in-page table of contents, and remove obsolete Manager CSS, navigation copy and dead selectors.

## 1.2.7

- Centralize device detection under **Detected Controllers** above **Wake on Controller**, with one classification source for Wake on Controller and correlated read-only controller battery reporting.
- Keep Wake on Controller, Game Mode after wake and controller batteries separate from classification and controller audio, and refresh Manager and Remote battery data through the existing change feed.
- Add USB **Controller Audio Output** for DualSense, DualSense Edge, DualShock 4 and the official Sony USB Wireless Adaptor with honest USB-only/Bluetooth and offline notes, preserved default audio output, reconnection reconciliation in the controller reader, and standard PC audio output integration in Desktop Mode and Game Mode.
- Centralize the host dependency inventory for Dashboard **System dependencies** and Diagnostics, distinguishing installed, missing required and optional or unused dependencies without reporting disabled features as missing requirements.
- Rename the action runner page to **Run Actions** while keeping the Sleep timer, action aliases and SSH commands.
- Move **Remote Streaming** to the bottom of the Manager Remote page and expand its managed Sunshine configuration with GPU, driver, session and encoder auto-detection, verified Linux options for encoder, render-node adapter, capture method, codecs/HDR, quality and encoder-specific tuning, strict validation, compatibility warnings, Save settings and **Restore Recommended Defaults**. Legacy encoder preferences migrate and external Sunshine configurations stay unchanged.

## 1.2.6

- Add an optional **Video encoder** selector (`Automatic` / `Software (CPU)`) for managed Sunshine in Manager Remote Streaming settings, with diagnostic hints for repeated VAAPI/EGL frame-conversion errors.

## 1.2.5

- Move connected controller battery status into **Controllers** in Manager and Remote (while keeping **Host status**), move **Sleep timer** into **Run Actions** and Remote **Power** actions under verified power enablement, and keep both Dashboards clean.
- Align user guides and cleanup minor unused helpers; add maintainer-only pinned asset verification script outside release packages.

## 1.2.4

- Add a **Sleep timer** for 15–120 minute suspend delays with Cancel and live remaining time.
- Add **Hetzner** and **Gandi LiveDNS** Local HTTPS DNS-01 providers with single-token setup and ownership-safe LAN IPv4 record publishing and cleanup.

## 1.2.3

- Add full **Configuration Backup** export, preview and transactional restore in **Manager Settings**, excluding paired devices, TLS certificates, DNS tokens and custom script files.
- Add **Export Support Bundle** in **Diagnostics** to save a sanitized diagnostic report for troubleshooting.
- Use wall-clock checks and shorter retries for automatic Local HTTPS certificate renewal across suspend, show certificate renewal status in Manager and Remote **Host status**, and update managed LAN DNS records on network route events without overlapping refreshes.
- Isolate Remote pairing and authentication rate limits per peer, include failed Remote Input WebSocket handshakes, and cache versioned static assets cleanly.
- Add a quick **Copy WoL MAC** button on the Remote Dashboard when a PC is unreachable and a copyable `wakeonlan` command under Settings.
- Show read-only connected controller battery status in the Manager Dashboard and Remote Dashboard / **Host status**.

## 1.2.2

- Align the streaming settings buttons and update Manager and Remote guide names.
- Keep PYZ updates in their original format when selected in Manager.

## 1.2.1

- Initialize a private streaming profile when the native Sunshine package is already available on a clean installation.
- Improve Virtual Pad stick response and hold Close for two seconds to exit.
- Fit Favorites and Quick Access to their panel widths and group Remote settings under expandable headings.

## 1.2.0

- Use the Bazzite Companion name across the project and Decky, with Manager and Remote as its applications.
- Arrange Dashboard panels, choose menu pages and pin action categories or Virtual Pad.
- Move several pad controls together, tune each stick with a local preview and edit during streaming.
- Show sustained connection trouble and close the viewer when the video connection ends.

## 1.1.1

- Enable Bluetooth adapter wake automatically when a controller needs it. Adjust the shared suspend scan interval on supported adapters.
- Find Wake on Controller at the top of Controllers, with separate controls for switching to Game Mode.

## 1.1.0

- Open the Virtual Pad layout editor directly from Remote Input or Controllers.
- Find the same Virtual Pad instructions in both sections of the offline guide.

## 1.0.15

- Customize Virtual Pad positions, sizes and visibility for each orientation. Enable touch feedback on supported devices.
- Use small stick movements for precision and full travel for speed. Streaming pad controls stay visible for ten seconds after release.
- Connect automatically in Remote Input. Hold a mouse button while moving on the touchpad and type with the device keyboard without a visible text box.

## 1.0.14

- Customize Quick Access from available pages and keep shortcuts when access changes.
- Use touch or standard browser gamepads with Remote Streaming and Remote Input.
- Move the floating controls across the viewer and choose custom video dimensions, frame rate and bitrate.

## 1.0.13

- Request temporary Gamescope composition for experimental managed capture. Distinguish lost capture, dark frames and stalled playback.
- Support browser installation prompts and maskable Android icons. Keep the offline app and paired PCs on the same origin.
- Show Bluetooth HID services, distinguish post-resume activity from verified wake and keep controller tests open when an excluded device reconnects first.
- Release the Remote Input connection on suspension and recheck streaming authorization during startup.

## 1.0.12

- Send literal text from both remote keyboards through the focused session. Preserve physical shortcuts and account for the active keyboard group in Game Mode.
- Stage the native Sunshine package for managed Game Mode capture on compatible Bazzite deployments. Game Mode streaming remains experimental.

## 1.0.11

- Add an offline **BCM Remote Guide** with topics for app controls, permissions and synchronization.
- Add literal **Symbols** and a physical **AltGr** modifier to the BCM System Keyboard. Use the active Gamescope keymap for Clipboard and keyboard text.
- Use Adaptive Streaming with a compatible native Sunshine KMS service in Game Mode. Keep the physical layout in place and offer the existing video quality controls, including **60 fps**.

## 1.0.10

- Launch the latest validated BCM Remote shell offline. Prevent stale server packages and older cached shells from rolling back an installed update.
- Use the Gamescope seat keymap for Device Keyboard text in Game Mode. Keep the integrated keyboard's physical key and modifier controls.
- Restore saved display layouts automatically when KDE becomes ready after an interrupted stream or reboot. Wait for a compatible monitor topology, verify the result and maintain a bounded correction budget.
- Show the Manager's synchronized action categories as separate collapsible panels under **Actions**. Keep existing commands, Favorites and Search.
- Put **Display Profiles** first on the Remote Displays page and add **Apply** beside each saved profile name.
- Give **Actions** distinct category icons and keep alias editing in **Settings** under **Check aliases**. Search and Favorites still use the full authorized catalog.
- Show **Host status** only on request, with separate sections for component activation, services and controller wake. Read Controller Input installation and activation from the host.

## 1.0.9

- Reconcile pending display recovery against the live KDE layout, including after a reboot. Clear the saved recovery state when the original layout is already active or after a selected BCM display profile is verified.
- Add **Retry Display Recovery** and **Keep Current Display Layout** to BCM Remote. Keep streaming available on the current layout while recovery is pending.
- Check synchronization on foregrounding, network recovery and host changes, with a lightweight periodic fallback. Keep configuration drafts and local preferences independent of live status.
- Retain a complete previous PWA shell, validate the synchronized offline configuration and show cached mappings, profiles, aliases and component information when the PC is unreachable.
- Make the Remote Input touchpad and keyboard controls immediately accessible on small screens. Move sensitivity into **Pointer** and keep both keyboard modes on the existing connection.

## 1.0.8

- Refine **Manager Settings** and **Install & updates** with compact activation controls, clearer package states and one place for repair and removal.
- Save pointer sensitivity per paired PC in BCM Remote. Give the slider a full-width track and a live multiplier. Keep Super and generic PC and KDE controls in the integrated keyboard.
- Group installation under **System Features**, **Additional Interfaces** and **Input Methods**. A complete BCM Remote install includes streaming, Remote Input, File Transfer and remote Clipboard.
- Add activation controls in **Manager Settings → Installed Components**. Preserve shared dependencies, pairings and preferences when deactivating features or removing a Remote installation.
- Give **Clipboard**, **Remote Input** and **File Transfer** their own Remote navigation entries. Remote Input retains both the redesigned **BCM System Keyboard** and the native **Device Keyboard**.
- Keep Remote Input connected through idle periods using heartbeat messages and reconnect with the saved pairing after brief network interruptions. Input events are never replayed after reconnecting.
- Validate previous launchers according to their own release requirements when updating the Manager.
- Apply Clipboard permission and activation checks to Remote action requests. Keep dependencies when cleanup cannot stop an owned service.

## 1.0.7

- Add **Remote Input** for authenticated, session-scoped pointer and keyboard control from BCM Remote, independent of desktop streaming.
- Combine Clipboard and Remote Input in one BCM Remote destination when both are installed and authorized; keep File Transfer separate and preserve independent permission checks.
- Reuse ydotool/uinput, install its shared input daemon only when needed, and keep the feature behind a separate per-device pairing permission.
- Add bounded WebSocket event validation, touchpad gestures, a virtual keyboard and disconnect-driven worker cleanup.
- Keep the 1.0.7 updater compatible with valid 1.0.6 launchers by applying required-payload checks according to each package's release version.

## 1.0.6

- Add contextual offline guides with wider tables and scrollable command blocks. Refine the light theme and the native window minimum.
- Adapt the Manager and BCM Remote menus to installed components and device permissions. Keep saved settings when features are temporarily unavailable.
- Include File Transfer with BCM Remote and keep Clipboard independently installable. Use one **Share or Save File** action from each Remote file preview.
- Combine action alias editing, SSH copy controls and SSH PDF export in **Action Aliases & SSH**.
- Add **Restore Saved Display Layout** to BCM Remote when display recovery is pending. Require an explicit confirmation, retry under the display-operation lock and retain the original snapshot unless KDE verifies the restored layout.

## 1.0.5

- Refine the Dashboard, profile layout and shared navigation. Add themes, window startup preferences and BCM service controls under Manager Settings.
- Open the built-in manual at the top of each selected guide. Give the desktop Manager a dedicated File Transfer page and keep Clipboard & File Transfer in BCM Remote.
- Combine BCM Remote's PC preferences and authorized host tools under Settings.
- Deliver live pairing, transfer and configuration changes from the standalone PYZ. Share a three-file activity history between the Dashboard and file page while keeping all pending offers available.
- Add configurable outgoing expiry and explicit temporary storage cleanup. Open file previews inside BCM Remote with a visible return button and browser-supported save options.

## 1.0.4

- Give the Manager the BCM Remote palette, typography and controls, with layouts that adapt to the window and keep the Operation Log above the current page.
- Start new pairing invitations with every available permission selected. Keep installation choices empty until the user selects components or chooses Install All.
- Send files in both directions through Clipboard & File Transfer. Keep PC-to-device offers available to one paired recipient for seven days, with a separate device permission and no new service.
- Preserve exact KScreen mode and scale values in a per-session journal. Confirm a stable layout after capture stops and bound automatic corrective changes across restarts.

## 1.0.3

- Complete stream shutdown after the current start or quality change settles, then release the viewer and allow pending PWA updates.
- Refresh Local HTTP addresses on Linux network events with a periodic fallback. Suspend idle stream checks while the viewer is hidden or the backend has no active lease.
- Recheck Remote authorization when a notification or stream request resumes. Restrict privileged keyboard settings reads and reap completed shortcut processes.
- Validate the shipped files and PWA identity. Replace verified experimental packages only after both new artifacts pass validation.

## 1.0.2

- Update BCM Remote automatically on launch and foreground return while preserving pairing and saved preferences.
- Verify new offline resources before activation and defer reload while an app window is streaming or has unsaved changes.
- Keep Manager updates from interrupting an active BCM Remote stream and preserve backend authentication records during rollback.

## 1.0.1

- Add a movable streaming overlay with Streaming Settings, Keyboard and Stop Streaming.
- Consolidate connection details on the dashboard and add Favorites to the responsive action search.
- Synchronize shared Favorites and configuration through Manager change notifications and foreground recovery.
- Recognize authorized physical controller reconnections during the resume window and retain wake preferences across identifiable USB port moves.
- Add Retry Wake Setup and Remove Device with current USB topology checks and ownership-aware restoration.

## 1.0

First release of Bazzite Companion Manager. BCM uses the same application version on both branches. The package uses semantic version 1.0.0.

- Manage system, audio, Bluetooth and display actions. Configure keyboard and controller shortcuts, SSH commands, aliases and custom actions.
- Use BCM Remote on Local HTTP, Local HTTPS and Tailscale HTTPS independently or simultaneously. Pair approved devices, synchronize mappings and settings, manage favorites and use the clipboard.
- Stream the desktop through Sunshine and Moonlight Web Stream. Use the approved LAN address for browser mDNS host candidates when establishing WebRTC. Preserve temporary layouts and audio routing through stop and recovery.
- Configure Ethernet wake, controller wake and per-receiver Game Mode preferences. Distinguish wake attribution from Steam Game Mode startup.
- Open the Decky mapping pages on Preferred Controller and navigate manually through the shared controller mappings.
- Install, update and remove BCM under its own launcher, service names, data, pairing, PWA and Decky identities. Preserve shared services and other plugins during cleanup.
- Use the User Guide, Game Mode compatibility guide and controller wake instructions for supported combinations and hardware limits.
