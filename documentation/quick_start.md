# Quick start

Three short guides for the most common tasks. Install the Manager first: open the `.pyz` in Desktop Mode, choose **Install Application** and follow the prompts. [Installation details](installation_and_updates.md)

For an existing installation, use **System Management → Install & Updates** to check for a release on your channel and review it before installing. [Update instructions](installation_and_updates.md#update-an-existing-installation)

If KDE cannot launch the file, open Konsole in the download folder. Type `python3`, add a space, drag the extracted or downloaded `.pyz` into Konsole and press Enter. For example, if you named it `companion.pyz`, run `python3 ./companion.pyz`.

## Connect your phone

You need the **Remote** component. Add it under **System Management → Install & Updates → Manage Components**.

1. Open **Remote** and select **Guided Setup**.
2. Choose a connection. **Local HTTP** is the fastest to set up, but it is not encrypted. **Tailscale HTTPS** works at home and away. **Local HTTPS** needs a DNS name.
3. Select **Create pairing QR and code**. Scan the QR with your phone within five minutes.
4. On the phone, check the PC name and select **Pair and synchronize**.

On Local HTTP, **Clipboard**, **Custom actions**, **Remote Streaming**, **File Transfer** and **Remote Input** start off. Enabling them requires confirmation. Pair on trusted HTTPS for browser installation, offline access and notifications where supported.

If the page does not open, check that both devices use the same network. [Remote guide](remote.md)

## Run an action from your controller

You need the **Controller Input** component.

1. Connect the controller. Check that it appears under **Devices & Wake → Devices**.
2. Open **Shortcuts → Controller Mappings** and select your controller.
3. Select **Add mapping**. Choose the buttons and the action, for example **Volume up**.
4. Select **Save controller mappings**. Hold the buttons to run the action.

Use **Safe controller input test** to see which buttons the Manager detects. The test never runs an action. [Controller mappings](shortcuts.md#controller-mappings)

## Stream your PC to another device

You need **Remote** and a device that is already paired.

1. Open **Remote → Streaming** and select **Configure Remote Streaming**. Approve the installation in Konsole if asked. Restart the PC if the Manager requests it.
2. Open **Remote → Paired Devices** and allow **Remote Streaming** for your device.
3. On the device, open **Streaming** and start the stream.

Streaming needs a direct network path to the PC. Start on the same network, then try Tailscale. [Remote Streaming guide](remote_streaming.md)

## If something does not work

1. Open **System Management → Diagnostics** and select **Run Checks**.
2. Open the red and yellow categories first.
3. Select **Export Support Bundle** before you report a problem. It leaves out passwords, keys and pairing links. [Troubleshooting](maintenance.md)
