# Desktop Manager

Open a page from the sidebar to start at its default tab. Search results can open a specific tab. Expand a section to see its controls. Closing a page resets its open sections and previews. Saved settings are independent of these controls. If a save fails, correct the highlighted problem in the editor and try again.

## Dashboard

**Dashboard** summarizes the Manager, installed components, Remote connections and paired devices, system health, streaming and recent transfers. Open **System Management → Diagnostics** for service and dependency inventories. **Not checked** means a host check has no result yet. Select **Run Checks** to verify the current state.

Use **Refresh status** after changing the installation in Konsole. **System Management → Diagnostics → Run Checks** reports the status of each detected unit. **System Management → Install & Updates** controls which editors and actions are available. The optional LAN service and controller readers can run after the desktop window closes.

## Navigation

The sidebar groups ten pages.

- **Overview** opens **Dashboard**.
- **Devices & Connections** contains **Remote**, **Displays**, [Devices & Wake](devices.md) and **File Transfer**.
- **Automation** contains **Actions**, [Apps & Automation](automation.md), [Steam](steam.md) and [Shortcuts](shortcuts.md).
- **Management** contains **System Management** and **Guides**.

Returning from another page opens the default tab, or the first available tab if that feature is unavailable. Direct links open their target tab. Refreshing status keeps your current tab.

A page whose component is not installed stays in the sidebar in a lighter color. Select it to open **Install & Updates**.

The Manager starts maximized by default and follows the desktop light or dark preference. The sidebar highlights the current page. The native window normally keeps a minimum of 860 × 600 logical pixels, with a lower limit when the screen work area is smaller. Independent cards share a row when there is room. At smaller window widths the page uses fewer columns and keeps editors, display previews and logs readable. The **Operation Log** appears above the current page and can be dismissed.

On [Displays](displays_and_audio.md), open **Standard** and select a monitor in the layout preview to edit its settings beside or below the preview. **New Profile** starts from KDE or a manual layout. **Capture Current Layout** replaces the selected layout after confirmation. **Save Profiles** stores edits and **Discard Changes** restores saved profiles. **Apply This Layout** lets you try the selected layout without saving it. Discarding edits leaves the active displays unchanged. Expand **Profile tools** to import, export, preview commands or delete the selected profile.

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

Use **Displays → Display Profiles → Streaming** to plan a temporary Virtual Display layout in advance. Manager labels the preview as illustrative. The paired Remote determines the size. Desktop actions continue to use Standard profiles.

Use **Refresh Audio** or **Refresh Displays** inside the selector to scan again. A scan leaves the live configuration unchanged. Save a layout and its audio settings together under **Displays → Display Profiles**.

Open **Select Audio** to see current playback and recording devices. Choose an output, an input or both, then select **Apply**. **Keep unchanged** preserves that side. **Select Display** switches the desktop to one connected screen or sets the default for the next Game Mode start. Use **Display Profiles** separately to apply a saved layout. The **Audio & Display** card sits beside the action form on wide screens and below it on smaller screens. To pin either selector, open **Quick Panel → Edit → Quick Access**.

With the power component installed and enabled, **Run Actions** shares the PC deadline with the Remote timer indicator and shows a compact **Power Timer** card with the current status and remaining time. Choose **Suspend** or **Shut down**, then select 15, 30, 60, 90 or 120 minutes or enter 1–1440 whole minutes. Press **Start** to begin the countdown. Selecting a preset only changes the duration. Select **Cancel** to stop a pending timer. A manual start replaces the current timer. An automation can only start a timer when none is active. The countdown pauses while the PC sleeps. If the timer status is unknown, retry cancellation.

## File Transfer

Install **Remote** to enable **File Transfer**. **Send Files** and **Receive Files** appear together at the top. Drag files from your file manager onto the drop zone or select **Choose Files**, review the list, choose a paired recipient and select **Send Files**. Only paired devices with File Transfer permission appear as recipients. Dropped files are validated and staged privately on this PC before sending; host paths are never accepted from the browser. Under **Receive Files**, select **Choose Folder** to use an existing writable receive folder or **Open Folder** to see completed files. New inboxes default to **Bazzite Companion** under Downloads while existing **BCM** or custom folders stay unchanged. Active and pending transfers and Transfer Activity appear below. Open **Storage Settings** for offer retention, temporary storage usage and **Clear Temporary Files**.

[File Transfer and browser downloads](remote.md#file-transfer) · [Steam Game Mode compatibility](GAMEMODE.md)


## Manager Settings

Open **System Management → Settings** for installed features and appearance. Expand **Configuration Backup** below **Desktop & Appearance** to export or restore settings.

Settings groups System Features, Additional Interfaces and Input Methods. Each group shows what is installed and what is enabled. Disabling a feature keeps its configuration and blocks its operations across Bazzite Companion. Open **System Management → Install & Updates** from this group to install, repair or remove packages.

Choose **System Default**, **Light**, or **Dark** under **Appearance**. The change applies immediately in the Manager. It keeps the KDE theme and Remote's appearance independent. Under **System tray and startup**, use **Start maximized** to choose how the native window opens. **Use GitHub to find new versions and check update files** controls the [version check](installation_and_updates.md#new-versions). KDE and the compositor decide where to place windows and native file dialogs.

Use the switch beside Remote, Controller Input or Keyboard Shortcuts to pause or resume that feature. **Remote features** opens expanded. Close it to keep it collapsed during refreshes. It manages Remote Input, Remote Streaming, remote Clipboard and File Transfer independently. Remote closes capture and restores displays before stopping. Finish any active file transfers first. **System Management → Diagnostics** provides the detailed service and dependency status.

Use **Devices & Wake → Devices** for names, classification, battery and audio. Expand a receiver to inspect its own settings. Open **Wake Settings → Startup & Wake** to review login and resume rules. See [Shortcuts](shortcuts.md) for controller mappings, keyboard combinations and PDF exports.

The **Actions** page has **Run Actions**, **Custom Actions** and **Aliases & SSH**. **Custom Actions** lists registered actions first and uses one **Add Action** workflow with **Import Script**, **Add Variant** and **Register Existing Script** methods. **Aliases & SSH** starts with all action categories collapsed, preserves manual expansion while searching and restoring prior states during the visit, resets categories and technical details to collapsed after leaving or switching tabs, and keeps the saving controls in a sticky top bar. Each compact alias row distinguishes saved and pending alias values, exposes copy controls and keeps full commands and action IDs in expandable technical details.

The **Remote** page has five tabs including **Connections**, **Paired Devices**, **Wake-on-LAN**, **External Integrations** and **Streaming**. **Connections** shows Local HTTP, Local HTTPS and Tailscale HTTPS together; the Local HTTPS setup checks certificate support before opening its form and resumes after a required restart. Use Configure to revise a saved connection and Enable or Disable for its listener. Advanced manual certificate settings remain available. **Paired Devices** places **Pair Device** beside the device list, with copy buttons for the invitation link and code, compact device rows and expandable permissions. **Wake-on-LAN** shows Ethernet adapter status and controls. **Streaming** groups **Streaming Configuration**, **Hardware & compatibility** and **Sunshine Service Management**. For managed Sunshine, Hardware & compatibility shows detected GPU and driver, active session, recommended and effective encoders, codec capabilities, Sunshine status and collapsible hardware diagnostics. Streaming Configuration has the video encoder, graphics adapter and capture method plus collapsible **Codecs & HDR**, **Quality & Performance** and **Encoder-Specific Tuning** groups. Encoder tuning shows only controls for the selected or automatically resolved encoder. **Save Settings** stores managed changes for the next stream start; **Restore Recommended Defaults** resets only managed streaming preferences. Compatibility warnings explain unsupported choices. Reused external Sunshine installations keep their own configuration and show only their login fields.

You can configure **Wake-on-LAN (Ethernet)** under **System Management → Settings** when Remote is absent. If Remote is installed, the **Wake-on-LAN** tab on the Remote page shows the same Ethernet settings.

**Storage Settings** under **File Transfer** controls the expiry of future outgoing offers. Seven days is the default. **Clear Temporary Files** cancels waiting outgoing offers and removes their staging copies. It leaves source files, received files and already saved downloads in place. The button is separate from **Clear Activity**.

**System Management → Settings → Configuration Backup** exports or restores your display profiles, controller mappings, keyboard shortcuts, action aliases, favorites, custom action metadata and feature activation states in one JSON file. Review the preview and confirm any missing components. Manager installs them before applying settings. See the [restore instructions](configuration_files.md#restore-a-backup) for credentials and service recovery. Paired devices, TLS certificates, DNS tokens and custom script files are excluded.

## Transfer Activity and live updates

The three recent entries on **Dashboard** update automatically from the same queue as **File Transfer**, including activity from Remote. The file page also lists every active or waiting file. **Clear Activity** clears the recent display while preserving the queue. Later events can appear again for a file that remains active.

The Manager listens for changes to pairing, device permissions, saved profiles, mappings, aliases and transfers while visible. Hardware events refresh the relevant display and controller sections, including controller connection, battery and charging changes. A bounded fallback rechecks service and connection status. Unsaved fields remain in the open editor. Expandable sections keep your open or closed state during refreshes on the same page or tab, while leaving the page or switching tabs resets them to their intended defaults, including collapsed action categories, device details and advanced settings.

## Guides

Open **Guides** to read the manual. Toggle **Guide index** for more reading space. Use **Copy code** above a command block to copy it. Use **Guide** at the top of any page to open the relevant topic. The index and search cover setup, permissions, controllers, shortcuts, profiles, audio, file exchange, streaming, maintenance and troubleshooting. The guide index scrolls independently, and each article starts with a compact collapsible **In this guide** table of contents. Selecting a guide opens it at the top. Selecting a heading takes you straight to that section. You can select and copy commands. Wide tables and code blocks scroll within the guide when needed. The standalone PYZ contains the manual for offline use. Optional external links can open the system browser.

## Apps and automation

Open [Apps & Automation](automation.md) for App Launcher, routines, schedules, presets and conditions. Use [Steam](steam.md) to manage your Steam library, downloads and running games. **Launch Steam** starts the client in your current session. Each **Install** opens a fresh library choice for that game.

## Desktop & Appearance

**Check for updates on startup** is in [Install & Updates → Manager & Updates](installation_and_updates.md#new-versions). Disabling it keeps the periodic and manual options available.

In Quick Panel, choose **Search Actions** to find a command by name or alias. Choose **Devices & Wake** to open the full device page. **Select Audio** includes both playback and microphone selection.

Under **System Management → Settings → Desktop & Appearance**, choose the theme (**System Default** automatically follows KDE Plasma's effective color scheme via XDG Desktop Portal / `kdeglobals` and updates live without restarting Manager; explicit **Light** and **Dark** overrides are preserved), Dashboard metrics, desktop alerts and startup behavior. Enabled services start independently. Login startup controls only the Manager window. Enable **Start in the tray at login** to keep WebViews unloaded until you click the tray icon. With **Open compact Quick Panel from the tray icon** enabled, left-clicking the tray opens a customizable compact dashboard with live System Status, Quick Access (including optional Select Audio and Select Display buttons), Favorite Actions, Display Profiles, connected Controller batteries, and verified Remote/Streaming listeners. Select **Edit** inside the Quick Panel to show, hide, reorder or reset panels; panels for uninstalled components hide automatically. Select **Expand** (or right-click the tray icon) to open the full Manager window. App Launcher, Select Audio, Select Display and Power Timer open in a window over Quick Panel. Scroll inside the window and choose **Close** or press `Esc` to return to the same place. With no window open, press `Esc` or click `×` to hide Quick Panel. Save changes. **PC Status** reads supported Linux counters every two seconds while visible. Manager and Remote share recent samples. CPU utilization needs two samples. Storage shows used and total space plus free space. Some graphics drivers and sleeping GPUs do not expose live metrics.

**Desktop Settings → Dashboard** controls visibility of PC Status and Steam Status. PC Status retains its metric choices while hidden. **Steam Status** includes the current transfer and checks Steam's active game processes, including supported non-Steam shortcuts, even when the game started before Manager opened. It verifies the executable or game-session evidence and checks Steam headers, library capsules, per-game cache folders and custom grid artwork. A controller icon stands in for missing artwork. The duration is the process age. App Launcher games require a matching desktop game entry. In Game Mode, Steam shortcuts without a desktop entry can also be identified by their exact executable, Steam process and Gamescope window. Shared launchers, emulators and apps that hand off to another executable may be omitted. Media playback remains in Remote Media Controls.

Save your progress before confirming **Quit Game**. This runs **Quit active game** with **PC actions** permission in Remote. It targets the active Steam game at execution time. Check which game is active before choosing **Confirm**. An accepted request can take a moment to take effect.

### System tray and startup

Install Manager before choosing login startup. Manager starts on KDE Desktop entry, including when returning from Game Mode. **Start in the tray at login** is enabled by default for new preferences and can be turned off to open the window. Closing to the tray is independent. The login tray waits for Plasma to register its system tray; use the application launcher if the tray is unavailable. In the native WebKit window, click the tray icon to return, or use its menu to open a page or **Exit Manager**. Exiting leaves independent services running. Browser windows and fallback window engines do not offer the native tray controls.

### Desktop Notifications

Enable the categories you want and select **Send test**. **Steam Downloads** covers completed games, the completed queue and detected license prompts. The Remote service must be running for event delivery with Manager closed. Select a recent notification to open the corresponding Manager page, such as File Transfer. This requires an installed Manager and desktop action support. Plasma manages history and interruptions. Desktop alerts can include device and received file names. Pairing and a new connection are separate events. Short reconnects are grouped. A low battery warning uses 15%. Browser push preferences are independent. Gamescope may not show desktop notifications.
