# Desktop Manager

**Dashboard** summarizes the Manager, installed components, Remote connections and paired devices, system health, streaming and recent transfers. Open **System Management → Diagnostics** for service and dependency inventories. **Not checked** means a host check has no result yet. Select **Run Checks** to verify the current state.

Use **Refresh status** after changing the installation in Konsole. **System Management → Diagnostics → Run Checks** reports the status of each detected unit. **System Management → Install & Updates** controls which editors and actions are available. The optional LAN service and controller readers can run after the desktop window closes.

The sidebar groups nine pages: **Dashboard**; **Remote**, **Displays**, **Controllers** and **File Transfer**; **Actions** and **Shortcuts**; **System Management** and **Guides**. Returning from another page opens the default tab, or the first available tab if that feature is unavailable. Direct links open their target tab. Refreshing status keeps your current tab.

The Manager starts maximized by default and follows the desktop light or dark preference. The sidebar highlights the current page. The native window normally keeps a minimum of 860 × 600 logical pixels, with a lower limit when the screen work area is smaller. Independent cards share a row when there is room. At smaller window widths the page uses fewer columns and keeps editors, display previews and logs readable. The **Operation Log** appears above the current page and can be dismissed.

On **Displays**, select a monitor in the layout preview to edit its settings beside or below the preview. **Save profiles** stores edits. **Apply this layout** changes the active displays. Expand **Profile tools** to import, export, preview commands or delete the selected profile.

## Keyboard shortcuts

Install keyboard support and the feature you want to control. In **Aliases & SSH**, give the target an alias. Open **Shortcuts → Keyboard**; shortcut rows stay compact with the name, action, keycaps and enabled state visible. Expand a row to edit it, choose a letter or F1–F12 with two or three of Ctrl, Alt and Shift, or select **Record Shortcut** and press the combination directly. Press Escape to cancel recording. Recording rejects combinations with fewer than two modifiers or a duplicate assignment, and while recording or editing it does not activate registered actions. Enable the shortcut and save. The listener reloads saved changes automatically. Check overlap warnings against KDE global shortcuts if another application also responds.

Use **Export keyboard** to back up your shortcuts before restoring defaults.

## Audio, Steam and system actions

| Feature | What you can do |
| --- | --- |
| Audio and media | Cycle the output or microphone, adjust volume, mute, pause playback or change tracks. Enabled USB controller outputs and supported Bluetooth DualSense and DualSense Edge headphone outputs appear as standard PC audio devices and take part in output cycling. Use a display profile to select audio together with a screen layout. |
| Steam | Refresh the Steam interface, close the current game, restart Steam or restart its Gamescope session. Game Mode recovery actions require an identifiable active session. |
| Session | Switch between Plasma and Game Mode on supported Bazzite images. A session change can close the current game or application. |
| System and power | Control Wi-Fi and Bluetooth, suspend, reboot or power off. Restarting the display manager requires the authorization included with System Features and ends the graphical session. |
| Clipboard | Use Remote, SSH commands or configured shortcuts to copy, paste or send text. Focus the intended field before pasting. |

## Run Actions

Search by name, category or command in **Actions → Run Actions**, then preview or run the selected action. Ordinary actions use the primary **Run Action** control; only operations that end or interrupt your session ask for confirmation. **Run Registered Command** is available in the expandable advanced section and accepts only registered commands and aliases, never arbitrary shell input. **Aliases & SSH** shows the saved alias or full command for each installed action.

With the power component installed and enabled, **Run Actions** shows a compact **Sleep Timer** card with the current status and remaining time. Choose 15, 30, 60, 90 or 120 minutes to suspend the PC after a delay, or select **Cancel** to stop a pending timer. The remaining time refreshes every 30 seconds. Starting a new timer replaces the current one.

## Shortcut reference

Open **Shortcuts → Reference & PDF**. The **PDF Export Sections** checkboxes select any combination of installed control methods for **Download selected PDF**, independently from the **Saved Mappings Preview** selector below. The preview shows one section at a time at full width; SSH Commands previews are grouped by category with copy buttons for saved aliases and registered commands.

## File Transfer

Install **Remote** to enable **File Transfer**. **Send Files** and **Receive Files** appear together at the top. Drag files from your file manager onto the drop zone or select **Choose Files**, review the list, choose a paired recipient and select **Send Files**. Only paired devices with File Transfer permission appear as recipients. Dropped files are validated and staged privately on this PC before sending; host paths are never accepted from the browser. Under **Receive Files**, select **Choose Folder** to use an existing writable receive folder or **Open Folder** to see completed files. New inboxes default to **Bazzite Companion** under Downloads while existing **BCM** or custom folders stay unchanged. Active and pending transfers and Transfer Activity appear below. Open **Storage Settings** for offer retention, temporary storage usage and **Clear Temporary Files**.

[File Transfer and browser downloads](remote.md#file-transfer) · [Steam Game Mode compatibility](GAMEMODE.md)


## Manager Settings

Open **System Management → Settings** for installed features, appearance and configuration backup.

Settings groups System Features, Additional Interfaces and Input Methods. Each group shows what is installed and what is enabled. Disabling a feature keeps its configuration and blocks its operations across Bazzite Companion. Open **System Management → Install & Updates** from this group to install, repair or remove packages.

Choose **System Default**, **Light**, or **Dark** under **Appearance**. The change applies immediately in the Manager. It keeps the KDE theme and Remote's appearance independent. Use **Start maximized** to choose how the native window opens. **Reset Appearance** restores these two preferences. KDE and the compositor decide where to place windows and native file dialogs.

Use the switch beside Remote, Controller Input or Keyboard Shortcuts to pause or resume that feature. **Remote features** manages Remote Input, Remote Streaming, remote Clipboard and File Transfer independently. Remote closes capture and restores displays before stopping. Finish any active file transfers first. **System Management → Diagnostics** provides the detailed service and dependency status.

Use **Controllers → Devices** for names, classification, battery and audio. Expand a receiver to inspect its own settings. **Wake on Controller** controls wake and Game Mode after wake. Under **Shortcuts**, search **Controller Mappings** or **Keyboard** and filter by enabled state. Saving includes hidden rows. **Reference & PDF** shows saved mappings.

The **Actions** page has **Run Actions**, **Custom Actions** and **Aliases & SSH**. **Custom Actions** lists registered actions first and uses one **Add Action** workflow with **Import Script**, **Add Variant** and **Register Existing Script** methods. **Aliases & SSH** starts with all action categories collapsed, preserves manual expansion while searching and restoring prior states during the visit, resets categories and technical details to collapsed after leaving or switching tabs, and keeps the saving controls in a sticky top bar. Each compact alias row distinguishes saved and pending alias values, exposes copy controls and keeps full commands and action IDs in expandable technical details.

The **Remote** page has four tabs: **Connections**, **Paired Devices**, **Wake-on-LAN** and **Streaming**. **Connections** shows Local HTTP, Local HTTPS and Tailscale HTTPS together; certificate and DNS setup and advanced settings are inside the Local HTTPS card. **Paired Devices** places **Pair Device**, open by default, beside the device list, with compact rows and expandable permissions. **Wake-on-LAN** shows Ethernet adapter status and controls. **Streaming** groups **Streaming Configuration**, **Hardware & compatibility** and **Sunshine Service Management**. For managed Sunshine, Hardware & compatibility shows detected GPU and driver, active session, recommended and effective encoders, codec capabilities, Sunshine status and collapsible hardware diagnostics. Streaming Configuration has the video encoder, graphics adapter and capture method plus collapsible **Codecs & HDR**, **Quality & Performance** and **Encoder-Specific Tuning** groups. Encoder tuning shows only controls for the selected or automatically resolved encoder. **Save Settings** stores managed changes for the next stream start; **Restore Recommended Defaults** resets only managed streaming preferences. Compatibility warnings explain unsupported choices. Reused external Sunshine installations keep their own configuration and show only their pairing fields.

You can configure **Wake-on-LAN (Ethernet)** under **System Management → Settings** when Remote is absent. If Remote is installed, the **Wake-on-LAN** tab on the Remote page shows the same Ethernet settings.

**Storage Settings** under **File Transfer** controls the expiry of future outgoing offers. Seven days is the default. **Clear Temporary Files** cancels waiting outgoing offers and removes their staging copies. It leaves source files, received files and already saved downloads in place. The button is separate from **Clear Activity**.

**System Management → Settings → Configuration Backup** exports or restores your display profiles, controller mappings, keyboard shortcuts, action aliases, favorites, custom action metadata and feature activation states in one JSON file. Previewing a backup validates all sections and highlights any custom scripts that need to be imported on the PC first. Paired devices, TLS certificates, DNS tokens and custom script files are excluded.

## Transfer Activity and live updates

The three recent entries on **Dashboard** update automatically from the same queue as **File Transfer**, including activity from Remote. The file page also lists every active or waiting file. **Clear Activity** clears the recent display while preserving the queue. Later events can appear again for a file that remains active.

The Manager listens for changes to pairing, device permissions, saved profiles, mappings, aliases and transfers while visible. Hardware events refresh the relevant display and controller sections, including controller connection, battery and charging changes. A bounded fallback rechecks service and connection status. Unsaved fields remain in the open editor. Expandable sections keep your open or closed state during refreshes on the same page or tab, while leaving the page or switching tabs resets them to their intended defaults, including collapsed action categories, device details and advanced settings.

## Guides

Open **Guides** to read the manual. Toggle **Guide index** for more reading space. Use **Copy code** above a command block to copy it. Use **Guide** at the top of any page to open the relevant topic. The index and search cover setup, permissions, controllers, shortcuts, profiles, audio, file exchange, streaming, maintenance and troubleshooting. The guide index scrolls independently, and each article starts with a compact collapsible **In this guide** table of contents. Selecting a guide opens it at the top. Selecting a heading takes you straight to that section. You can select and copy commands. Wide tables and code blocks scroll within the guide when needed. The standalone PYZ contains the manual for offline use. Optional external links can open the system browser.
