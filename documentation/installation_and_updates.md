# Installation and updates

## Install

1. Extract the release ZIP and open the single Manager `.pyz` at its top level in KDE Plasma. You can also open the separately distributed Manager `.pyz` directly.
2. Open **System Management → Install & Updates** and select **Install Application**. The welcome step explains the required System Features and KDE application.
3. Choose optional components. **Select All** selects compatible options and **Clear Selection** installs only the required features. Decky Plugin requires Decky Loader and includes Controller Mappings and Steam Integration. Review the selected components, dependencies and services before starting.
4. Select **Install**, follow the prompts in Konsole and check the completion summary. Expand the operation log for details. Administrator authentication may be required for packages, power commands and display manager recovery.
5. Open Manager from the KDE application menu. **Components** shows installed, missing or partially installed features. Use **Manage Components** to install, repair or selectively remove optional components. It opens in **Install** mode with an empty selection.

**Maintenance & Repair** contains System Features repair, KDE menu refresh and refresh of the installed Manager. **Manager & Updates** shows the running and installed versions and offers GitHub updates and manual ZIP/PYZ installation. **Uninstall & Cleanup** contains **Cleanup & Restore**, with complete application removal and reset options.

**Refresh** reapplies the installed version. **Update** installs a newer version on the same channel. Controller checks list bundled defaults first and saved mappings second. Available actions may outnumber assigned combinations. Check the summary and any service or reboot warnings before testing Remote.

Closing Konsole during an unfinished authentication prompt cancels the operation. If a package transaction is already running, Manager waits for safe completion and checks the actual installation state before allowing another attempt. Successful logs close after 20 seconds unless warnings require attention. If a package is staged, restart Bazzite at a convenient time to activate it.

The installer checks the entire selection before applying changes. If an installation step fails, it stops and restores the previous component files and service settings. Review the completion summary for skipped, cancelled or failed components and retry when ready.

- **System Features** installs local Clipboard, System Audio, Display & HDR, power, session, Steam, system controls and display manager recovery together. Enable or disable individual features in **System Management → Settings**. Bazzite Companion keeps their settings and dependencies.
- **Additional Interfaces** offers **Remote** and the **Decky Plugin** separately. Remote includes [Remote Streaming](remote_streaming.md), [Remote Input](remote_input.md), [File Transfer](remote.md#file-transfer) and remote Clipboard. Decky requires an existing Decky Loader. Installing or updating the plugin includes both Controller Mappings and [Steam Integration](steam.md).
- **Input Methods** offers **Controller Input**, **Keyboard Shortcuts** and **SSH Commands**. Install and enable them independently. A shortcut for a disabled feature remains saved until you enable its target again.

The installer resolves dependencies for each selection. Local and remote Clipboard share the host tools they use, and the same ydotool daemon can serve Clipboard and Remote Input. See [Component requirements](dependencies.md).

After a successful first installation with Remote, the completion page offers **Start Remote Setup** or **Configure Later**. Guided Setup is a separate, optional configuration flow. Reopen it from Remote or the Dashboard reminder when ready. [Remote Guided Setup](remote.md#guided-setup)

For Game Mode capture, installing or updating **Remote** on a supported Bazzite image stages the official Sunshine package if Bazzite Companion manages capture. Approve the package installation in the local terminal. Keep using Desktop Mode until the next regular boot. [Remote Streaming](remote_streaming.md)

The restart notice lists pending packages and the capabilities they affect. **Active now** shows verified running input services and reachable Remote connections. An installed feature may still need configuration. For example, while `xclip` is staged, KDE Wayland can still read text through `wl-paste`.

Configure optional Wake on Controller in **Devices & Wake → Wake Settings**. A Manager update keeps controller choices for Game Mode and existing USB wake rules. [Wake on Controller](devices.md#wake-on-controller)

For browser access, follow [Remote setup and pairing](remote.md). Use a trusted HTTPS address for the widest browser support. Installing a web app is optional.

## Update an existing installation

1. In KDE, open **System Management → Install & Updates** and select **Check Now**.
2. Review the available version and **Release Notes**, then select **Download Update**. The Manager verifies the GitHub asset digest, package contents, version and channel.
3. Review the verified package and component list. Select **Install Selected Update**, confirm and follow any prompts in Konsole.

The update refreshes the KDE app and installed components, adds any missing System Features and keeps saved settings. Stop streaming before updating the Manager or repairing Remote. If the Manager cannot check the streaming services, retry in KDE Desktop Mode. On success, the Manager reopens and shows the result in the Operation log. If an update fails, read the log, resolve the reported problem and retry. A failed component update restores the previous managed files and service settings where possible.

Remote applies the new web app when it is safe to reload. Keep using the paired app at the same address. Updates preserve paired devices, pending invitations, the receive folder, queued files and saved client preferences. [Automatic app updates](remote.md#automatic-app-updates)

### New versions

Open **System Management → Install & Updates → Manager & Updates**. **Check for updates on startup** makes a fresh background request each time the Manager starts, including KDE login to the tray. It requires **Use GitHub to find new versions and check update files**. Reopening the window from the tray refreshes the installed channel if the last attempt is at least a minute old. After a network or GitHub error, reopening waits five minutes before retrying. The Dashboard shows new versions and desktop alerts follow your notification preference. Nothing installs automatically.

Periodic checks reuse a successful result for 24 hours and wait at least an hour after a failed attempt. A failed check keeps the last successful time, version and release notes. Each channel has its own cache. Turning off startup checks leaves periodic checks available. **Check Now** explicitly requests a fresh GitHub check.

### Switch release channels

1. Open the installed Manager, enable GitHub checks and choose **Stable** or **Experimental** under **Release channel**. The selector previews the latest valid published package on that channel. Stable uses published regular releases from `main`. Experimental uses published numbered pre-releases from `experimental`. Drafts, branch commits and packages without a verifiable GitHub download are excluded. Channel changes require a release that understands typed device automations. The installed channel stays active during preview.
2. Select **Switch to Stable** or **Switch to Experimental** to download and verify the official package. Review both versions before confirming. Experimental builds may be unstable. A confirmed switch can install a lower version. Ordinary updates and local files keep their same-channel and version checks.
3. Manager requires matching installed versions and a target supporting the same configuration and return-switch protocol. If no compatible release exists, keep the current channel. Older Stable packages may lack this support. Stop streaming before switching.
4. After confirmation, Manager saves a private portable backup under `~/.config/bazzite-companion-manager/channel-backups/`. The target checks the backup and component selection before installation. Pairing credentials and custom scripts stay on the PC, outside the backup. Installed Remote and Decky components follow the full update. Allow open Remote sessions to finish editing and reload.
5. On failure check the Operation log for rollback results. If you need to restore portable settings, open **Settings → Configuration Backup · Export & Restore**, choose the dated JSON file and review the preview before restoring. After success the restarted Manager checks the new channel.

### Update from a local package

Use **Choose Release ZIP / PYZ…** to reapply the current package or install a newer package from your channel. You can also launch a trusted new PYZ and select **Update Installed Manager**. This uses the new package’s compatibility checks.

### Origin of an update file

When you select a release file, the Manager compares it with the files published on GitHub. The preview shows the result and the SHA-256.

- **Matches the file published on GitHub** — the file is the original.
- **Differs from the one published on GitHub** — someone changed the file, or it is your own build. Download it again if you did not build it.
- **Not on the GitHub releases page** — this version is not published. This is normal for a test build.
- **Not compared** — GitHub could not be reached or the check is off in Settings.

For a manual package, review the comparison before confirming. For a Manager download, a matching SHA-256 is required.

## Remove

Open **System Management → Install & Updates → Manage Components**. In **Install** mode, select missing or repairable optional components, choose **Install Selected**, review the dependencies and confirm installation. In **Remove** mode, select installed optional components, choose **Remove Selected**, review the selected components and removal details, and choose **Confirm Removal**.

**Select All** and **Clear Selection** affect eligible components for the current operation. Switching modes clears the selection. System Features are required. Use **System Management → Settings** to turn individual features off. If a selected component is needed by another installed component, the removal review explains the dependency. For example, Controller Input is required by Decky Plugin. Review the current installation after any cancellation or incomplete operation.

Shortcuts for removed features become available again after reinstallation. Removing Remote preserves saved pairings, certificates and file transfers. Selective removal keeps shared package dependencies in place. Complete Cleanup can remove verified Bazzite Companion owned RPM layers.

Under **System Management → Install & Updates → Cleanup & Restore**, choose **Uninstall Manager** to remove installed components and keep profiles, pairings, certificates and copied custom actions. Use **Complete Cleanup** to also erase those files and Bazzite Companion's pending transfer copies and settings. The files you sent or saved in your receive folder remain in place. Reconnect any unavailable receive volume if cleanup reports a tracked incomplete file there. **Preview Component Reset** keeps the KDE application available and removes its installed components and settings.

Both removal modes remove the permanent executable, owned desktop and autostart entries, launcher links and application icons. They remove the Manager's references from the KDE application menu and ask Plasma to rebuild its index in the current session. Reinstall with **Install Application** to recreate the same application ID and icon.

Review the preview and type the confirmation shown for the selected operation. **Remove Manager-installed dependencies with Complete Cleanup** uses the existing package and service ownership records. It can restore tracked SSH firewall and external service changes and stage removal of Manager-installed RPM layers. Packages with unknown origins and base image packages are retained. The system Bluetooth, NetworkManager and stock ydotool integrations are shared. Cleanup stops the Manager-specific ydotool unit where installed. If an owned Bazzite Companion service fails to stop, cleanup keeps its dependencies for a retry. Reboot Bazzite to complete any staged RPM changes.

Cleanup stops the shared Remote backend, removes its Serve route, restores temporary display and audio state, and reverts Ethernet and controller wake changes where recorded. It restores a verified Manager DNS record if it has not changed elsewhere. DuckDNS subdomains and externally managed DNS records remain with their owner. Failed restoration keeps the record needed for another attempt. Reopen the release package to retry and consult the global **Operation log**. The Manager removes only its own Decky plugin files and plugin-specific data. Decky Loader is shared even if an earlier Manager workflow initially helped install it. Both removals preserve the loader service, enablement, Steam integration, other plugins and their settings. Bazzite Portal reports installation state. Check Decky in Steam's Quick Access menu and open another plugin to verify operation. External Sunshine runtimes and original imported scripts remain in place. [Decky verification and recovery](decky_loader.md) · [Steam Game Mode compatibility](GAMEMODE.md)
