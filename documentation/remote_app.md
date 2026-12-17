# Remote app guide

## Dashboard

Check the connection and session at the top. Expand **Sync details** for the last synchronization time. Pending changes and conflicts appear directly in the summary. Select **Sync now** to check immediately or send saved edits.

- Under **Quick Access**, select **Edit**, choose pages, **Virtual Pad**, **System Volume** or action categories and select **Save**. Enabled shortcuts appear first. Use the arrows to reorder them. Turning one off moves it below the active shortcuts. Turning it back on adds it to the end of the active group. Your choices stay with this PC on this device. A hidden shortcut returns when access is restored.
- A category shortcut opens its commands. Select **Run** to execute one. **Virtual Pad** connects directly without video. Close it to return to the Dashboard.
- Open **Edit layout**. Check the panels you want, use the arrows to reorder them and choose an arrangement. Review the preview and select **Save**. **Reset to default** restores the original arrangement when saved. Panels stack when space is tight. Rotating back restores the saved proportions. Each panel fits its shortcuts to its own width.
- **Favorites** holds individual actions. Add or remove an action using the star in Actions or Search Actions. Favorites synchronize with the PC.
- Select a waiting file to open **File Transfer**.
- When the PC is unreachable and a saved Wake-on-LAN adapter exists, **Copy WoL MAC** copies its MAC address for a wake app or another device.

### System Volume

Open **Actions → Audio** or add **System Volume** in **Quick Access → Edit**. Use **Preview** to check the full row before saving. The slider follows the PC’s default output even when no player is open. Drag to set the level or tap **Mute** or **Unmute**. Changing outputs or adjusting volume on the PC updates the controls together.

Live volume requires an online PC, **System Audio** and **Control** permission. Your Quick Access choice stays saved while the control is unavailable.

### Now Playing

Start music or a video on the PC. A compatible player appears on the Dashboard while playing or paused. With several players, **Automatic** favors playing media and recent activity. Choose a player to keep controlling it until it closes.

Use the available playback buttons or drag the progress slider to seek. Controls and artwork depend on the player.

Check the label before adjusting volume. **Application volume** affects only the selected player. Unmute restores its last known level or 50% if unknown. When the player has no writable volume, **System volume** controls the PC’s default audio output, including other applications. Muting the output preserves its level.

The panel needs an online connection, Control permission and System Audio on the PC. It disappears when playback ends. Track details are never saved for offline use.

## Actions

Open a category to see its commands. Select **Run** to perform an action on the PC. Open **Details** for the description, **Preview** and **Copy** where available.

- Use **Search Actions** in the top bar to find a command by name, category, description or alias.
- In **Audio actions**, select **Scan audio outputs**, choose a playback device and select **Switch output**. Enabled USB controller outputs and supported Bluetooth DualSense and DualSense Edge headphone outputs appear as standard playback devices.
- **System**, **Power**, **Sessions** and **Steam** contain controls such as locking the PC, restarting Steam and switching sessions. Read the confirmation before running actions that can interrupt applications.
- Open **Power management** to use **Sleep timer** when Control permission is granted and the power component is installed and enabled. Search for **Sleep Timer** or use its star to add or remove it from Favorites. Opening it shows the controls. Choose 15, 30, 60, 90 or 120 minutes to suspend the PC after a delay, or select **Cancel** to stop a pending timer. The remaining time updates while the Actions page is open. Starting a new timer replaces the current one.
- Use the **Clipboard** category to find text actions. **Open Clipboard** lets you review the text before sending it.

## Controllers and shortcuts

Under **Controllers**, select the controller type to see its mappings and choose the preferred controller. Open a mapping to change its buttons, timing or assigned action. Use **Keyboard shortcuts** to set keyboard combinations for the PC.

When connected controllers are reported, **Controllers** shows a compact **Controller batteries** card while the PC is online. Only currently connected classified controllers appear, each separately with its name (including a custom name set in the Manager), real battery percentage or **Battery level unavailable**, charging or discharging state when reliably reported, and a **Low battery** indicator when the level is low. Disconnected controllers, wireless receivers, headphones, keyboards, mice and other non-controller devices are excluded, and unassociated readings do not appear as controller entries. Disconnecting a controller or losing the PC connection removes the card immediately. Names, battery levels, charging states and connection changes synchronize live through the existing change feed, including a rename saved in the Manager, without re-pairing or manual configuration. **Settings → Host status** lists the same connected controller batteries and association rules.

1. Select **Save locally** in the editor.
2. Select **Sync now** to apply the saved changes to the PC, or enable automatic sending in Settings.
3. If both devices changed the same item, choose the version to keep in **Sync Conflict**.

## Displays

Under **Display Profiles**, select **Apply** beside a synchronized profile. Open its name to edit the arrangement and save it. **Connected Displays** shows the PC's current outputs and can switch the active display where supported.

Applying a profile requires a connection and a compatible KDE desktop. A profile can move windows or interrupt the picture briefly as monitors switch modes.

## Clipboard

- **Read PC Clipboard** shows the PC's current clipboard text in the app.
- **Copy to Phone Clipboard** copies the text shown in the app to this device.
- **Send Text to PC** types or pastes the text shown in the app into the focused PC field.
- **Send Phone Clipboard** reads this device's clipboard and sends it to the focused PC field. The browser may require HTTPS and permission.

Click the intended field on the PC first. **Clear** empties the text field in Remote.

## File Transfer

To send a file, choose it under **Send Files** and select **Send Files**. The PC saves it in its receive folder.

Under **Incoming Files**, open a file to preview it or select **Share or Save File**. Use **Back to Remote** to leave the preview. Save and share options depend on the browser and file type. A preview is not a saved download.

## Remote Input

Open **Remote Input** to connect automatically. **Stop input** keeps the connection off until you select **Connect to PC**, open the pad or leave and reopen Remote Input.

- **Touchpad** — Drag to move, tap to click or use two fingers to scroll. To drag a window or select text, hold **Left click** and move another finger on the touchpad. Lift the button finger to drop. **Right click** works the same way. **Pointer** adjusts touchpad sensitivity.
- **System Keyboard** — Use **Symbols**, navigation, function and media keys. Tap a modifier and a key for a physical shortcut using the PC layout. Select **Close keyboard** when finished.
- **Device Keyboard** — Focus a text field on the PC, then tap **Device Keyboard** to type using the phone or tablet. Tap it again to dismiss. Some games accept physical keys only.

### Virtual Pad

Select **Open Virtual Pad** to play without video. Hold **Close** for two seconds or use Back to return to the previous page. Lift your finger or slide off the button to cancel. If Remote Input was already connected, it stays connected.

- Touch a stick and drag from the point of contact. Move a little for precision or farther for full speed. Lift to center. Press **L3** or **R3** to click a stick.
- Combine directions and buttons with multiple fingers. Hold **LT** or **RT** for a full pull, then slide upward for lighter pressure.
- Select **Edit Pad Layout** beside **Open Virtual Pad**. Drag a control to move it or select it from the list. Adjust **Size**, select **Hide**, or choose a hidden control and select **Show**. Editing sends no input.
- Turn on **Multi-select** and tap the controls you want to move together. Drag a selected control to move the group. Tap again to deselect or use **Clear**. Turn off Multi-select to adjust one control.
- Under **Analog sticks**, choose left or right. Set **Dead zone** to ignore tiny movements, **Sensitivity** for midrange speed and **Response** to choose linear travel or a progressive curve with finer control near center and full travel. Drag from the test center to compare touch and output. The values stay local. **Reset this stick** restores its defaults. Select **Done**, then **Save** in the editor.
- Rotate to edit the other orientation. **Reset to Default** resets the current orientation. **Save** applies the layouts to the pad and streaming on this device for this PC. **Cancel** discards your edits.
- Enable **Haptics** in the editor for a short vibration on button presses where the browser and device allow it.

For a physical controller, connect it to your device and press a button while the app is visible. The browser must expose a standard gamepad layout. The bottom face button sends A and the right button sends B, regardless of the printed labels. The system may reserve Guide. Remote Input shares one pad between touch and the first supported controller.

## Remote Streaming

1. Select **Adaptive Streaming**, **Current Configuration** or a **Display Profile** where offered. In KDE, Adaptive Streaming can temporarily change the PC's display layout. Current Configuration keeps it in place.
2. Select a resolution and frame rate. **Automatic** resolution uses the screen size. For **Custom**, enter even video dimensions. **Automatic** bitrate estimates a target from the video size and frame rate. Reduce Mbps if the picture stalls.
3. Select **Start Streaming**. Drag **+** anywhere in the viewer. Tap it for **Virtual Pad**, **Keyboard**, **Streaming Settings** or **Stop Streaming**. The menu button fades when idle. The pad hides after ten seconds without touch once all controls are released. Tap the picture to reveal hidden controls. Choose **Virtual Pad** again to turn it off.

Use **Streaming Settings → Edit Virtual Pad** to adjust the pad while watching the stream. Save or cancel to resume control. **Poor connection** indicates sustained network trouble. If the video connection ends, Remote closes the viewer. Start again once the PC is reachable.

**Streaming Settings** includes audio, quality, fullscreen, view position and statistics. Moving the view changes how the picture is displayed on this device. **Apply Quality** reconnects the picture. The actual frame rate depends on the source, PC, network and decoder. Black bars preserve the picture’s proportions.

In Game Mode, Adaptive Streaming adjusts video quality without changing the displays. If the picture stays black, open the Steam menu on the PC and check **Statistics**. Stop and reconnect if video does not resume. Switching sessions can end the stream.

If KDE display recovery is pending, **Retry Display Recovery** checks the saved layout. Use **Keep Current Display Layout** to accept the layout you see on the PC.

Managed Sunshine encoding and capture preferences are configured on the PC in the Manager's **Remote → Streaming** tab. The Manager detects the GPU, session and available encoders, recommends Automatic settings, warns about unsupported choices and can restore recommended defaults. Existing Sunshine installations keep their own configuration. [Remote Streaming setup and settings](remote_streaming.md)

## Settings

Choose a paired PC at the top. **This device** groups appearance and navigation preferences. **Selected PC** groups connection preferences, backups, aliases, host information and profiles, subject to your permissions. Expand a heading to edit its settings, then select it again to collapse the section. Open the PC name to change automatic synchronization. Save edits before leaving Settings.

- Expand **Navigation menu**, select the pages to show and choose **Save menu**. Restore pages here at any time. Hidden pages can still open from Quick Access when authorized.

- **Paired PCs** selects the PC and sets its local name and sync preference. **Remove PC from this device** removes the saved pairing and local edits for that PC.
- **Appearance** selects **System**, **Light** or **Dark**.
- **Install Remote** appears when your browser offers installation. Use a trusted HTTPS address. On Android, choose **Install** in Chrome. A shortcut can open a browser tab. On iPhone and iPad, use Safari’s **Share → Add to Home Screen**.
- **Check aliases** opens the command alias editor. Select **Save aliases** to write changes to the PC, or **Close** to exit. Search Actions can find commands by alias. Offline, select a saved alias to copy it. Remote refreshes the saved list when the PC reconnects.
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

Ordinary HTTP on a LAN address is unencrypted. Browser exceptions for localhost do not extend to an ordinary LAN IP. Browsers restrict camera, clipboard, push and service workers to secure contexts. Bazzite Companion also requires HTTPS for automation credentials. Use the PC-hosted HTTPS app for management. Keep using the same address, browser profile and installed icon to retain pairing.

## Notifications

1. On Android, open Remote in a compatible browser or install the web app. On iPhone or iPad with Web Push support, use Safari → Share → Add to Home Screen. Open the installed icon and pair there if needed.
2. Open **Settings → Notifications**. Choose categories and a low battery threshold from 1 to 50%. Tap **Enable notifications** and allow the browser prompt. Use **Save preferences** after making changes.
3. Tap **Send test**. Acceptance by the push provider does not guarantee delivery. Each installation has its own choices. Use **Disable and unsubscribe** to remove them. Revoking the device in Manager also removes its subscription.

- Low battery alerts use connected controllers with a known level and identity. Charging or going above the threshold resets the alert.
- File Transfer alerts cover files ready to save, completed uploads and recorded failures for this device. File names stay private.
- Sleep Timer alerts report a scheduled timer, early cancellation and an approaching deadline when observed in time. They cannot confirm that a powered-off PC completed an action.
- A startup alert follows a new PC boot once Remote is reachable. Session alerts require a confirmed change between Desktop Mode and Game Mode. Connection warnings flag a Remote listener that could not start.
- Device permissions and enabled features limit available events. Alerts can show controller names on the lock screen. Tapping opens Remote without executing a command.

If the PC needs encryption support, select **Request notification support**. In Manager, select Remote under **Install & Updates** and repair it. Restart if prompted and reopen Notifications.

The PC must be awake and running Remote. Both devices need internet to reach the browser's push service, even on a LAN. No incoming public connection is required. Check browser and system permissions, Focus or Do Not Disturb, battery restrictions, certificate trust and the selected categories. If permission was denied, allow it in system or site settings and reopen Remote. If a subscription expired, enable it again. Supported providers include Google, Apple and Mozilla. Delivery and timing vary by platform.

## Android launcher shortcuts

Use **Install app** in a compatible Android browser at the trusted HTTPS address. Long-press the installed Remote icon for **Remote Streaming**, **Remote Input**, **Virtual Pad**, **Clipboard** and **Actions**. Drag an entry onto the Home Screen if your launcher permits it. Remote Streaming opens setup. Remote Input waits for Connect. Virtual Pad uses its normal direct input session.

The browser and launcher decide which entries appear and how many fit. A bookmark may lack shortcuts. If missing, open the installed app online, finish pending edits or streaming, allow the update and reopen it. Allow time for the launcher to refresh the manifest. Check browser updates and launcher support before clearing anything. Keep site data to preserve pairing. iOS does not provide equivalent Android launcher menus.

## External integrations

Open **Remote → External Integrations** in Manager. To set up on a phone, use **Remote → Paired Devices → Permissions** in Manager and grant **Manage external integrations** to a trusted HTTPS device with **Shared settings** and **PC actions**. Then open **Settings → External Integrations** on the phone. This permission allows global enable and disable. Each phone manages the integrations it created. Manager can manage all of them. Removing this permission or revoking the pairing deletes the integrations created on that device.

Enable integrations, choose **Add integration**, choose the platform, enter a name and check only the actions needed. Confirm any disruptive actions. An authorized task can run immediately without a confirmation on the PC. Generate the credential. Copy it now into a private task and use **Test connection**. Test from the automation app too. Choose the address reachable from the device and keep certificate verification on.

### Apple Shortcuts

1. In Shortcuts create a shortcut and add **Get Contents of URL**. Paste the test URL. Expand the options and select **POST**.
2. Add a header named **Authorization**. Paste the entire value including Bearer. Choose a JSON request body with no fields. Run the shortcut and check for a successful response.
3. Replace the URL with the action URL. Add a text field named **action** containing the copied action ID. Try a low-risk action such as Volume +5%. Name and save the shortcut.
4. Run it in Shortcuts or by name with Siri. Add it to the Home Screen, a Shortcuts widget, a supported Action Button or a personal automation. Apple may require permission, unlocking or confirmation. These steps are manual.

### Tasker and Android

1. Create a task and add **Net → HTTP Request**. Choose POST. Paste the test URL and the copied headers on separate lines. Enter `{}` as the body. Leave certificate verification enabled.
2. Run the task and check for HTTP 200. Substitute the action URL and the copied JSON body, for example for Play/Pause. Save and run the task.
3. Attach it to a profile trigger, shortcut, widget or supported Quick Settings tile. Other HTTP automation apps can send the same requests. Remote itself does not require Tasker.

### Credential safety

Use separate credentials for different tasks. Keep secrets out of shared shortcuts, exports, URLs, screenshots, logs and clipboard history. **Edit** adjusts permissions. **Rotate credential** invalidates the previous value immediately. Update the header in each affected task. **Disable** pauses one integration. **Revoke** permanently removes it. Disable all integrations to pause automation globally. Check feature activation and permissions if an action stops working. Review and reauthorize changed aliases.

## Sync, permissions and offline use

Bazzite Companion checks for PC changes when you open the app, return to it or reconnect. **Last sync** shows when it last verified the configuration. The automatic sending preference controls when your saved edits are sent to the PC.

With an HTTPS installation and a cached copy of the app, you can open this guide and consult synchronized controller mappings, keyboard shortcuts, display profiles and aliases offline. Actions, live status, input, transfer and streaming need an active connection. The app does not queue live commands while offline.

Available pages depend on the PC's components and the permissions granted to this device. If a section you need is missing, check its availability and your pairing permissions on the PC.
