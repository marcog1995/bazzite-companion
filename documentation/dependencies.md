# Requirements

The desktop Manager requires Bazzite with KDE Plasma, Python 3.11 or later and Konsole. Selected components may use systemd, Steam/Game Mode, `rpm-ostree` and the following tools:

| Component | Tools checked by the installer |
| --- | --- |
| SSH | OpenSSH server (`sshd`) |
| Clipboard | `ydotool`, `ydotoold`, `wl-copy`, `wl-paste`, `xclip` (required for Game Mode and X11 clipboard reads) |
| Audio | `pactl`, `playerctl` (media shortcuts and MPRIS discovery). Media Controls uses the session bus through the desktop’s Python Gio bindings. Bluetooth DualSense/Edge controller headphones also check `parec` and `libopus.so.0` |
| Displays | `kscreen-doctor` |
| Steam | `xprop` |
| System controls | `bluetoothctl`, `nmcli` |
| Web Push | The optional Fedora package `python3-cryptography` provides encryption and signing. Repair Remote installs it only when requested or needed by a subscription. No separate daemon or pip installation is required. |
| Automatic Local HTTPS | The Manager installs `lego` 5 when you request automatic certificates and checks it for renewal. Imported certificates do not require it. |
| Tailscale HTTPS | Setup checks for Tailscale and installs it if needed. The Manager checks it during maintenance when the connection is enabled. |
| Remote | OpenSSL, `qrencode-libs` (pairing QR codes), `ip` and `ethtool` |

Only the portable Manager is needed to open **Dashboard**, **System Management** and the offline **Guides**. Every installation includes System Features. Remote, Decky Plugin and the input methods are optional. **System Management → Settings** shows installed features and their activation state. **System Management → Diagnostics** shows the services and host tools. A missing host tool can affect a particular operation even when its component is installed.

| Component | Provides | Bazzite Companion requirements and access |
| --- | --- | --- |
| Clipboard | Read, paste and send text through the installed control methods. | Included with System Features and reused by Remote. The Remote text panel requires the device's Clipboard permission. |
| Remote | Complete browser/PWA interface, including Remote Streaming, Remote Input, File Transfer and remote Clipboard support. | Installed as one interface package. Reuses Clipboard scripts and their shared ydotool dependency. File Transfer and each remote permission remain separately authorized. |
| Remote Input | Direct pointer and keyboard control over the authenticated Remote connection. | Included with Remote and uses the existing `ydotool`/uinput input path. Does not use Sunshine or Moonlight. |
| Input Methods | Controller Input, Keyboard Shortcuts and SSH Commands. | Independently installed control methods that reuse Bazzite Companion's central action registry instead of installing duplicate action backends. |
| Remote Streaming | Sunshine and the Moonlight viewer, with temporary display and audio recovery. | Included with Remote. The viewing lease requires Remote Streaming permission. Native text injection uses the installed Clipboard tools. |
| Audio, Displays, Steam, Session, Power, System | Installed together with System Features and enabled individually. | Remote actions require Action control. Editing keyboard shortcuts, mappings or profiles requires Configuration. |
| Keyboard shortcuts and controllers | Local input listeners with saved action mappings. | Each mapped action needs its corresponding component. Pausing a listener keeps the bindings. Bluetooth DualSense and DualSense Edge headphone output also needs `parec`, `libopus.so.0`, `pactl`, `systemd-run` and a writable hidraw device; missing optional tools appear in Diagnostics and in Audio Configuration. |
| Display Manager restart | An explicit privileged restart action. | System Features setup authorizes this command separately from power controls. Restarting ends the graphical session. |
| SSH | OpenSSH access and command aliases in compatible remote shells. | Enable the features used by your commands. |
| Decky Plugin | Manage controller shortcuts in Game Mode. | Includes the controller runtime. Decky Loader is shared and installed independently. |

Use **System Management → Install & Updates → Manage Components → Install** and select optional components. **Install Selected** opens the plan showing needed packages. The installer stages missing supported packages and tells you if a Bazzite reboot is needed. Install Decky Loader separately to use the optional plugin.

The desktop window uses Qt 6 WebEngine through PySide6 or PyQt6, or GTK 4 with WebKitGTK 6 through PyGObject. If neither embedded engine is available, the Manager tries a Chromium-family app window. Use `--browser` to open the Manager in your regular browser.

The installer uses systemd, sudo and GNU tar. Controller and keyboard readers need access to the corresponding Linux input devices. Managed capture uses KWin on Plasma Wayland and native Sunshine on compatible Gamescope systems. Bazzite Companion uses the shared `xprop` tool to request a composed picture for the duration of a managed Game Mode stream. The Manager verifies the matching Fedora RPM before staging it for the next boot. Layered packages can affect major Bazzite upgrades. Check compatibility before upgrading. Game Mode switching needs the session tools supplied on compatible Bazzite images. Steam actions need Steam, and audio actions use `wpctl` when available.

**Wake-on-LAN (Ethernet)** uses NetworkManager and the host's `ethtool` to configure and verify the wired adapter. Configure it under **Remote → Wake-on-LAN**, or under **System Management → Settings** when Remote is absent.

**Wake on Controller** uses host systemd tools, the system D-Bus, udev and Linux sysfs. Bluetooth wake uses BlueZ. Its optional `btmgmt` tool allows Bazzite Companion to set the suspend scan interval on supported adapters. The Manager also detects `bluetoothctl`, which is optional for wake. **Controllers → Wake on Controller** reports missing components and only offers **Install Missing Dependencies** if the system has a Bluetooth interface and the BlueZ package is confirmed missing. It uses the existing Bazzite package installer for that explicit request. An unavailable system bus, missing kernel wake interface or disabled adapter needs its own diagnostic. A normal uninstall keeps system packages. The full-uninstall preview lists the RPM layers eligible for optional removal.

The source build uses ImageMagick to derive platform icons from the official artwork. Wake verification and the Game Mode switch use system PyGObject to receive logind events. The Decky plugin uses the API supplied by Decky Loader and ships with ready-to-run JavaScript.
