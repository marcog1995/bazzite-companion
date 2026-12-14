# Bazzite Companion Experimental 1.2.7

- [x] Phase 1: Centralize device detection in a collapsible **Detected Controllers** section above **Wake on Controller**, move classification controls and the non-controller disclosure there, show only classified controllers in **Wake on Controller**, correlate sysfs batteries with detected controllers using safe matching and classification overrides, and refresh Manager and Remote battery data through the existing change feed.
- [x] Centralize the host dependency inventory in `host_dependencies.py`, show installed, missing required and optional or unused dependencies on Manager Dashboard **System dependencies**, reuse the same evaluation in Diagnostics, and rename the action runner page to **Run Actions** while keeping its tab ID, Sleep timer, aliases, SSH commands and guide links. Pass 316 Python tests and `tests/webkit_manager_smoke.py`.
- [x] Phase 2: Add native USB **Controller Audio Output** for DualSense, DualSense Edge, DualShock 4 and the official Sony USB Wireless Adaptor with verified PipeWire/ALSA card correlation, honest USB-only/Bluetooth and offline states, private saved preferences, default-sink preservation, hotplug reconciliation in the existing controller reader, standard PC audio output integration including disabled-card filtering, Manager **Enable Audio Output** control, documentation and regression coverage.
- [x] Remote Streaming configuration and hardware-aware Sunshine defaults: verify Linux Sunshine 2026.914.233613 options, detect GPUs/DRM render nodes, active session/capture methods, encoders, codecs/HDR status and recommend hardware encoding with software fallback; store validated expanded preferences in the private managed streaming settings with legacy `encoder` migration, compatibility warnings, Save and **Restore Recommended Defaults**; move **Remote Streaming** to the bottom of the Manager Remote page below connections, pairing, paired devices and Ethernet wake; preserve external Sunshine configuration, Desktop/Game Mode capture defaults and display recovery; update guides, changelog and collaboration docs.
- [x] Technical decision: Linux Sunshine 2026.914.233613 supports encoders `auto`/`nvenc`/`vaapi`/`vulkan`/`software` (Intel uses VAAPI; no Linux QuickSync), capture `auto`/`nvfbc`/`wlr`/`kms`/`x11`/`kwin`/`portal`, HEVC/AV1 modes `0..3`, NVENC/VAAPI/Vulkan/software tuning, `qp`, `min_threads`, `fec_percentage` and `lan_encryption_mode`; Windows-only or unsupported keys (QuickSync/AMF/VideoToolbox, Windows display-device HDR, Windows key repeat, NVENC HAGS/OpenGL-on-DXGI/split encode) are not exposed.
- [x] Pass 320 Python tests, 25 JavaScriptCore tests and `tests/webkit_manager_smoke.py` on 4096×2304 Xvfb. Version bump and PYZ/ZIP builds remain separate.
- [ ] Verify managed hardware-aware Sunshine defaults on physical AMD RX 580 VAAPI/EGL failure hardware with Software (CPU) fallback, NVIDIA NVENC/AV1 hardware, Intel VAAPI and multi-GPU systems, including HEVC/AV1/HDR capability reporting and Game Mode KMS capture.
- [ ] Verify physical DualSense, DualSense Edge and DualShock 4 USB audio output switching, default-sink preservation, disabling and reconnect reconciliation in Desktop Mode and Steam Game Mode on Bazzite hardware.
- [ ] Verify physical Bluetooth-only controller rows show the USB-only note without an audio switch, and that controller input, rumble, battery reporting and Wake on Controller remain unaffected while disabled controller cards stay out of audio lists.

## 1.2.6

- [x] Add managed Sunshine **Video encoder** preference (`auto` default, `software` CPU fallback) with strict validation, status/diagnostics hint for repeated EGL/VAAPI frame-import failures, Manager Remote Streaming control without re-pairing, external configuration preservation, troubleshooting documentation and unit coverage.
- [x] Pass 298 Python tests and `tests/webkit_manager_smoke.py` on 4096×2304 Xvfb, then build and verify `bazzite-companion-1.2.6.pyz` and `bazzite-companion-1.2.6-experimental.zip`.
- [ ] Verify Software (CPU) restores live Remote Streaming video on Radeon RX 580 / VAAPI EGL import failure hardware and confirm normal Automatic hardware encoding on supported GPUs.

## 1.2.5
- [x] Move controller battery status to Manager **Controllers** and Remote **Controllers** (keeping **Host status**) and move **Sleep timer** controls to Manager **Run Actions** and Remote **Actions → Power** under verified power enablement; keep Dashboards clean, update user guides and changelog, audit internal Markdown links and stale UI branding, and remove dead helpers.
- [x] Add maintainer-only `tools/check_pinned_assets.py` for GitHub release checks and bounded, URL-restricted Sunshine/Moonlight asset SHA-256 refresh with atomic dry-run/apply updates, maintenance documentation and mocked-HTTP tests; keep `tools/` excluded from the PYZ and release ZIP.
- [x] Pass 295 Python tests, 25 JavaScriptCore tests and all three 4096×2304 Xvfb WebKitGTK suites (`webkit_smoke.py`, `webkit_update_smoke.py`, `webkit_manager_smoke.py`), then build and verify `bazzite-companion-1.2.5.pyz` and `bazzite-companion-1.2.5-experimental.zip`.

## 1.2.4
- [x] Add **Hetzner** (`HETZNER_API_TOKEN`) and **Gandi LiveDNS** (`GANDIV5_PERSONAL_ACCESS_TOKEN`) Local HTTPS DNS-01 providers with safe single-token Lego environment passing, bounded urllib LAN IPv4 publishing and ownership-safe restore/delete, CNAME and multiple-A refusals, safe HTTP error mapping, Manager provider labels and urllib-mocked tests.
- [x] Add a **Sleep timer** with allowed 15/30/60/90/120 minute delays, transient `bcm-sleep-timer` user service running the resolved `power-ssh suspend` action, atomic private `sleep-timer.json` deadline, live status and cancel in Manager and Remote (`control` scope), power feature/provider gates and action gate, fake-subprocess/time unit tests and Remote scope tests.
- [x] Pass 290 Python tests, 25 JavaScriptCore tests and all three 4096×2304 Xvfb WebKitGTK suites (`webkit_smoke.py`, `webkit_update_smoke.py`, `webkit_manager_smoke.py`), then build and verify `bazzite-companion-1.2.4.pyz` and `bazzite-companion-1.2.4-experimental.zip`.
- [ ] Verify real certificate issuance and LAN IPv4 record publishing/cleanup with Hetzner and Gandi LiveDNS accounts.
- [ ] Verify real Sleep timer suspend, cancel, replacement and remaining-time display on physical Bazzite hardware.

## 1.2.3
- [x] Add read-only connected controller battery reporting from bounded `/sys/class/power_supply` reads in Manager `/api/state` and Remote `status`/`host-info`, with sanitized names, no identifiers or paths, Manager Dashboard chips and Remote Dashboard/Host status rows. Add fake-sysfs and Remote scope tests; pass 284 Python tests, 25 JavaScriptCore tests and rebuild the Remote bundle.
- [ ] Verify controller battery reporting on physical Bazzite hardware with Sony, Xbox and generic device batteries.
- [x] Fix host-state leakage in `tests/test_backend_packaging.py` (`setup_ydotool` now mocks `systemctl is-enabled ydotool.service`) and replace the last unescaped category-picker `innerHTML` update in `sources/ui.html` with DOM node updates.
- [x] Isolate Remote pairing and authentication rate limits per peer (bounded to 64 peers with a wider global cap), apply `auth` rate limits to failed Remote Input WebSocket handshakes, and serve immutable cache headers only for exact `?b=`/`?v=` static assets while keeping `no-store` for HTML, workers, manifest, API and downloads.
- [x] Move automatic Local HTTPS certificate renewal to wall-clock checks (15-minute poll, 45-second boot grace, 12-hour interval, 30-minute transient retry respecting `retry-after.json`/`interrupted.json`), persist safe renewal outcomes in `renewal-status.json` and surface them in Manager Local HTTPS status and Remote **Host status**. Share Netlink route events for Local HTTPS `manageDns` with a non-overlapping refresh lock.
- [x] Add self-contained `sources/config_backup.py` (staged in backend and required from 1.2.3 while keeping 1.2.2 launchers valid) for Manager **Configuration Backup** export, preview and transactional rollback-safe restore across display profiles, controllers, keyboard, aliases, favorites, custom action metadata and feature states—strictly excluding pairings, TLS certificates/keys, DNS tokens, custom script bodies and ledgers.
- [x] Add **Export Support Bundle** in Manager Diagnostics with strict redaction of Bearer/WebSocket tokens, PEM private keys, DNS tokens, `#pair=` links, Tailscale consent URLs and `$HOME` paths. Add read-only offline **Copy WoL MAC** on Remote Dashboard and **Copy wakeonlan command** under Remote Settings. Keep Decky Loader plugin unchanged (version metadata synced only).
- [x] Add `.github/workflows/ci.yml` on `experimental` (excluded from release archives) running PWA build, JavaScriptCore, Python `unittest`, 4K Xvfb WebKitGTK suites and `build_release.py` verification inside `fedora:43`.
- [x] Pass 279 Python tests, 25 JavaScriptCore tests and all three WebKitGTK headless suites (`webkit_smoke.py`, `webkit_update_smoke.py` migrating to 1.2.3, and `webkit_manager_smoke.py`) on 4096×2304 Xvfb. Verify 118 PYZ entries, 22 ZIP entries, 32 Remote assets (`1.2.3-bfdb934dcaa425bc`), matching standalone vs embedded PYZ bytes (`sha256: 2fb3c578bcc4...`) and zero `shell=True` / bare `except`.
- [ ] Verify real DHCP IP change on Local HTTPS (`manageDns`), real suspend/resume across ACME renewal checks, real provider certificate issuance, and physical streaming/mobile acceptance on isolated hardware.

## 1.2.2

- [x] Align streaming controls and rename the Remote guides. Preserve installed identities and stage only the selected package using its validated extension.

- [x] Pass 270 Python and 25 JavaScriptCore tests. Check ZIP and PYZ uploads beside unrelated archives, Remote controls at 260, 320 and 400 pixels, Manager WebKitGTK and the packaged 1.2.1 browser upgrade.
- [x] Verify both ZIPs, match all 117 rebuilt main PYZ entries and update the local installation from 1.2.1. Match the launcher hash, 32 Remote files and Decky version. Preserve the existing main history and keep collaboration files experimental.
- [ ] Physical streaming and mobile device acceptance remain open.

### Local DNS fix after 1.2.2

- [x] Reproduce the worker startup failure with loopback in the published PYZ. Import the worker from the archive or backend directory in isolated Python. Preserve process limits and credential handling.
- [x] Pass 15 targeted tests and verify the active LAN IPv4 through the locally patched Manager. Only remote_acme.py changed inside the installed PYZ. Published artifacts remain unchanged.
- [ ] Verify provider publication and certificate issuance during an explicit Local HTTPS setup.

## 1.2.1

- [x] Reproduce the unconfigured native provider classification on 1.2.0. Exercise the installed native Sunshine binary under a temporary profile with loopback HTTPS login, invalid login rejection and profile recreation.
- [x] Fit dashboard actions to panel widths, collapse secondary settings, refine analog travel and require a two-second press to close standalone Virtual Pad.
- [x] Pass 270 Python and 25 JavaScriptCore tests, Manager and Remote WebKitGTK checks and a 1.2.0 to 1.2.1 upgrade in one isolated web profile. Exercise eight panel arrangements at five viewport sizes, Settings disclosures, cancellation and timed closure, and congested input with a simulated socket.
- [x] Verify the packaged Manager loopback feed and File Transfer. Match 117 PYZ entries, 22 ZIP entries and 32 Remote assets. The installed listener served 1.2.0. The isolated Remote build is `9dde6d13029ffd01`.
- [x] Run the packaged streaming module with native Sunshine 2026.914.233613 and Moonlight Web Stream v3.0.2 on Xvfb with temporary storage, direct child processes and software H.264. Verify Desktop discovery after fresh setup, ordinary removal, missing credentials, private profile cleanup and rejected credentials. Verify 1,000 worker reports through a pipe. Physical video and cursor tests remain open.
- [ ] Check physical streaming and display recovery on both desktops, real Steam cursor response and mobile PWA behavior.

## 1.2.0

## Project identity and Remote controls

- [x] Verify the existing GitHub repository and both branch tips. Keep the HTTPS origin, update its slug and leave publishing to the owner.
- [x] Keep installed roots, the desktop ID, Decky folder, service IDs, authorization scopes, PWA identity and storage stable. Update visible names and validate both package generations. Require matching service markers and commands during maintenance.
- [x] Derive shortcuts and menu preferences from the scoped catalog. Preserve per-PC choices and dashboard arrangement. Reuse the touch editor in the viewer, support multi-selection and preview the real signed axis values locally.
- [x] Sample existing WebRTC reports only while viewing. Use sustained loss, jitter or latency for the warning and route confirmed disconnection through normal teardown. Retain the host recovery journal and the original Gamescope pipeline.
- [x] Inventory 146 files, check 12 shell scripts and review the 37 Remote routes. Pass 267 Python and 25 JavaScriptCore tests, Manager and Remote WebKitGTK checks, two WebKit upgrade scenarios including the 1.1.1 archive, and ten isolated Gamescope text layouts. Wait for native pointer motion before clicking the range control. The Remote suite passed three consecutive runs. WebRTC and controller events used fixtures.
- [x] Match 117 PYZ entries, 22 ZIP entries and all 32 Remote assets against the build inputs. Verify both update previews against the installed 1.1.1 backend and run the final 1.2.0 PYZ with an isolated home for the authenticated loopback feed and File Transfer. Remote build `508fe9abd87c89b5` remains local. The live Tailscale HTTPS listener served 1.1.1 during review.
- [x] Require exactly one Manager PYZ at the ZIP root. Test missing, nested and extra executables and report direct PYZ validation errors in the updater. Rebuild both 1.2.0 packages after 268 Python tests passed.
- [x] Move the linked experimental checkout to `bazzite-companion-experimental` using Git's worktree metadata. Preserve the existing working changes and leave the stable checkout in place.
- [ ] On isolated hardware check in-place update and removal, Steam Input cursor feel, physical gamepads, Decky, real session loss and physical display restoration. Test trusted HTTPS installation on Android and iOS.

## 1.1.1

## Shared Bluetooth wake setup

- [x] Compare five controlled deep sleep trials with disconnected controllers and unchanged USB hub policy. The user confirmed Xbox wake twice at 60 ms and twice at 160 ms, including one 329-second sleep. At 1280 ms the PC button was needed. Preserve the 11.25 ms scan window observed on this adapter. Restore test settings and keep raw HCI records private.
- [x] Use the paired controller identity to select the radio, share the setting across Bluetooth profiles and verify only the suspend interval. Use a bounded pre-sleep check for resets. Keep Game Mode selection independent. Expose one optional override per managed adapter in the Manager panel. Start collapsed with a live controller count and separate Game Mode status.
- [x] Pass 263 Python tests including 62 controller wake cases, 22 JavaScriptCore tests, Manager and Remote WebKitGTK checks, the offline upgrade and ten isolated Gamescope text layouts. Check the collapsed summary, enable count, shared adapter setup and interval reset in WebKit. Inspect light and dark screenshots at 620 and 1024 pixels. Exercise privileged changes only in fixtures.
- [x] Build and verify the experimental 1.1.1 PYZ and ZIP. Match the extracted UI, Manager and wake helper to the source, verify the unit with systemd-analyze and read the actual adapter through the extracted helper. Keep installed 1.1.0 and host settings intact.
- [ ] Check the packaged privileged setup, actual suspend, adapter reinitialization, power consumption, repeated overnight wakes and final restoration on hardware. Include Classic, LE and multiple radios. Keep physical wake separate from reconnection.

## Bluetooth wake verification on 1.1.0 sources

- [x] Match the installed wake module to the experimental source. Compare eight manual suspend cycles on Bazzite KDE with Intel AX200, BlueZ 5.87 and Linux 7.3.6. Keep captures and device identifiers outside the repository.
- [x] Confirm Xbox HID over LE wake with the USB root hub policy enabled and disabled in deep sleep and disabled in s2idle. Two deep sleep attempts required the power button, one with an active link and one with disconnection verified before suspend. Restore the original hub policy and deep sleep. Leave adapter policy, pairing and scan parameters unchanged.
- [x] Compare Classic HID connection events from DualSense and DualShock with the filtered Xbox advertising reports. Confirm the DualShock PS-button wake and automatic Gamescope startup. Keep the DualSense physical trigger unconfirmed. Verify that disabled Game Mode switching on Xbox is respected.
- [x] Protect LE eligibility through a disabled root hub and distinguish adapter preparation from peer attribution. Pass 55 wake tests and 256 Python tests overall. Clarify the physical verification procedure.
- [x] Follow up with controlled disconnected trials in the 1.1.1 investigation. No shared hub change is justified.

## 1.1.0 Shared pad editor and Remote guide

- [x] Add Edit Pad Layout beside Open Virtual Pad in Remote Input. Share the toolbar, permission checks and editor with Controllers. Suspend input during editing and preserve manual Stop.
- [x] Include the Virtual Pad instructions in Controllers and shortcuts and Remote Input from one guide source. Verify the offline bundle and the two entry points in WebKitGTK with a simulated input socket.
- [x] Test upgrades at a minor version boundary with distinct worker versions and migrate the packaged 1.0.15 PWA in the same browser profile. Check pairing, preferences, offline navigation and drafts.
- [x] Pass 255 Python tests, 22 JavaScriptCore tests, WebKitGTK Remote and Manager checks, and GTK text reception in isolated Gamescope with ten keymaps. Verify the packaged pad through evdev including stale state and teardown.
- [x] Build and inspect the experimental 1.1.0 PYZ and ZIP with Remote build 0882930eb301f564. Preview the upgrade with the installed 1.0.15 updater. Leave the live installation unchanged.
- [ ] Verify on phones and tablets in the installed PWA, including touch feedback, IME, Steam Input precision, multitouch dragging and physical controller feedback. Check real Sunshine playback and monitor recovery on the test PC.

## 1.0.15 Virtual Pad, multitouch and Remote Input

- [x] Preserve the existing experimental work. Verify installed 1.0.14 and the active Tailscale HTTPS shell, app, pad module and worker (52a1f250231dc7de). Leave the live service, Steam Input, Sunshine, Gamescope and physical displays unchanged.
- [x] Use the shared touch surface in both pads and the Controllers editor. Put sticks outside the directional and face controls in landscape. Keep position, size, visibility and optional discrete touch feedback local to this paired PC. Store separate orientations and fit them to the usable area. Keep editing independent of input and make the streaming pad hide ten seconds after the last release.
- [x] Connect automatically on entering Remote Input and reuse the session for the pad. Respect Stop through sync, focus and network changes. Capture native text in a focusable field outside the layout. Use independent mouse button pointers and a per-worker held set, with renewal while held and release on cancellation, inactivity and teardown. Streaming uses the viewer's own pointer path.
- [x] Repeat the off-center contact on both packaged builds in Chrome for Testing 159.0.8154.59 on Linux. On 1.0.14, contact alone sent (-14417,-9175). On 1.0.15 the first sample was neutral. Use first contact, a one CSS pixel noise threshold and a progressive radial response through full travel. Replay the browser samples through the extracted pad and verify evdev right stick values 1150, 10813 and 32767 at 10%, 50% and 100% travel, diagonal (23170,23170), negative travel and neutral release.
- [x] Test three simultaneous emulated touch points and capture field focus without page scroll in Chrome at four phone sizes. Check pad geometry at 17 viewport sizes. Verify actual held left movement, independent right and middle buttons, stale release, explicit release and EOF through the packaged worker with a private ydotool socket and exclusive readback of its new evdev device. Verify packaged pad creation and cleanup twice.
- [x] Review the scoped changes against the starting worktree and inspect the Git diff. Address narrow viewport spacing, stale held state, per-PC preference deletion, legacy button support and update persistence. Pass 255 Python tests, 22 JavaScriptCore tests and four WebKitGTK runs under Xvfb (Remote, Manager, update, packaged 1.0.14 migration). Use simulated sockets and vibration in the UI tests. Check actual GTK text in isolated Gamescope with it, us, gb, fr, de, es, ru, gr, us:intl and us:dvorak.
- [x] Verify the 1.0.15 PYZ, ZIP, packaged CLI and installed updater preview. Compare 82 canonical entries and 31 web assets. Serve the extracted backend on loopback and confirm online and offline Remote 020efe2c32e03104. Synthetic H.264 WebRTC reported 59 fps at 720p and 90 fps at 1440p. These figures describe a local browser test only.
- [ ] Verify Steam Input cursor precision, real drag and drop, text selection and resize in KDE and games. Check mobile IME, OS keyboard, orientation, touch vibration and controller rumble on Android, iOS and iPadOS in browsers and installed PWAs. Check repeated real Sunshine playback and physical display recovery in both sessions on an isolated test installation before publication.

## 1.0.14 Remote Streaming, Quick Access and Virtual Pad

- [x] Preserve the working 1.0.13 Gamescope capture path reported by the user. Verify the installed backend and trusted Tailscale HTTPS assets (Remote 3ebe4159d1b6d1cf). Keep the live installation unchanged.
- [x] Use Remote Streaming across the Manager, Remote, components, APIs, service lifecycle, installer, tests and guides. Keep the existing pairing scope. Resolve old settings, unit ownership, routes and component IDs at compatibility boundaries. Retain the package entries required by the 1.0.13 validator.
- [x] Share navigation and Quick Access eligibility. Keep ordered, per-PC choices across permission changes and updates. Test registry extension, hidden selections and stale routes.
- [x] Use standard Gamepad API positions and one owner per slot. The pinned viewer's standard table starts with B, A, Y, X. Send named positions once through its authenticated input channel. Use the existing Remote Input worker with Linux uinput for the standalone pad. Share touch and physical state, with independent overlay timers and a full-viewport black stage. Keep custom encoded quality independent of physical modes.
- [x] Review the diff again for migration, display recovery, revocation, release ordering, input limits and update races. Separate pointer and gamepad budgets and correct stick click hit areas. Verify 20 controls including Close at 17 Chrome viewport sizes from 320×568 to 1920×1080.
- [x] Pass 252 Python tests, 20 JavaScriptCore tests and four WebKitGTK runs under Xvfb (Remote, Manager, update and packaged 1.0.13 upgrade). Use socket and viewer fixtures for touch, controls, permissions and navigation. Check the GTK receiver in nested Gamescope for it, us, gb, fr, de, es, ru, gr, us:intl and us:dvorak.
- [x] Build local experimental 1.0.14 (Remote 52a1f250231dc7de). Compare 82 canonical entries and 31 web assets. Verify both archives with the installed updater, preview the upgrade, launch the packaged CLI and test the packaged worker twice with exclusive evdev readback, stale neutralization and device removal.
- [x] Serve the extracted package on loopback. Verify offline loading in Chrome for Testing 159.0.8154.59 on Linux. For synthetic H.264 WebRTC video, the receiver reported 60 fps at 1280×720 (60 requested, 234 decoded, 0 drops, 0.093 Mbps) and 90 fps at 2560×1440 (120 requested, 341 decoded, 0 drops, 0.162 Mbps). The low-detail source tests decoding and picture detection only. Check the installed viewer input class with a simulated control transport.
- [ ] Test the update on an isolated Bazzite installation. Verify Steam and games with physical pads on iPadOS, Android and desktop browsers, including installed PWAs, Steam Input preferences, face positions, haptics, reconnect and simultaneous touch.
- [ ] Check repeated KDE and Gamescope streams with Sunshine, audio, input, actual delivered quality, session changes and disconnects. Verify recovery after interrupted temporary layouts across boots and check HDR, VRR and physical signal stability. Keep publication pending real-device verification.

## 1.0.13 Capture, installation and Bluetooth wake

- [x] Inventory tracked and pending sources, services, routes, packaging inputs, tests and guides. Recheck the changed paths against installation, rollback, access control, offline data and service ownership. Preserve the existing experimental work. Inventory coverage does not establish hardware acceptance.
- [x] Verify installed 1.0.12 (Remote 6b9e919bcdaa5729) on Bazzite 45.20261205, kernel 7.3.6-ogc4.1, Plasma Wayland, Radeon RX 9060 XT and native Sunshine 2026.914.233613. Four Game Mode logs show 180–181 framebuffer acquisition failures each. KWin ScreenCast used the same H.264 Vulkan encoder without those KMS errors.
- [x] Request temporary composition on the verified primary Gamescope display before starting managed KMS capture. Retain the previous property and restore only the matching session after capture stops. Keep physical display state unchanged. Check picture progress in the viewer and report missing frames. Verify lease acquisition and release on a nested compositor.
- [x] Check the installed Tailscale Serve HTTPS endpoint, TLS, redirects, public assets, worker and offline loading. Keep the native installation prompt available, provide a maskable icon and handle static HEAD requests. Preserve scope, paired data and existing update rules. Test Chrome for Testing 159.0.8154.59 on Linux in an isolated profile, including installation, standalone launch and offline reload. No Android device was attached.
- [x] Check BlueZ 5.87, Intel AX200, btusb and deep sleep. The Xbox HID over LE peer has kernel flags 0x07 and the Classic HID Sony peers have 0x01. All permit wake. Xbox reappeared 0.48 and 0.54 seconds after resume with automatic switching disabled. The kernel omits Bluetooth debugfs. Record advertised HID, connection and adapter sleep evidence separately. Keep the selected verification open if an excluded device reconnects first.
- [x] Second review corrected input socket close codes, input validation, install prompt timing, an empty Quick Access panel and an import dependency in staged maintenance. Pass 247 Python tests, 18 JavaScriptCore tests and all three WebKitGTK suites under Xvfb, including the 1.0.12 to 1.0.13 update. Read actual GTK text under nested Gamescope on it, us, gb, fr, de, es, ru, gr, us:intl and us:dvorak.
- [x] Verify the 1.0.13 ZIP, executable PYZ, Decky metadata, all 82 canonical entries and 28 Remote resources (3ebe4159d1b6d1cf). Run the packaged CLI, both 1.0.12 updater previews and an isolated upgrade dry run with no missing packages. Check Chrome standalone installation and offline launch from the extracted server on loopback. Two synthetic 640 × 360 H.264 WebRTC sessions reported 60 and 59 fps, 235 and 234 decoded frames, no reported drops and a dark-to-visible transition. This measures a local browser path only.
- [ ] Verify on the installed candidate with a phone. Compare repeated Steam, game and Plasma sessions, visible pictures, delivered frame times at 60 fps, audio, input, teardown, display signal and recovery. Confirm keyboard output in Steam and mobile IME behavior. Test Android Chrome WebAPK installation and iOS PWA resume under trusted HTTPS.
- [ ] Compare one controller per suspend, connected and disconnected before sleep. Inspect LE filter programming, scanning and controller advertisements across sleep on a test system. Compare supported sleep states. Verify physical wake separately from reconnection and opt-in Game Mode switching. Repeat clean installation, repair and removal on isolated hardware with shared Decky Loader.

## 1.0.12 Literal text and managed Game Mode capture

- [x] Compare the installed 1.0.11 launcher, backend, text helper and Remote bundle with the experimental build. Verify the isolated test processes use the candidate implementation.
- [x] Route unmodified printable keys, Symbols and device text through the shared text path. Use the verified Gamescope input method and resolve ambiguous single keys against the focused Xwayland keyboard group. Preserve the existing KDE paste and physical combination paths.
- [x] Reproduce the single-character mismatch with two groups. Test the correction in a nested Gamescope Xwayland GTK field with virtual KWin input. Keep the opt-in headless receiver in tests/gamescope_text_smoke.py.
- [x] Select the official release RPM for the Bazzite deployment through host_dependencies. Keep managed configuration and pairing intact while moving to the native provider after boot. Start the transient host with KMS in Game Mode and KWin capture in Plasma Wayland. Never change the physical layout in Game Mode.
- [x] Bazzite 45.20261205, KDE Wayland, Gamescope 3.17.0, Sunshine 2026.914.233613. Verify the Fedora 45 x86_64 RPM checksum and capability metadata. An unprivileged extracted binary could not acquire the DRM framebuffer. Keep the active desktop and installed services unchanged.
- [x] Read the GTK field after full strings, individual characters and replacement edits in headless Gamescope on it, us, gb, fr, de, es, ru, gr, us:intl and us:dvorak. Verify the packaged helpers on it and us:intl. Check the same multilingual string through isolated KWin Wayland clipboard paste. Exercise the us,it group 0 fallback with synthetic input confined to virtual KWin.
- [x] Run the extracted Fedora Sunshine binary on the private KWin display with an isolated PipeWire graph. KWin ScreenCast entered the streaming state and Sunshine detected H.264, HEVC and AV1 Vulkan encoders. No browser video, sound or frame-rate measurement was made in that probe.
- [x] Pass 242 Python tests, 17 JavaScriptCore tests and the Manager, Remote and update WebKitGTK suites on Xvfb. Upgrade the same browser profile from the 1.0.11 bundle to 1.0.12 build 6b9e919bcdaa5729. Verify both archives, byte-identical embedded PYZ, installed 1.0.11 update previews and packaged installer dry run. The only missing package in the actual deployment preview is Sunshine.
- [x] Verify the deployed native Sunshine binary, file capabilities and retained client connectivity. Framebuffer acquisition remains under investigation.
- [ ] Measure decoded video, frame pacing at a requested 60 fps, audio, input and repeated teardown in Steam, a game and KDE with a physical mobile client. Check the actual installed PWA version after upgrade.
- [ ] Verify both keyboards in Steam and games with the real input devices, dead keys, Compose, mobile IME, layout changes and session transitions. Nested tests do not establish acceptance on the Steam shell.

## 1.0.11 Remote help and experimental Game Mode streaming

- [x] Compile the dedicated application guide into the cached Remote UI. Retain the setup guide and include the app guide in the Manager's local manual.
- [x] Distinguish literal **Symbols** and Device Keyboard input from physical key and modifier combinations. Replace the Game Mode Clipboard path's default Ydotool typing map with the shared Gamescope text translator.
- [x] Reuse an active native Sunshine KMS provider in Game Mode. Restrict its viewer to encoded-video quality changes, request SDR and keep the KDE display transaction out of the Game Mode start and stop paths. Keep the managed AppImage for KDE.
- [x] Remove development history and repetitive product explanations from the guides and interface. Keep release history in the changelog and document the copy standard in AGENTS.md.
- [x] Verify the full punctuation, letter, digit, accented-character and AltGr sequence in the receiving GTK entry under isolated KWin Wayland and nested Gamescope Xwayland. The tests used the same committed-text translation and injected input into the test compositor. Verify US and Italian layouts in the XKB regression tests.
- [x] Pass 232 Python tests and 17 JavaScriptCore tests. WebKitGTK exercises the guide at phone widths down to 320 CSS pixels with the host disconnected, light and dark themes, the symbol toolbar, Game Mode layout restrictions, a return to Desktop Mode and an update from the packaged 1.0.10 PWA.
- [x] Check the active Bazzite deployment. It uses the managed Sunshine AppImage and has no active native KMS provider. Confirm the need for native Sunshine and the known Gamescope direct-scanout limitation in upstream documentation. Keep capture privileges, external configurations and session startup under their respective owners.
- [x] Verify the local experimental PYZ and ZIP, both integrated guides, identical executable bytes in the ZIP and exclusion of collaboration files. Replace the superseded experimental packages after verification.
- [ ] Verify playback, video frame pacing at a requested 60 fps, audio, input and repeated teardown with the live Bazzite Steam shell, an active native Sunshine KMS service, a running game and a physical mobile browser.
- [ ] Verify Game Mode text in Steam fields on target hardware. Nested Gamescope and isolated KDE sessions exercise the input path without switching the desktop in use.

## 1.0.10 installed shell, Gamescope text, automatic recovery and Actions

- [x] Replace 1.0.9's navigation fallback to a previous shell. Preserve same-build repairs, the application's origin and offline configuration. Guard activation with the highest activated release and migrate to a worker URL an older BCM server cannot supply.
- [x] Route Game Mode live edits through the Wayland seat keymap and libxkbcommon. Validate the complete edit before sending deletes or key presses. Keep the existing physical key path and KDE clipboard-based committed text.
- [x] Resume recovery in the existing user service after a reboot, including when KDE initially reports a different geometry with the original monitors present. Distinguish display readiness failures from a persisted limit on actual corrections. Reuse shared locks and change notifications.
- [x] Give each permitted group from the shared Manager catalog its own collapsed panel in Remote Actions. Keep the catalog order and titles, the audio output selector, action confirmations, Favorites and Search. Migrate old navigation links and Quick Access preferences.
- [x] Put Remote Display Profiles above Connected Displays and apply a synchronized profile directly from its collapsed row. Keep the saved-profile and live-connection checks.
- [x] Pass 226 Python tests, 17 JavaScriptCore tests and the Manager, Remote and PWA WebKitGTK suites. Reproduce the 1.0.8 to 1.0.9 regression with archived code and verify upgrades from both packages, failed updates, offline relaunch, same-build cache repair and stale server protection in 1.0.10.
- [x] Read an actual Italian keymap from an isolated headless Gamescope seat. Verify XKB mapping for Italian and US keys, unsupported characters, repeated characters, press and release order, and the unchanged KDE paste path in fixtures.
- [x] Verify staged dependency, installation, update, rollback and removal behavior. Check Python, JSON and shell syntax, and scan the additions for private keys and common credential patterns.
- [x] Verify category order, independent panels, live component filtering, profile ordering and application from a closed row in WebKitGTK. Verify the same-version PWA update from the preceding 1.0.10 package with its distinct build identifier.
- [x] Remove the alias-only Actions panel while retaining aliases in Search and Favorites. Give each visible category a distinct icon and open the Settings alias editor through **Check aliases**, with editing and an explicit **Close** control.
- [x] Fetch the detailed Host status report only when requested. Display installation, activation, service runtime and controller wake support separately. Use the live Controller Input installation marker and effective activation flag.
- [x] Pass 227 Python tests and 17 JavaScriptCore tests. Verify the explicit Host status check, alias editor with draft protection, alias search and Actions category icons in WebKitGTK. Check the report in phone portrait and landscape viewports. Pass the Manager and same-version PWA update smoke suites.
- [ ] Verify a physical Bazzite shutdown and reboot mid-stream, transition from Game Mode to KDE, real signal stability and live Game Mode keyboard input. Verify foregrounding and offline reopening on iOS Home Screen and Android PWA installations.

## 1.0.9 display recovery, automatic synchronization and offline Remote

- [x] Reconcile a pending display journal against stable, normalized KScreen observations even after the correction budget is exhausted. For a different boot, permit automatic changes only when the previous temporary layout is recognized.
- [x] Serialize verified Wayland profile application, accepting the current layout, temporary streaming layouts and restoration with the existing display lock. Preserve the journal on failure. Allow streaming without a modeset while a previous layout is pending.
- [x] Signal journal changes through the Manager and Remote change feeds. Keep the two recovery actions within the paired streaming scope. Read operational state from the host and guard the UI from earlier in-flight responses.
- [x] Use the existing revision and change feed on startup, return, reconnect and a visible 45-second fallback. Pull changes independently of the preference to send saved edits automatically. Timestamp only a verified revision or accepted snapshot.
- [x] Persist a validated configuration snapshot per PC. Keep live recovery, file bodies and Clipboard text out of the offline snapshot. Use a complete matching app shell or the most recent complete predecessor. Preserve the installed PWA identity and IndexedDB preferences.
- [x] Fit the touchpad and direct keyboard controls to the visible viewport. Keep keyboard scrolling inside its panel and put persistent sensitivity in the Pointer popover.
- [x] Inspect the host in read-only mode. The older journal records two corrections for the same topology. All original connectors are present, and the actual screen positions differ from the saved original.
- [x] Pass 221 Python tests and 17 JavaScriptCore tests. Run the Manager, Remote and PWA update WebKitGTK smoke suites on Xvfb. Verify a same-origin update from the packaged 1.0.8 build, reconnect and automatic recovery status refresh, cold launch on host failure, and fallback to the preceding shell after removing a current cache entry.
- [x] Exercise the existing dependency and maintenance contracts in isolated fixtures, including shared ownership, selective removal, rollback and payload validation of the 1.0.8 launcher and archive. Check Python, JSON and shell syntax and scan the changes for private keys and common token patterns.
- [ ] Verify physical monitor restoration through reboot, suspension and Game Mode on an isolated Bazzite installation. Verify physical mobile Home Screen resume, offline launch, file download and native keyboard behavior. Browser and simulated recovery tests cannot measure signal stability or predict storage eviction.

## 1.0.8 UI refinement and publication

- [x] Consolidate Manager Settings around installed feature switches, appearance and file storage. Keep detailed service information in Diagnostics. Present package selection, repair and removal together in Install & updates.
- [x] Keep only generic PC and Linux/KDE presets in the integrated keyboard. Use a common modifier row, preserve both keyboard modes and clear local input state on disconnect.
- [x] Store pointer sensitivity per paired PC in the existing IndexedDB settings. Use a full-width native range with a multiplier readout and pace cursor motion below the backend event limit.
- [x] Audit the component registry, staged maintenance, permission checks, transport, shared services, public guides and package inventory. Apply the Clipboard scope on the action route, limit the receive time for partial WebSocket frames, reject unverified input units and retain state and dependencies after a failed service stop.
- [x] Validate Python, Bash and JSON syntax, repository documentation links and common credential patterns. Retain the existing application version because 1.0.8 is the pending experimental release and the PWA build identity distinguishes updated resources.
- [x] Pass 216 Python tests and 17 JavaScriptCore checks. Run the Manager, Remote and PWA update smoke suites in isolated Xvfb profiles. Exercise native pointer clicks at both slider endpoints and verify the preference across navigation, reload and update from the preceding local 1.0.8 bundle.
- [x] Verify the standalone PYZ, its matching copy in the ZIP and the 19 offline guides. Check that the stable worktree remains clean at its original commit.
- [ ] Verify remaining physical mobile, KDE Wayland, Game Mode and target Bazzite service lifecycle behavior on isolated hardware.

## 1.0.8 package architecture and Remote Input

### Decisions and implementation

- [x] Organize install choices into System Features, Additional Interfaces and Input Methods. Resolve shared module requirements from the existing component registry and track the RPM consumers separately from package ownership.
- [x] Include Remote Desktop, Remote Input and File Transfer with BCM Remote and reuse the local Clipboard module. Keep Decky independent of BCM Remote and preserve the shared Decky Loader.
- [x] Persist feature deactivation separately from installation. Check the activation record for remote operations, the Manager, the action dispatcher and installed control commands. Keep remote permissions and paired credentials independent of activation. Reuse component-change notifications for available actions and UI state.
- [x] Repair one selected package from the open Manager build. Preserve pairings, certificates and pending file transfers on selective Remote removal. Leave the existing dependency ownership ledger and Complete Cleanup in charge of host package removal.
- [x] Separate Clipboard, Remote Input and File Transfer in BCM Remote. Keep an integrated grouped BCM System Keyboard and a separate Device Keyboard. Use the same authenticated WebSocket for both.
- [x] Fix idle input connections. The old buffered HTTP reader could remain unusable after a socket timeout. Read frames directly after the WebSocket upgrade, add lightweight heartbeat messages and reconnect with the saved pairing using a single backoff timer. Send key combinations as complete press and release events.
- [x] Require the new activation module in 1.0.8 packages and validate preceding launchers against their own release requirements. Preserve stable PWA installation identifiers.

### Verification and next steps

- [x] Pass 213 Python tests and 17 JavaScriptCore checks. Exercise idle ping followed by input, stale requests after deactivation, shared host dependency references, UTF-8 input forwarding and staged updater rollback in isolated fixtures.
- [x] Pass all three WebKitGTK smoke suites on Xvfb. Exercise both Remote Input keyboard modes, touchpad gestures, reconnect without input replay, live Manager File Transfer and the PWA update on the same origin. Verify upgrade from the preceding packaged 1.0.7 worker without re-pairing.
- [x] Validate the tracked 1.0.6 launcher and the previous 1.0.7 package with the new updater's release-aware payload checks.
- [x] Build and verify the 1.0.8 Manager PYZ and complete Experimental ZIP. Keep the executable in the experimental checkout and the ZIP in the projects directory.
- [ ] Verify iOS Safari and Home Screen, iPadOS, Android, real Wi-Fi loss and changes, physical input alongside Remote Input, KDE Wayland and Steam Game Mode.
- [ ] Verify real installation, repair and selective removal from a clean Bazzite deployment, including systemd, layered RPM activation and Decky in Game Mode.

Work on `experimental` coordinates Marco G. (`marcog1995`) and Alberto (`AlbiB97`). Alberto's independent listener, tailnet, DNS and Ethernet wake work remains part of the shared implementation. The desktop, Game Mode and streaming work use the same installed backend. The canonical repository is `marcog1995/bazzite-companion`.

## Current scope

- [x] Keep the Manager, Decky and BCM Remote on version 1.0.12 with the shared BCM package and launcher identity.
- [x] Preserve one Remote backend with independent Local HTTP, Local HTTPS and Tailscale HTTPS listeners. Keep provider updates and certificate renewal scoped to owned records and the configured network.
- [x] Keep shared revisions and transaction receipts for controllers, keyboard, profiles and Favorites. Keep Quick Access local. Reuse change notifications and the existing foreground fallback.
- [x] Preserve the PWA manifest identity, pairing and browser preferences across releases. Verify each complete offline bundle before activation and wait for open drafts, saves and stream shutdown.
- [x] Keep the authenticated viewer on its paired origin. Preserve display and audio recovery, pinned Sunshine and Moonlight, input controls and local viewing preferences.
- [x] Keep the physical controller registry independent of the current USB route when identification is reliable. Retain Retry Wake Setup and Remove Device, recheck hardware support on the current route and preserve shared USB wake controls.
- [x] Allow one Game Mode request after an authorized physical controller reconnects within six seconds of resume. A competing event does not block this path. Button-only inference still requires a single unambiguous controller.
- [x] Validate the incoming update and the installed launcher against the required resources for their respective releases. Keep pairing records under backend ownership during update and rollback.

## 1.0.7 Remote Input

- [x] Add an optional Remote Input component that depends on BCM Remote and the existing ydotool/uinput path. Clipboard and File Transfer remain technically independent; Remote Desktop is unaffected.
- [x] Add the per-device `remote-input` pairing scope without changing permissions already stored for paired devices. The invitation UI offers this scope only when the component is installed.
- [x] Add a same-origin WebSocket endpoint with exact Origin and host checks, existing token authorization, permission revalidation, a single active client, bounded frames and event-rate limits.
- [x] Restrict events to bounded relative pointer motion, wheel movement, three mouse buttons and explicit Linux key codes. Launch a transient user worker with fixed ydotool argument lists; close it on disconnect, revocation or backend shutdown. No shell command or Sunshine/Moonlight path is exposed.
- [x] Add the responsive Remote Input page, relative touchpad, tap-click, two-finger scroll, click buttons, sensitivity control and a modifier-aware virtual keyboard. Stop sessions when leaving the page or backgrounding the PWA and defer PWA reload while a session is active. The page now hosts Clipboard in a distinct panel when both permissions are available; File Transfer has its own page and Clipboard authorization remains independent.
- [x] Stage the existing BCM ydotool daemon for the next boot when `rpm-ostree` has staged its package. Keep the shared daemon installed while Clipboard or Remote Input remains; selective removal keeps stock ydotool services and shared RPM dependencies.
- [x] Include the worker, backend and versioned PWA asset in the release and installed backend inventories. Add user guidance and dependency documentation.
- [x] Make Manager payload validation release-aware. Remote Input resources are mandatory for 1.0.7 and later, while a valid installed 1.0.6 launcher remains acceptable during a 1.0.7 maintenance update.
- [x] Rebuild the 1.0.7 PYZ and Experimental ZIP after the updater compatibility correction; retain the existing version number.
- [x] Pass 208 Python unit and integration tests, including WebSocket scope, event validation, one-client enforcement, revocation and disconnect cleanup. Pass 17 JavaScriptCore model checks and the BCM Remote, PWA update and Manager WebKitGTK smoke suites. The Manager UI smoke ran with a 4096 × 2304 Xvfb screen to cover its 4K resize case.
- [x] Build and verify the experimental 1.0.7 PYZ and ZIP, including the Remote Input helper, static PWA module, pairing scope and bundled guide.
- [ ] Exercise real KDE Wayland input, simultaneous physical input, mobile browsers, Wi-Fi loss, Game Mode and systemd service lifecycle on an isolated Bazzite host. No physical input was injected during implementation tests.
- [ ] Retry the 1.0.7 maintenance update on the user's Bazzite installation; this workspace does not modify or install packages on that host.

## 1.0.6 modular installation and interface

- [x] Share component script ownership and BCM dependencies between the installer, updater and selective removal. Connect Display Manager restart to System controls, Decky to the controller runtime, and streaming to BCM Remote.
- [x] Include File Transfer with BCM Remote and separate it from Clipboard and its Linux text tools. Preserve pairing scopes, pending offers, received files and destination settings. Fix missing modules in staged update and cleanup operations.
- [x] Use runtime component evidence for optional Manager pages and Remote navigation. Refresh catalogs on the existing change feed, scope Remote catalog entries and require the provider for direct display and audio operations. Preserve dormant mappings, aliases, Favorites and Quick Access preferences.
- [x] Combine action editing and SSH commands with copy controls for alias paths and full commands. Keep SSH export, validation and the existing action invocation paths. Keep archived configurations readable while components are absent.
- [x] Add one contextual offline guide link per page, improve intrinsic table sizing and confine horizontal overflow to tables and code. Use distinct light theme surfaces and an 860 × 600 logical-pixel native minimum bounded by the work area.
- [x] Offer one Share or Save File action from the Remote preview. Keep sharing, streamed save and a same-button authenticated attachment fallback.
- [ ] Record physical mobile attachment behavior, KDE scaling and complete live Bazzite lifecycle checks when hardware and an isolated installation are available.

### Manager navigation follow-up

- [x] Reset the Manager scroll position when switching sections. Opening Guides from the sidebar starts at the page heading. Direct links to a guide or chapter still reveal the selected content.
- [x] Verified navigation among long Install & Updates, BCM Remote and Guides pages in WebKitGTK. Selecting the current section keeps its scroll position.
- [x] Removed the clipped outline on pointer interaction with native selects and retained an inset keyboard focus indicator. Verified mouse and keyboard input on Theme and Display Profile in WebKitGTK on X11.
- [x] Added an authenticated BCM Remote action to retry restoration of the saved display snapshot after automatic recovery reaches its retry limit. A manual retry resets only the correction budget and retains the snapshot until KDE verifies the layout.
- [x] Confirmed the retry is serialized with display operations, requires the paired device's Streaming permission, and leaves the saved snapshot in place on failure. Added a Remote UI callback and regression coverage for retaining the journal and resetting only the explicit retry budget.
- [x] Passed 202 Python tests, 17 JavaScriptCore tests and both BCM Remote WebKitGTK smoke suites. Rebuilt and verified the version 1.0.6 PYZ and Experimental ZIP, including the Remote recovery action in the packaged app bundle.
- [ ] Verify manual recovery on the actual KDE display stack with the user's saved layout. No physical display recovery was triggered during these tests.

## 1.0.5 Manager settings, manual and live activity

- [x] Rename the local Overview to Dashboard and align the common navigation order with BCM Remote. Keep host administration and remote Quick Access and Favorites in their respective dashboards. Show recent transfers and pairing on the Manager Dashboard.
- [x] Keep profile names within their field and lay out New Profile, capture and deletion at the available width. Use a native minimum of 620 × 480 logical pixels, bounded by the available display area. Keep appearance independent of KDE and remote-client preferences. Let the compositor place windows instead of storing display coordinates.
- [x] Add System Default, Light and Dark with immediate application. Keep Start maximized and Reset Appearance in Manager Settings. Manage only verified BCM Remote, controller-reader and keyboard-listener units. Show installed, running and startup states independently. Preserve startup choices through updates and use capture recovery and the transfer lock for Remote maintenance.
- [x] Compile the 18 public Markdown documents into a searchable internal manual in the PYZ. Use formatted headings, sections, tables, links and selectable commands. Keep existing technical documentation resources for packaged component compatibility and exclude collaboration files from the integrated manual.
- [x] Keep a dedicated File Transfer page in the Manager and both Clipboard and File Transfer in BCM Remote. Preserve Clipboard permissions, aliases, Favorites and keyboard and controller workflows. Share a three-file recent activity view and keep a separate complete pending list. New outgoing offers receive their own expiry. Clear Activity changes display history while Clear Temporary Files cancels waiting outgoing offers.
- [x] Combine BCM Remote settings and scope-checked host tools in Settings. Preserve unsaved alias edits when saving PC preferences. Redirect existing Settings bookmarks that use the legacy tools hash.
- [x] Open a selected manual guide at the top. Keep explicit heading links targeted and coalesce concurrent manual loads.
- [x] Use the existing configuration and kernel watcher for a single authenticated local subscription, with keyed changes and bounded foreground fallback. Refresh only the visible page's relevant operations and protect active inputs, unsaved editors, focus and open controller groups.
- [x] Fix the packaged Manager's change feed. The portable launcher now shares its running extracted Manager with lazy backend imports. Keep watches across creation and replacement of the configuration root, and reread the transfer queue if an event arrives during an existing request.
- [x] Keep file previews within BCM Remote with a visible Back to BCM Remote button and return focus to the incoming list. Keep the existing authenticated download boundary, direct streaming save and small-file sharing where supported. Viewing a preview leaves the file offer pending.
- [ ] Verify save and return from the preview on physical iPhone and iPad Home Screen installations, and test Android with large files. Embedded PDF viewing and download destinations depend on the browser. Physical KDE scaling and stream and service transitions remain part of the hardware acceptance round.

## 1.0.4 Manager, File Transfer and display recovery

- [x] Inventory the existing Manager views and preserve their control identities, conditional visibility and backend routes. Overview retains application, service and status controls. Install & updates retains component and method selection, preview, update and the three removal modes. BCM Remote retains independent listeners, certificate setup, advanced TLS, pairing, revocation, streaming and Ethernet Wake. Displays retains profile management, preview, output geometry and audio controls. Controllers retains mappings, preference, test, reference and all Wake-on-Controller operations. Keyboard, Custom actions, Action aliases, SSH commands and Shortcut reference retain their editors, catalogs and imports or exports. Run Actions retains command, action and Clipboard text tests. Diagnostics & docs retains service checks and guides. The Operation Log remains global.
- [x] Adopt BCM Remote light and dark colors, shared surface and control styles, system typography and matching focus treatment in the existing Manager window. Use stacked cards at narrow widths, two or three columns for independent panels, and full-width editors and logs. Keep the existing navigation and the same Operation Log behavior.
- [x] Start install choices clear and keep Select All, Install All and individual selection. New invitations default to all available permissions. Send the reviewed permission list only on explicit invitation creation. Existing devices retain their scopes and can gain File Transfer explicitly.
- [x] Stream file bodies through the existing authenticated listeners. Keep outgoing copies and transfer state in a private SQLite-backed queue, scoped to the intended device. Publish completed incoming data with a no-replace link in the configured receive directory. Track length and SHA-256 during streaming. Keep received files and source originals outside cleanup. Use browser downloads or a detected save picker and retain sent files for retries within seven days.
- [x] Reuse Remote configuration notifications for incoming file offers, keep File Transfer outside PWA resource caches and defer shell reloads during file selection or active transfers. The native Manager keeps the existing PySide/PyQt and WebKitGTK file choosers and has a KDE dialog fallback for browser app mode.
- [x] Save a session-identified KScreen snapshot with exact mode ID, refresh and scale values. Wait for owned capture to stop, apply a delta and verify several stable observations. Persist a budget per observed topology and reject repeat commands for the same mismatch. Retain the journal for a missing output or unresolved layout. Show a recovery notice in the global Operation Log.
- [ ] Verify physical display signal stability on KDE Wayland across HDMI, DisplayPort, mixed refresh rates, HDR and VRR. The host journal did not establish the reported flicker's hardware cause.
- [ ] Verify the new file flows and browser downloads on physical iOS, iPadOS and Android and with real Tailscale Serve routing. Verify live streaming interference, KDE scaling and suspend, resume and hotplug recovery in an isolated installation.

## 1.0.3 audit changes

- Stream Stop waits for the current start or replacement request before releasing its lease. The browser avoids repeated heartbeat timers while hidden and resumes its existing checks on return. The backend parks its lease watcher while idle.
- Local HTTP address discovery uses Linux link, IPv4 address and route notifications. The backend checks immediately on a connection change and retains a 30-second fallback while the event socket is available. If the socket is unavailable, the existing service loop still rechecks the address.
- Stream starts recheck listener activation and authorization under the lease lock. Change notifications recheck the pairing, configuration scope and listener after waiting. Configuration monitor cleanup closes its descriptors and can run more than once.
- The root keyboard service opens only bounded regular configuration files owned by the desktop user and reaps completed shortcut processes. The Manager prints its session URL only in an explicitly requested interactive `--no-browser` launch. Normal launch and restart logs report the listen address.
- Custom Action import validates the alias registry once. Removed unused imports and unused mapping work. Retained the existing dependencies, services, third-party versions and license attributions.
- The release ZIP includes explicit documentation and profile lists. The build checks both archive CRCs, the Remote static inventory and manifest identity, and component versions. Experimental builds publish the new PYZ and ZIP first, then prune older verified BCM outputs. The root PYZ is the executable published on `experimental`. The external ZIP and local build files are excluded from Git.

## Evidence and open acceptance

- Fixtures cover Bluetooth and USB classification, device identity and route changes, shared hubs, wake ownership, coexisting wake evidence and the resume deadline. Earlier live tests observed DualShock and DualSense reconnects and Game Mode on some resumes. A later wireless receiver test reached the session switch and Bazzite recovered to Plasma. Keep that recovery under the session launcher.
- The previous release's browser tests used a persisted profile in installed Chrome and standalone Brave. WebKitGTK also exercised draft protection, HTTPS resource updates and an archived worker. Repeat on physical mobile devices before recording mobile acceptance.
- Earlier isolated KWin and Chromium exercises checked direct WebRTC, audio and restoration over HTTP and HTTPS. A Windows Chrome LAN connection timed out resolving an mDNS candidate before the LAN fallback was added. Repeat on Windows with the current package.
- Ordinary uninstall and Complete Cleanup preserve shared Decky Loader, stock services and external scripts. Fixture and isolated KDE tests cover launcher cleanup. Earlier host logs contained a loader restart and crash-threshold shutdown. The upstream trigger remains unproven.

## Next acceptance round

- [ ] Repeat pairing and update in the same Home Screen app on physical iPhone, iPad and Android devices.
- [ ] Test wake after port moves, long suspend and service restarts with both DualShock 4 units, Xbox Bluetooth and wireless receivers. Check dedicated and shared hubs and one Game Mode request per qualifying resume.
- [ ] Exercise remote audio, video, input and recovery on real Tailscale and Gamescope sessions. Repeat Local HTTP with Windows Chrome.
- [ ] Verify first install, update, reboot and both removal modes in an isolated Bazzite installation. Confirm Decky Quick Access and another plugin after each removal mode.
- [ ] Verify Ethernet wake with a real Magic Packet and provider onboarding, renewal and restore in isolated environments. Keep repeat ACME testing on staging.

## Earlier release verification

### 1.0.6 verification

- [x] Passed 200 Python tests and 17 JavaScriptCore tests. Partial installation plans cover Remote and Clipboard independently and verify the actual dependencies of Decky and Display Manager restart. The authenticated transfer fixtures exercised Local HTTP, HTTPS and a simulated Tailscale proxy with Clipboard absent, alongside recipient isolation and revocation tests.
- [x] Verified Manager navigation after component removal and reinstallation in WebKitGTK, including all contextual guide links, guide-table sizing in three theme modes, alias and full SSH command display, and live File Transfer from a fresh-profile package. Tested layouts at 620 through 3840 CSS pixels and simulated scaling with browser zoom.
- [x] Launched the packaged native GTK window under X11 and checked its 860 × 600 minimum-size hint. Verified saving an alias and copying a full command in the interactive Manager fixture.
- [x] Verified the Remote menu's live Clipboard and File Transfer changes, authenticated attachment fallback, pairing, search and streaming controls in WebKitGTK. Reused a single profile with the 1.0.5 packaged PWA and 1.0.6 update fixtures. Pairing and browser preferences survived without a new invitation.
- [x] Reviewed public links, checked Python, Bash and JSON syntax, and scanned the checkout and package text for private key and common credential patterns. Preserved attribution and pinned third-party assets.
- [x] Verified the Experimental ZIP and the standalone 1.0.6 PYZ, their matching embedded executable, and the 18 built-in guides from an isolated, source-free directory. Removed the superseded Experimental 1.0.5 archives after verification.
- [ ] Physical iOS, iPadOS and Android share sheets and downloads, real native KDE scaling, live Bazzite component installation and removal, Game Mode hardware, production DNS, and the real Tailnet remain outside the isolated fixture results.

### 1.0.5 verification

- [x] Passed 198 Python tests and 17 JavaScriptCore tests. New coverage includes paused service transitions, persistent appearance, versioned manual generation, per-offer expiry, activity reset and prevention of treating previews as deliveries.
- [x] Passed all three WebKitGTK suites. The Manager verified guide selection and reopening at the top, File Transfer recipient focus, five pending files with a three-entry history, themes, and every view at 620 through 3840 CSS pixels including 620 × 480 and portrait windows. Native scaling was simulated with WebKit zoom. A standalone PYZ in a fresh profile received actual file transfer notifications from separate code writing the same spool. Both the open File Transfer page and Dashboard showed completed entries within the event test window without navigation or reload to reveal each new entry.
- [x] Verified the Remote Clipboard and File Transfer flows, the unified Settings page and its scoped controls, legacy navigation, draft preservation and preview return. Tested both a consecutive-version PWA fixture and the previous 1.0.5 packaged bundle with its unchanged origin, pairing and browser profile.
- [x] Checked Python, shell and JSON syntax and public documentation link targets.
- [x] Built and verified the 1.0.5 experimental PYZ and ZIP. Launched the standalone PYZ in an isolated source-free directory and fetched its 18-guide manual over loopback. Matched the embedded PYZ to the standalone file and verified the Stable artifact hashes after replacing the obsolete experimental 1.0.4 files.
- [ ] Physical iPhone, iPad and Android checks and isolated live systemd and KDE scaling acceptance remain open.


### 1.0.4 verification

- [x] Passed 193 Python tests. The added coverage exercises device scope and revocation, transfers over loopback HTTP and TLS fixtures and a simulated Tailscale proxy, multi-file naming, interrupted and concurrent transfers, zero-byte and Unicode files, private spool restart and expiry, no-replace publication and SHA-256 integrity. Display tests cover exact properties, partial application, repeat suppression across process replacement and bounded stability verification. The existing suite retains the simulated stream cycles and the install, rollback, cleanup and shared service checks.
- [x] Passed 17 JavaScriptCore tests and the Manager, Remote and PWA update WebKitGTK suites. The Manager ran at CSS widths from 620 to 3840 pixels, including a portrait window and zoom at 125%, 150% and 200%. The Remote suite exercised the File Transfer selection and decline UI with fixtures. The 1.0.3 packaged PWA upgraded in the same profile to 1.0.4, keeping its pairing and honoring a draft and an active stream replacement.
- [x] Compared the original 253 static Manager IDs, 103 data attributes and 64 API paths against the redesigned UI. Captured before-and-after views of Overview, Install & updates, and BCM Remote in an isolated graphical browser.
- [x] Checked Python, JSON, shell syntax and local documentation link targets.
- [x] Built and verified the versioned 1.0.4 PYZ and external Experimental ZIP. Checked both archive CRCs, the embedded versus standalone PYZ, its help command, manifest identity and compatibility validation of the 1.0.3 package. Removed the previous Experimental PYZ and ZIP after both new artifacts passed verification. The local Stable checkout and its package hashes matched their starting state.
- [ ] Physical iPhone, iPad and Android downloads, live tailnet transfers, physical HDR and VRR display signal stability, and end-to-end testing against a real KDE Desktop Mode or Game Mode session remain open. The 8 MiB data fixture checks bounded transfer code and integrity. Maximum-size files and simultaneous real streaming require hardware and network verification.


### Prior 1.0.3 evidence

- [x] Passed 176 Python tests, including the 20 simulated stream cycles across the three listener types and fixtures for controller wake, setup, rollback, cleanup and release identity.
- [x] Passed 17 JavaScriptCore tests and the Manager, Remote and PWA update smoke suites in isolated X11/WebKitGTK sessions. The update suite also migrated the packaged 1.0.2 assets. The two-window fixture exercised a draft, a held stream replacement and the final Stop.
- [x] Checked Python, shell and JSON syntax, unused Python imports, documentation links and the local package build. Screen recovery, service state and DNS provider tests used fixtures in this milestone.
- [x] Launched the 1.0.3 PYZ help entry point in a temporary profile and verified the updater preflight with the 1.0.2 executable. Verified both archive CRCs, matching bundled PYZ bytes and the exclusion of collaboration files. The build replaced the root 1.0.2 PYZ and removed the 1.0.0, 1.0.1 and 1.0.2 experimental ZIPs.
