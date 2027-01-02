# Remote Streaming

Remote Streaming lets you see and control your PC inside Remote. Sunshine captures and encodes the PC's active session. Moonlight Web Stream delivers the video and audio to the browser over WebRTC.

## Install and pair

1. Open **System Management → Install & Updates → Manage Components** in the KDE Manager. In **Install** mode, select **Remote** under Additional Interfaces, choose **Install Selected**, review the plan and confirm installation. The package includes Remote Streaming.
2. In the Manager, open **Remote → Streaming → Configure Remote Streaming**. Keep Desktop Mode active while the Manager checks the capture backend and prepares the local streaming service. Setup works even when Remote is disabled. The Manager reports the session, GPU and any encoder information Sunshine provides.
3. Enable any of Local HTTP, Local HTTPS and Tailscale HTTPS. Pair on the address you intend to use. The three connections share a single viewing lease and one set of capture services. Disabling a different connection leaves the current stream available. [Connection setup](remote.md#install-remote-and-enable-access)
4. Under **Remote → Paired Devices → Pair Device**, grant **Remote Streaming** when creating a pairing code. For a previously paired device, enable **Remote Streaming** under **Paired Devices**. Approve only devices you trust with access to the active desktop.

The Manager creates a private Sunshine profile and generates its console login automatically for managed streaming. It can reuse an unconfigured system Sunshine executable. **Configure Remote Streaming** also repairs the private login. Ordinary removal keeps this profile. Complete Cleanup removes it.

## Start and control a session

1. Open **Streaming**. The configuration page starts on Display, including after disconnecting. Use the horizontal scrollable section tabs to switch sections in portrait or landscape. Configure **Display** and **Video & Quality**, then select **Start Streaming**. The initial display configuration keeps the PC layout. While connecting or reconnecting, the stage keeps a dark background and hides interactive overlays (**Gamepad** and **Function Bar**) until video is ready, leaving the floating menu button available for Settings or Stop Streaming.
2. The viewer opens fullscreen if the browser allows it. Immersive Mode is the fallback. Use **Zoom & View → Fullscreen** to switch modes without changing the host configuration. The video fills the visible streaming surface and keeps its aspect ratio. The viewer adjusts to rotation, window resizing and fullscreen transitions while keeping the stream fitted to the available space. Controls respect the device safe areas. System status bar visibility depends on the operating system and browser, particularly in iOS and iPadOS web apps. Physical mobile rotation and display-cutout behavior still require device verification.
3. Tap the circular floating button to open the configured control interface (Quick Menu by default). The Quick Menu contains icon buttons for streaming functions. Drag it to another position, hold it to open the **Function Bar**, or select Function Bar in the menu. Tap the main button again or tap outside to dismiss the menu. An outside tap is consumed by Remote.
4. Before streaming, configure Display, Video & Quality, Floating Controls, Mouse & Touch and Gamepad. Open **Settings** from the Quick Menu or Function Bar during streaming to access **Zoom & View** and **Floating Controls → Live commands** for keyboard, clipboard and mute controls. Select **Apply and Restart** to renegotiate display or video settings. Mouse, touch, client audio, zoom and floating-control preferences apply immediately. Select a different display source or monitor shutdown preference for the next stream.
5. Select **Stop Streaming** and confirm to end the stream.

**Start Streaming** in Dashboard Quick Access uses these settings. Remote remembers video quality separately for Desktop Mode and Game Mode. On a mode change Remote closes the previous viewer, waits for capture to stop and gives the destination at least five seconds to settle. It checks Gamescope and an active KMS output in Game Mode. On a Plasma Wayland desktop it waits for an active display and completion of any previous display recovery. Remote checks again before reconnecting and makes up to three start attempts within two minutes. Select **Cancel** to stop waiting. If the PC remains unavailable, check its session and use Start Streaming again. Verify both directions with your Sunshine setup before relying on unattended reconnection.

### Video and connection

**Display Resolution** and **Display Refresh Rate** describe the capture output. **Stream Resolution**, **Stream FPS** and **Bitrate** describe the requested transmission. Physical Display keeps its resolution and refresh rate when video quality changes or the client rotates. **Automatic** keeps the recommended stream resolution. Match Display uses the reported capture mode. If the backend cannot identify a mode, choose a preset or supported custom resolution. The default video quality is **720p · 30 FPS · 4 Mbps**. Automatic bitrate estimates a target from the video dimensions and frame rate. Manual bitrate is in Mbps. Actual delivery depends on the source, encoder, connection and decoder.

Open **Video & Quality** or turn on **Statistics** during playback. Allow two updates while moving the cursor or scrolling continuously. Remote samples WebRTC about every 2.5 seconds and observes presentation callbacks only while diagnostics are visible. A dash means the browser does not report a measurement or there is no usable sample yet.

- **Requested** shows your settings. **Negotiated** shows the viewer parameters accepted by the host. Received Mbps measures the change in incoming video bytes. A static desktop or black scene can use fewer frames and less bandwidth.
- **FPS** separates incoming frames, decoded frames and frames submitted for presentation. The browser cannot confirm which frames the panel actually displayed. A high decoded rate alone cannot establish smooth motion.
- **Frame ms** shows the average and 95th percentile of intervals between expected display times. **Media P95** uses the video timestamps. At a steady 60 FPS the interval is about 16.7 ms. At 120 FPS it is about 8.3 ms. Compare these numbers during repeated motion, at the same quality and orientation. Missed callbacks indicate gaps in observation. Those intervals are excluded from timing summaries.
- **Buffer** and **decode** are average video jitter buffer residence and decode time per frame over the reporting interval. Freezes and dropped frames are cumulative browser counters. RTT measures network round trips. It does not include capture, decoding or display latency.

Amber indicates sustained degradation. Red indicates interrupted video or severe measured conditions. No picture content is sampled to establish liveness. If motion looks uneven, compare the same movement with Statistics off and on. On the Apple Home Screen the extra video output runs only in Mini Player. Expanding restores the single main player.

Remote attempts bounded video recovery on the existing authenticated viewing lease. The PC allows up to 120 seconds after receiving a background notice. Otherwise the normal lease is 55 seconds. iOS may suspend or discard the page before delivery. If the page was discarded, open **Streaming** on the same paired device and connection. **Waiting for reconnection** shows the remaining time on the PC. Choose **Resume Streaming** to replace the viewer while keeping the display layout, or **Restore Previous Display Configuration** to end the session immediately. Other paired devices with Remote Streaming permission see the same countdown. They can restore the displays during the wait. Only the original device on its original connection can resume. Restoration ends the session for everyone. If verification fails, check Display Recovery before starting again. If the PC missed the background notice, allow about 20 seconds for missed heartbeats. Background playback is not guaranteed. If the connection remains unavailable, the host lease expires independently and restores the layout. Switching networks can change the authorized peer address and require starting a new stream. Stop Streaming cancels recovery. Retry video is available in Video & Quality while recovery is possible.

### Floating controls and input

If you assign **Keyboard** to a long press, hold the floating button still until **Release** appears and lift your finger to toggle the keyboard.

Use **Floating Controls** to choose the default menu and long press action. Add commands to the Quick Menu or Function Bar. See the [Remote app guide](remote_app.md#remote-streaming) for optional tools, command groups and shortcuts. The same instructions are available offline in Remote.

Use [Mouse & Touch](remote_app.md#mouse--touch) to select Direct Pointer or Trackpad. For game controls, configure the [Virtual Pad](remote_app.md#virtual-pad). See [Keyboard & Clipboard](remote_app.md#keyboard--clipboard) for text entry and clipboard permissions.

### Picture-in-Picture

Choose **Picture-in-Picture** in the floating controls during playback. Remote asks the browser to open a system video window. If that request is unavailable or refused, the draggable **Mini Player** keeps the stream visible inside Remote. Drag the player to reposition it. **Hide Mini Player** leaves a small button at the lower right with its own drag position. Drag it to reposition it or tap it to show the player again. **Expand** returns to the viewer. **Stop Streaming** ends the session after confirmation.

On iPhone and iPad, use a Safari tab to try system Picture-in-Picture. Remote uses the in-app player in standalone Apple Home Screen mode. Support also varies by browser on Android and desktop. The system can suspend background playback or close the window. Leaving system Picture-in-Picture while Remote stays hidden can end the stream. Return to Remote to check the session before starting again.

Use [Move View](remote_app.md#move-view) to reposition the picture while the keyboard is open. This leaves the host display unchanged.

The viewer prepares its audio player at startup and retries interrupted playback. If the browser requires a tap, use **Resume Audio** under Audio. **Mute Audio** affects the client only. Sunshine's built-in virtual sinks are omitted from normal output selection and Audio Cycle. The managed session restores its previous output only while it still owns the change.

Remote covers the viewer until video is ready. During connection, choose **Show Logs** for a snapshot of the available Moonlight events. Close and reopen to refresh. Avoid sharing raw connection details.

## Advanced capture settings

Leave managed Sunshine on Automatic unless you need to troubleshoot capture or encoding.

Open **Remote → Streaming**. **Hardware & compatibility** shows detected GPUs and drivers, the active desktop or Game Mode session, the recommended encoder, the effective encoder when verified, codec capabilities and streaming setup status, with detailed hardware diagnostics and render nodes in an expandable group. **Streaming Configuration** provides these verified Linux Sunshine controls:

- **Video encoder** — Automatic, NVIDIA NVENC, VAAPI, Vulkan or Software (CPU compatibility fallback). Linux Sunshine uses VAAPI for Intel GPUs rather than QuickSync.
- **Graphics adapter** — Automatic or a detected render node such as `/dev/dri/renderD128`. Only detected `/dev/dri/renderD*` nodes are accepted.
- **Capture method** — Automatic, KMS (DRM), KWin ScreenCast, X11, wlroots, XDG Portal or NvFBC. Automatic follows the active desktop or Game Mode as described above.
- **Codecs & HDR** — H.264 is always available. HEVC and AV1 can be Automatic, Disabled, or advertised as Main/Main10 profiles. Linux Sunshine advertises 10-bit HDR through HEVC or AV1 Main10; HDR also depends on the client, codec and session, and Remote requests SDR.
- **Quality & Performance** — Quantization parameter (0–51), minimum CPU threads (1–256), FEC percentage (1–255) and LAN encryption (Disabled, supported clients or required).
- **Encoder-Specific Tuning** — Shows only settings for the selected or automatically resolved encoder: NVENC preset (P1–P7), two-pass mode, spatial AQ, single-frame VBV increase (0–400%) and H.264 CAVLC; VAAPI quality, rate control, block-level bitrate control and strict AMD H.264/HEVC frame limits; Vulkan tuning and rate control; or Software preset and tune. When Automatic is not yet resolved, the panel explains this and shows the Software (CPU) fallback settings.

Select **Save Settings** to apply managed changes to the next stream start without changing pairing, authentication, listeners, external Sunshine or display layouts. An active stream keeps its current settings. Select **Restore Recommended Defaults** to return every managed streaming preference to Automatic and recommended Sunshine defaults. Expand **Sunshine Service Management** to find **Configure Remote Streaming**, **Recheck services** and **Stop streaming services**. Bazzite Companion shows a compatibility warning when a choice is not supported by the detected hardware, driver or session, such as NVENC on an AMD-only PC, AV1 without an AV1 encoder, KMS without DRM capabilities, or a non-KMS capture override in Game Mode. Settings are validated before saving; unsupported values and arbitrary adapter paths are rejected.

If streaming shows a black screen and the Sunshine log reports repeated `Couldn't import RGB Image` or `Could not convert image` errors, for example on older AMD GPUs using VAAPI and KWin capture, choose **Software (CPU — compatibility fallback)** for the managed video encoder. Restart the stream after saving. These controls apply only to Bazzite Companion's managed Sunshine profile and leave external Sunshine installations unchanged.

If you already run your own Sunshine host, keep its normal capture settings, audio devices and applications. The Manager shows its existing-installation login fields instead of the managed Sunshine tuning panel, and never changes that installation's configuration. If necessary, enter its existing console login and local HTTP port in the Manager to authorize local access. The Manager discards those credentials after the request. An existing installation needs a standalone **Desktop** entry with no launch or preparation commands. Close any existing Sunshine stream before starting another. For managed capture on compatible Bazzite Game Mode images, the Manager stages the verified native Sunshine package. It takes effect on the next boot. The package grants Sunshine privileged access to capture the screen. Remote runs as your desktop user. The managed AppImage supports KDE while the deployment is pending or where the native package is unavailable. [Sunshine on Bazzite](https://docs.bazzite.gg/Advanced/sunshine/)

## Display configuration

Remote Streaming opens on **Display**. Choose **Display Source** first. Expand **Display Settings** for resolution, area, orientation, logical desktop size, scale and refresh. **Display Area Preview** shows the usable video rectangle. **Layout Preview** shows where active displays meet. Each panel opens independently. All panels close when you leave settings, including when you switch between setup and the viewer. Your saved display and Safe Area preferences stay in place.

### Display Area

In Remote → Streaming → Display, choose how much of the device's available browser viewport to use.

- **Full Screen** fills the available viewport, including unsafe edges wherever the browser permits.
- **Safe Area (Recommended)** fits the picture inside browser-reported safe edges, such as a cutout or home indicator. Browsers without reported insets use the full available viewport.
- **Custom** excludes independent top, bottom, left and right margins using sliders or numeric CSS pixel values. The preview shows the usable rectangle. Margins are constrained to leave room for interactive controls (at least 192 CSS pixels on each axis when the viewport permits). Reset Margins clears the current orientation. The app saves separate portrait and landscape margins for the paired PC on this device.

Remote requests immersive fullscreen when supported. Safari controls its browser bars. An iOS or iPadOS Home Screen launch requests a translucent status bar so Remote can paint the area beneath it dark throughout the session. Remote temporarily uses Dark on the viewing device from startup through Mini Player, other pages, reconnects, mode switches and the wait to resume your own stream. Once the session and its display restoration request finish, Remote returns to your selected theme. Seeing another device’s waiting stream leaves your theme unchanged. The OS controls the status icons and can retain the launch appearance. When the OS reports no top inset, Remote cannot paint outside its viewport. Remote uses dark colors for the viewer, connection messages and logs, including when Light is selected. Verify the system bar on an installed iPhone or iPad in Light, Dark and System Default, starting in each orientation and checking repeated rotations, keyboard use, reconnect, foreground return and exit. Desktop WebKit cannot verify the system bar. If the system keeps its status bar or other browser UI visible, the usable area begins at the actual available viewport. Custom margins apply to that viewport without additional automatic insets. With Match Device, a bottom-only margin shortens the output from the bottom. Fixed resolutions retain the selected aspect ratio and center any letterboxing within the resulting rectangle. Automatic orientation can rotate fixed virtual modes with the device. While streaming, Display Area edits update the settings preview. The running stream continues using the applied area and its orientation-specific margins. Select **Apply and Restart** to apply the edited area to the picture, including when using Match Device. Closing settings keeps edits pending for this stream. Disconnecting discards unapplied area changes. Controls and dialogs follow the visible viewport and reported system edges independently of custom video margins. Physical Display retains its selected configuration.

### Virtual Display

On KDE Plasma Wayland, set managed Sunshine capture to **Automatic** or **KWin ScreenCast** in Manager → Remote → Streaming. In Remote, choose **Virtual Display** as the Display Source. **Match Device** estimates a supported resolution using the usable viewport, device pixel ratio and size limits. Choose Automatic orientation to follow device rotation, or keep a fixed Landscape or Portrait orientation. The preview and margin controls use the selected orientation. If the browser declines a native lock, the viewer fits the local screen without changing the fixed capture dimensions. Search, dialogs and keyboards can cover the picture without changing Match Device. Select a supported preset or enter even custom dimensions. The native KWin output is SDR. Select 60, 90, 120, 144 or 165 Hz. KDE must expose and apply the requested timing, which can be fractional. Stream FPS is independent of display refresh, subject to capture, encoder and decoder limits. Match Device preserves the usable aspect ratio while limiting height to 2160 pixels because the pinned Moonlight viewer rejects taller video. A manual display mode can be used with a lower Stream Resolution.

**Scale** adjusts the KDE desktop's logical size on the temporary Virtual Display. Choose 50–300% in 5% increments or use a preset. The default is 100%. The logical desktop resolution shows the estimated space available to KDE applications and the active size during streaming. Select **Apply and Restart** to apply a scale change during streaming. Automatic rotation uses the applied scale, and closing settings retains pending scale edits until you apply them or disconnect. Scale is saved per paired PC on this device. Physical monitor scaling and the video zoom setting are independent. If KDE cannot apply the requested scale, Remote reports the failure and attempts to restore the previous stream.

### Physical Displays

- **Keep Current Layout** keeps the physical monitors as they are when you apply it. On startup the virtual display extends the desktop to the right. During playback it stays in place. Switching from Turn Off leaves the physical screens off. Use Custom Layout to enable screens during playback. The original desktop remains the recovery target when streaming stops.
- **Turn Off** makes the virtual screen the only active output after video starts. This replaces a checked monitor power option.
- **Custom Layout** uses a saved Streaming Profile for this session. Use **+** to create one or the pencil to edit it with **Shared settings** access. Saving from Streaming Settings sends the profile to the PC automatically. Check **Layout Preview** for the dashed virtual screen, primary display and logical dimensions.

Profiles are shared. Each browser remembers its selection per paired PC. During a Virtual Display stream on KDE Plasma Wayland, reopening settings shows the applied layout. The pencil opens the selection without focusing the name field. Tap the field to type. Selecting a different profile updates the preview. Closing settings discards that unconfirmed selection. If the saved profile changes on the PC, the entry marked **applied version** keeps the current layout available for preview and editing. Polling, synchronization and previewing never switch layouts.

- **Apply Layout** applies the selected saved profile or physical display mode. It is also available if the saved profile changed under the same name.
- **Apply temporarily** uses the edited layout for this session. The selector identifies the source profile when available. The pencil reopens the temporary changes. The saved source stays intact.
- **Save & Apply** requires **Shared settings** access. Remote saves the draft locally, synchronizes it and checks the PC copy before applying it. If synchronization fails, check the connection or conflicting edits and retry in the editor. The current layout stays active.
- **Apply and Restart** applies Display Area, resolution, refresh rate and scale. It keeps the applied layout even if another profile is selected for preview.

A layout change can briefly reconnect capture. The original physical layout remains the recovery target throughout the session. Stop streaming to change Display Source. Physical Display streams and Game Mode do not support live layout changes.

Remote waits for video before turning off physical screens. Changing the desktop bounds can briefly reconnect the picture.

With **Automatic** orientation, rotate and hold the device for two seconds. Turning back cancels the change. Close the device keyboard to let a pending rotation take effect. Fixed orientations keep their capture size. If KDE cannot provide the requested mode, Remote tries to restore the previous stream.

Stop streaming to restore the physical configuration before releasing the temporary screen. Independent physical display edits are preserved when they can be verified. The host retains the journal while an owned change still needs recovery. Missing monitors or unsupported timings can leave recovery pending.

### Physical Display

- **Current Configuration** is the initial default. It leaves the host display settings in place. Select an available capture target if supported.
- **Adaptive Streaming** on a physical display with managed Sunshine and KDE Wayland selects an advertised primary mode using the initial client size, aspect ratio and current refresh rate. It can change the resolution, refresh rate and KDE scale, moves the primary to the origin and temporarily disables other outputs and mirroring. It keeps the monitor orientation. Rotation and video quality changes do not repeat this step. With **Current Configuration**, a 4K 120 Hz TV can stay at 4K 120 Hz while sending 1080p at 60 FPS.
- **Virtual Display** uses a separate KDE output with its own size, refresh rate and scale. **Match Device** uses the usable viewing area and can resize on rotation. Physical outputs follow the chosen monitor policy. In all three cases video size and FPS are separate requests. Check Statistics for actual delivery.
- **Display Profile** applies the display settings of a compatible Standard profile. Profiles with disconnected displays or unavailable modes are excluded. Audio routing remains under the PC's existing settings.

The browser remembers the last configuration used for each paired PC on that client. For a temporary layout, Bazzite Companion reads the live KScreen state and saves a verified recovery journal identified by the streaming session before issuing the display change. The journal captures the advertised mode identifier, unrounded refresh and scale, positions, rotation, priority, mirroring, enabled outputs and the available HDR, WCG and VRR properties. It also retains the available output identity. Changes to stream quality and capture target keep the original journal. Current Configuration skips layout changes.

## Troubleshooting and recovery

Stop streaming to restore the original display and audio state. The PC also attempts recovery after startup failure or session expiry.

Bazzite Companion attempts recovery during orderly shutdown while KDE can still be queried. If the desktop is gone or power is lost, the journal remains on disk. A new KDE Wayland session can verify and recover it. If KDE has already restored the original layout, Bazzite Companion clears recovery without sending another display change. The installed Remote service retries while KDE Wayland and KScreen are starting, even with no browser or Manager open. KDE may load a different geometry after reboot. Bazzite Companion restores the saved original when it can identify the original displays and apply their settings. A disconnected display, a changed monitor topology or a mode the monitor no longer advertises can require a decision.

Open **Streaming** in Remote and choose **Retry Display Recovery** to try the saved layout, or **Keep Current Display Layout** to verify and accept the layout you use now. Accepting it retires the saved recovery snapshot. Applying a display profile in the Manager or Remote also resolves old recovery once KDE confirms the requested layout. If verification fails or a stream is active, the recovery record remains available.

While recovery is pending, **Current Configuration** can stream the existing layout. **Adaptive Streaming** falls back to that layout and cannot replace the saved recovery snapshot. Temporary **Display Profile** streaming becomes available again after recovery. Reused Sunshine installations retain their own capture settings. KScreen verifies the layout reported by the compositor. Physical signal stability, including HDR and VRR over HDMI and DisplayPort, requires hardware testing.

Keep the captured display awake. On KDE, display standby can freeze video while Sunshine stays connected. Power changes can also affect mirrored displays.

### Flicker after streaming

A verified KDE layout cannot confirm the physical signal. Automatic colour resolution does not establish the negotiated link depth. If flicker occurs, record when it starts and compare the kernel, KWin and Remote logs with the start and stop times. A lower refresh rate that temporarily hides flicker does not confirm recovery at the original rate.

**Current Configuration** lets you compare capture with and without a temporary layout. If the original rate is unstable, stop testing. Remote does not cycle refresh rates, force a colour depth or reset the session.

## Sessions, displays and network

- **KDE Plasma** uses KWin ScreenCast in the managed Wayland configuration and X11 capture in an X11 session. With a reused Sunshine installation, Sunshine uses its own capture configuration. Hardware encoding and the negotiated video codec depend on the GPU, Sunshine and the browser. The viewer requests SDR and negotiates available H.264, HEVC or AV1 formats. Browser codec support varies. HDR conversion and quality adaptation are unverified.
- **Displays.** The **Physical Display** list identifies the connector, mode, primary display and current stream. It updates when Bazzite Companion detects a display change. Switching briefly restarts the streaming services inside the same viewing lease and reconnects using the selected capture target and aspect ratio. Existing Sunshine installations retain their configured capture target. [Sunshine monitor shortcuts](https://docs.lizardbyte.dev/projects/sunshine/v2026.914.233613/md_docs_2getting__started.html)
- **Steam Game Mode** uses DRM/KMS for managed capture. Bazzite Companion selects Adaptive Streaming, requests SDR and leaves the physical displays unchanged. Request a frame rate supported by the host and decoder. Higher requests do not change the physical refresh rate. Bazzite Companion temporarily requests a composed picture on compatible Gamescope sessions. If the picture stays black, check **Statistics**. A capture warning means Sunshine could not read the display image. Open the Steam menu and retry the stream. Capture of the Steam interface and individual games depends on the graphics stack. Switching sessions ends the stream. Start it again when the new session is ready. [Steam Game Mode compatibility](GAMEMODE.md) · [Native Sunshine on Bazzite](https://docs.bazzite.gg/Advanced/sunshine/)
- **Local network.** Remote uses its current HTTP or HTTPS port for signaling. WebRTC advertises the selected listener’s PC address and needs direct UDP on the PC, using ports 48950–48955. Keep both devices on the same IPv4 subnet. Guest Wi-Fi isolation and restrictive local firewalls can block media while the page still loads. When a browser hides a LAN WebRTC host candidate behind an mDNS name, Bazzite Companion uses the approved client's existing LAN connection address and the browser's advertised UDP port. This avoids dependence on multicast DNS for the media negotiation. Local HTTP leaves the page, pairing credentials and stream setup unencrypted. Use it only on a trusted LAN. WebRTC encrypts media and input data channels. [WebRTC transport security](https://www.rfc-editor.org/rfc/rfc8835.html#section-4)
- **Browser capabilities.** The viewer sends the negotiated video track directly to the browser's WebRTC decoder. This path can work on HTTP without WebCodecs and adds no bridge transcoding. The upstream WebSocket pipeline has separate signaling and can use Media Source Extensions for video, but a plain WebSocket would expose media and input on HTTP. Bazzite Companion enables the authenticated WebRTC route. If the browser lacks WebRTC or a compatible negotiated codec, use another browser. For browser controls that require a secure context, such as gamepad access on some browsers or keyboard lock, use HTTPS. [Moonlight Web Stream transports and browser limitations](https://github.com/MrCreativ3001/moonlight-web-stream/tree/v3.0.2#limitations)
- **Tailscale.** Serve carries HTTPS for the viewer, APIs and WebRTC signaling. Video, audio and input travel separately over WebRTC to the PC's Tailscale IPv4 on UDP ports 48950–48955. The tailnet access rules must allow both paths. Remote uses HTTP signaling and WebRTC data channels for streaming. [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve)

## Update or remove

Use **Update Installed Manager** to update the Manager and its viewer together. Bazzite Companion keeps your paired devices. Update independently installed Sunshine through its original package manager.

Disable **Streaming** in **System Management → Settings → Remote features** to stop offering streams. Removing **Remote** removes its streaming tools. Uninstall preserves independently installed Sunshine. You can remove the **Streaming** client from a reused Sunshine installation.

## Components and licenses

[Sunshine](https://github.com/SunshineStream/Sunshine) is GPL-3.0. [Sunshine v2026.914.233613 source and release](https://github.com/SunshineStream/Sunshine/releases/tag/v2026.914.233613) and its [Flathub packaging](https://github.com/flathub/dev.lizardbyte.app.Sunshine) are available from the maintainers.

[Moonlight Web Stream v3.0.2](https://github.com/MrCreativ3001/moonlight-web-stream/releases/tag/v3.0.2) is GPL-3.0. Bazzite Companion installs its upstream GNU/Linux archive for x86-64 or ARM64 after checking a pinned SHA-256. The Sunshine and Moonlight release pages contain the corresponding source. These executables are obtained separately from their upstream distributors and are absent from the Bazzite Companion archives.

In Game Mode, the virtual gamepad’s Quick Access button uses the supported Steam keyboard shortcuts through the authorized host input service. Keep Steam’s default in-game Quick Access Menu shortcut (Ctrl+Shift+Tab). Ordinary Home and A inputs remain independent.

## Microphone during streaming

When a paired device has the **Remote Microphone** permission, you can toggle the microphone from the **Streaming Quick Menu** or add **Microphone** to the configurable **Function Bar**. It shares the same PipeWire **BC Remote Mic** input (`pw-loopback`) as the standalone Quick Control without restarting or reconfiguring video capture.

- Bazzite Companion automatically selects **BC Remote Mic** as the PC's default input when started and restores the previous input on stop (unless you switched manually or the old input disappeared). It never changes the audio output sink.
- Stopping a stream ends the microphone only if it was started during that stream; a standalone session started earlier stays active until you stop it.
- On iOS with AirPods/Bluetooth headsets, simultaneous microphone capture uses the OS voice session, which can shift volume and apply voice ducking while speaking.

Use **Microphone** in the Quick Menu or Function Bar with the [Remote Microphone permission](remote_app.md#remote-microphone). Start it from Quick Access before streaming to keep it active when the stream ends. A microphone started for the stream ends with it.
