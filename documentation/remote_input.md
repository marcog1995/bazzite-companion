# Remote Input

Remote Input lets an authorized paired device control the Bazzite PC's pointer, keyboard and gamepad over Remote. It works without video streaming and does not start or depend on Sunshine or Moonlight.

## Requirements and access

Install **Remote** from **System Management → Install & Updates**. It includes Remote Input, Remote Streaming, File Transfer and the Clipboard resources used by remote text exchange. Remote Input uses Bazzite Companion's existing `ydotool`/uinput path; it does not add a network port. Check **System Management → Settings** and **System Management → Diagnostics** if the input socket or its host dependency is unavailable.

Select the **Remote Input** permission when pairing a new device. Existing devices keep their saved permissions; change one under **Remote → Paired Devices**. The backend checks the paired token, connection origin, installed component, activation state and permission. Only one device can control Remote Input at a time.

## Connect and control

Open **Remote Input** to connect automatically. Tap to click, drag with one finger to move the pointer or scroll vertically with two fingers. To drag, hold **Left click** or **Right click** while moving another finger on the touchpad. Release the button to drop. Use the sensitivity slider beside the mouse controls to choose a multiplier from 0.5× to 3×. It applies as you move the slider. The chosen value stays with this paired PC in the current browser or installed app, including after reconnects and app updates.

The touchpad fills the available space. Portrait puts evenly sized mouse and Clipboard controls below it, with both keyboard buttons on the next row. Landscape puts the gamepad, edit and Stop controls alongside the mouse, Clipboard and keyboard controls in a dedicated grid to the right of the touchpad. The status dot shows the connection state. The red square stops input.

Open either keyboard directly. **BC Keyboard** appears below the touchpad in portrait and beside it in landscape. Use the category selector for Main, Symbols, Navigation, Function, Numpad, Media and Linux / KDE. Tap the Clipboard icon for Paste choices and the X to close. On very short screens, scroll within the keyboard to reach additional keys. The touchpad stays available.

When the native device keyboard occupies screen space, Remote adjusts to the remaining visible viewport. On short landscape screens, the touchpad, mouse and Clipboard controls remain accessible with a dedicated X to dismiss the keyboard. In portrait, tap **Device Keyboard** again or dismiss it using the device's keyboard control. The full layout returns when the keyboard closes.

- **BC Keyboard** is Remote’s built-in keyboard. It enters letters, numbers and punctuation. Choose **Symbols** in the category selector for more characters. Select Shift, Ctrl, Alt, AltGr or Super and a key to send a physical combination using the PC layout. The modifiers clear after use.
- **Device Keyboard** uses the native keyboard, suggestions and dictation available on your device. Committed text is sent through the same authenticated input session. Text typed while disconnected is not replayed after reconnection.

The Copy and Paste icons open two choices each. Use **Copy** and **Paste** for the focused PC application. Use **Copy to Device** for a newly copied PC selection and **Paste from Device** for text on your device. Cross-device clipboard transfers require the Clipboard feature and permission. If the browser denies direct clipboard access, Remote provides a manual text dialog.

Switch keyboards without reconnecting. Select **Stop input** to disconnect and **Connect to PC** to resume. Leaving the page ends the session.

## Gamepad

Select **Open Virtual Pad** for fullscreen touch controls. Touching anywhere inside a stick area anchors a relative `(0, 0)` origin directly under your thumb (moving the visual stick to that point inside the ring), so you can slide smoothly in any direction from the moment you press down without a jump. Sticks use true CSS-pixel radii, clamp rigidly at the circular rim, apply a calibrated **4%** default Scaled Radial Deadzone (remapping `[deadzone, 1.0]` smoothly onto `[0.0, 1.0]`, and starting immediately with zero dead zone when set to `0%`), use a smooth progressive curve (transparently tuned slightly gentler in Desktop Mode and responsive in Game Mode without an extra mode button), and recenter immediately with zero inertia on release or touch cancellation. Select **Edit Pad Layout** beside **Open Virtual Pad** to customize each orientation. [Virtual Pad controls](remote_app.md#virtual-pad) Hold **Close** for two seconds or use Back to leave. If input was already connected, use **Stop input** to disconnect.

Pin **Virtual Pad** in Dashboard Quick Access to open it directly. In the editor, use **Multi-select** to move controls together. Under **Analog sticks**, tune each stick separately and try it locally. At 100% sensitivity, the edge of the rendered stick reaches full output at any size. Higher sensitivity reaches full output earlier. Lower sensitivity softens the middle of the range. Linear and Progressive responses both preserve the radial dead zone and diagonal direction. The tester uses the same calculation as the standalone and streaming pads. A receiving game or desktop controller profile may also apply a dead zone. Changes apply only to touch controls.

For a physical controller, press a button after connecting to the PC. Remote Input shares one virtual gamepad between touch and the first controller the browser exposes with a standard layout. Button positions follow the standard layout, even when printed labels differ. Some systems reserve the Guide button. The PC must allow virtual input and the receiving app must support a gamepad.

In Game Mode, when Gamescope reports that Steam has input focus over a running game, the standalone pad centers the gameplay device and uses Steam's keyboard navigation for the menus. Use the directional controls, A to select, B to return, Home and Quick Access, and Steam's supported shortcuts. Held input is released when routing changes. Gamescope focus must be available, and Steam must accept its keyboard shortcuts. Steam Input and games that open raw input devices have their own input routing. Complete isolation and all Steam menu functions cannot be guaranteed on unsupported Steam/Gamescope configurations. Live Game Mode menu acceptance remains open. Streaming continues using its own gamepad transport.

## Connection behavior

An application heartbeat detects a stalled WebSocket, with a bounded timeout and exponential reconnect backoff. Short network interruptions reconnect using the existing paired session. Gamepad availability updates while Remote Input stays open when Desktop Mode or Game Mode becomes ready, including after reconnecting. When a mobile browser backgrounds Remote, the socket pauses and reconnects when the app returns to the foreground. Input events are never queued for reconnection. The PC releases held mouse buttons and centers the pad if the device stops sending held input.

## Security and network

The authenticated WebSocket accepts bounded pointer, scroll, mouse-button, key and committed-text events. It uses a fixed Linux key map and sends committed text through standard input. The backend periodically revalidates the device token and checks feature activation before accepting each event. Closing the connection closes its transient input worker.

Local HTTP does not encrypt network traffic. Use Local HTTPS or Tailscale HTTPS on networks you do not fully trust. Do not expose Bazzite Companion through a public port-forward or Tailscale Funnel.

## Limitations and troubleshooting

Remote Input relies on the host's ydotool/uinput support and appropriate access to its socket. A missing command or socket makes the input session unavailable; check the ydotool service in **System Management → Settings** and the dependency status in **System Management → Diagnostics**. Physical keyboard and mouse input can be used at the same time; injected input is an additional virtual input device.

KDE uses the PC clipboard to paste text into the focused field. Game Mode uses Gamescope text entry or a matching key combination on the active layout. A game that accepts only physical keys may ignore text. Use **Device Keyboard** to compose accented characters before sending them. Release held keys on the PC if they affect the result.

The feature targets KDE Plasma on Wayland, but input injection can be constrained by the compositor, sandbox or Bazzite image. Steam/Game Mode and Gamescope compatibility varies by version and requires verification on the target system. A network drop closes the old input worker; no queued action is replayed.
