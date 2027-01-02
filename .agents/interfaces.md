# Manager and Remote UI, permissions, navigation, guides, status, settings and media

Keep Search focus, the favorite-actions ID, non-editable initial dialog focus and recording warnings. Preserve native select pointer guards and session action IDs during Quick Panel refresh. Share action symbols, launcher pickers and confirmation dialogs through companion.js.

## Mandatory acceptance for new and existing components

1. Define an entry default in Manager navigation or Remote routing. Reset tabs, temporary menus and nested disclosures on real departure. Honor explicit search, Quick Access, setup and deep links. Displays starts on Standard and standalone Streaming Settings on Display.

2. Use native summary or aria-expanded controls. For asynchronous panels call bcmCompanion.reveal on the mounted content after user activation. Reveal the start of oversized content in its scroll owner, respecting sticky bars, safe areas and reduced motion.

3. Await the operation and update data before Manager completed, Remote completionNotice or shared bcmCompanion.result. Close only related editors and panels and show the result at the top. Distinguish local writes from PC confirmation.

4. Keep drafts on failure or timeout, reveal an inline error inside blocking dialogs and re-enable retry. Preserve unrelated work and confirm destructive exits.

5. Use bcmCompanion.showDialog and a heading for initial focus. Only the explicit Remote header Search gesture focuses an editable field on open. Keep other dialogs and refreshes free of text autofocus. Keep keyboard, touch and controller navigation available.

6. Restore disclosures by stable keys on same-page updates. Polling, synchronization, resize and rotation must preserve edits, navigation and scroll. Never reveal on render or on a generic toggle.

7. Persist settings and applied profile identity independently of transient UI. Keep streaming and standalone settings separate. Only explicit commands can apply layouts or restart capture.

8. Reuse shared styles and display-layout.js. Stack narrow headings, align controls, preserve aspect ratio, collapse read-only previews and reserve interaction hints for editable layouts. Check narrow, landscape, tablet and desktop views in WebKit.

## Navigation and live state

Keep unavailable Manager pages visible with .locked and link to Install & Updates. Preserve internal controller IDs and deep links. Use Devices & Wake for hardware and Shortcuts for mappings and references. Keep guide groups, navigation, release paths and installed documentation aligned. Build guides.json from the public allowlist. Check relative links, anchors and independently scrollable wide tables on narrow screens.

Use shared headers, tabs, keycaps, search, badges, cards, empty states and confirmations. Keep a single dismissible operation log, clear closed pairing previews and filter sensitive output. Use notify with false for success, true for failure and 'notice' for incomplete work. Keep a single dismissible Remote notice in the active context. Keep diagnostics and full host checks on demand.

Use one permission-filtered registry for Remote navigation and Quick Access, independent of stored preferences. Keep unavailable pins for later. On return or sync, patch Dashboard in place. Keep polling demand-driven and separate service status, activation, installation and live device evidence. Reuse shared change watchers. Preserve device classification and selection during refresh.

Use tests/ui_interactions.js and both host suites for shared controls. Exercise all registered pages, narrow and wide card geometry, themes, pointer, keyboard and controller traversal.

**Media Controls.** Keep MPRIS discovery and control in `remote_media.py`, installed with the shared backend. Use a single demand-driven session bus monitor per Remote application. Only Dashboard subscribers with PC actions permission and enabled System Audio receive live media via the change feed. Keep metadata out of configuration, caches and logs. Revalidate the unique D-Bus owner, track and capabilities before commands. Normalize volume at the player boundary and preserve amplification. In Media Controls offer system volume only for players without reliable writable volume. Share one system control, audio-control commands, change feed and output subscription with the optional full-width Quick Access item and expanded Actions audio group. Volume-only requests must skip player scans and metadata. Preserve the native player selector during updates and never refocus it after a choice. Never redirect an application command to system volume. Never open artwork files or fetch arbitrary URLs. Migrate device-local panel order and visibility together.

Keep the optional Remote configuration wizard separate from the installation wizard. Reuse the mounted connection, Sunshine service and pairing controls and the existing installer and activation APIs. Store only connection choice, optional-step choices and reminder preferences in the private Manager setup record. Derive step readiness, reboot impact and Dashboard reminders from live configuration, paired-device realms and relevant deployment dependencies. Keep pairing previews transient, preserve manual settings and paired devices, and allow independent steps to continue during a pending reboot. Verify guided setup and the original manual entry points with the Manager WebKit fixtures. Keep summary titles and intrinsic-width status badges aligned in their own rows, with full-width wrapping details beneath each title. Check every status at narrow and zoomed window sizes in light and dark themes.

Use canonicalSnapshot and syncDirtyFlag for persistent editors. Compare saved IDs and ordered steps independently of search, disclosures and asynchronously loaded labels. Enhance Steam filters and the per-game install destination with the shared combobox. Always confirm installation. Use 2:3 local capsules and keep Dashboard artwork independent. Keep REMOTE_NAV_GROUPS separators between visible groups only.

Keep Sequence Preview in companion.js. Project the permitted catalog and editor draft locally without invoking validate or save. Keep Check sequence separate. Test both hosts with disabled entries, unsaved branches and nested routine disclosures. Edit the shared Sequence settings and Preview section in automation.md. Remote expands its Markdown link when building the offline guide.

Retain the Remote game key for Steam Status order and visibility. Keep download controls inside the panel and respect control and steam-view independently. Manager stores showSteam and showStatus separately from metrics.

Use shared compact, content-width pills for internal section navigation. Keep one left-aligned row with horizontal overflow and reveal the active item without moving the page. Keep commands rectangular or square with rounded corners. Leave value controls and primary navigation independent. Use a moderate modal backdrop and lighter nested confirmation, without transforms on fixed menu ancestors. Focus a non-editable heading and keep themed keyboard focus visible without persistent touch rings. Preserve mounted Dashboard controls and mark uncertain samples unavailable.

Use the shared disclosure rules in remote/public/styles.css for full-width native summaries. Keep the menu and pointer-settings triggers independent. Use the compact variant for nested details, keep the heading aligned with its contents and reserve no rows for closed history. Keep launcher history outside the name column. Test with long traces, a sibling without history and a refresh while open. Use muted text for transport and technical metadata, semantic colors for results, and intrinsic tracks for independent cards. Keep Profile Audio Output open on entry and preserve the user's choice on refresh and completion. Limit guide prose width without constraining tables.

Measure shared compact controls and accessible names in both hosts. Check the launcher toolbar, integration editor, long automation names, disclosures and the 320px active microphone header in WebKit.
