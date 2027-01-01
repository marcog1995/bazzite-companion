# Bazzite Companion

![Manager icon](assets/bcm-icon.png)

Bazzite Companion (BC) is an independent community tool for managing, automating and remotely controlling a Bazzite PC. **Bazzite Companion Manager** (BCM), the host application for Bazzite KDE, includes an offline manual and brings together system actions, display profiles, audio devices and controller mappings. Run actions from [keyboard or controller shortcuts](documentation/shortcuts.md), custom commands or SSH. The optional Decky plugin includes Controller Mappings and [Steam Integration](documentation/steam.md) for Desktop and Game Mode.

- **Remote** pairs trusted browsers for configuration, actions, clipboard and file transfers. Local HTTP, Local HTTPS and Tailscale HTTPS can run at the same time. [Remote guide](documentation/remote.md) · [Notifications and Android shortcuts](documentation/remote.md#notifications-and-installed-shortcuts) · [HTTPS automation](documentation/remote.md#external-integrations)
- [Streaming Profiles](documentation/displays_and_audio.md) let you arrange a simulated Virtual Display alongside physical monitors before starting a KDE Plasma Wayland stream. Each Remote device chooses its own layout.
- **Remote Streaming** adds a Sunshine and WebRTC viewer with adaptive display settings and keyboard, mouse and touch input. [Remote Streaming](documentation/remote_streaming.md) · [Picture-in-Picture](documentation/remote_streaming.md#picture-in-picture)
- **Devices & Wake and Wake-on-LAN** help compatible hardware wake from suspend. Configure per-controller wake and Game Mode preferences in the desktop app. [Wake on Controller](documentation/devices.md#wake-on-controller) · [Wake on LAN](documentation/remote.md#wake-on-lan)
- **Desktop Mode and Game Mode** support different sets of actions and display options. [Game Mode compatibility](documentation/GAMEMODE.md)

- Use **Search Actions** in Quick Panel for a command or alias. Build [routines and schedules](documentation/automation.md) and edit **Startup & Wake** rules in the same automation catalog.

![Manager showing Devices and Wake with simulated controllers](documentation/images/controller-devices.png)

These screenshots use sample data. [Quick Panel](documentation/images/mini.png) · [Automations](documentation/images/automation.png) · [Remote Dashboard](documentation/images/remote.png)

## Requirements and feature status

Bazzite Companion runs on Bazzite with KDE Plasma 6 and Python 3.11 or later. It is not tested on other distributions. Remote needs a current browser on the other device.

| Feature | Status |
| --- | --- |
| Actions, audio, display profiles, keyboard and controller shortcuts, SSH commands | Ready for daily use |
| Remote configuration, actions, clipboard and file transfer | Ready for daily use |
| Remote Streaming, Remote Input, Virtual Pad | Experimental. Results depend on the GPU, network and client device |
| Wake on Controller | Experimental. Depends on the controller, receiver and motherboard |

## Start in Desktop Mode

1. Download the `.pyz` or the release ZIP from the [releases page](https://github.com/marcog1995/bazzite-companion/releases). If you chose the ZIP, extract it first. Open the `.pyz` as your desktop user. If KDE opens an archive viewer, see the [Konsole instructions](documentation/quick_start.md).
2. Open **System Management → Install & Updates**. Choose **Install Application**, then select optional interfaces and input methods. Follow the prompts in Konsole. Manager includes System Features and the KDE menu entry.
3. You can add optional components later with **Manage Components**. Open **Actions → Aliases & SSH** to name an action, then assign it in the keyboard or controller editor.

For an existing installation, use **System Management → Install & Updates** to check, download and install updates from your channel. [Installation, updates and removal](documentation/installation_and_updates.md)

[Quick start](documentation/quick_start.md) · [User guide](documentation/readme.md) · [Release notes](changelog.md)

## Connections and maintenance

Pair only trusted devices and grant the permissions they need. Local HTTP is unencrypted and intended for trusted networks. New HTTP pairings start without the permissions that type on the PC, run scripts, stream or move files. [Security policy](SECURITY.md) For browser capabilities such as offline access, use a trusted HTTPS address on the LAN or through optional private Tailscale Serve. Installation as a standalone web app depends on the device and browser. [Browser compatibility and pairing](documentation/remote.md#browser-compatibility)

The installer checks [component requirements](documentation/dependencies.md) and shares host tools where needed. Use **Install & Updates** for repair or removal. Ordinary uninstall keeps user settings. Review **Complete Cleanup** carefully before removing saved data. Decky Loader remains shared with other plugins.

## Build from source

With Python 3 and ImageMagick installed, run `python3 build_release.py --experimental` from the experimental checkout. The build verifies both files, writes the executable to the checkout and writes the ZIP to the parent directory. Use `--pyz-dir` and `--zip-dir` to select existing output directories. The manifest selects the default channel. Use `--stable` to build a local Stable package. Use `python3 sources/__main__.py` to launch the current sources. Equal sources and build tools produce byte-identical packages. [Development checks](https://github.com/marcog1995/bazzite-companion/blob/HEAD/CONTRIBUTING.md#check-your-change) · [Contributing](https://github.com/marcog1995/bazzite-companion/blob/HEAD/CONTRIBUTING.md)

## Credits

Marco G. ([marcog1995](https://github.com/marcog1995)) and Alberto ([AlbiB97](https://github.com/AlbiB97)) contributed to the integrated desktop, networking and streaming tools. Decky Loader, Sunshine, Moonlight Web Stream, Bazzite and third-party libraries are maintained by their respective projects. Bazzite Companion is community maintained. The project's own code uses the [MIT License](LICENSE). See the component guides for third-party licenses and source links.
