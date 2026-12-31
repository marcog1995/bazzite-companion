# Remote app guide

## Moving between pages

Pages reopen on their first section. Search and Quick Access can take you directly to a specific tool. Opening a group brings its contents into view. Tap **Search Actions** to start typing immediately. Other dialogs wait until you choose a field. A refresh keeps your place on the current page. Returning to Displays starts on Standard, with layout previews closed. Streaming Settings opens on Display outside a session.

Check the message at the top after saving. A local save can still be waiting for synchronization. If saving fails, review the error in the editor and retry before leaving.

## Dashboard

When **No paired PCs** appears, choose **Pair a PC** to open pairing in Settings. A disconnected PC keeps its existing pairing.

The badge beside the PC name shows **Desktop Mode** or **Game Mode** while online. **Connected** means the session is still unknown. **Connecting** and **Disconnected** replace the mode while Remote lacks a live connection. Expand **Sync details** for the last synchronization time. Pending changes and conflicts appear directly in the summary. Select **Sync now** to check immediately or send saved edits.

- Choose **Edit Quick Access** to pin pages, action categories and quick controls. Arrange them in **Dashboard order**. **Start Streaming** starts or resumes playback. **Streaming** opens settings. **File Transfer** opens the sender and **File Transfer Menu** opens the full page. Hidden choices return when access is restored.
- A category shortcut opens its commands. Select **Run** to execute one. **Gamepad** opens the shared fullscreen touch controls (the same component as **Remote Input → Virtual Pad**) without video. Close it to return to the Dashboard.
- Open **Edit layout**. Check the panels you want, use the arrows to reorder them and choose an arrangement. Review the preview and select **Save**. **Reset to default** restores the original arrangement when saved. Panels stack when space is tight. Rotating back restores the saved proportions. Each panel fits its shortcuts to its own width.
- **Favorites** holds individual actions. Add or remove an action using the star in Actions or Search Actions. Favorites synchronize with the PC.
- Select a waiting file to open **File Transfer**.
- When the PC is unreachable and a saved Wake-on-LAN adapter exists, **Copy WoL MAC** copies its MAC address for a wake app or another device.

### PC Status and Currently Playing

Choose **Edit Layout** to show either panel. Select readings under **PC Status metrics**. CPU usage needs two samples. Unsupported readings stay hidden.

**Currently Playing** checks for games independently of Manager. Steam and Gamescope can identify a game even while the Steam menu is open. A shared launcher or a game that changes executable may leave the panel empty. Both panels require **PC actions** and an online PC.

Save your progress before confirming **Quit Game**. This uses **Quit Active Game** and may force the game to stop without a save prompt. Remote needs **PC actions**. If the game changed or Steam cannot identify the active game, quit from the game itself.

### System Volume

Open **Actions → Audio** or add **System Volume** in **Quick Access → Edit Quick Access**. Use **Preview** to check the full row before saving. The slider follows the PC’s default output even when no player is open. Drag to set the level or tap **Mute** or **Unmute**. Changing outputs or adjusting volume on the PC updates the controls together. Use **Select Audio** to choose a playback device or microphone.

Live volume requires an online PC, **System Audio** and **PC actions** permission. Your Quick Access choice stays saved while the control is unavailable.

### Media Controls

Start music or a video on the PC. A compatible player appears on the Dashboard while playing or paused. With several players, **Automatic** favors playing media and recent activity. Choose a player to keep controlling it until it closes.

Use the available playback buttons or drag the progress slider to seek. Controls and artwork depend on the player.

Check the label before adjusting volume. **Application volume** affects only the selected player. Unmute restores its last known level or 50% if unknown. When the player has no writable volume, **System volume** controls the PC’s default audio output, including other applications. Muting the output preserves its level. In a two-column landscape Dashboard where **Quick Access** already displays **System Volume**, Media Controls hides the duplicate **System volume** slider while keeping **Application volume** available when supported.

The panel needs an online connection, **PC actions** permission and System Audio on the PC. It disappears when playback ends. Track details are never saved for offline use.

## Actions

Open a category to see its commands. Select **Run** to perform an action on the PC. Open **Details** for the description, **Preview** and **Copy** where available. **Display status**, **Check session**, layout and audio lists and supported dry runs open a result with **Copy result**.

- Use **Search Actions** in the top bar to find a command by name, category, description or alias.
- In **Audio actions**, open **Select Audio** to see the current output and input. Choose one or both and select **Apply**. Leave either section on **Keep unchanged** to preserve its default. **Refresh Audio** updates the status. Reopen or refresh **Select Audio** to see virtual outputs and microphones created during a stream. You can switch to headphones and back while the streaming output exists. In **Display Actions**, **Refresh Displays** reads connected screens without changing the layout. Enabled USB controller outputs and supported Bluetooth DualSense and DualSense Edge headphone outputs appear as standard playback devices.
- **System**, **Power**, **Sessions** and **Steam** contain controls such as locking the PC, restarting Steam and switching sessions. Read the confirmation before running actions that can interrupt applications.
- Open **Power Actions** to use **Sleep Timer** when **PC actions** permission is granted and the power component is installed and enabled. Search for **Sleep Timer** or use its star to add or remove it from Favorites. Opening it shows the controls. Choose **Suspend** or **Shut down**, then select 15, 30, 60, 90 or 120 minutes, or select **Cancel** to stop a pending timer. Tap the active timer at the top of Remote to review the PC deadline or cancel. **Last known** means the PC has not confirmed the current state. Starting a new timer replaces the current one.
- Use the **Clipboard** category to find text actions. **Open Clipboard** lets you review the text before sending it.

## Apps & Automation

Use the horizontal tabs for **App Launcher**, **Routines**, **Scheduled Actions** and **Automations**. In **Edit Quick Access**, pin **Apps & Automation** for the whole page or use the **App Launcher** quick control to launch an app directly. Previous launcher pins keep their position.

Ask the owner to grant **Apps and automation**, **Shared settings**, **PC actions** and **Custom actions**. In **Apps & Automation → App Launcher**, search **All Applications** and select the star to save an app on the PC. Under **Saved**, rename it or remove the entry without uninstalling the app. Desktop apps need Desktop Mode. Steam games can launch in either mode. **Launching** means the request is pending. **Running** means the PC detected the app.

- Use **Add step** to build a routine, schedule or automation. Delays run before each step. Schedules and automations can reuse routines. Put **Switch to Game Mode** last, even inside a routine. Use **Check sequence** before enabling a rule and **Recent runs** to inspect results.
- **Scheduled Actions** run once, daily or on selected weekdays. The editor starts with today’s date on the PC. Enter local time as 930 or 09:30. Choose a future time for a single run. Missed runs are skipped.
- For **Device connected** or **Device disconnected**, choose **Any Device**, **Device Type** or **Selected Devices**. Use Add condition for session checks and Advanced Options for the execution delay. Choose **Select Desktop Display** for KDE or **Select Game Mode Display** before switching to Game Mode.

The **When** menu groups session, startup and wake, device, application and game, streaming and Remote, and display, network and power events. Choose **After Startup**, **After Wake** or **After Startup or Wake** and set **Detection** to **Always**, **Device Present** or **Device Not Present**. Startup includes devices already connected at login. Wake checks reconnections during the six seconds after resume. A confirmed match can start immediately. A shared session change waits for other pending rules that may need to run first. Absence requires a complete, successful observation window.

Choose one **When** event. Use **Add condition** to check PC state before **Then**. **All (AND)** requires every condition. **Any (OR)** requires at least one. Add one subgroup of up to two conditions to combine them. For example, require Desktop Mode and either a connected controller or an active audio output. Remove the last condition to remove its subgroup. With no conditions, this check always passes. With Then alone, checks follow the initial and first action delays. Open **Advanced Options** for **Execution Delay**. For Startup & Wake, **Only run in** requires the mode at startup or before sleep, even with **Any (OR)**. Time ranges use PC time and can cross midnight. An unknown result skips execution if the other conditions cannot decide the outcome.

Select **Audio Device** under device events for connection changes. Display events track physical connections. Display Profile changed requires a confirmed matching Standard layout on KDE Wayland. Application events identify unique desktop executables and exported Flatpak apps. The first detected instance starts the app event and the last one closing ends it. Apps already open when monitoring starts set the baseline. Use Steam game events for Steam titles.

On supported Plasma Wayland desktops, **System Idle** fires once per idle period. **System Active** follows activity after the selected threshold. The Remote service uses compositor notifications, including idle inhibitors. Timing restarts after resume or provider changes. Monitoring pauses during detected games, Remote Input and streaming. Controller activity outside recognized games may go unnoticed.

Network events follow NetworkManager connectivity. Power and low battery events depend on reported hardware. Low battery requires discharge below the threshold and rearms at or above it. Remote connections track sustained foreground update subscriptions and tolerate brief interruptions.

Expand **Automation details** to inspect delays, conditions and targets. **Recent runs** keeps the latest five runs per automation on the PC, including failures and skips. Manager and Remote share the same history. On first access after updating, the PC permanently removes older runs and keeps the full trace and timings of the remaining entries. Quick Control App Launcher keeps the launch controls and search without history. Preview and read-only actions stay in manual Actions. Replace removed actions before enabling a sequence. **Check sequence** warns about offline devices. You can keep their saved names and selections. Each device step checks its target after its delay and briefly waits for it to connect. A nested routine whose conditions are false is skipped and the next step runs.

With at least one **If** condition, choose **Add Else** to handle a false result. For example, on entering Desktop Mode, check whether your headphones are disconnected. In **Then**, select the speakers. In **Else**, select the headphones. BC checks for reconnecting devices before deciding. With both branches, conditions run after Execution Delay and only the selected branch applies its action delays. Unknown state skips the rule. A failed Then action never starts Else.

Choose a **Failure policy** for each action. **Required** stops execution on final failure and is the default. **Continue on failure** records the error and runs the next action. Permission changes, cancellation and safety checks still stop execution.

**Auto Retry** is available for output, microphone, Desktop display and Game Mode display selections. **Automatic** is the default for existing and new actions. It tries immediately and checks temporary failures again on availability events or at increasing intervals for up to three seconds, six during Startup or Wake and ten for output selection in a Desktop Mode entered rule. **Off** tries once. **Custom** allows 1–10 extra tries 0.1–10 seconds apart, with at most 60 seconds of configured waiting. Delay runs once per action. A newer selection supersedes pending attempts. Configuration Backup preserves both branches and their settings.

**Recent runs** shows **Completed**, **Completed after retry**, **Completed with errors** or **Action failed** with branch, attempt and timing details. Unconfirmed requests stay separate. A recovered attempt leaves a record without counting as a final failure.

**Select Audio** shows the system output name alongside the active port. A graphics card can serve multiple screens. Check the screen name and port number before saving a TV action. If the driver exposes an output without a usable port, **Default device only** sets and verifies the default device only. This cannot confirm audio at a specific screen. Unused ports are hidden from the automation editor. Saved devices remain listed while offline.

For Bluetooth headphones, choose the playback port you want. During login the audio service can publish a card before its profiles and outputs. BC checks the same card and port again and can restore an available playback profile. A hands-free output does not replace a saved stereo port. If Recent runs reports a missing route and the output stays absent in system settings, reconnect the device and check its playback profile.

For a TV that only exposes audio in Game Mode, use **Select Game Mode Display** (Required), **Select Audio Output** (Continue on failure), then **Switch to Game Mode** (Required). Saving the display leaves the Desktop layout unchanged. The PC can activate a compatible inactive audio profile. With Automatic, an unavailable optional selection can defer its retries until a relevant display or session change succeeds. BC verifies the same target again. A connected display alone cannot confirm a usable audio route.

A failed rule leaves independent rules eligible. Matching session switches run once after preparation. Incompatible requests stop the switch. All entries belong to the PC. Losing the creating device’s authorization blocks unattended execution. After a restore, removal or new pairing, review each blocked entry. In Manager or an authorized Remote, choose **Recover** to use the current authorization. The entry stays disabled. Review the steps, recover any dependent apps and routines first, then choose **Enable**. Edit expired schedules before enabling them.

**Enable Wake** needs **Shared settings**. For hardware changes requiring administrator access, use Manager. See [Devices & Wake](#device-inventory).

Remote handles schedules and ordinary events. Controller Input handles startup and resume. The PC retains ownership of its rules. Select **Disable** to pause it or **Refresh** to check results.

## Devices & Wake

Open **Device Details** and use **Hide** to exclude a device from wake and automation selection. **Other Devices** is a category. **Hidden Devices** starts collapsed. Use **Show** there to restore visibility without granting wake. A shared receiver can still wake the PC.

### Device inventory

Open **Devices** to check device types and names. Under **Wake Settings → Startup & Wake**, choose startup after login, resume or both. Select a device condition or run every time. Negative rules wait for the full window. The **Game Mode Switch** preset opens an editable rule. Select individual controllers, including known offline controllers, or keep the Controller filter. Save after reviewing the actions.

### Controller batteries

When connected controllers are reported, **Devices & Wake → Devices** shows a compact **Controller batteries** card while the PC is online. Only currently connected classified controllers appear, each separately with its name (including a custom name set in the Manager), real battery percentage or **Battery level unavailable**, charging or discharging state when reliably reported, and a **Low battery** indicator when the level is low. Disconnected controllers, wireless receivers, headphones, keyboards, mice and other non-controller devices are excluded, and unassociated readings do not appear as controller entries. Disconnecting a controller or losing the PC connection removes the card immediately. Names, battery levels, charging states and connection changes synchronize live through the existing change feed, including a rename saved in the Manager, without re-pairing or manual configuration. **Settings → Host status** lists the same connected controller batteries and association rules.

## Shortcuts

Under **Controller Mappings**, choose a controller and edit the buttons, timing or assigned action. Use **Keyboard Shortcuts** to set key combinations for the PC. Choose **Import / Export Configuration** for JSON files or **Download PDF** for a reference sheet of the selected sections. The available tabs depend on the enabled components.

For on-screen gamepad controls, layout editing and analog stick calibration, open **Remote Input → Virtual Pad** (or enable **Gamepad** inside **Streaming**). Both surfaces share the same synchronized pad and per-PC configuration.

1. Select **Save locally** in the editor.
2. Select **Sync now** to apply the saved changes to the PC, or enable automatic sending in Settings.
3. If both devices changed the same item, choose the version to keep in **Sync Conflict**.

## Displays

Open **Display Profiles → Streaming** to prepare a temporary layout without starting a stream. Use **Detect displays** to update saved hardware information. Choose a starting layout, then **New Profile**. Copying a Standard layout leaves the original intact. Include a physical screen to manage it, then use **Active** to control its power. Drag the dashed Virtual Display to a physical edge, adjust alignment or offset and choose a primary screen. **Edit** also renames a profile. **Duplicate** and **Delete** affect the shared collection. Offline edits use the saved inventory and need synchronization before use. Expand Connected Displays, Game Mode Display or HDMI-CEC for details.

Under **Display Profiles → Standard**, select **Apply** beside a synchronized profile. Open its name to edit the arrangement and save it. **Connected Displays** shows the PC's current outputs and can switch the active display where supported.

Each display has an **Enabled**, **Disabled** or **Unchanged** selector. Enabled shows the layout fields and lets you choose a detected mode or enter a custom resolution and refresh rate. Disabled turns that display off when applied. Unchanged leaves its current PC state outside the profile. Keep at least one display enabled in the profile. Switching states retains the unsaved layout fields in the editor.

Applying a profile requires a connection and a compatible KDE desktop. A profile can move windows or interrupt the picture briefly as monitors switch modes.

## Clipboard

| Button | Destination |
| --- | --- |
| **Read PC Clipboard** | Shows the PC clipboard in Remote. |
| **Copy to Phone Clipboard** | Copies the displayed text to this device. |
| **Send Text to PC** | Types or pastes the displayed text into the focused PC field. |
| **Send Phone Clipboard** | Reads this device's clipboard and sends it to the focused PC field. The browser may require HTTPS and permission. |

Click the intended field on the PC first. **Clear** empties the text field in Remote.

## File Transfer

### Send to the PC

From **Edit Quick Access → Quick Controls**, add **File Transfer** to send files from the Dashboard. Choose one or more files, remove any unwanted selections and tap **Send Files**. Check progress and wait for confirmation. Both this dialog and the full page use the configured receive folder and the same **Transfer Activity** on the PC.

### Receive on this device

Under **Incoming Files**, open a file to preview it or select **Share or Save File**. Use **Back to Remote** to leave the preview. Save and share options depend on the browser and file type. A preview is not a saved download.

After saving, choose **Yes** to remove only the offered copy from the queue, or **No** to download it again. When a browser handles the download, check your saved file first and choose **I saved the file**. Sharing or starting a download does not prove that a file was saved. You can also remove an already delivered item from the queue later. The original on the PC and the saved file on your device stay intact.

## Remote Input

The touchpad fills the available viewport. In portrait, the mouse and Clipboard controls share one full-width row and both keyboard buttons share the next. In landscape, the gamepad, mouse, Clipboard and keyboard controls form a grid beside the touchpad. The mouse, pointer and pad icons have accessible names and tooltips.

Open **Remote Input** to connect automatically. **Stop input** keeps the connection off until you select **Connect to PC**, open the pad or leave and reopen Remote Input.

- **Touchpad** — Drag to move, tap to click or use two fingers to scroll. To drag a window or select text, hold **Left click** and move another finger on the touchpad. Lift the button finger to drop. **Right click** works the same way. The sensitivity slider beside the mouse buttons adjusts touchpad sensitivity.
- **BC Keyboard** — Open the compact category selector for Main, Symbols, Navigation, Function, Numpad, Media and Linux / KDE. Tap a modifier and a key for a physical shortcut using the PC layout. Tap the X when finished. The keyboard appears below the touchpad in portrait and beside it in landscape.
- **Device Keyboard** — Focus a text field on the PC, then tap **Device Keyboard** to type using the phone or tablet. Tap it again or use the keyboard dismissal control. Remote adjusts the controls to the remaining visible space when the device keyboard appears, including a compact touchpad and mouse and Clipboard controls in short landscape viewports. Some games accept physical keys only. Tap **Copy** or **Paste** for PC and device clipboard choices. **Copy** copies the current selection on the PC and **Paste** pastes the PC clipboard. **Copy to Device** transfers a freshly copied PC selection and **Paste from Device** inserts device text into the focused PC application. Cross-device operations require Clipboard permission and an active Clipboard feature. Allow browser clipboard access when prompted, or use the manual text dialog if access is unavailable.

### Virtual Pad

In **Remote Input**, select **Open Virtual Pad** to play without video. Hold **Close** for two seconds or use Back to return to the previous page. Lift your finger or slide off the button to cancel. If Remote Input was already connected, it stays connected.

- Touch anywhere inside a stick area to anchor a relative `(0, 0)` origin directly under your thumb; the visual stick indicator moves to your touch point inside the ring and output starts strictly at zero even if you touch near the edge. Sliding from that origin uses rendered CSS-pixel radii, clamps rigidly at the circular boundary, ignores tiny drift inside the central dead zone (**4%** by default, or none when set to **0%**), remaps the remaining range smoothly onto `[0, 1]` with a Scaled Radial Deadzone so movement starts immediately without a jump, and recenters immediately with zero inertia when you lift your finger or cancel a touch. The smooth progressive curve gives fine micro-movement precision near the center (transparently tuned slightly gentler for Desktop Mode cursor control and responsive in Game Mode without needing an extra mode button) and full speed at the rim. Press **L3** or **R3** to click a stick.
- Steam detects the virtual controller as **BC**. In Game Mode, **•••** opens Steam’s Quick Access Menu through the host input service using Steam’s keyboard shortcuts. Keep the default in-game Quick Access Menu shortcut (Ctrl+Shift+Tab) configured in Steam. Availability depends on Game Mode and the host input service. Combine directions and buttons with multiple fingers. Hold **LT** or **RT** for a full pull, then slide upward for lighter pressure.
- Select **Edit Pad Layout** beside **Open Virtual Pad**. Drag a control to move it or select it from the list. Adjust **Size** and **Appearance → Opacity**, select **Hide**, or choose a hidden control and select **Show**. The layout, including the Quick Access Menu button in Game Mode, is shared by the standalone and streaming pads. Editing sends no input.
- Turn on **Multi-select** and tap the controls you want to move together. Drag a selected control to move the group. Tap again to deselect or use **Clear**. Turn off Multi-select to adjust one control.
- Under **Analog sticks**, choose left or right. Set **Dead zone** to ignore tiny movements, **Sensitivity** for travel and speed and **Response** to choose linear travel or a progressive curve with finer control near center and full travel. At 100%, the visible boundary gives full travel at any stick size. Higher settings reach full input earlier. Drag from the test center to compare touch and output using the same response as the virtual sticks. The values stay local. **Reset this stick** restores its defaults. Select **Done**, then **Save** in the editor.
- Rotate to edit the other orientation. **Reset to Default** resets the current orientation. **Save** applies the layouts to the pad and streaming on this device for this PC. **Cancel** discards your edits.
- Enable **Appearance → Haptics** in the editor for a short vibration on button presses where the browser and device allow it.

Steam menu navigation depends on Gamescope reporting input focus. For video sessions, see [Gamepad during streaming](#gamepad).

For a physical controller, connect it to your device and press a button while the app is visible. The browser must expose a standard gamepad layout. The bottom face button sends A and the right button sends B, regardless of the printed labels. The system may reserve Guide. Remote Input shares one pad between touch and the first supported controller.

## Remote Streaming

### Start a session

1. Choose **Display** and review the PC layout.
2. Select **Video & Quality** and check the stream resolution.
3. Select **Start Streaming**.

The standalone configuration page opens on Display whenever you enter it or return from a stream. Use the horizontal scrollable section tabs to switch sections comfortably in portrait or landscape. Open Settings from the floating controls during playback to access keyboard, clipboard, view and audio. Statistics and video recovery are available in Video & Quality. Streaming keeps a dark background across connecting, reconnecting and app resume to avoid harsh screen flashes, and temporarily hides interactive overlays (**Gamepad** and **Function Bar**) until the video connection is ready while keeping the floating menu button available for Settings or Stop Streaming.

When the PC is waiting for reconnection, reopen **Streaming** on the same connection. **Resume Streaming** reconnects the viewer. **Restore Previous Display Configuration** ends the session immediately. The countdown shows how long the PC will keep the current layout.

### Display and Video & Quality

| Settings | What changes |
| --- | --- |
| **Physical Display** | PC resolution and refresh rate. **Current Configuration** is the default. |
| **Video & Quality** | Stream resolution, FPS and bitrate. **Automatic** recommends a bitrate target. |

Choose Match Display, a preset or supported custom video dimensions. Apply and Restart explicitly reconnects video when needed.

**Display Area** determines where the picture fits on your device.

- **Full Screen** uses the entire available browser viewport, including cutouts and gesture areas where supported.
- **Safe Area (Recommended)** uses the safe edges reported by the browser to avoid cutouts, rounded corners and system gestures. On a device with no reported unsafe edges, it fills the available viewport.
- **Custom** lets you set the top, bottom, left and right margins independently in CSS pixels. Adjust the sliders or enter values directly. The preview shows the excluded edges. Reset Margins clears the current orientation's margins. Portrait and landscape settings are saved separately on this device for the selected PC.

The browser hides system bars in fullscreen when supported. Any space already reserved by the platform is outside the available viewport. Custom margins apply to video and pointer mapping. Floating controls and dialogs use the full system-safe viewport, including space outside the picture. Match Device follows the usable area after its margins are applied. Fixed video sizes retain their aspect ratio and fit inside the selected area. During streaming, Display Area edits update the preview. Select **Apply and Restart** in **Display Settings** to apply them to the video; **Streaming Profile** changes are applied independently via **Apply Layout**. Rotation uses the currently applied portrait or landscape margins. Closing settings keeps pending Display Area edits for this stream. On reopening, expandable panels are closed and the profile selector shows the applied layout. **Save & Apply** synchronizes the profile automatically. Disconnecting discards unapplied Display Area edits.

#### Virtual Display

**Requirement** · Virtual Display requires KDE Plasma Wayland with managed Sunshine and Automatic or KWin capture. Select Match Device or a supported resolution and Automatic, Landscape or Portrait orientation. Open **Display Settings** to change resolution, scale and refresh. Open **Display Area Preview** to inspect safe edges.

| Physical Displays | During playback |
| --- | --- |
| **Keep Current Layout** | Leaves physical monitors as they are at application time, including screens already off. At first startup the virtual screen extends the desktop to the right. |
| **Turn Off** | Disables physical screens after video confirmation. |
| **Custom Layout** | Uses a Streaming Profile for this session. |

Use the plus or pencil with **Shared settings** permission and sync before starting. **Layout Preview** shows the proposed arrangement. Settings on this device supply the virtual size, orientation and scale. The browser remembers its own choice per paired PC. A renamed profile stays selected. Select again if it was deleted.

**Recovery** · The backend saves the original layout before changing it, verifies capture before disabling monitors, and restores physical displays before removing the virtual output.

#### Modes and rotation

If you switch between Desktop Mode and Game Mode, Remote waits for the destination and checks its capture settings before reconnecting. Use **Cancel** while waiting to stop the attempt. Video quality is saved separately. Virtual Display and desktop profiles apply only in Desktop Mode.

**Landscape** and **Portrait** select the preview, margins and capture orientation. If your device cannot lock rotation, the picture fits the local screen while capture keeps its orientation. Search, file selection and keyboard overlays can cover the video temporarily.

Native virtual output uses SDR. Choose 60, 90, 120, 144 or 165 Hz where KDE accepts and verifies the requested mode. Stream FPS is independent. Match Device keeps automatic dimensions within the current viewer’s 2160-pixel height limit to support tall phone displays. Automatic rotation follows the settled usable viewer area and reuses the same screen. The managed capture is reinitialized for a new display mode and the viewer checks the decoded dimensions. If the requested mode cannot be supported safely, Remote attempts to retain the previous stream and reports the limitation. Game Mode keeps physical display settings.

### Floating Controls

Tap the circular floating button for the default control interface, Quick Menu or Function Bar, drag it to reposition it or hold it to open the Function Bar by default. The bar stays visible during interaction. Use its drag handle, Quick Menu or collapse control. Under **Floating Controls**, edit the command selection and order, preview the layout, choose toolbar size, opacity, orientation and snapping. Reset Position keeps your chosen commands. The app remembers the layouts per PC on this device.

| Optional control | What opens |
| --- | --- |
| **Gamepad** | The same virtual pad used during playback. Menus release held inputs. |
| **File Transfer** | Select files, follow upload progress and check the PC’s confirmation. Requires File Transfer permission. |
| **App Launcher** | The shared picker. Desktop apps require Desktop Mode and the launcher needs **Apps and automation**. |
| **Actions** | Open favorites, search all available actions and tap the star to add or remove a favorite. |
| **Select Audio** | The PC output and input picker. |

Choose these under **Long Press Action**, **Edit Quick Menu** or **Edit Function Bar**. For **Keyboard**, hold until **Release** appears, then lift your finger. Moving the button cancels the hold.

#### Function Bar

The **Function Bar** supports both individual commands (such as `Esc`, `Ctrl`, `Tab`, `F1` or a single shortcut) and **expandable command groups** marked with a corner indicator. Tap a group button to open its anchored popover (clamped within the safe viewport in both portrait and landscape), tap another group to switch directly, or tap the same button, outside or **Escape** to close it.

Available groups include **Functions (F1–F12)** (F1–12), **Navigation** (Nav, arrow keys, `Home`, `End`, `PgUp`, `PgDn` — stays open for repeated taps and supports hold-to-repeat on arrows), **Clipboard** (`Copy`, `Copy to Device`, `Paste`, `Paste from Device`), **Shortcuts** (`Cut`, `Select All`, `Undo`, `Redo`, `Alt+Tab`, `Alt+F4`, `Ctrl+Shift+Esc`), **Special Keys** (Keys), **Modifiers** (Mod) (stays open with hold-to-lock), **View Controls**, **Input** and **Streaming**.

In **Edit Function Bar**, use **Single command** + **Add** for individual keys or **Expandable group** + **Add Group** for full groups (shown with a **Group** badge in the list). Both **Edit Quick Menu** and **Edit Function Bar** mark already-added items as disabled **(Added)** to prevent duplicates.

### Display scale

**Scale** under Virtual Display changes the KDE desktop scale from 50–300%, with a 100% default and an effective logical desktop resolution preview. During streaming, select Apply and Restart to apply a new scale. Automatic rotation preserves the applied scale. Physical monitors keep their scaling.

### Mouse & Touch

Choose a touchscreen mode and a separate physical mouse mode in **Mouse & Touch**. Use **Direct Pointer** to position the pointer where you touch or **Trackpad** for relative movement. Check **Cursor Appearance** if the cursor is hard to see.

#### Move View

**Zoom & View** changes only the client picture. Fit is 100%, Zoom reaches 400%, Move View pans and supports pinching, and Reset View appears when the view changes and restores Fit and normal input.

### Gamepad

The streaming gamepad shares the [Virtual Pad](#virtual-pad) layout and stick calibration. Open the pad to collapse floating controls. Tap its icon again to release controls and hide it. Adjust opacity and supported haptics under **Appearance**.

### Picture-in-Picture

Choose **Picture-in-Picture** in the floating controls during playback. Remote asks the browser to open a system video window. If that request is unavailable or refused, the draggable **Mini Player** keeps the stream visible inside Remote. Drag the player to reposition it. **Hide Mini Player** leaves a small button to show it again. **Expand** returns to the viewer. **Stop Streaming** ends the session after confirmation.

On iPhone and iPad, use a Safari tab to try system Picture-in-Picture. Remote uses the in-app player in standalone Apple Home Screen mode. Support also varies by browser on Android and desktop. The system can suspend background playback or close the window. Leaving system Picture-in-Picture while Remote stays hidden can end the stream. Return to Remote to check the session before starting again.

### Keyboard & Clipboard

**Keyboard & Clipboard** opens or hides the device keyboard. Focus the PC field first. Copy, Cut and Paste are PC keyboard shortcuts. Tap Copy or Paste for the menu of clipboard choices beside its button. Paste from Device sends approved phone text for insertion; Copy to Device copies the current PC selection and transfers the verified new text. Cross-device transfers require Clipboard permission and browser access. Keep the PC field focused. Copying identical text requires a new clipboard offer or an X11 selection event. If the application does not publish either, Remote cannot verify the repeat. Sensitive offers and automatic Klipper restores are excluded on Plasma Wayland. If browser access is denied, use the offered manual text box. Toolbar interaction preserves the device keyboard focus where supported. Tap a modifier on the Function Bar to arm it for one combination, hold to lock it and tap again to release. Select the default control interface in Floating Controls. The Function Bar can align automatically with the nearest edge. Both surfaces have their own editable command lists. The floating button and Function Bar hide after five seconds of inactivity. Touch the streaming surface to reveal them. Playing with the virtual gamepad keeps the controls hidden.

On Plasma Wayland with Klipper running, the streaming keyboard and Remote Input's Device Keyboard mark typed text as sensitive to keep it out of history. Each paste allows multiple reads so web fields can request the same text again. Klipper restores the last item it retained. Items excluded from history or stored in other formats may be lost. Typing stops if the current selection is already marked sensitive. Apps that delay reading beyond the temporary selection’s lifetime can still miss text. Without Klipper, typing replaces the PC clipboard. Explicit clipboard commands and Game Mode text entry keep their usual behavior.

### Statistics and troubleshooting

**Video & Quality** shows video statistics and recovery status. Turn on **Statistics** to compare received, decoded and presented FPS during motion. Frame P95 describes longer intervals between expected presentations. Media P95 uses video timestamps. A dash means unavailable. Static scenes can reduce FPS and bitrate. On the Apple Home Screen, expanding the Mini Player releases its extra video output. Amber indicates sustained connection degradation and red indicates severe problems or interrupted video.

#### Reconnection

**Limit** · iOS can suspend or discard Remote. When the PC receives the background notice, it allows up to two minutes for a brief interruption. Returning to the same page resumes the heartbeat and attempts video recovery on the existing session. If the notice cannot be delivered, the ordinary 55-second lease applies. A network change can require a new session. A longer interruption or closed app allows the host lease to expire. Select **Stop Streaming** and confirm to stop immediately. If KDE recovery is pending, choose Retry Display Recovery or Keep Current Display Layout.

## Settings

Choose a paired PC at the top. **This device** groups appearance, navigation, start page and notification preferences. Choose the default start page under Appearance. Explicit links and launcher shortcuts still open their intended destinations. The default falls back to Dashboard when unavailable. The Guide opens the current section when a topic is available. **Selected PC** groups connection preferences, backups, aliases, host information and profiles, subject to your permissions. Expand a heading to edit its settings, then select it again to collapse the section. Open the PC name to change automatic synchronization. Save edits before leaving Settings.

- Expand **Navigation Menu**, select the pages to show and choose **Save menu**. Restore pages here at any time. Hidden pages can still open from Quick Access when authorized.

- **Paired PCs** selects the PC and sets its local name and sync preference. **Remove PC from this device** removes the saved pairing and local edits for that PC.
- **Appearance** selects **System**, **Light** or **Dark**.
- **Install Remote** appears when your browser offers installation. Use a trusted HTTPS address. On Android, choose **Install** in Chrome. A shortcut can open a browser tab. On iPhone and iPad, use Safari’s **Share → Add to Home Screen**.
- **Check aliases** opens the command alias editor. Choose **Save aliases** to update the PC. Offline, select a saved alias to copy it.
- **Backup & reference** exports configuration and creates keyboard or controller reference sheets. **Individual profiles** imports or exports one configuration section.
- **Host status** offers an on-demand component, service, Local HTTPS certificate and connected controller battery check. **Wake-on-LAN (Ethernet)** shows the saved MAC address and a copyable `wakeonlan` command for waking the PC from another device.

## HTTPS and compatibility

Open **Remote → Connections** in the desktop Manager. Enable Local HTTPS with an imported trusted certificate or use automatic certificate setup. A DNS name points to the PC, a trusted certificate confirms its identity and a working network route lets your device reach it. HTTPS alone provides no route from outside your home. Use Tailscale HTTPS on your private tailnet for access away from home. Neither local certificates nor Web Push require opening a public port.

| Feature | LAN HTTP | Trusted HTTPS | Device and network requirements |
| --- | --- | --- | --- |
| Basic Remote | Yes | Yes | Paired browser with a route to the PC. No internet required on the LAN. |
| Camera scanner and browser clipboard | No | Supported browsers | Browser permission and a reachable PC for sync. Manual pairing and text entry remain available on HTTP. |
| Offline app | No | Supported browsers | Load once online. The cached guide and saved information work offline. |
| Notifications | No | Supported browsers | Internet on PC and device for push. Reach the PC for setup and opening details. Use the installed app on iPhone and iPad. |
| Launcher shortcuts | No | Supported Android launchers | Install the PWA. Live controls need a route to the paired PC. The launcher may need internet to update. |
| Apple Shortcuts | No | Yes | Shortcuts on iPhone or iPad with access to the PC. Siri and some triggers need internet. |
| Tasker | No | Yes | Optional Android app with a route to the PC. Local requests work without internet. |
| Generic HTTP clients | No | Yes | A client that supports verified HTTPS, JSON and custom headers. Local requests work without internet. |

Local HTTP leaves pairing and commands unencrypted. Use a trusted HTTPS address for features requiring a secure browser context. Changing protocol, hostname, port or browser profile can leave saved settings and pairings behind. Open the original address or pair again.

## Notifications

1. On Android, open Remote in a compatible browser or install the web app. On iPhone or iPad with Web Push support, use Safari → Share → Add to Home Screen. Open the installed icon and pair there if needed.
2. Open **Settings → This device → Notifications**. Choose categories and a low battery threshold from 1 to 50%. Tap **Enable notifications** and allow the browser prompt. Use **Save preferences** after making changes.
3. Tap **Send test**. Acceptance by the push provider does not guarantee delivery. Each installation has its own choices. Use **Disable and unsubscribe** to remove them. Revoking the device in Manager also removes its subscription.

- Low battery alerts use connected controllers with a known level and identity. Charging or going above the threshold resets the alert.
- File Transfer alerts cover files ready to save, completed uploads and recorded failures for this device. File names stay private.
- Sleep Timer alerts report a scheduled timer, early cancellation and an approaching deadline when observed in time. They cannot confirm that a powered-off PC completed an action.
- A startup alert follows a new PC boot once Remote is reachable. Session alerts require a confirmed change between Desktop Mode and Game Mode. Connection warnings flag a Remote listener that could not start.
- Device permissions and enabled features limit available events. Alerts can show controller names on the lock screen. Tapping opens Remote without executing a command.

Check the last delivery attempt in Notifications. Acceptance by a browser push service means it accepted the encrypted request. Delivery to the device depends on connectivity, notification permissions, focus modes and OS battery restrictions. A rejected or uncertain delivery displays its status without exposing the subscription.

If the PC needs encryption support, select **Request notification support**. In Manager, select Remote under **Install & Updates** and repair it. Restart if prompted and reopen Notifications.

The PC must be awake and running Remote. Both devices need internet to reach the browser's push service, even on a LAN. No incoming public connection is required. Check browser and system permissions, Focus or Do Not Disturb, battery restrictions, certificate trust and the selected categories. If permission was denied, allow it in system or site settings and reopen Remote. If a subscription expired, enable it again. Supported providers include Google, Apple and Mozilla. Delivery and timing vary by platform.

Tap an alert to open its section. Remote waits for the PC and permissions before loading transfers. Reconnect or pair when asked. Opening an alert never runs the associated PC action.

## Android launcher shortcuts

Use **Install app** in a compatible Android browser at the trusted HTTPS address. Long-press the installed Remote icon for **Streaming**, **Remote Input**, **Virtual Pad**, **Clipboard** and **Actions**. Drag an entry onto the Home Screen if your launcher permits it. Remote Streaming opens setup. Remote Input waits for Connect. Virtual Pad uses its normal direct input session.

**Limit** · These are shared manifest entries. Remote cannot set native dynamic shortcuts per device. A WebAPK update can take a day or longer. The browser and launcher decide which entries appear and how many fit. A bookmark may lack shortcuts. If missing, open the installed app online, finish pending edits or streaming, allow the update and reopen it. Allow time for the launcher to refresh the manifest. Check browser updates and launcher support before clearing anything. Keep site data to preserve pairing. iOS does not provide equivalent Android launcher menus.

## External integrations

Open **Remote → External Integrations** in Manager. To set up on a phone, use **Remote → Paired Devices → Permissions** in Manager and grant **Manage external integrations** to a trusted HTTPS device with **Shared settings** and **PC actions**. Then open **Settings → External Integrations** on the phone. Only Manager can enable or disable integrations globally. Each phone manages the integrations it created. Manager can manage all of them. Removing this permission or revoking the pairing deletes the integrations created on that device.

Enable integrations in Manager, choose **Add integration**, choose the platform, enter a name and check only the actions needed. Confirm any disruptive actions. An authorized task can run immediately without a confirmation on the PC. Generate the credential. Copy it now into a private task and use **Test connection**. Test from the automation app too. Choose the address reachable from the device and keep certificate verification on.

### Apple Shortcuts

1. In Shortcuts create a shortcut and add **Get Contents of URL**. Paste the copied action URL into the URL field.
2. Expand the options and select **POST** as the method. Choose JSON under Request Body and leave the body empty.
3. Under **Headers**, add a new header. Type **Authorization** manually into the Key field. Select **Copy authorization value** in Bazzite Companion and paste the entire value, including Bearer, into Value. Save the shortcut. Keep certificate checks enabled. Test it with a low-risk action such as Volume +5%.
4. Run it in Shortcuts or by name with Siri. Add it to the Home Screen, a Shortcuts widget, a supported Action Button or a personal automation. Apple may require permission, unlocking or confirmation. These steps are manual.

### Tasker and Android

1. Create a task and add **Net → HTTP Request**. Choose POST. Paste the action URL and the copied header in Headers. Leave Body empty. Leave certificate verification enabled.
2. Run the task and check for HTTP 200. Start with a low-risk action. Save and run the task.
3. Attach it to a profile trigger, shortcut, widget or supported Quick Settings tile. Other HTTP automation apps can send the same requests. Remote itself does not require Tasker.

### Credential safety

Use separate credentials for different tasks. Keep secrets out of shared shortcuts, exports, URLs, screenshots, logs and clipboard history. **Edit** adjusts permissions. **Rotate credential** invalidates the previous value immediately. Update the header in each affected task. **Disable** pauses one integration. **Revoke** permanently removes it. Disable all integrations to pause automation globally. Check feature activation and permissions if an action stops working. Review and reauthorize changed aliases.

## Sync, permissions and offline use

Bazzite Companion checks for PC changes when you open the app, return to it or reconnect. **Last sync** shows when it last verified the configuration. The automatic sending preference controls when your saved edits are sent to the PC.

With an HTTPS installation and a cached copy of the app, you can open this guide and consult synchronized controller mappings, keyboard shortcuts, display profiles and aliases offline. Actions, live status, input, transfer and streaming need an active connection. The app does not queue live commands while offline.

Available pages depend on the PC's components and the permissions granted to this device. If a section you need is missing, check its availability and your pairing permissions on the PC.
