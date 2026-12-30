# Backup, import and PDF

Use **Export Standard and Streaming profiles** in **Displays**, **Export all controllers** in **Shortcuts → Controller Mappings** or **Export keyboard** in **Shortcuts → Keyboard** to save a JSON backup. In the desktop app, choose the folder and filename in **Save File**. If you opened the Manager in a browser, the browser controls download prompts. The matching **Import** control replaces the saved configuration for the selected section.

For a printable summary, use **Download PDF** on **Shortcuts → Controller Mappings**, **Download keyboard PDF** on **Shortcuts → Keyboard** or **Download SSH PDF** on **Actions → Aliases & SSH**, or choose export sections under **Shortcuts → Reference & PDF** and download one PDF. The Reference & PDF preview is independent from the export checkbox selection. PDF contains saved shortcuts only; save edits first.

JSON exports contain saved profiles or mappings. Display exports include both Standard and Streaming profiles. Use **Apply this layout** to activate an imported Standard profile. For a Streaming Profile, synchronize the changes and select **Custom Layout** in Remote Streaming. Importing an older display file without Streaming Profiles preserves the existing streaming collection.

The display file keeps desktop layouts in `profiles` and streaming layouts in `streamingProfiles`, keyed by persistent IDs. A streaming layout stores physical settings and display fingerprints, primary selection and an edge anchor. Per-device streaming settings and the selected ID stay in the paired browser. Check the detected displays before using a profile on a different PC.

The release ZIP includes `profiles/controller-defaults.json`. A controller import replaces the four saved controller profiles together.

Settings are under `~/.config/bazzite-companion-manager/`. Executables and imported scripts are under `~/.local/share/bazzite-companion-manager/`. Back up the managed `actions/` directory if your mappings use custom scripts.


## File Transfer

Bazzite Companion keeps the receive folder setting, device-scoped transfer metadata and outgoing staging copies in the private `file-transfers/` directory under its user configuration. The backend and Manager share this storage. The receive folder itself is a user directory and is kept during maintenance. The change marker tells Remote that shared state changed and contains no file names or credentials.

Incoming transfers use an incomplete file on the same filesystem as their destination. After validating the length and completion, Bazzite Companion publishes a new filename atomically. Cleanup removes tracked incomplete files where the destination is available. If a custom volume is unplugged, reconnect it so cleanup can finish.


## Local Manager settings

The private `manager-ui.json` stores the Manager theme and whether its native window starts maximized. Remote theme and device preferences stay in their respective browsers. The Manager records an explicit Remote pause in `remote-paused.json` so connection setup can respect it. The systemd units retain their startup state across an update.

The file queue keeps its retention policy and the activity cutoff with its settings. Each waiting file has its own expiry. Clearing activity updates the cutoff. It leaves waiting files, transfer state and user files in place. Ordinary uninstall preserves these settings, and Complete Cleanup removes their Manager-owned storage.

The private `controller-steam-runtime.json` stores passive Steam Controller reader connection and battery state with private permissions and no device paths or credentials. Bazzite Companion reads it only while the controller is connected and falls back to Linux power supply data when available.

The streaming directory keeps Bazzite Companion's private Sunshine profile and its managed Sunshine preferences under the `sunshine` object in its settings file. These preferences cover verified Linux Sunshine options for encoder, detected render-node adapter, capture method, codecs, quality and encoder tuning. Legacy `encoder` values migrate automatically. Restoring recommended defaults rewrites only this managed preference object; external Sunshine installations and their configuration files are never modified.

## Automation and device settings

In the Manager configuration directory, `automations.json` holds saved apps, routines, schedules and rules, including the editable Game Mode Switch preset. The startup marker in `startup.json` prevents duplicate runs during the same boot. The active timer uses `sleep-timer.json` for its deadline and action. Bluetooth controller headphone output uses `controller-bt-audio.json`. Use the corresponding controls to change these settings.

**Displays → Game Mode Display** writes the preferred connector and automatic fallback to `~/.config/environment.d/90-bcm-gamemode-display.conf`. The selection takes effect when Game Mode next starts. Choose **Automatic** to remove a managed override.

## Private Remote access

The private pairing file `remote-devices.json` holds notification subscriptions, category choices and deduplication state. `remote-push-key.json` stores the installation signing key. `remote-integrations.json` holds action grants and credential hashes. Keep these files private. Ordinary maintenance retains them. Complete Cleanup removes them. Use Manager to revoke individual devices and integrations.

## Manager backup

The PC backup includes Quick Panel order, hidden sections and Quick Access, the preferred Game Mode connector, keyboard Hold Time and controller synchronization. Restoring a disconnected connector shows a warning. The preference takes effect on the next Game Mode start. Restore never applies a display layout. Remote keeps its local preferences on each device.

Complete Cleanup removes the BC Game Mode override only when the file contains the single connector setting written by Manager. Uninstall keeps it.

## Restore a backup

Use **System Management → Settings → Configuration Backup** for Standard and Streaming display profiles including profile audio, known controller identities, device names, manual classifications, hidden devices, known audio and display selector IDs, controller and keyboard mappings, controller synchronization and preference, aliases, favorites, action metadata, feature activation, appearance, desktop notifications, tray preferences, PC metrics, managed encoder preferences and automation definitions. Restore validates the document first and rolls back configuration writes on failure. Restoring a profile does not apply it to a display.

1. Choose the saved file and review the proposed installation and service changes. Confirm to install missing components and dependencies before restoring settings. Follow administrator prompts in Konsole. If a deployment needs a restart, restart Bazzite and select the same backup again. Existing custom scripts must be independently reviewed and installed before restoring dependent mappings. Do not copy unknown scripts. Manager recreates the generated automation script from the installed package.
2. Restore only trusted backups. Saved apps, routines, schedules and event rules retain their activation state. Future triggers can run automatically. Expired one-time schedules remain inactive. If the original Remote grant is unavailable, choose **Recover** in Manager or an authorized Remote and review the entry before enabling it. Import missing scripts on the PC before restoring their registrations.
3. Manager restores login preferences and checks the requested Remote and input services. It can configure managed Sunshine and resume saved connections. Follow Tailscale sign-in prompts. If a key or DNS token was removed by Complete Cleanup, finish Local HTTPS under **Remote → Connections**. Check the trusted LAN interface if it changed. Earlier backups may lack interface or controller installation details. Controller wake and audio grants, mobile notification categories and external grants remain for review. Establish trusted HTTPS, pair devices, enable notifications and issue new integration credentials as needed. Backups exclude authentication tokens, certificates, private keys, push subscription endpoints, custom script bodies, hardware wake ledgers and file contents.
4. Use **Remote → Settings** on each client to export its own configuration including Dashboard order, visibility, metrics, Quick Access, Favorites and appearance. Keep the browser profile for local input, stream and device preferences. Session and playback state are temporary.

Remote stores the streaming layout and quality choices and the per-PC `streaming-ui` preference record in the browser's existing IndexedDB settings store. The latter includes floating command lists, default interface, hold action, toolbar appearance, automatic or manual orientation, mouse and touch modes and normalized portrait and landscape positions. The streaming layout contains the requested virtual display refresh rate. These records contain no clipboard data or session credentials.
