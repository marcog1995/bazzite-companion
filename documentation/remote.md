# Remote

Remote lets you manage a Bazzite PC from a phone, tablet or computer. Install the web interface on the PC, enable at least one connection and pair the device you will use.

## Guided Setup

After the first guided installation includes Remote, choose **Start Remote Setup** or **Configure Later**. You can reopen **Remote → Guided Setup** at any time. The wizard uses the same connection, Sunshine and pairing controls as the manual sections below.

1. Choose Local HTTP for a trusted home network, Local HTTPS for a secure local connection with a certificate, or Tailscale HTTPS for a private tailnet connection from home or away. Enable the selected connection and follow any certificate or sign-in prompts.
2. Decide whether to configure Sunshine for screen streaming. You can install or repair missing resources, enable streaming, or explicitly skip it. The rest of Remote can work before streaming is ready.
3. Pair a device using an active connection and choose its permissions. Follow the on-screen instructions to install Remote from Safari on iPhone/iPad or Chrome on Android. Existing pairings are retained. You can skip this step or continue pairing while an independent component is awaiting a reboot.
4. Review the current connection, backend, Sunshine and pairing results. If a staged package needs a reboot, choose **Restart PC** and confirm, or finish and reboot later.

The Manager remembers your selected connection and optional choices in its private configuration directory. It checks the current resources and resumes from the first outstanding step when you reopen Guided Setup, including after updates and reboots. Invitation previews, pairing codes and credentials are temporary. Dashboard's Remote setup reminder reflects incomplete configuration. **Remind Me Later** postpones it for 24 hours, and **Don't Show Again** dismisses future setup reminders. Explicit skips and a manually configured Remote connection with an existing paired device also suppress reminders for optional setup.

## Install Remote and enable access

1. In the KDE Manager, open **System Management → Install & Updates → Manage Components**. In **Install** mode, select **Remote** under Additional Interfaces, choose **Install Selected**, review the plan and confirm installation. The package includes Remote Streaming, Remote Input, Clipboard and File Transfer.
2. Open **Remote** from the Manager navigation. **Connection Status** shows the backend and each access method. **Dashboard** provides a compact summary. **Active** means the address responded successfully from the PC. A guest Wi-Fi, firewall or tailnet policy can still prevent a client from reaching it.
3. Enable any combination of the following connections. Use **Disable** on an individual connection to close that access path. The Manager keeps its settings for reactivation. A fresh installation starts with all three access methods disabled.

| Connection | Where it works | Setup | Browser features |
| --- | --- | --- | --- |
| Local HTTP | Trusted local network | PC address. No DNS account or certificate. | Pair by link or by opening the QR from your device camera. Preferences, sync, manual clipboard and Remote Streaming work in compatible browsers. The page and signaling are unencrypted. |
| Local HTTPS | Local network | A trusted certificate for a DNS hostname. The Manager supports DNS-01 setup. | Adds the integrated QR scanner, browser clipboard and cacheable app shell where the browser supports them. |
| Tailscale HTTPS | Private tailnet from home or away | Tailscale account, MagicDNS and HTTPS Certificates. Clients normally need Tailscale connected. | The same secure browser features as Local HTTPS. Serve handles TLS. Remote Streaming also requires direct UDP to the PC. |

The browser can store preferences and pairing on HTTP or HTTPS. An installed app or Home Screen shortcut can use separate storage from the browser that opened the link. HTTPS allows the interface to load from its cache when supported. Sync, PC actions, clipboard and streaming require an active connection with the PC.

### Local HTTP

1. On the **Local HTTP** card, choose the PC's Ethernet or Wi-Fi network. Select **Enable**.
2. On the client, use the displayed address on the same trusted local network. The usual port is 8765.
3. Use **Disable** to close the listener or **Enable** to reopen it. The HTTP address remains independent of Local HTTPS.

### Local HTTPS

1. On **Local HTTPS**, select **Set up**, or **Configure** for an existing connection. The Manager checks Lego 5 and installs it automatically if needed before showing the certificate form. Follow any prompts in Konsole and restart Bazzite if requested. On reopening Manager, the unfinished setup resumes in Connections. Previously entered provider, hostname, DNS choice and network are restored. Enter the DNS token after certificate support is ready. Tokens and agreement confirmation stay out of the setup draft. Manual HTTPS settings remain available for your own certificate.
2. Select your DNS provider and enter a hostname and API token. The Manager supports **DuckDNS**, **Cloudflare**, **deSEC**, **DigitalOcean**, **Hetzner** and **Gandi LiveDNS**. With **DuckDNS**, enter the subdomain and the Manager adds `.duckdns.org`. With **deSEC**, use the `dedyn.io` suffix or **Custom domain**. With the other providers, enter the full domain. Give the token only the DNS read and edit permissions for the selected zone: Cloudflare uses Zone Read and DNS Edit; DigitalOcean uses domain read and record edit; Hetzner uses a Cloud API token with DNS read and edit access; Gandi LiveDNS uses a personal access token with **Manage domain name technical configurations** and its automatic read permissions.
3. Keep **Publish the selected private IPv4 address through the DNS provider** checked to let the Manager publish the PC's local address. Clear it if you already manage the record. The Manager uses DNS-01 verification. Your PC can remain private without port forwarding.
4. Read and accept the **Let’s Encrypt Subscriber Agreement**, then select **Set up HTTPS**. The Manager shows progress and verifies the HTTPS address.
5. For a trusted certificate you already manage, open **Local HTTPS — Advanced Settings** and use **Apply manual HTTPS settings**. After disabling a saved configuration, select **Enable Local HTTPS** to reuse it. The button is disabled when it is already active. The connection card shows the certificate and renewal information.

If the Manager reports DNS rebinding protection, your local resolver may be blocking a public DNS name that returns a private address. Check the hostname in your router or resolver and use a per-host exception or local DNS record if supported. Local HTTP and Tailscale HTTPS remain available independently. [DuckDNS API](https://www.duckdns.org/spec.jsp) · [Hetzner Cloud DNS API](https://docs.hetzner.cloud/reference/cloud#tag/zones) · [Gandi LiveDNS API](https://api.gandi.net/docs/livedns/) · [Let’s Encrypt DNS-01](https://letsencrypt.org/docs/challenge-types/#dns-01-challenge)

### Tailscale HTTPS

1. On **Tailscale HTTPS**, choose **Set up Tailscale HTTPS**. The Manager starts the service and presents the official sign-in or approval flow when required. Follow the sign-in link in the setup terminal. An administrator may need to approve the PC or enable MagicDNS and HTTPS Certificates. Use **Tailnet DNS settings** if the card asks for this. Once approved, the Manager checks Serve and shows the address.
2. Open that address from a device connected to your tailnet. Pair it with Remote as usual. Serve manages the certificate, renewal and HTTPS proxy. No router port forwarding is required. New setups use port 8443.
3. Use **Disable** to close the Bazzite Companion access path while retaining your tailnet account. Use **Reconfigure Tailscale** to remove the Manager-owned Serve route, sign this PC out and sign in again. Confirm the warning before continuing. Signing out affects the whole PC and can interrupt other applications on the original tailnet. The Manager edits only its own Serve route and keeps both local Remote access methods available. Services on the original tailnet depend on that account being connected. After signing in, use the new Tailscale address in **Connection Status** and pair again if the browser origin changed. If you cancel sign-in after logout, repeat setup to restore Remote on the tailnet. [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve)

## Notifications and installed shortcuts

Use the [compatibility table](remote_app.md#https-and-compatibility) to choose a connection. Local HTTPS can use an existing certificate or automatic DNS validation. The name must resolve to an address the device can reach and the certificate must be trusted by that device. A normal LAN IP over HTTP is outside the secure context required by browsers. No public server, router forwarding or new account is needed for outgoing push.

Use [Notifications](remote_app.md#notifications) in the app on each paired device. The Manager shows subscriptions in **Paired Devices**. Removing a pairing removes its subscription. The existing Remote service sends encrypted messages through supported browser providers. Check [iPhone and iPad Home Screen support](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/) and the [Android installation steps](remote_app.md#android-launcher-shortcuts). The browser and launcher control [manifest shortcut availability](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Manifest/Reference/shortcuts).

## External Integrations

Under **Remote → External Integrations**, enable access explicitly and grant individual actions to a named integration. Use the [phone setup guide](remote_app.md#external-integrations) for [Apple Shortcuts](https://support.apple.com/guide/shortcuts/request-your-first-api-apd58d46713f/ios), [Tasker](https://tasker.joaoapps.com/userguide/en/help/ah_http_request.html), permissions and credential rotation. A device with integration management can create credentials that work while the device is offline. Revoking its pairing or removing integration management permanently deletes the integrations it created. Ordinary uninstall keeps private settings. Complete Cleanup removes credentials, pairings and push keys.

### Action links and device permissions

The guided setup copies an action-specific HTTPS URL. Use POST with an Authorization header containing the dedicated Bearer credential. In Apple Shortcuts, type Authorization in the Key field and paste the copied authorization value, including Bearer, into Value. Keep credentials in the header to protect them from URL history, previews and logs. The endpoint rejects GET requests. Apple Shortcuts accepts an empty JSON object. Tasker can leave the body empty. The generic API also supports `POST /bcm/v1/integrations/execute/ACTION_ID` with an empty body or JSON object. Existing requests to the shared execute endpoint remain supported.

Automation management is separate from external credential management. Grant **Apps and automation** only to trusted paired devices with Shared settings, PC actions and Custom actions. See [Apps and automation](automation.md) and [Desktop Notifications](desktop.md#desktop-notifications).

### Generic HTTPS API v1

Use the exact HTTPS address from setup. Supply the dedicated credential from private client storage as a Bearer value. Do not reuse pairing tokens. Send JSON objects by POST. The test and discovery requests never run actions.

| Path | Body | Result |
| --- | --- | --- |
| `/bcm/v1/integrations/test` | `{}` | `{"ok":true}` for an enabled, authorized integration |
| `/bcm/v1/integrations/actions` | `{}` | Available authorized IDs and names in `actions` |
| `/bcm/v1/integrations/execute` | `{"action":"ACTION_ID"}` | `{"ok":true}` when accepted. A launched process can still fail later. |

Example for Bash with curl. Replace the example origin and select an ID from discovery before executing. Enter the credential without the Bearer prefix.

```bash
base=https://remote.example.org/bcm/v1/integrations
read -rsp 'Credential ' credential
remote_post() {
  printf 'Authorization: Bearer %s\n' "$credential" |
    curl --fail-with-body --header @- --json "$2" "$base/$1"
}
remote_post test '{}'
remote_post actions '{}'
# After reviewing the chosen action, replace ACTION_ID and uncomment the next line.
# remote_post execute '{"action":"ACTION_ID","requestId":"unique_request_001"}'
unset credential
```

Only registered, fixed actions and aliases are available. Choose an existing variant for fixed arguments. The interactive clipboard and arbitrary arguments are excluded. The optional **requestId** accepts 8–64 letters, digits, underscores or hyphens. Reuse it for retries of one request. The last 64 IDs per grant are rejected on reuse. A stolen bearer can issue new requests, so rotate immediately if exposed. Never retry a disruptive command blindly.

Check the JSON **error** message. HTTP 403 indicates an invalid credential, origin or permission. HTTP 409 can indicate a busy, changed, disabled or repeated action. HTTP 422 indicates a rejected request. HTTP 429 means wait before retrying. Requests are limited to 60 per minute per peer with a shared cap.

## Media Controls

Enable **System Audio** in Manager Settings and give the paired device **PC actions** permission. Start a compatible media player in the same Linux user session. Remote uses the MPRIS interface shared with the existing media shortcuts. Check that the player exposes media controls if it does not appear. Game Mode works only when the player is reachable on the session bus.

[Dashboard controls](remote_app.md#media-controls) show **Application volume** for players with writable volume or **System volume** for the default output. System volume affects all applications on that output. The same [System Volume control](remote_app.md#system-volume) is available in **Actions → Audio** and as an optional full row in **Quick Access**, even without a media player. Quick Access groups main section menus, action categories and dedicated controls in its editor. **Select Audio** opens playback and microphone choices. **Select Display** opens the display picker. Individual executable actions are available in Favorites and Actions. Remote accepts embedded PNG or JPEG artwork and selected public thumbnail paths on i.scdn.co and i.ytimg.com. The browser requests those thumbnails directly without credentials. Local files, redirects and other URLs are excluded. Browser privacy settings may hide thumbnails.

## Pair and install the app on your device

1. On the PC, open **Remote → Paired Devices → Pair Device** in the Manager. Select an active connection, review the selected permissions, clear any access you want to withhold, and select **Create pairing QR and code**. Keep the section open. The invitation expires after five minutes, after redemption or when you close the pairing section. All available permissions start selected for a new pairing. **Manage external integrations** and **Open PC paths** require HTTPS. Local HTTP requires separate confirmation for sensitive grants. They take effect when the remote device completes pairing.
2. On **Local HTTP**, use your device camera or QR reader and open the link it shows. On either HTTPS connection, open **Settings → Pair a PC → Scan QR code** when the browser supports scanning. Allow camera access or choose a saved image in the scanner. Photos stay on the device.
3. To pair without scanning, select **Copy link** in the Manager. Open **Settings → Pair a PC** on the device, paste the **Pairing link**, select **Continue**, then use **Copy code** in Manager and paste the one-time pairing code. On HTTPS, expand **Use a pairing link and code** to reach the link field. Choose a device name and select **Pair and synchronize**. A QR invitation already contains the one-time code.
4. To install, open the active address on the device. On iPhone or iPad, use Safari's **Share → Add to Home Screen** and enable **Open as Web App** when it appears. On Android, open the trusted HTTPS address directly in Chrome. Choose **Settings → Install Remote** in the app when offered, or **Add to Home screen → Install** in Chrome. If a QR opens a different browser or storage context, use the link and code inside the installed app. Switching between connections can also require a new pairing.

Choose a PC in **Settings → Paired PCs → Selected PC**. In the Manager, open **Paired Devices** to revoke access or change the available permissions for an existing device. Expand **Permissions** to change all applicable permissions without pairing again. Remove **Apps and automation** and **Manage external integrations** before removing permissions they require. Removing integration management deletes that device’s integration credentials. Check the confirmation before continuing. In the web app, **Remove PC from this device** removes the local pairing and drafts. Use **Export configuration** before switching origins if you want to move local preferences and drafts. Backups exclude device tokens.

If Chrome offers only **Create shortcut**, check that you opened the HTTPS address in a regular Chrome tab and that the certificate is trusted. Local HTTP supports browser access. A shortcut may open a tab. An installed Android app opens in its own window and appears under Android **Settings → Apps**. Android app packaging also depends on the device's browser and installation services. Keep your site data to retain pairing.

### Pairing permissions

**Shared settings** lets a device edit profiles, mappings, aliases and favorites. **PC actions** runs commands. **Custom actions** also needs PC actions. Grant **Apps and automation** only to devices trusted to run unattended sequences with all three permissions. **Manage external integrations** allows a trusted HTTPS client to manage separate credentials.

Review **Clipboard**, **Remote Input**, **Remote Streaming** and **File Transfer** individually. Review **View Steam**, download control, installation and removal separately. Clear dependent grants before revoking **View Steam**. New pairings leave existing devices and revoked permissions unchanged. Enabling sensitive permissions requires explicit confirmation on HTTP. Revoke access on the PC under **Paired Devices**. Hiding a menu item only changes navigation.

## Browser compatibility

Open Remote directly in a browser to use it without installation. A shortcut may open a regular tab. A standalone web app has its own window. Check the launch behavior before relying on it offline.

- **Local HTTP** on a private LAN address provides no TLS. Use it only on a trusted network and never forward this listener to the Internet. Ordinary navigation, pairing and touch controls can work even when service workers, offline launch, direct QR scanning, physical controllers or clipboard access are unavailable.
- **Trusted HTTPS** requires a certificate valid for the hostname and trusted by the receiving device. Resolve certificate errors before pairing. The PC can remain private. A [secure context](https://developer.mozilla.org/en-US/docs/Web/Security/Secure_Contexts) allows more browser APIs, subject to permissions, hardware and browser support.
- **Tailscale** connects authorized devices over an encrypted private network. [MagicDNS](https://tailscale.com/kb/1081/magicdns) resolves device names. An HTTP address on that network still uses HTTP in the browser. Use the full HTTPS hostname and port shown by the Manager for [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve). Tailnet access rules and Remote pairing both apply. No public Funnel is required.

Keep one stable HTTPS address when possible. The Serve address can work at home and away with Tailscale connected. A change of scheme, hostname or port creates a different web origin. It can have a separate installation, pairing, preferences and offline cache. A paired PC selection cannot transfer a site's permissions or cache across origins.

### Installation troubleshooting

1. Open Remote in a normal browser tab. Check the full address, connection status and whether the menu offers installation or only a shortcut.
2. On HTTP, try Local HTTPS or private Tailscale HTTPS. Check certificate trust and the device date. Never bypass a certificate warning.
3. Check OS support, browser version, installation services and managed-device restrictions. [Chrome on Android](https://support.google.com/chrome/answer/9658361?co=GENIE.Platform%3DAndroid&hl=en) can offer installation from the Home screen menu. In Safari on [iPhone](https://support.apple.com/guide/iphone/open-as-web-app-iphea86e5236/27/ios/27) or [iPad](https://support.apple.com/guide/ipad/open-as-web-app-ipad8f1f7a29/27/ipados/27), use Share and enable **Open as Web App** when offered.
4. On desktop Chrome or [Edge](https://learn.microsoft.com/en-us/microsoft-edge/progressive-web-apps/ux), check the address bar and app menu. [Firefox on Windows](https://support.mozilla.org/en-US/kb/web-apps-firefox-windows) offers web apps on supported builds. Other browsers can have different home screen or app options. Try another compatible browser if useful.
5. Finish active work, close other Remote windows and reopen online to apply updates. If installation should be available, inspect the [manifest and installation requirements](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable) in browser developer tools. Check that icons and the service worker load from the same origin. Keep site data to preserve pairing. Continue using the browser if installation is unavailable.

## Let’s Encrypt limits and renewals

| Limit | Maximum | Approximate refill |
| --- | --- | --- |
| New certificates for the exact same identifiers | 5 in 7 days, shared across accounts | 1 every 34 hours |
| New certificates for a registered domain | 50 in 7 days, shared across accounts | 1 every 202 minutes |
| New orders for an account | 300 in 3 hours | 1 every 36 seconds |
| Failed authorizations for one identifier and account | 5 in 1 hour | 1 every 12 minutes |

Quota comes back progressively. Let’s Encrypt uses the Public Suffix List to determine a registered domain, so a provider's hostname can be grouped differently from its apparent parent domain. When capped, wait until the retry time reported by Let’s Encrypt. Correct DNS or token permissions before retrying failed validation. Uninstalling, deleting or revoking a certificate, or opening another account does not reset a shared domain or identifier limit. [Let’s Encrypt rate limits](https://letsencrypt.org/docs/rate-limits/) · [Public Suffix List](https://publicsuffix.org/)

Automatic setup bounds ACME requests at 20 seconds per HTTP call. Connecting and creating or discovering the order can take up to 60 seconds. Publishing the DNS-01 challenge gets up to 60 seconds, and DNS propagation gets up to 180 seconds, with a separate 60-second allowance for authorization. Certificate issuance gets 45 seconds in Lego. The Lego process has a six-minute ceiling even if its output stops. Publishing the optional IPv4 record and checking local DNS have their own limits of 60 and 50 seconds. The Manager allows up to nine minutes for the full setup status, including local certificate and listener checks.

On timeout, the local request and its helper processes stop. **Operation log** shows the last stage and a sanitized error. The previous ACME order may still exist at Let’s Encrypt. Lego's CLI cannot resume an unfinished order. The Manager checks Lego's saved certificate and key, honors a reported retry time, and waits at least ten minutes after a locally interrupted order before allowing a fresh request. A stale TXT record can remain when the DNS provider could not complete cleanup. Other Remote connections stay available, and a valid certificate can still be reused.

Bazzite Companion uses Lego 5 with DNS-01. It reuses a still-trusted managed certificate, keeps it during ordinary uninstall, and uses Lego's renewal path with existing ACME state when the certificate approaches expiry. ACME Renewal Info (ARI) renewals that qualify are exempt from the limits. Older renewal detection can still count exact-set and authorization failures. When Lego reports the retry time or a `Retry-After` value, the Manager holds off until that time. Tests use fixtures or an isolated staging account. Normal setup requires a trusted production certificate. **Complete Cleanup** can remove the managed certificate and private key, so another setup may require new issuance. [Lego command reference](https://go-acme.github.io/lego/references/ref-flags/) · [Let’s Encrypt staging](https://letsencrypt.org/docs/staging-environment/)

## Daily use

Open **Guide** in Remote for instructions on Dashboard, Search Actions, mappings, Clipboard, Remote Input and streaming. The same [Remote app guide](remote_app.md) is available in the Manager.

## Automatic app updates

Bring Remote to the foreground after updating the PC. Over HTTPS, the app installs an available update after active streams and unfinished edits are closed. Open it at the same address to retain the pairing, saved preferences and offline information.

## Offline access

Open Remote over HTTPS while the PC is available to prepare the offline app. With **Shared settings** permission, you can consult the last synchronized controller and keyboard mappings, display profiles and action aliases. The Remote guide and local preferences also remain accessible. Dashboard shows when the PC could not be reached. Host status checks, commands, streams, Clipboard and File Transfer need a connection. Local configuration drafts use the existing save-and-sync flow. The app never queues live actions to run later.

Streaming Profiles share the display configuration and its edit conflicts. Remote keeps the Physical Displays mode and selected profile ID in this browser for each pairing. Sync offline edits before using Custom Layout. Use [Remote Streaming](remote_streaming.md) for Desktop Mode requirements.

Live API requests go directly to the host. A failed or invalid response leaves the last valid configuration in place. If the browser clears or evicts the stored app or its essential files, reopen Remote while the PC is reachable. Use the same address to repair the installed shell. Browser storage policies vary. PDF previews vary by browser. **Back to Remote** remains available in the file preview dialog.

The installed app and its storage are scoped to the origin and browser profile. A different hostname, port or protocol can open a different app or pairing context. Browser or OS site-data deletion and explicit Manager revocation can remove access. Turn on the app or bring it to the foreground to run an update check on a suspended mobile app. [WebKit Home Screen apps](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/) · [WebKit storage policy](https://webkit.org/blog/14403/updates-to-storage-policy/)

## File Transfer

Installing **Remote** installs the complete remote bundle, including Remote Input, Remote Streaming, File Transfer and the Clipboard resources used by remote text exchange. The desktop Clipboard feature remains independently switchable in **System Management → Settings → Installed Components**. Remote pages still require the corresponding saved device permission. Change a permission for an existing device under **Remote → Paired Devices**; Bazzite Companion does not grant new permissions to existing devices automatically.

- To send to the PC, open **Send Files** from **File Transfer**. Choose one or more files, remove any you want to skip and select **Send Files**. The PC saves each completed file automatically. Duplicate names get a number. The Manager's **File Transfer** page shows the destination under **Receive Files**. You can also drag files onto **Send Files** in the Manager; dropped files are validated and staged privately before sending. New inboxes default to **Bazzite Companion** under Downloads. Check **Receive Files** for the current folder. An unavailable custom folder stops the transfer until that folder is available or you select another one.
- To send from the PC, use **File Transfer → Send Files** in the Manager. Choose files and one authorized device. The recipient sees the offer under **Incoming Files**, including after closing Remote or restarting its backend. The Dashboard links to new offers. The PC stages its own copy and leaves the original in place. Select **Cancel** in **Active and Pending Transfers** to withdraw a waiting file. Use **File Transfer → Storage Settings** for offer retention and temporary file cleanup.
- On the receiving device, select **Download** to open an in-app preview. **Back to Remote** closes it and returns to the incoming list. Small images can be shown directly, and PDFs can preview when the browser supports the embedded viewer. Use **Share or Save File** to open the native share sheet for supported small files, the save picker or the browser's Downloads flow. Larger files stream without loading the whole file into JavaScript memory. Some mobile browsers restrict attachment downloads from embedded web apps. Save options and destinations depend on the browser and OS. **Download sent** records a server transfer, while the browser determines where the file is saved. The host sets each offer's expiry when sending it. [Browser save picker](https://developer.mozilla.org/en-US/docs/Web/API/Window/showSaveFilePicker)
- The server accepts files up to 8 GiB each and uses a shared 32 GiB reservation budget, a cap of 128 queued or active files and a 256 MiB free-space reserve. Actual space and browser limits still apply. Retry an interrupted file from the beginning. Bazzite Companion sends one file at a time from the Remote selection and avoids browser-blocked bursts of automatic downloads. Revoking the device cancels its pending offers. Downloaded files remain where the user saved them.
- Use **Local HTTPS** or **Tailscale HTTPS** for sensitive files. **Local HTTP** sends traffic unencrypted over the trusted LAN. File content uses the current connection and stays outside the PWA cache. A closed or suspended app sees new offers at the next open or foreground refresh.


## Remote Streaming

Use the **Remote → Streaming** tab in the Manager. **Hardware & compatibility** shows detected hardware, diagnostics, the recommended and effective encoders and Sunshine status. **Streaming Configuration** shows capture and codec choices, quality and encoder tuning for the selected or automatically resolved encoder, compatibility warnings, **Save Settings** and **Restore Recommended Defaults**. **Sunshine Service Management** contains **Configure Remote Streaming**, **Recheck services** and **Stop streaming services**. Reused Sunshine installations show only their login fields and keep their own configuration. Grant **Remote Streaming** when pairing or under **Paired Devices**. [Setup and troubleshooting](remote_streaming.md) · [Using the viewer](remote_app.md#remote-streaming)

## Remote Input

Grant **Remote Input** under **Pair Device** or **Paired Devices**. [Remote Input requirements](remote_input.md) · [Touchpad and keyboard controls](remote_app.md#remote-input)

## Wake-on-LAN

Use **Settings → Wake-on-LAN (Ethernet)** to configure an external sender. Copy individual values, **Copy all details** or **Copy wakeonlan command** for a router, app or another computer. Remote cannot send UDP Magic Packets directly. Check the saved time for each PC when offline. A change to the wired network can invalidate the saved IP address, prefix or broadcast. UDP port 9 is a common choice.

In Manager, check the wired profile, BC preference and driver separately. System default leaves policy to NetworkManager. Linux may restrict reading the driver with ethtool. An unknown value does not mean wake is disabled. Choose **Check driver** and authorize the read to verify without changing the network. A last verified value can be stale. Use Enable or Disable only to change policy. Restore Previous Setting returns a managed profile to its prior setting. Even a verified driver setting cannot prove physical wake from a particular power state.

Wake depends on BIOS or UEFI, the wired adapter, the PC's power state and your network. To wake from another network, an online router or device at home must send the packet on the LAN. Tailscale on the powered-off PC cannot receive it.

## Operation Log

The KDE Manager shows one **Operation log** above the current page. Select **×** to hide it while a job runs or after it finishes. The job continues and a later operation can open the same panel again.

## Uninstall

Use **System Management → Install & Updates → Cleanup & Restore → Uninstall Manager** to remove installed components and keep settings, certificates, pairings and copied custom actions. Use **Complete Cleanup** to also remove saved user data and certificates, restore confirmed Manager DNS changes when possible, and optionally remove tracked external dependencies. Review the preview before confirming. Tailscale accounts and unrelated Serve routes, reused Sunshine installations and original external action scripts are kept. Untracked DNS records and DuckDNS subdomains are kept. [Installation and updates](installation_and_updates.md)

When editing an external integration, review the checked actions before saving. Rotation replaces the credential, so update the external app. Revoke removes access. Disable all integrations pauses access globally.
