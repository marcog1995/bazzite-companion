# Display profiles and audio

## Choose a profile type

Open **Displays → Display Profiles**. In Remote, choose a detected resolution and then one of its refresh rates. Reconnect a missing display before changing its stored mode. Each visit starts on **Standard**. Under **Streaming**, choose the **Base layout** to copy when creating a profile. Expand **Layout preview** to inspect a saved layout. Choose **Edit** to move displays or change the primary display. **Standard** contains desktop layouts, including existing profiles and their audio rules. **Streaming** contains shared, temporary layouts for a virtual screen on KDE Plasma Wayland. Only Standard profiles are available to desktop actions, shortcuts, Quick Panel and automations. Manager opens the main controls on the **Game Mode Display** and **HDMI-CEC** tabs. Remote checks connected displays, Game Mode and HDMI-CEC on entry according to the permissions of this device. Expand a section to inspect its controls.

Standard profiles require all enabled displays. An absent disabled screen stays in the profile. Apply the profile again after reconnecting that screen to disable it.

## Streaming Profiles

1. Detect displays in Desktop Mode. In **Streaming**, select a **Base layout** (**Current physical layout** or a **Standard** profile) and choose **New Profile**. The copy is independent of the starting layout and leaves the desktop unchanged.
2. Saved profiles appear in **Saved profiles** with primary, active physical screen and anchor summaries, **Edit**, **Duplicate** and **Delete** buttons, and a collapsed **Layout preview** you can expand on demand.
3. A new streaming profile inherits the primary display from the chosen **Base layout** (falling back to the first active physical screen if the original primary is disabled or unavailable). **Virtual Display** is never made primary automatically; select it explicitly in **Primary** if desired. Only when no active physical display remains does **Virtual Display** become primary. Existing saved profiles keep their explicit primary choices during editing, duplication and application.
4. Select a physical screen. **Include in profile** assigns settings to this screen. Clear it to leave the screen under its current settings. Clear **Active** on an included screen to switch it off after video starts. Set mode, orientation, position, scale and supported colour, mirroring or VRR options. Confirm the identity explicitly if hardware changed.
5. Drag the dashed **Virtual Display** to an edge or choose the reference screen, side, alignment and offset. Keep independent screens touching and avoid overlap. Use mirroring for intentional duplication.
6. Save and check the preview on the intended Remote device. Streaming Settings synchronizes saved profiles automatically. Editing and previewing do not create an output or run Sunshine. Manager illustrates the virtual screen at a reference size. Remote derives the estimate from Display Settings, including Match Device and the usable area. The profile stores the anchor and physical settings only.
7. In **Streaming → Display**, choose **Virtual Display → Physical Displays → Custom Layout** and select the profile. During an active Virtual Display stream on KDE Plasma Wayland, the **Streaming Profile** section offers **Apply Layout** to switch layouts without restarting when supported, while editing the profile opens with no automatic text-field focus and offers **Cancel**, **Apply temporarily** (session only) and **Save & Apply** (checks the saved copy on the PC before applying it). **Apply and Restart** stays separate in **Display Settings** for resolution, refresh rate, scale and Display Area. The desktop returns to its pre-stream state after capture stops. Reconnect missing monitors if recovery is pending. **Delete** removes the shared profile. Devices using it must select again.

Game Mode does not support applying these temporary layouts. For capture requirements and the other physical display modes, see [Remote Streaming](remote_streaming.md).

## Standard profiles

In Manager, choose **New Profile** and enter a unique name. Capital letters and internal spaces are allowed. **Capture current display layout** is selected by default and includes the current audio target when available. Choose **Configure layout manually** to start with an empty layout, then add and enable at least one display.

To update an existing profile, select it and choose **Capture Current Layout**. Check the name before confirming. This replaces its monitor settings, including unsaved monitor edits. It keeps the name, description, audio rules and links from shortcuts, routines, automations and saved actions. Cancelling or a failed capture leaves the profile unchanged.

Drag monitors in the preview to arrange them. Select one to edit its resolution, refresh rate, scale, rotation, position, primary status or HDR. The selector also lists disabled and newly detected monitors. **Preview commands** shows the generated commands.

**Save Profiles** stores all Standard drafts for synchronization with Remote. **Discard Changes** restores the last saved profiles. Neither changes the desktop. Choose **Apply This Layout** and confirm to try the selected layout and its audio settings, even before saving. The draft stays unsaved. Discarding edits does not undo a live switch. To switch back, apply the previous saved layout.

In [Remote](remote_app.md#displays), **New Profile** offers live capture or manual setup. Expand a Standard profile to capture a replacement, save or discard edits. **Apply** beside its name can try the draft before saving. Each display has three states. **Enabled** shows the configuration fields, including a detected or custom mode. **Disabled** turns that display off when applied. **Unchanged** preserves its current PC state and leaves it out of the saved profile. Keep at least one display enabled in each profile.

Each profile can switch the audio output together with the display layout. **Profile Audio Output** opens by default. Use it to scan for and select a device, capture the current output, test a switch or move active streams. While you remain on the Displays page, background refreshes keep your open or closed choice; leaving the page resets it to the expanded default. For independent playback and recording choices, open **Select Audio** in Manager **Run Actions** or Remote **Audio actions**. Both sections show the current device. Choose which defaults to change and leave the other on **Keep unchanged**.

| Audio mode | Behavior |
| --- | --- |
| Automatic | Restore the captured output if available. Otherwise, use the enabled display's HDMI or DisplayPort audio when available. |
| Follow enabled display audio | Use the audio output associated with the primary enabled display. |
| Selected audio device only | Use the selected device when connected. |
| Keep current audio | Apply the display layout while keeping the current audio output. |

Use **Capture current audio** to save the active device or **Test audio switch** to try the selected output. Enable **Move active audio streams** to move playback to the selected device.

Controller audio configuration lives in **Devices & Wake → Devices → Device details → Audio Configuration**. When **Controller Audio Output** is enabled for a USB DualSense, DualSense Edge, DualShock 4 or official Sony USB Wireless Adaptor, or for a Bluetooth DualSense or DualSense Edge 3.5 mm headphone connection, the controller appears naturally as a standard PC audio output in the Manager audio selector, Remote **Audio actions**, **Displays** profile audio and **Cycle audio output**. Bluetooth DualSense outputs use a managed `bcm_dualsense_bt_*` PipeWire sink that tracks KDE, Steam and `wpctl` volume and mute controls. Disabled controller cards stay out of these lists. Virtual Sunshine streaming sinks remain excluded from normal output selection and cycling. Enabled controller outputs work the same way in Desktop Mode and Steam Game Mode.

From a terminal, use `display-profiles capture NAME` to capture a profile, `display-profiles capture-audio NAME` to update its audio and `display-profiles audio-list` to list live outputs. Use `display-profiles preview NAME` to review the commands and `display-profiles apply NAME` to apply the layout. Put names containing spaces in quotes, for example `display-profiles apply "Living Room"`.

## Display replication and VRR / Adaptive Sync

Choose **Unchanged** to leave a setting out of the profile. For example, **HDR → No** turns HDR off, while **HDR → Unchanged** leaves it as it is. Clear both position fields to omit the coordinates. Scale is shown as a percentage. Saving a profile keeps the underlying factor even when the displayed percentage is rounded.

Both Manager and Remote display editors expose **Replica of** (native KScreen `mirror`) and **VRR / Adaptive Sync** (`vrrpolicy`: Unchanged, Never, Automatic or Always) with synchronized validation and preview rendering. Selecting a replication source disables independent coordinates and Primary selection on the mirrored follower while preserving coordinates when switching back to **None (Independent)**. Self-replication, disabled sources and chained/circular replication are rejected.

## Game Mode Display

Open **Displays → Game Mode Display** in Manager (or the synchronized **Game Mode Display** panel in Remote) to configure the default output used when entering Steam Game Mode via `~/.config/environment.d/90-bcm-gamemode-display.conf` (`OUTPUT_CONNECTOR=<output>,*`, preserving automatic fallback if the monitor is unplugged). A configuration backup includes this preference. Restoring **Automatic** clears the managed override. Files containing other settings are protected. Leave **Automatic (Bazzite default)** to preserve standard Bazzite behavior. Because `gamescope-session-plus` has no reversible live connector-swap API, changes take effect on the next Game Mode start. **Select Display** in Manager **Run Actions**, Quick Panel and Remote Quick Access uses the current session. Desktop Mode activates the chosen screen before disabling other physical screens. Game Mode saves the connector for the next session. A saved display profile remains a separate choice.

## Native Bazzite HDMI-CEC

Open **Displays → HDMI-CEC** in Manager (or the **HDMI-CEC** panel in Remote) to inspect Bazzite's native HDMI-CEC state (`CEC_MODE=native` with `cecd.service` / `steamosctl`, or `CEC_MODE=dgpu` with `cec-ctl` / USB adapters). Power, standby and audio commands require a kernel CEC adapter and `cec-ctl`. **Select Input** requires an active native service with `steamosctl` or a direct adapter with a valid HDMI physical address. If no kernel adapter appears, Manager can also discover USB adapters with `cec-client`. A detected adapter can still lack command support. After changing adapters or service settings, select **Refresh CEC status** to check again immediately. If a scan fails, check adapter access and retry. An empty scan means the scan completed without finding any devices. Disabling HDMI-CEC hides and deactivates those actions without deleting saved mappings or routines.
