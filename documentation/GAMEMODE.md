# Steam Game Mode compatibility

Steam Game Mode on Bazzite runs Steam inside Gamescope. The desktop Manager and its KDE configuration tools run in Desktop Mode. Start there to install components, authorize services, pair devices or set up Remote. An installed backend can keep working when the graphical session changes.

| Feature | Game Mode | Requirements and differences from Desktop Mode |
| --- | --- | --- |
| KDE Manager and installation | Not Supported | Open **Install & updates**, **Diagnostics** and the native editors in KDE. |
| Volume, mute and audio output | Supported | Install Audio. The same PipeWire/WirePlumber session is controlled through `pactl`. Steam's volume indicator can lag behind the selected device. |
| Microphone, source and media actions | Not Yet Verified | The audio backend controls available sources through `pactl`. Media actions require a visible MPRIS player and `playerctl`. Desktop Mode supports the same controls. |
| Clipboard and text entry | Partially Supported | Gamescope accepts committed text in compatible fields. Direct key combinations depend on the active PC layout. KDE uses clipboard paste. Browser clipboard access requires HTTPS. |
| Keyboard shortcuts | Not Yet Verified | The system reader uses Linux input devices. Install and configure **Keyboard** in KDE. The action and the target application's input handling still determine the result. |
| Controller shortcuts | Partially Supported | Install Controllers. Readers use Steam HID or physical evdev input. Input grabbing, Steam Input, permissions and the action's own requirements can limit a shortcut. |
| SSH commands | Supported | Install **Short SSH Commands** and enable SSH access. The shell dispatcher is independent of the compositor. Individual aliases inherit their action's session requirements. Configure in Desktop Mode. |
| Custom Actions | Partially Supported | The same installed action registry is used by shortcuts and the authorized Remote API. Commands that need KDE, a window or an interactive terminal depend on the session. Import or configure scripts in KDE. |
| Steam actions | Partially Supported | Some actions require a recognizable Steam or Gamescope session. Recovery and restart depend on the active Gamescope user service. Closing a game depends on how Steam launched it. |
| Session switch | Partially Supported | Use the supported Bazzite session switch with the **Desktop / Game Mode Switch** component. Switching logs out of the current graphical session and can close games or desktop applications. |
| Suspend, reboot, shutdown | Partially Supported | The Power component uses systemd/logind and its installed permissions. System state and sleep inhibitors can block requests. |
| Screen Lock | Not Supported | KDE provides a lock screen in Desktop Mode. Bazzite Companion has no Gamescope lock-screen implementation. |
| Bluetooth adapter control | Partially Supported | Install System and use the BlueZ backend. Steam may take time to update its Bluetooth indicator. Manage pairing and wake settings in the native UI as appropriate. |
| Display layout, profiles and monitor switching | Not Supported | The editor and profile backend use KScreen. Apply and restore KDE layouts in Desktop Mode. |
| Physical resolution, refresh rate, HDR and VRR | Not Supported | Gamescope and Steam manage their display options. The KDE display backend does not change Gamescope output modes or HDR. Encoder capability and viewer support are separate from physical display settings. |
| Wake-on-LAN (Ethernet) | Partially Supported | Configure the active Ethernet profile in KDE. The driver, firmware and network determine Magic Packet wake. Remote shows authorized read-only observations. |
| Wake on Controller | Partially Supported | Firmware, the input path and the sleep state determine hardware wake. Enable wake for the controller in KDE. Bazzite Companion configures supported Bluetooth adapters automatically. **Game Mode after wake** can switch from Plasma on an identified controller wake or when an authorized physical controller reconnects within six seconds of resume. The software rule also applies when that controller has no verified hardware wake path. |
| Remote | Partially Supported | Its three listeners share a user service. Pairing, preferences, search and Quick Access are browser features. Controls still depend on the active session and the client's permissions. Configure connections in KDE. |
| Remote Streaming | Experimental | On supported Bazzite images, Bazzite Companion starts native Sunshine with DRM/KMS after the package becomes active at boot. Adaptive Streaming keeps the display layout intact. Managed capture can temporarily use Gamescope composition. A black picture or missing frames indicates that video is unavailable. Capture and the delivered frame rate depend on the GPU, game and client. |
| Decky Loader plugin | Not Yet Verified | Install Decky Loader separately, then install the Bazzite Companion plugin and controller runtime from KDE. |
| View Mappings and Mapping Editor | Not Yet Verified | Both pages start on **Preferred Controller**. Use the existing profile controls to browse other controllers. The editor uses the same saved mappings and permissions as KDE. |

## Displays, capture and input

KScreen and KWin expose the KDE output layout and desktop capture interfaces. The Gamescope session owns its own modes and outputs. A monitor listed in Linux or visible to Sunshine is not necessarily a target Bazzite Companion can rearrange. Use Steam's own Game Mode settings for display options it exposes. During Remote Streaming, the list of eligible capture targets depends on Sunshine. **Adaptive Streaming** in Game Mode leaves the host display layout in place. Switching sessions ends the stream. A pending KDE display restore resumes when KDE Wayland is available. [Bazzite Game Mode](https://bazzite.app/guide/bazzite-ui/) · [Bazzite Sunshine guide](https://docs.bazzite.gg/Advanced/sunshine/)

Physical gamepad input and Steam Input's virtual devices are separate. A reader must have access to the physical device. Window focus, compositor permissions, keyboard layout and the focused app can also change the result of remote input. For session changes, use Steam's **Switch to Desktop** or Bazzite's supported return-to-Game-Mode action and save open work first.

[Controller setup and wake](controllers.md) · [Decky plugin](decky_loader.md) · [Remote](remote.md) · [Remote Streaming](remote_streaming.md)
