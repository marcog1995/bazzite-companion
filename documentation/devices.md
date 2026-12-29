# Devices & Wake

Open **Devices & Wake → Devices** to identify hardware. Open **Wake Settings** to manage suspend and resume. To assign buttons, see [Shortcuts → Controller Mappings](shortcuts.md#controller-mappings).

## Devices

Use **All**, **Connected only** or **Wake enabled** to filter devices. Select **Refresh Devices** after connecting a peripheral. Populated categories open automatically except **Uncategorized**. Expand a closed category to see its devices. Wide windows show two cards side by side when space allows.

Compare the hardware name, port or Bluetooth connection under **Device details** before editing a row. A receiver can stay connected while its controller is off.

Expand **Controllers** to review gamepads. Open **Wireless Receivers**, **Mice**, **Keyboards**, **Audio Devices**, **Other Devices** or **Uncategorized** to find other devices. Empty groups may be hidden. If Linux cannot identify a device, look in **Uncategorized** and choose the correct **Device Type**. Choose **Automatic** to clear an override. Use **Other Device** for an identified peripheral outside the listed types.

Your effective device type controls the icon and the automation source list in Manager and Remote. Changing the type does not switch on hardware wake. Supported controllers and explicitly classified peripherals can have wake controls. A keyboard or mouse cannot trigger controller-only Game Mode switching or supply a controller battery reading.

Each **Device details** area starts collapsed. While you stay on the same page or tab, background refreshes keep sections you opened or closed and preserve unsaved edits. Returning to this page or tab collapses the categories and their nested details. Saved device settings stay in effect. **Audio Configuration** appears first when controller audio is available. Expand it separately to change the output. **Technical Device Info** preserves the original hardware name, stable device ID, USB model, detected inputs and diagnostics. **Adapter Info** and **Classification Details** follow as compact collapsed sections. Information already shown in the header is not duplicated.

Choose the pencil **Rename** button beside a detected device name in **Devices** to give it a custom name in Bazzite Companion. Clear the name to restore the detected label. The custom name appears consistently in **Devices**, **Wake Settings**, battery information and paired Remote apps, and updates synchronize through the existing change feed without re-pairing. The hardware name remains in **Technical Device Info**, and renaming does not change stable device identifiers, classification, wake settings, audio settings or controller mappings.

## Controller batteries

Controller battery readings are associated with their detected controller and shown directly in that controller's row header whenever a reliable identity match exists, using the custom name where set. Each indicator shows the remaining capacity, charging or discharging state and a **Low battery** warning when the level is low. A separate **Unassociated Battery Readings** panel appears only in the Manager when a reading cannot be reliably linked to one detected controller; it is never assigned to the wrong device or to receivers, headphones, keyboards or mice. Disconnecting a controller removes its stale reading. Remote shows only currently connected classified controllers in **Controller batteries**, omits disconnected controllers, wireless receivers and non-controller devices, and reports **Battery level unavailable** when no real level is available. Connection, battery, charging and custom-name changes refresh live through the existing change feed. Battery reporting is read-only in both the Manager and Remote.

For a Steam Controller Puck, keep Controller Input running to receive wireless connection and battery updates. The first percentage may take several seconds to arrive. When a live USB connection identifies the receiver, **Devices** groups it under the physical controller. Expand **Receiver** for its name, classification and technical details. A connected receiver alone does not count as a controller. The receiver keeps its own Wake on Controller setting even when the controller is turned off. The Steam Controller appears as a connected controller only when Linux reports its live input or battery state; turning the controller off removes its battery reading, and a previously detected controller is shown disconnected only in the Manager. Wired Steam Controllers and wireless controllers paired to the receiver show real battery percentage and charging or discharging state from Linux `power_supply` or the private Steam reader runtime state, or **Battery level unavailable** when the controller does not report it. Custom names and classification are shared with Remote through the existing controller identity.

## Controller Audio Output

Each controller row's **Device details → Audio Configuration** subsection shows **Enable Audio Output** for a classified controller when Linux exposes a real USB audio card for it. This includes DualSense, DualSense Edge, DualShock 4 and the official Sony USB Wireless Adaptor over USB. Enabling the switch turns on the controller's Linux audio device as a standard PC audio output and keeps your current default output unchanged. Choose the controller output in **Displays** profile audio, Remote **Audio actions**, or cycle to it with **Cycle audio output**. Turning the switch off disables the card and removes it from audio output lists.

DualSense and DualSense Edge also support stereo output to their 3.5 mm headphone jack over Bluetooth. The managed **DualSense Wireless Controller (Bluetooth Headphones)** or **DualSense Edge Wireless Controller (Bluetooth Headphones)** PipeWire output sends encoded audio through the controller's hidraw interface while gamepad input continues normally. This needs the Bluetooth controller connected, write access to its hidraw device, and the host tools `libopus.so.0`, `pactl`, `parec` and `systemd-run`; **Audio Configuration** shows the exact missing requirement if one is unavailable. A transient user service stops and removes the managed output when the controller disconnects or **Enable Audio Output** is turned off. KDE, Steam and `wpctl` volume and mute controls change headphone loudness through the PipeWire output, and your default audio output is preserved when the bridge starts.

DualShock 4 audio output remains USB-only. Over Bluetooth, and when a supported controller is disconnected, **Audio Configuration** shows a note instead of a switch and explains the requirement. Saved preferences are applied again when the controller reconnects over USB or Bluetooth, and the bridge stops when a DualSense is switched from Bluetooth to USB. Other controllers appear only when Linux reports a correlated USB audio card with a playback profile. Audio output settings do not change Wake on Controller, controller batteries, input mappings or vibration.

## Wake on Controller

In **Wake Settings**, use **Wake from Sleep** for hardware wake. Under **After Wake**, choose allowed controllers for the Game Mode switch and review **Wake Automations**. Select **Manage All Automations** to edit the same rules in **Apps & Automation**. Expand **Advanced Wake Settings** for diagnostics.

Wake Automations use the local session recorded before a completed suspend. They work in Desktop Mode and Game Mode with automatic switching on or off. If the mode is unknown, only rules for any mode qualify. The six-second observation window and matching rules run before an eligible switch from Desktop Mode. A delayed rule can postpone the switch. Game Mode never requests another switch. **Every wake** has no device filter. For **Any device reconnects** or **No device reconnects**, choose a type or **Any device type**. For **Selected device reconnects** or **No selected device reconnects**, also select one or more devices under **Source**. One matching reconnection is enough. Negative conditions require a complete six-second observation window without a match. An inventory failure suppresses negative results. Button activity alone does not count. A connected receiver does not establish that its controller reconnected. Existing wake rules keep their Controller filter.

Remote shows the current permission. Change USB hardware settings, dedicated hub settings and Bluetooth adapter setup in Manager when indicated. Remote can change permitted BlueZ settings and the per-device preference on an already enabled shared hub. The hub itself may remain enabled. Enabling a permission does not prove that the device can physically wake the PC.

Execution delays start together after the observation window. Actions run one at a time. Suspending again cancels pending steps. A rule saved from Remote needs the saving device to retain its automation permissions. Review older rules in the Manager and save them again from the device that should authorize them.

1. Pair the Bluetooth controller or connect its USB cable or receiver.
2. In **Devices & Wake → Devices**, confirm the device is classified as **Controller**. Open **Wake Settings** and check the wake count and the **After Wake** section. Turn on **Enable wake** in the controller row. Approve any request in Konsole. If Bluetooth wake permission is already on, open **Advanced Wake Settings** and select **Set up Bluetooth wake** under **Bluetooth adapters** once for all enabled controllers.
3. Save your work and use **Verify wake** to test a real suspend cycle. The controller reader is required for verification and automatic Game Mode switching.

If a controller is missing, power it on and select **Refresh Devices**. Look under **Uncategorized** in **Devices & Wake → Devices** if Linux cannot identify it. Use the pencil **Rename** button on the device row in **Devices & Wake → Devices** to change its displayed name. Expand **Details & verification** in the **Wake Settings** row to use **Verify Wake**, **Retry Wake Setup**, **Restore Previous Setting** or **Remove Device**. Controller audio status stays in **Devices → Device details → Audio Configuration**, not on **Wake Settings**. Hardware wake depends on the controller, adapter, firmware and sleep mode.

| Connection | How it works |
| --- | --- |
| Bluetooth | The Manager changes the paired device's BlueZ **WakeAllowed** setting. BlueZ stores it with the pairing. The adapter and its USB or PCI path must support wake. Some gamepads only identify themselves as controllers while connected. Turn one on and refresh if it is missing. |
| USB cable | Bazzite Companion reads the physical USB device and associated interfaces for a usable wake control. A Bazzite Companion rule can reapply hardware wake across ports when a reliable, unique hardware serial is available. |
| Wireless receiver | Linux controls wake for the whole USB receiver. Controllers that share it use one switch. Some receivers become recognizable only after a controller connects. |

| Status | Meaning |
| --- | --- |
| Enabled | The device's wake setting is enabled and the detected path is usable. A real wake still needs a practical test. |
| Via USB hub or USB root hub | The hub exposes an enabled wake path. Use **Verify wake** to find out whether the receiver can wake the PC through that path. |
| Disabled | The device's wake setting is off. |
| Requires Configuration | Read the diagnostic for a missing host component, a permission issue, a blocked adapter or a saved setting that differs from the current value. |
| Unsupported | The current device, driver or adapter exposes no applicable hardware wake control. Try **Retry Wake Setup** after connecting through another supported path. |
| Disconnected or Detecting | The device is absent or Linux has yet to finish configuring its current connection. |
| Unknown | Bazzite Companion lacks enough information to verify the current hardware state. |

### Bluetooth adapters

In Remote, **Enable Wake** needs configuration permission. The checkbox waits for the PC to confirm the change. If administrator approval is required, use **Devices & Wake → Wake Settings** in Manager. A connected Steam Controller Puck can appear under a disconnected controller. Expand the receiver to access its own settings.

**Enable wake** also enables wake on the controller's adapter when Linux exposes a dedicated USB wake control and the upstream path is ready. This can let other paired devices with wake permission wake the PC. A powered-off adapter must be turned on first.

Under **Wake Settings → Advanced Wake Settings → Bluetooth adapters**, expand **Scan interval** to change how often the adapter listens for Low Energy devices during sleep. The setting is shared by all controllers using that adapter. Shorter intervals can improve reliability but may use more power. Select **Apply** to save or **Reset to default** to return to 160 ms on compatible adapters.

The interval appears when a controller uses this setting and the adapter supports it. Disabling the last controller restores the previous interval and any adapter wake setting enabled automatically by Bazzite Companion. An adapter enabled separately keeps its own setting.

Open **Details & verification** to see the Bluetooth services reported by the controller. **Classic HID** and **HID over LE** can both support wake. Classic Bluetooth uses incoming connection requests. Low Energy relies on the adapter scanning for the paired device while the PC sleeps. Controller firmware, adapter support and the selected sleep mode can affect each path differently.

To check one controller, leave the others off and select **Verify wake**. Try one cycle while connected. For a second cycle, turn the controller off and wait for Bluetooth to show it as disconnected before suspending. Once the PC is asleep, turn on the controller. If the PC stays asleep, wake it independently.

Linux may leave the wake source unidentified even when the controller turns the PC on. A reconnection within six seconds can trigger **Game Mode after wake** regardless of what woke the PC. **Last activity after resume** records that separate event.

### Wake through a USB hub or host controller

The controller and its wake path appear in one row. Bazzite Companion checks the USB device and its USB or HID interfaces. It looks for a usable hub or USB root hub when the device lacks its own wake control. On an identified USB PCI host that blocks an otherwise usable path, **Retry Wake Setup** can enable that host's wake control with confirmation and verify the result. Shared paths can also wake the PC for other devices on that path. [Linux USB power management](https://docs.kernel.org/driver-api/usb/power-management.html#the-user-interface-for-dynamic-pm)

On a shared hub, turning **Enable wake** off excludes the receiver from Bazzite Companion's wake logic. The shared hardware may still resume the PC, but that receiver cannot trigger an automatic switch. Wake settings for other controllers, keyboards and mice stay with their respective devices. The row shows **Disabled for this controller** while hardware wake remains enabled on the hub.

When the first controller enables wake on a disabled Bluetooth adapter, Manager turns off dormant BlueZ wake grants for other paired controllers without a saved authorization on that adapter. Enable additional controllers individually. **Restore Previous Setting** returns a changed pairing to its recorded permission. Other device types keep their permissions.

Choose controllers independently in **After Wake → Allowed Controllers for Game Mode switch**. For a Steam Controller connected through a Puck, select the controller. The receiver keeps its hardware wake controls. Turn the switch off to keep hardware wake and resume to the current session. Changing **Enable wake** preserves the saved Game Mode preference. Turn on the controller once for initial detection if the receiver looks generic in standby. A previously identified receiver can stay configurable in a known standby mode. The monitor waits for a new physical gamepad connection or other verified wake evidence.

If Linux confirms a single-port hub with only the controller attached, **Enable wake** also changes the dedicated hub's hardware wake setting when authorized. **Restore Previous Setting** returns that hub to its recorded policy. USB hardware can reset its wake setting on reconnect or reboot. The Bazzite Companion exclusion remains saved, and the row reports when hardware wake is still enabled.

### Switch to Game Mode after waking with a controller

The optional **Switch to Game Mode after wake** setting is off by default. It requires the controller reader and the **Desktop / Game Mode Switch** component. Once enabled, use **Allowed Controllers for Game Mode switch** to choose which ones may switch sessions. A switch can close open desktop programs and discard unsaved work.

The controller reader captures the state before logind suspends the PC. It checks kernel wake IRQs, USB device and hub counters, and Bluetooth wake reports. A verified eligible controller wake can switch immediately. After a completed suspend, an authorized physical controller that reconnects within six seconds can switch to Game Mode even if Linux reports another wake source. A new Bluetooth gamepad or USB receiver input is sufficient on its own. Bazzite Companion honors individual exclusions, ignores virtual inputs and duplicate interfaces, and makes one switch request per resume. A controller that stays connected throughout suspend can qualify through meaningful gamepad button activity if the wake evidence is unambiguous.

The panel distinguishes a verified wake from an inference. It shows the last wake decision and whether the switch was requested, Steam started in Gamescope, or Bazzite returned to Desktop Mode during startup. For details, read the journal for the user service `bcm-controller-gamepads.service`. If wake is verified and the PC returns to Desktop Mode, also check the Gamescope session service journal. Bazzite can return to KDE when its short-session recovery is triggered.

With Plasma locked, the Manager requests Game Mode only through the supported Bazzite session switch. The desktop lock stays in place. If that path is unavailable or your login setup requires authentication, the ordinary sign-in flow still applies. [Bazzite's session switch](https://github.com/ublue-os/bazzite/blob/main/system_files/deck/shared/usr/bin/return-to-gamemode) · [BlueZ wake events](https://github.com/bluez/bluez/wiki/MGMT#controller-resume)

### Choose your controller and connection

Start with **Devices & Wake → Devices** and confirm the device is listed as **Controller** or **Wireless Receiver**. Then locate its row in **Wake Settings**. If it is missing, expand **Uncategorized** in **Devices**, compare its name and USB port or Bluetooth pairing, and use **Refresh Devices**. With **Switch to Game Mode after Wake** on, select the controller under **Allowed Controllers for Game Mode switch** to test the automatic transition. Open **Details & verification** and use **Verify Wake**, then repeat the hardware check below for each connection you use.

| Controller or connection | Connect and find it | Hardware setting and known limits |
| --- | --- | --- |
| Steam Controller, wireless receiver | Plug in the paired receiver and look for the wireless receiver row for wake configuration. Turn on the controller to see connection and battery information above the receiver. | Configure **Enable wake** or the hub option on the receiver row; receiver wake stays independent of whether the controller is on. Prior Bazzite journal evidence confirms a wired receiver woke the PC and started Gamescope. |
| Steam Controller, Bluetooth | If the controller firmware supports Bluetooth LE, pair in Desktop Mode and select its Bluetooth row. | Use the device's **Enable wake** and check the adapter if needed. Bluetooth wake for this controller still needs a hardware test. |
| DualShock 4 | Pair in Desktop Mode or attach a USB data cable. Identify the Bluetooth **Wireless Controller** by pairing it with other controllers off. | Use the Bluetooth row or the USB row appropriate to the connection. Prior Bluetooth tests include successful switches and reconnections that were vetoed by competing wake evidence. Repeat the test on both DualShock 4 units under the new rule. USB wake still needs a hardware test. |
| DualSense | Pair in Desktop Mode or attach a USB data cable, then look for the DualSense row. | Enable wake for the active connection and check the Bluetooth adapter if needed. Bluetooth hardware wake and a successful transition appear in the prior journal. USB wake still needs a hardware test. |
| Xbox Controller, Bluetooth | Pair a Bluetooth-capable model in Desktop Mode and look for its Bluetooth row. | Use **Enable wake** if BlueZ exposes the paired device's control. The original controller's Bluetooth wake remains unverified. |
| Xbox Controller, Xbox Wireless Adapter | Connect the supported adapter, pair the pad through the adapter, then locate the USB receiver while the pad is active. | Linux needs a working driver and a usable wake path for the receiver. Use **Enable wake** on the receiver row. Original Xbox Wireless Adapter wake remains unverified. |
| Wired USB controller | Use a data cable. Connect directly first and look for the name and USB connection. | Use the device's **Enable wake** if Linux exposes it. Test after reconnecting and with your normal hub topology. USB recognition itself does not verify physical wake. |
| Generic Bluetooth controller | Pair in Desktop Mode, confirm the row belongs to the pad, and identify it once with the controller powered on. | Use **Enable wake** if available, then check the adapter. A generic name or a working mapping alone is insufficient evidence of hardware wake. |
| Proprietary 2.4 GHz receiver | Use its matched receiver, connect and turn on the pad once so Linux can enumerate both states. Find its USB port and detected name. | Follow the shared hub procedure if there is no device-level control. A prior test demonstrates this path for one receiver. Other receivers and firmware remain unverified. |
| Any USB controller through a hub | Find the hub name and port in the controller row. | Use **Enable wake** to control the receiver and **Game Mode after wake** to choose whether its wake starts Game Mode. On a shared hub, Bazzite Companion can exclude the receiver individually while keeping shared hardware wake enabled. |

Driver recognition of an XInput-compatible controller does not verify wake with an original Xbox controller, either over Bluetooth or through the Xbox Wireless Adapter.

### Verify on real hardware

1. Enable the available wake setting and select **Refresh Devices**. With the controller connected, select **Verify wake** on its row. Leave **Switch to Game Mode after wake** off to test wake alone. To test the session switch too, turn it on and check **Game Mode after wake** for the selected controller.
2. Save your work and make sure you can resume with the PC's power button. For a controller power-on test, turn off the controller before suspending the PC from the desktop. Leave its USB receiver connected.
3. Wait until it is suspended. Try turning on the controller, pressing a button or reconnecting it. Use the power button if the PC stays asleep.
4. Select **Refresh Devices** after resuming. The controller's row shows the wake result and whether the Manager requested or confirmed Game Mode. Repeat with the connection and suspend mode you plan to use.
5. To verify switching after another wake source, resume with the power button and turn on the enabled controller immediately. Check that the journal records its reconnection and one Game Mode request.

Some PCs keep the Bluetooth adapter or USB receiver powered during suspend and cut power to it after shutdown. Wake on Controller configures suspend wake. Power-on from shutdown and wake from hibernation are outside this feature. Automated tests use simulated devices and never change the PC's power state.

### Move or remove a device

Bazzite Companion identifies a Bluetooth controller by its BlueZ pairing. For USB, it prefers a reliable hardware serial and falls back to a distinctive combination of USB descriptors. The current port and hub are rediscovered separately. A device with a strong or unambiguous descriptor match retains its classification, name and preferences across supported port moves. When multiple devices have indistinguishable identifiers, Bazzite Companion keeps them separate and requires an explicit setting for the current connection. Conflicting saved preferences remain available for review.

**Retry Wake Setup** reloads the device's current topology, saves the desired wake setting and attempts to apply it. Bazzite Companion verifies Linux's readback and shows the outcome in the **Operation log**. A reliable serial lets an authorized USB rule follow the device. Other paths can require fresh authorization, especially when they involve a different shared hub or PCI host. The gamepad reader attempts to reapply a saved device wake setting through existing authorization when it detects a usable connection.

**Remove Device** deletes the saved wake preferences, classification, name and diagnostic history and restores controls owned exclusively by the device when possible. Shared controls and Bluetooth pairings are preserved. A removed device can be detected again after reconnecting or choosing **Refresh Devices**. Removal leaves the controller's shortcut mappings available.

### Disable or restore wake

Turn off **Enable wake** to disable wake for the device. This removes any USB enable rule created for it. If USB wake was already enabled before the Manager changed it, turning it off applies to the current connection and the kernel may re-enable it on reconnect or reboot.

Choose **Restore Previous Setting** to return to the policy the Manager found before its first change. You can restore a disconnected USB receiver to remove its rule. A Bluetooth controller may stay powered off if BlueZ still knows the pairing. Reconnect its adapter if it is unavailable. Removing Controllers, resetting components or fully uninstalling the Manager also restores managed wake settings. A cleanup diagnostic identifies an unavailable Bluetooth adapter or an externally modified rule that needs attention before removal can finish.

[Steam Game Mode compatibility](GAMEMODE.md)
