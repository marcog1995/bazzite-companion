# Display profiles and audio

In **Displays**, select **New Profile** or **Capture current layout**. Profile names can include capital letters and internal spaces. The layout preview is the main view: drag displays to arrange them, or select a display in the preview or monitor list to edit it. Disabled displays and detected displays not yet in the profile remain available in the selector and are marked there. Only the selected monitor's form is shown, with Enabled, Primary, HDR, rotation, resolution and refresh rate, scale and position. Select **Save profiles** to keep changes or **Apply this layout** to activate it; the preview alone never changes physical displays. **Preview commands** shows the generated commands.

In Remote, each display in a profile has three states. **Enabled** shows the configuration fields, including a detected or custom mode. **Disabled** turns that display off when applied. **Unchanged** preserves its current PC state and leaves it out of the saved profile. Keep at least one display enabled in each profile.

Each profile can switch the audio output together with the display layout. **Profile Audio Output** is expanded by default; collapse it to free space and use it to scan for and select a device, capture the current output, test a switch or move active streams. While you remain on the Displays page, background refreshes keep your open or closed choice; leaving the page resets it to the expanded default. In Remote, open **Audio actions → Scan audio outputs** to switch live playback independently of a profile.

| Audio mode | Behavior |
| --- | --- |
| Automatic | Restore the captured output if available. Otherwise, use the enabled display's HDMI or DisplayPort audio when available. |
| Follow enabled display audio | Use the audio output associated with the primary enabled display. |
| Selected audio device only | Use the selected device when connected. |
| Keep current audio | Apply the display layout while keeping the current audio output. |

Use **Capture current audio** to save the active device or **Test audio switch** to try the selected output. Enable **Move active audio streams** to move playback to the selected device.

Controller audio configuration lives in **Devices & Wake → Devices → Device details → Audio Configuration**, which opens expanded by default within the device details and has its own remembered state. When **Controller Audio Output** is enabled for a USB DualSense, DualSense Edge, DualShock 4 or official Sony USB Wireless Adaptor, or for a Bluetooth DualSense or DualSense Edge 3.5 mm headphone connection, the controller appears naturally as a standard PC audio output in the Manager audio selector, Remote **Audio actions**, **Displays** profile audio and **Cycle audio output**. Bluetooth DualSense outputs use a managed `bcm_dualsense_bt_*` PipeWire sink that tracks KDE, Steam and `wpctl` volume and mute controls. Disabled controller cards stay out of these lists. Virtual Sunshine streaming sinks remain excluded from normal output selection and cycling. Enabled controller outputs work the same way in Desktop Mode and Steam Game Mode.

From a terminal, use `display-profiles capture NAME` to capture a profile, `display-profiles capture-audio NAME` to update its audio and `display-profiles audio-list` to list live outputs. Use `display-profiles preview NAME` to review the commands and `display-profiles apply NAME` to apply the layout. Put names containing spaces in quotes, for example `display-profiles apply "Living Room"`.

## Display replication and VRR / Adaptive Sync

Choose **Unchanged** to leave a setting out of the profile. For example, **HDR → No** turns HDR off, while **HDR → Unchanged** leaves it as it is. Clear both position fields to omit the coordinates. Scale is shown as a percentage. Saving a profile keeps the underlying factor even when the displayed percentage is rounded.

Both Manager and Remote display editors expose **Replica of** (native KScreen `mirror`) and **VRR / Adaptive Sync** (`vrrpolicy`: Unchanged, Never, Automatic or Always) with synchronized validation and preview rendering. Selecting a replication source disables independent coordinates and Primary selection on the mirrored follower while preserving coordinates when switching back to **None (Independent)**. Self-replication, disabled sources and chained/circular replication are rejected.

## Game Mode Display

Open **Displays → Game Mode Display** in Manager (or the synchronized **Game Mode Display** panel in Remote) to configure the default output used when entering Steam Game Mode via `~/.config/environment.d/90-bcm-gamemode-display.conf` (`OUTPUT_CONNECTOR=<output>,*`, preserving automatic fallback if the monitor is unplugged). Leave **Automatic (Bazzite default)** to preserve standard Bazzite behavior. Because `gamescope-session-plus` has no reversible live connector-swap API, changes take effect on the next Game Mode start. Quick Access **Select Display** detects Desktop Mode vs Game Mode automatically and routes to the matching backend safely.

## Native Bazzite HDMI-CEC

Open **Displays → HDMI-CEC** in Manager (or the **HDMI-CEC** panel in Remote) to inspect Bazzite's native HDMI-CEC state (`CEC_MODE=native` with `cecd.service` / `steamosctl`, or `CEC_MODE=dgpu` with `cec-ctl` / USB adapters). Power, standby and audio commands require a kernel CEC adapter and `cec-ctl`. **Select Input** requires an active native service with `steamosctl` or a direct adapter with a valid HDMI physical address. Detecting a USB adapter alone does not establish that commands can reach the TV. After changing adapters or service settings, select **Refresh CEC status** to check again immediately. If a scan fails, check adapter access and retry. An empty scan means the scan completed without finding any devices. Disabling HDMI-CEC hides and deactivates those actions without deleting saved mappings or routines.
