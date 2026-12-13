# Remote Input

Remote Input lets an authorized paired device control the Bazzite PC's pointer, keyboard and gamepad over BCM Remote. It works without video streaming and does not start or depend on Sunshine or Moonlight.

## Requirements and access

Install **BCM Remote** from **Install & updates**. It includes Remote Input, Remote Streaming, File Transfer and the Clipboard resources used by remote text exchange. Remote Input uses BCM's existing `ydotool`/uinput path; it does not add a network port. Check **Manager Settings** and Diagnostics if the input socket or its host dependency is unavailable.

Select the **Remote Input** permission when pairing a new device. Existing devices keep their saved permissions; change one under **BCM Remote → Paired devices**. The backend checks the paired token, connection origin, installed component, activation state and permission. Only one device can control Remote Input at a time.

## Connect and control

Open **Remote Input** to connect automatically. Tap to click, drag with one finger to move the pointer or scroll vertically with two fingers. To drag, hold **Left click** or **Right click** while moving another finger on the touchpad. Release the button to drop. Open **Pointer** and use **Pointer sensitivity** to choose a multiplier from 0.5× to 3×. It applies as you move the slider. The chosen value stays with this paired PC in the current browser or installed app, including after reconnects and app updates.

Select a keyboard from the toolbar. Tap its button again to dismiss it.

- **BCM System Keyboard** enters letters, numbers and punctuation. Open **Symbols** for more characters. Select Shift, Ctrl, Alt, AltGr or Super and a key to send a physical combination using the PC layout. The modifiers clear after use.
- **Device Keyboard** uses the native keyboard, suggestions and dictation available on your device. Committed text is sent through the same authenticated input session. Text typed while disconnected is not replayed after reconnection.

Switch keyboards without reconnecting. Select **Stop input** to disconnect and **Connect to PC** to resume. Leaving the page ends the session.

## Gamepad

Select **Open Virtual Pad** for fullscreen touch controls. Drag from first contact for fine stick movements, combine buttons or slide up from a trigger for partial pressure. Select **Edit Pad Layout** beside **Open Virtual Pad** to customize each orientation. [Virtual Pad controls](bcm_remote_app.md#virtual-pad) Select **Close** or use Back to leave. If input was already connected, use **Stop input** to disconnect.

For a physical controller, press a button after connecting to the PC. Remote Input shares one virtual gamepad between touch and the first controller the browser exposes with a standard layout. Button positions follow the standard layout, even when printed labels differ. Some systems reserve the Guide button. The PC must allow virtual input and the receiving app must support a gamepad.

## Connection behavior

An application heartbeat detects a stalled WebSocket, with a bounded timeout and exponential reconnect backoff. Short network interruptions reconnect using the existing paired session. When a mobile browser backgrounds BCM Remote, the socket pauses and reconnects when the app returns to the foreground. Input events are never queued for reconnection. The PC releases held mouse buttons and centers the pad if the device stops sending held input.

## Security and network

The authenticated WebSocket accepts bounded pointer, scroll, mouse-button, key and committed-text events. It uses a fixed Linux key map and sends committed text through standard input. The backend periodically revalidates the device token and checks feature activation before accepting each event. Closing the connection closes its transient input worker.

Local HTTP does not encrypt network traffic. Use Local HTTPS or Tailscale HTTPS on networks you do not fully trust. Do not expose BCM through a public port-forward or Tailscale Funnel.

## Limitations and troubleshooting

Remote Input relies on the host's ydotool/uinput support and appropriate access to its socket. A missing command or socket makes the input session unavailable; check the ydotool service in **Manager Settings** and the dependency status in Diagnostics. Physical keyboard and mouse input can be used at the same time; injected input is an additional virtual input device.

KDE uses the PC clipboard to paste text into the focused field. Game Mode uses Gamescope text entry or a matching key combination on the active layout. A game that accepts only physical keys may ignore text. Use **Device Keyboard** to compose accented characters before sending them. Release held keys on the PC if they affect the result.

The feature targets KDE Plasma on Wayland, but input injection can be constrained by the compositor, sandbox or Bazzite image. Steam/Game Mode and Gamescope compatibility varies by version and requires verification on the target system. A network drop closes the old input worker; no queued action is replayed.
