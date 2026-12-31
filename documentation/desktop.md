# Desktop Manager

Open a page from the sidebar to start at its default tab. Search results can open a specific tab. Expand a section to see its controls. Closing a page resets its open sections and previews. Saved settings are independent of these controls. If a save fails, correct the highlighted problem in the editor and try again.

## Dashboard

**Dashboard** summarizes the Manager, installed components, Remote connections and paired devices, system health, streaming and recent transfers. Open **System Management → Diagnostics** for service and dependency inventories. **Not checked** means a host check has no result yet. Select **Run Checks** to verify the current state.

Use **Refresh status** after changing the installation in Konsole. **System Management → Diagnostics → Run Checks** reports the status of each detected unit. **System Management → Install & Updates** controls which editors and actions are available. The optional LAN service and controller readers can run after the desktop window closes.

## Navigation

The sidebar groups ten pages.

- **Overview** opens **Dashboard**.
- **Devices & Connections** contains **Remote**, **Displays**, [Devices & Wake](devices.md) and **File Transfer**.
- **Automation** contains **Actions**, **Apps & Automation** and [Shortcuts](shortcuts.md).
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

With the power component installed and enabled, **Run Actions** shares the PC deadline with the Remote timer indicator and shows a compact **Sleep Timer** card with the current status and remaining time. Choose **Suspend** or **Shut down**, then select 15, 30, 60, 90 or 120 minutes, or select **Cancel** to stop a pending timer. The remaining time refreshes every 30 seconds. Starting a new timer replaces the current one. The countdown pauses while the PC sleeps. If the timer status is unknown, retry cancellation.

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

On wide windows, results use two columns in reading order. Both columns share one scrollbar. In Scheduled Actions, **Date** and **Time** use the PC clock.

Open **Apps & Automation** and choose a tool. On a paired device, grant **Apps and automation** under **Remote → Paired Devices** only to trusted devices. This requires Shared settings, PC actions and Custom actions. Manager and authorized Remote clients share entries. Editing a PC entry from Remote preserves PC ownership.

- **App Launcher** searches visible desktop entries, including exported Flatpak apps, and installed Steam games. Launching an app requires a desktop session. Steam games use Steam's launch request. A successful request cannot guarantee that the game will start. Steam shortcuts and library entries with the same AppID appear once. Choose **Saved** or **All Applications**. Combine **All**, **Games** or **Apps** with search. Use Play to launch, the pencil to rename a saved entry and × to remove it. Renaming retains shortcut bindings. Removing a saved entry leaves the application installed. Manager and Remote show local app and Steam icons where available. Removal clears direct assignments and pauses dependent automations. Quick Panel offers launch controls only. Use the star to save and register an app in one step.
- **Routines** run a sequence on demand. Name the routine, add registered actions or saved apps, then use the arrows to order the steps. Delay is the wait before a step. For example, choose an audio action, then a Game Mode action. Use registered variants for fixed arguments. Review warnings before saving.
- **Scheduled Actions** run a sequence once, daily or on selected weekdays. Use PC-local time. The editor accepts 930, 9:30 or 09:30 and defaults to today on the PC. Ordinary runs must start within the scheduled minute. Disruptive actions have a ten-second window. The PC must be awake with the Remote service running. Missed times are skipped, including missing spring clock times. A repeated autumn time runs only once.
- **Automations** lists all rules. Filter by **System & Devices** or **Startup & Wake**. For **Device connected** or **Device disconnected**, choose **Any Device**, **Device Type** or **Selected Devices**. The first inventory sample establishes a baseline. Use **Add condition** to check the current session and **Execution Delay** to wait before starting.
- Use [Startup & Wake](devices.md#wake-on-controller) for rules that run once per boot after login, after a completed suspend, or both. General automations can also watch Steam games, session transitions and streaming leases. Stream start accepts built-in audio commands only. Stream end waits for display and audio recovery.

### Sequence settings and Preview

Choose the eye (**Preview**) on an automation, routine or scheduled action, including a disabled one. Inside the editor the diagram reflects unsaved settings. Follow the arrows and expand routine and retry details. Preview reads the current catalog without running actions, saving or adding to Recent runs. **Check sequence** separately verifies the references with the PC.

The **When** menu groups session, startup and wake, device, application and game, streaming and Remote, and display, network and power events. Choose **After Startup**, **After Wake** or **After Startup or Wake** and set **Detection** to **Always**, **Device Present** or **Device Not Present**. Startup includes devices already connected at login. Wake checks reconnections during the six seconds after resume. A confirmed match can start immediately. A pending device filter that can only request the same switch need not delay it. Potential conflicts, session-dependent checks and preparation steps still require coordination. Absence requires a complete, successful observation window.

Choose one **When** event. Use **Add condition** to check PC state before **Then**. **All (AND)** requires every condition. **Any (OR)** requires at least one. Add one subgroup of up to two conditions to combine them. For example, require Desktop Mode and either a connected controller or an active audio output. Remove the last condition to remove its subgroup. With no conditions, this check always passes. With Then alone, checks follow the initial and first action delays. Open **Advanced Options** for **Execution Delay**. For Startup & Wake, **Only run in** requires the mode at startup or before sleep, even with **Any (OR)**. Time ranges use PC time and can cross midnight. An unknown result skips execution if the other conditions cannot decide the outcome.

Select **Audio Device** under device events for connection changes. Display events track physical connections. Display Profile changed requires a confirmed matching Standard layout on KDE Wayland. Application events identify unique desktop executables and exported Flatpak apps. The first detected instance starts the app event and the last one closing ends it. Apps already open when monitoring starts set the baseline. Use Steam game events for Steam titles.

On supported Plasma Wayland desktops, **System Idle** fires once per idle period. **System Active** follows activity after the selected threshold. The Remote service uses compositor notifications, including idle inhibitors. Timing restarts after resume or provider changes. You can edit, rename and re-enable existing idle rules in Game Mode. Monitoring resumes with a fresh baseline on a supported desktop. Monitoring pauses during detected games, Remote Input and streaming. Controller activity outside recognized games may go unnoticed.

Network events follow NetworkManager connectivity. Power and low battery events depend on reported hardware. Low battery requires discharge below the threshold and rearms at or above it. Remote connections track sustained foreground update subscriptions and tolerate brief interruptions.

Expand **Automation details** to inspect delays, conditions and targets. **Recent runs** keeps the latest five runs per automation on the PC, including failures and skips. Manager and Remote share the same history. On first access after updating, the PC permanently removes older runs and keeps the full trace and timings of the remaining entries. Quick Control App Launcher keeps the launch controls and search without history. Preview and read-only actions stay in manual Actions. Replace removed actions before enabling a sequence. **Check sequence** warns about offline devices. You can keep their saved names and selections. Each device step checks its target after its delay and briefly waits for it to connect. A nested routine whose conditions are false is skipped and the next step runs.

With at least one **If** condition, choose **Add Else** to handle a false result. For example, on entering Desktop Mode, check whether your headphones are disconnected. In **Then**, select the speakers. In **Else**, select the headphones. BC checks for reconnecting devices before deciding. With both branches, conditions run after Execution Delay and only the selected branch applies its action delays. Unknown state skips the rule. A failed Then action never starts Else. Once audio settles, a different confirmed default makes **Audio Output is active** or **Audio Input is active** false even if your device is offline. An unknown or ambiguous default cannot select Else.

Choose a **Failure policy** for each action. **Required** stops execution on final failure and is the default. **Continue on failure** records the error and runs the next action. Permission changes, cancellation and safety checks still stop execution.

For example, after Wake, make a headset selection optional if a missing headset should leave the speakers in use and still allow the Game Mode switch. With retries enabled, an unavailable audio step can wait for the switch and retry the same device afterward. A required audio step must succeed before the switch. An intervening unknown action or another selection of the same resource prevents deferral.

**Auto Retry** is available for output, microphone, Desktop display and Game Mode display selections. **Automatic** is the default for existing and new actions. It tries immediately and checks temporary failures again on availability events or at increasing intervals for up to three seconds, six during Startup or Wake and ten for output selection in a Desktop Mode entered rule. **Off** tries once. **Custom** allows 1–10 extra tries 0.1–10 seconds apart, with at most 60 seconds of configured waiting. Delay runs once per action. A newer selection supersedes pending attempts. Configuration Backup preserves both branches and their settings.

**Recent runs** shows **Completed**, **Completed after retry**, **Completed with errors** or **Action failed** with branch, attempt and timing details. Unconfirmed requests stay separate. A recovered attempt leaves a record without counting as a final failure.

**Select Audio** shows the system output name alongside the active port. A graphics card can serve multiple screens. Check the screen name and port number before saving a TV action. If the driver exposes an output without a usable port, **Default device only** sets and verifies the default device only. This cannot confirm audio at a specific screen. Unused ports are hidden from the automation editor. Saved devices remain listed while offline.

For Bluetooth headphones, choose the playback port you want. During login the audio service can publish a card before its profiles and outputs. BC checks the same card and port again and can restore an available playback profile. A hands-free output does not replace a saved stereo port. If Recent runs reports a missing route and the output stays absent in system settings, reconnect the device and check its playback profile.

For a TV that only exposes audio in Game Mode, use **Select Game Mode Display** (Required), **Select Audio Output** (Continue on failure), then **Switch to Game Mode** (Required). Saving the display leaves the Desktop layout unchanged. The PC can activate a compatible inactive audio profile. With Automatic, an unavailable optional selection can defer its retries until a relevant display or session change succeeds. BC verifies the same target again. A connected display alone cannot confirm a usable audio route.

A failed rule leaves independent rules eligible. Matching session switches run once after preparation. Incompatible requests stop the switch. All entries belong to the PC. Losing the creating device’s authorization blocks unattended execution. After a restore, removal or new pairing, review each blocked entry. In Manager or an authorized Remote, choose **Recover** to use the current authorization. The entry stays disabled. Review the steps, recover any dependent apps and routines first, then choose **Enable**. Edit expired schedules before enabling them.

### Building a sequence

Add steps directly to each editor. Choose **Select Audio Output**, **Select Microphone**, **Select Desktop Display** or **Apply Display Profile** for the current desktop. **Select Game Mode Display** saves the connector for the next Gamescope start. A detected TV may stay disabled in the current Desktop layout. Known targets can be selected offline. The PC must identify the selected display when the step runs. Place it before **Switch to Game Mode**. Place the session switch last, including inside a routine. Use **Check sequence** to verify references without running the actions.

Only enable triggers you understand. Scheduled Actions and Automations work with both interfaces closed. A new monitor establishes its baseline before reporting changes. Brief events between samples can be missed. Steam, session, device and streaming events have a one-minute cooldown, as do profile changes. After Wake rules run at most once per completed suspend cycle. Select **Disable** to stop future triggers. Use **Refresh** to see results and **Recent runs** for the last five executions per entry. Busy or unavailable operations are skipped. A failed required step stops the routine. An action that launches another process can complete before that process finishes.

Sequences allow 16 steps, up to 60 seconds per delay and two minutes of total delay. Routines cannot contain routines. Put custom and disruptive commands last, except for supported display and session steps. **Stop** cancels remaining steps when the current operation returns. Use **Disable** to pause an entry without removing assignments and **Enable** to resume it.

### Reuse an app or routine

Use the star for an app or **Save as action** for a routine. You can also register previously saved entries. Use the resulting action in Run Actions or Remote Favorites. Review or edit the automatically assigned alias in **Aliases & SSH** to use keyboard, controller, Decky and SSH workflows. Apps and routines keep their readable names even when you change the SSH alias. Saving a reviewed edit keeps existing assignments. Review dependent schedules, profiles and integration grants after changing the sequence. Deleting a saved app or routine removes its generated actions, alias and direct assignments, and pauses automation that uses it. External Integrations require a separate explicit grant. Remote users need the appropriate permissions.

## Desktop & Appearance

**Check for updates on startup** is in [Install & Updates → Manager & Updates](installation_and_updates.md#new-versions). Disabling it keeps the periodic and manual options available.

In Quick Panel, choose **Search Actions** to find a command by name or alias. Choose **Devices & Wake** to open the full device page. **Select Audio** includes both playback and microphone selection.

Under **System Management → Settings → Desktop & Appearance**, choose the theme (**System Default** automatically follows KDE Plasma's effective color scheme via XDG Desktop Portal / `kdeglobals` and updates live without restarting Manager; explicit **Light** and **Dark** overrides are preserved), Dashboard metrics, desktop alerts and startup behavior. Enabled services start independently. Login startup controls only the Manager window. Enable **Start in the tray at login** to keep WebViews unloaded until you click the tray icon. With **Open compact Quick Panel from the tray icon** enabled, left-clicking the tray opens a customizable compact dashboard with live System Status, Quick Access (including optional Select Audio and Select Display buttons), Favorite Actions, Display Profiles, connected Controller batteries, and verified Remote/Streaming listeners. Select **Edit** inside the Quick Panel to show, hide, reorder or reset panels; panels for uninstalled components hide automatically. Select **Expand** (or right-click the tray icon) to open the full Manager window. App Launcher, Select Audio, Select Display and Sleep Timer open in a window over Quick Panel. Scroll inside the window and choose **Close** or press `Esc` to return to the same place. With no window open, press `Esc` or click `×` to hide Quick Panel. Save changes. **PC Status** reads supported Linux counters every two seconds while visible. Manager and Remote share recent samples. CPU utilization needs two samples. Storage shows used and total space plus free space. Some graphics drivers and sleeping GPUs do not expose live metrics.

**Currently Playing** checks Steam's active game processes, including supported non-Steam shortcuts, even when the game started before Manager opened. It verifies the executable or game-session evidence and checks Steam headers, library capsules, per-game cache folders and custom grid artwork. A controller icon stands in for missing artwork. The duration is the process age. App Launcher games require a matching desktop game entry. In Game Mode, Steam shortcuts without a desktop entry can also be identified by their exact executable, Steam process and Gamescope window. Shared launchers, emulators and apps that hand off to another executable may be omitted. Media playback remains in Remote Media Controls.

Save your progress before confirming **Quit Game**. This can force the game to stop without a save prompt. BC checks the selected Steam processes or the unique App Launcher game service and waits for exit. If identity cannot be verified, no other game is selected. Remote needs **PC actions**. If the game changed or Steam cannot identify the active game, quit from the game itself.

### System tray and startup

Install Manager before choosing login startup. Manager starts on KDE Desktop entry, including when returning from Game Mode. **Start in the tray at login** is enabled by default for new preferences and can be turned off to open the window. Closing to the tray is independent. The login tray waits for Plasma to register its system tray; use the application launcher if the tray is unavailable. In the native WebKit window, click the tray icon to return, or use its menu to open a page or **Exit Manager**. Exiting leaves independent services running. Browser windows and fallback window engines do not offer the native tray controls.

### Desktop Notifications

Enable the categories you want and select **Send test**. The Remote service must be running for event delivery with Manager closed. Select a recent notification to open the corresponding Manager page, such as File Transfer. This requires an installed Manager and desktop action support. Plasma manages history and interruptions. Desktop alerts can include device and received file names. Pairing and a new connection are separate events. Short reconnects are grouped. A low battery warning uses 15%. Browser push preferences are independent. Gamescope may not show desktop notifications.
