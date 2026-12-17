# Backup, import and PDF

Use **Export all profiles** in **Displays**, **Export all controllers** in **Shortcuts → Controller Mappings** or **Export keyboard** in **Shortcuts → Keyboard** to save a JSON backup. In the desktop app, choose the folder and filename in **Save File**. If you opened the Manager in a browser, the browser controls download prompts. The matching **Import** control replaces the saved configuration for the selected section.

For a printable summary, use **Download PDF** on **Shortcuts → Controller Mappings**, **Download keyboard PDF** on **Shortcuts → Keyboard** or **Download SSH PDF** on **Actions → Aliases & SSH**, or choose export sections under **Shortcuts → Reference & PDF** and download one PDF. The Reference & PDF preview is independent from the export checkbox selection. PDF contains saved shortcuts only; save edits first.

JSON exports contain saved profiles or mappings. Use **Apply this layout** to activate an imported display profile.

The release ZIP includes `profiles/controller-defaults.json`. A controller import replaces the four saved controller profiles together.

Settings are under `~/.config/bazzite-companion-manager/`. Executables and imported scripts are under `~/.local/share/bazzite-companion-manager/`. Back up the managed `actions/` directory if your mappings use custom scripts.


## File Transfer

Bazzite Companion keeps the receive folder setting, device-scoped transfer metadata and outgoing staging copies in the private `file-transfers/` directory under its user configuration. The backend and Manager share this storage. The receive folder itself is a user directory and is kept during maintenance. The change marker tells Remote that shared state changed and contains no file names or credentials.

Incoming transfers use an incomplete file on the same filesystem as their destination. After validating the length and completion, Bazzite Companion publishes a new filename atomically. Cleanup removes tracked incomplete files where the destination is available. If a custom volume is unplugged, reconnect it so cleanup can finish.


## Local Manager settings

The private `manager-ui.json` stores the Manager theme and whether its native window starts maximized. Remote theme and device preferences stay in their respective browsers. The Manager records an explicit Remote pause in `remote-paused.json` so connection setup can respect it. The systemd units retain their startup state across an update.

The file queue keeps its retention policy and the activity cutoff with its settings. Each waiting file has its own expiry. Clearing activity updates the cutoff. It leaves waiting files, transfer state and user files in place. Ordinary uninstall preserves these settings, and Complete Cleanup removes their Manager-owned storage.

The private `controller-steam-runtime.json` stores passive Steam Controller reader connection and battery state with private permissions and no device paths or credentials. Bazzite Companion reads it only while the controller is connected and falls back to Linux power supply data when available.

The streaming directory keeps Bazzite Companion's private paired Sunshine profile and its managed Sunshine preferences under the `sunshine` object in its settings file. These preferences cover verified Linux Sunshine options for encoder, detected render-node adapter, capture method, codecs, quality and encoder tuning. Legacy `encoder` values migrate automatically. Restoring recommended defaults rewrites only this managed preference object; external Sunshine installations and their configuration files are never modified.

## Private Remote access

The private pairing file `remote-devices.json` holds notification subscriptions, category choices and deduplication state. `remote-push-key.json` stores the installation signing key. `remote-integrations.json` holds action grants and credential hashes. Keep these files private. Ordinary maintenance retains them. Complete Cleanup removes them. Use Manager to revoke individual devices and integrations.
