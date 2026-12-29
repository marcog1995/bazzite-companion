# Listeners, pairing, TLS, DNS, ACME, integrations, push, PWA updates and offline sync

### 1.6.0-experimental.1

Remote may use noninteractive BlueZ and permitted hub preferences only. Require Configuration, check the fresh device and operation before writes, and read back effective permissions. Present privileged changes in Manager.

### 1.5.3-experimental.33

Only a completed full channel switch can authorize an older cross-channel shell through the private backend receipt. Check the source, destination and worker integrity. Preserve the same-channel version floor, pairing and browser storage.


### 1.5.3-experimental.30 · Shared launcher and controls

Use the existing catalog stamp and automatic foreground sync for active automation hosts. Keep app mutations online and independent from offline shortcut drafts. Refresh display status on entry with the existing permission checks.

### 1.5.3-experimental.29 · Remote and streaming

Normalize microphone pins on read through quickAccess, including imported preferences. Preserve other pins, permissions and the original pairing. The combined input and output picker uses the existing scoped selection API.

### 1.5.3-experimental.27 · PWA video presentation

Verify package upgrades using the previous and current PYZ in the same paired PWA profile. Include Apple standalone playback and the browser PiP path in streaming checks.

### 1.5.3-experimental.25 · Interface acceptance

Keep transient disclosure keys scoped to the current page and PC. Keep unrelated dirty forms through same-page redraws. Show local and synchronized save outcomes separately.

### 1.5.3-experimental.24 · Streaming Settings

Join the current PC sync before sending a Streaming Settings save. Confirm matching profile ID and content in the accepted PC snapshot before live application. Preserve unrelated pending edits when automatic sending is off. Leave the editor retryable after sync failure. Revalidate the saved snapshot at the live endpoint. Never send a temporary entry as a saved ID.

### 1.5.3-experimental.20 · Streaming Profiles

Sync streamingProfiles as a sibling collection keyed by persistent random ID. Preserve it when a legacy write omits it. The streaming-layout setting is local to the paired PC in this browser. Never synchronize its physicalMode or selected profile ID. A missing profile blocks Custom Layout until the user chooses again.

2. **Independent Remote listeners.** The configuration stores HTTP, HTTPS and Tailscale under `connections` in `remote-settings.json`. One user service runs the shared application, configuration watcher, security limits and viewing lease. Reconcile only the listener that changed. Local HTTP binds to the trusted LAN, Local HTTPS serves its configured certificate and Tailscale Serve proxies to loopback. Tailscale uses Serve with its proxy bound to loopback. Authorize requests against their listener's current configuration. Check the installed backend release before writing the independent connection map from a portable Manager. Keep configuration health checks separate from desired enablement.

4. **Tailscale and DNS.** Verify tailnet status and local bind ownership. Use the official foreground Serve consent flow for missing HTTPS capability and keep consent URLs out of job logs. Treat listen failures as recoverable while the selected address is unavailable. Leave unrelated Serve configurations and tailnet settings under their respective owners. Reconfigure Tailscale explicitly confirms whole-device logout, removes the matching Bazzite Companion route, leaves both local listeners intact and starts official sign-in again. Keep the Tailnet WebRTC candidates scoped to the authorized peer and the PC's Tailnet address. Verify the served application over trusted TLS before reporting success. Avoid Funnel, router changes, UPnP and public listeners. DNS providers receive an explicitly selected local IPv4 and a least-privilege token; prefer single-token providers, pass credentials only through private files, and keep record writes bounded and ownership-safe. Diagnose resolver mismatches with no credential forwarding.

10. **ACME and Decky preferences.** Run the DNS worker from either the Manager PYZ or the installed backend directory and keep credentials on standard input. Bound DNS publication, local resolution, network calls, propagation, ACME authorization, issuance and the entire Lego process. Use a separate process group per request and release the installation lock on completion or failure. Log only safe phase names, outcomes and retry times. Preserve usable certificates, check for locally saved issuance before making another order, use Lego 5 Run with existing renewal state, and honor Let’s Encrypt Retry-After. If the CLI cannot resume a server-side order, enforce the interruption cooldown and wait for an explicit setup retry. Use isolated staging accounts or fixtures for development. Publish ownership before relying on DNS cleanup and compare provider records before restoring them. Decky starts its mapping pages on Preferred Controller and keeps manual navigation and the shared mappings.

13. **Remote updates.** Keep the manifest ID, start URL, scope and browser storage identity stable. Keep the protected worker at `remote-worker.js` and serve the legacy `sw.js` entry for migration. Version the offline bundle and the executable asset URLs together, including lazy imports. Verify the complete bundle before activation. Reuse startup, foreground, reconnect and same-origin version signals for update checks. Coordinate activation across app windows and defer reload while a window is streaming, restoring displays, editing or saving. Keep API and pairing traffic outside the service worker cache. Delete only superseded Bazzite Companion offline bundles for the same scope. Check both streaming units under the installation lock before updating Remote or repairing any of its modules. Stop maintenance if the check fails. Derive Remote installation from its app or service, never from leftover helper tools alone. Preserve backend ownership of paired-device and invitation files even on rollback. Test consecutive builds on one origin and browser profile, including migration from a previously packaged worker.

26. **Offline consultation and live synchronization.** Share alias fields between the editor and selectable offline view. Sleep Timer search and Favorites open the existing Power controls with Control permission. Reuse the revision check and change feed, coalesce foreground and reconnect events, and keep one visible periodic fallback even while subscribed. The automatic-send preference applies to saved edits. Preserve the validated per-PC configuration across connection failures. Keep live recovery, Clipboard and transfers outside persistent configuration snapshots. Serve navigation only from the installed validated shell. Retain at most one predecessor for exact versioned asset requests from existing windows. Repair the active shell with integrity checks and preserve the activated release floor. Use exact versioned URLs for executable assets and preserve the application identity during updates.

Use the Linux route event socket for Local HTTP and managed Local HTTPS DNS refresh, serialize background LAN DNS updates against overlap, and retain bounded discovery fallbacks. Release the socket when neither listener needs it. Use wall-clock checks and bounded failure retries for automatic Local HTTPS certificate renewal across suspend, persist only safe renewal status, and surface it in Manager and Remote Host status. Isolate Remote pairing and authentication rate limits per peer with a wider global cap, include failed Remote Input WebSocket handshakes, and serve immutable cache headers only on exact versioned static assets. Revalidate authorization when a long poll returns and when a stream enters its lease lock. Wait for in-flight stream replacements before sending Stop or applying a PWA update. Keep full Manager Configuration Backup portable and transactional in `config_backup.py` (required from release 1.2.3 while keeping 1.2.2 launchers valid during maintenance), strictly excluding paired devices, invitations, TLS keys, DNS tokens, custom scripts and hardware ledgers, and sanitize exported Support Bundles against credentials, keys, pairing links and home paths. The keyboard service reads bounded regular configuration files owned by its desktop user and reaps completed shortcut processes in its existing loop.

## Secure Remote tools

Keep the five manifest shortcuts in scope and retain launch intent until pairing and connection resolve. Preserve the app identity and use the existing page permission checks. Reuse the Remote change cursor for notifications. Store subscriptions with the HTTPS pairing and protect the installation signing key. Allow only approved public push services with encrypted records. Request PyCA through conditional Remote repair. Keep notification clicks navigation-only. Share the integration wizard and grant store across Manager and HTTPS Remote. Require explicit delegated management, hash dedicated credentials and remove owned grants on permission withdrawal. Restrict execution to the live registry and recheck feature and device authorization. Never export secrets or cache API traffic.

Start Lego installation only on an explicit automatic Local HTTPS setup request. Keep the form hidden until the supported executable is available and restore the pending setup route after reboot. Save only non-secret DNS and network fields, clear drafts on cancellation or completion, and recheck support before provisioning. Keep manual certificates independent of Lego. Use authenticated POST action URLs and clearly separate the Authorization header key and copied Bearer value.

For existing devices recheck the stored realm before granting a new sensitive scope. Local HTTP requires explicit confirmation. Derive DNS credential redactions from remote_acme.PROVIDERS. Validate the response snapshot before completing a synchronization transaction.
