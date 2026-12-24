# Maintenance and recovery

## Diagnostics

If a restart is pending, check the affected capabilities on Dashboard. Wait for the next deployment before retrying installation. After restart, use **Run Checks** to distinguish missing packages from stopped services or incomplete setup. The Manager preserves disabled features and paused Remote connections.

- Use **Dashboard → Refresh status** to recheck installed components and service states.
- Use **System Management → Diagnostics → Manager services → Restart managed services** to restart active or enabled Manager services and recover from systemd start-limit errors.
- **System Management → Diagnostics** lists compact expandable categories in one full-width column. **Run Checks** inspects host commands, **Refresh Services** rereads live service state and **Export Support Bundle** saves the sanitized report. Failed and warning categories open automatically; successful categories and raw output stay collapsed. Host checks that have not been run are shown as **Not checked** rather than **No issues**.
- Use **System Management → Diagnostics → Export Support Bundle** to save a sanitized diagnostics report (components, services, connection health, recent user service logs and the private application log with credentials, keys and pairing links removed).
- Use **System Management → Diagnostics → Report a Bug** to preview and copy a Markdown report or open a prefilled GitHub issue form with the selected area, a short summary, steps and expected behavior. Include the optional sanitized system summary only when useful, delete any private details, and attach an exported Support Bundle if more context is needed.
- Use **System Management → Settings → Configuration Backup** to export, preview and restore display profiles, controller mappings, keyboard shortcuts, aliases, favorites, custom action metadata and feature states without touching paired devices, TLS certificates or DNS tokens.
- Use **Restore default controller mappings**, **Restore default keyboard shortcuts** or **Restore default aliases** to restore that category after confirmation.
- Use **System Management → Install & Updates → Manage Components → Remove** to select optional components, review the removal plan and confirm. Removing Remote leaves Bluetooth controller audio running if you keep Controller Input. For missing core resources, choose **Check and repair System Features** or **Install Application** on a fresh installation.
- Use **System Management → Install & Updates → Cleanup & Restore** to reset managed components or uninstall the Manager.

Review installation, removal and reset results in the global **Operation Log**. For a full release update, check the result in Konsole.

**Steam Game Mode indicators:** audio mute may mute the selected device without changing Steam's volume bar; Bluetooth changes may not immediately update Steam's switch. Screen Lock depends on session support and may not display a lock screen in Game Mode.

| Symptom | Check |
| --- | --- |
| A controller shortcut is visible but does nothing | Check that its feature and alias are installed, the row is enabled, and the buttons and hold time match. Run **Open dry-run reader** before changing the mapping. |
| A controller does not wake the PC | Open **Controllers → Wake on Controller**, refresh the device list and read the diagnostic. Check the connection and selected sleep mode, then follow the [hardware verification steps](controllers.md#verify-on-real-hardware). |
| The PC wakes and stays in Desktop Mode | Check **Switch to Game Mode after wake** and the controller's **Game Mode after wake** switch. Run **Verify wake**, then refresh the device list after the test to see the result. [Hardware verification steps](controllers.md#verify-on-real-hardware) |
| A remote shell cannot find an alias | Copy the full executable path from **Actions → Aliases & SSH**. Connect as the account that owns the mappings. |
| Remote cannot be reached | Check the active mode and its address in the Manager. For Local HTTP, make sure the device is on the same local network. |
| A display profile restores the wrong output | Inspect `display-profiles audio-list`, preview the profile and capture its audio again with the desired device active. |
| An update stops in Konsole | Read the failing step and any rollback message. If a backup was retained, keep the reported directory until the installation is recovered. Reopen the incoming Bazzite Companion package to retry. |

## Installed resources

| Resource | Location or name | Removal behavior |
| --- | --- | --- |
| Permanent desktop app | `~/.local/opt/bazzite-companion-manager/Bazzite-Companion-Manager.pyz` | Both full removal modes remove the verified app bundle, KDE launcher and owned icon. |
| User settings | `~/.config/bazzite-companion-manager` | Ordinary uninstall keeps profiles, mappings, pairings, ACME data and managed certificates. Complete Cleanup removes them after any required restore. |
| Installed user data | `~/.local/share/bazzite-companion-manager` | Contains the shared backend, action and controller tools, web assets and pinned streaming downloads. Ordinary uninstall keeps user actions. Complete Cleanup removes the managed copies. |
| Application log | `~/.cache/bazzite-companion-manager/companion.log` | Records unexpected errors: time, area, error type and code line. It never contains messages, typed text or addresses. It is limited to 256 KB plus one older file. |
| Cache and state | `~/.cache/bazzite-companion-manager` and `~/.local/state/bazzite-companion-manager` | Cleanup removes the app cache and keeps any recovery record needed for an outstanding restore. Runtime locks belong to the desktop login session. |
| Launcher and icon | `bazzite-companion-manager.desktop` and the matching icon in the user's data directory | Both full modes refresh the KDE application index. Existing unrelated desktop entries are preserved. |
| User services | `bcm-remote.service`, `bcm-controller-steam.service`, `bcm-controller-gamepads.service` | Bazzite Companion stops and removes its installed units. Wake on Controller runs inside the existing gamepad reader. |
| File Transfer | Private queue, staging and configuration under the Bazzite Companion user configuration directory | Updates and ordinary uninstall keep the queue. Complete Cleanup stops Remote, removes owned staging and leaves originals and completed received files in place. |
| Streaming services | Transient `bcm-remote-streaming.service` and `bcm-remote-sunshine.service` | Stop capture and restore temporary display and audio state before removing streaming files. External Sunshine installations are preserved. |
| Bluetooth wake | `bcm-controller-wake-scan.service` and `/var/lib/bazzite-companion-manager-wake/` | The service runs once before sleep to restore the requested scan interval after adapter resets. Removing the last managed scan setting removes the service and its helper. |
| Optional system services and grants | `bcm-keyboard-hotkeys.service`, `bcm-ydotoold.service`, exact per-user Bazzite Companion sudoers rules and `90-bazzite-companion-manager-wake-*.rules` | Remove verified Bazzite Companion resources. Restore recorded USB wake changes. Preserve stock services and rules assigned to other owners. |
| Decky | `~/homebrew/plugins/BazziteCompanionManager` and its matching Decky data, settings and logs | Remove verified plugin files while preserving Decky Loader, Steam and the other plugins. |
| Network resources | Manager-owned Tailscale Serve route, tracked DNS records and optional tracked SSH firewall changes | Remove the owned route, restore eligible DNS records and apply selected dependency cleanup. |

## Development checks

`sources/release.json` supplies the product version and channel. The build stamps the Manager, Remote bundle and Decky metadata and verifies both archives. See the [contributor release procedure](../CONTRIBUTING.md#publish-a-release) for the tag convention and release checks.

`tools/check_pinned_assets.py` is a maintainer-only helper excluded from packages and release archives.
Run `python3 tools/check_pinned_assets.py --check` from the repository root to compare pinned Sunshine and Moonlight Web Stream versions with the latest GitHub releases.
Use `--sunshine <version>`, `--bridge <version>`, `--fedora <list>` and `--apply` to checksum and atomically refresh pinned SHA-256 values; without `--apply` it prints the ready-to-paste updates.

Run the lint, Python regression suite and Remote JavaScript tests from the repository root.

```sh
ruff check .
python3 -m unittest discover -s tests
node --test remote/tests/model.test.js
```

With the JavaScriptCore 6.0 bindings installed, `python3 remote/tests/jsc_model.py` runs the Remote cases without Node.js. The browser checks require GTK 4, WebKitGTK 6, PyGObject and a graphical session. Build the disposable Remote site before running its browser check.

```sh
python3 remote/build.py
python3 remote/tests/webkit_smoke.py
python3 remote/tests/webkit_update_smoke.py
python3 remote/tests/webkit_input_layout.py
python3 remote/tests/webkit_streaming_rotation.py
python3 tests/webkit_manager_smoke.py
python3 tests/webkit_components_management.py
python3 tests/webkit_remote_guided_setup.py
```

The Manager page is split into `sources/ui/`. `ui_build.py` joins the files, and the build stores the result as `ui.html` in the package. Two builds of equal sources with the same tools have the same SHA-256.

`remote/dist/site` is generated from `remote/public` and the shared Remote guide. The release builder packages the same sources directly.

See [Steam Game Mode compatibility](GAMEMODE.md) for session limitations and [Decky verification and recovery](decky_loader.md) if the Quick Access entry is unavailable.
