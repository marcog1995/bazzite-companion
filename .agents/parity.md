# Cross-client controls

Use companion.js for icons, action groups, search, launch-only pickers, dialogs and shared device fields. Keep action IDs and Quick Panel keys select-audio and select-display. Normalize microphone pins to audio-output in quickAccess on read, preserving order and removing duplicates. manager_displays resolves fresh device keys before applying changes. Keep audio input in Select Audio and controller audio in Devices & Wake.

Persist Quick Panel order and visibility in quick-panel.json through manager_preferences. Hide unavailable panels, reuse Dashboard status rows and live routes, avoid full Manager polling in mini mode. Use quickControlDialog for tools and independent links for pages. Escape closes the active dialog first. Check all twelve choices and multiline favorites at 380 × 540. Follow portal and KDE theme changes in GTK4 and popup windows while preserving explicit overrides.

Keep Game Mode Display and HDMI-CEC distinct. Use bcm_paths.managed_game_output for single-connector and wildcard overrides, preserve unmanaged content and test Automatic. Share bounded CEC discovery, invalidate on adapter changes and command errors and gate each command by support. Preserve native and discrete GPU modes and dynamic physical addresses.

Share display-layout.js for Standard and Streaming profiles. Keep unrounded positions, scale, rotation, mirror and VRR across validation, sync and application. Use one snapshot for the preview and editor. Preserve physical and virtual primary choices. Only Standard layouts feed direct application, automation and Quick Panel.

Keep the streaming iframe mounted outside #view, release page locks on minimize and block virtual resize in Mini Player or PiP. Hide and expand retain the lease. Use the top-level mirror only while needed. Test native denial, replacement, expansion, teardown and Apple standalone fallback.

In Manager Standard profiles, New Profile defaults to a fresh KDE capture and also offers manual setup. Capture Current Layout requires a named confirmation and replaces only the selected outputs, even at the profile limit. Preserve the profile key, metadata, audio and references. Keep drafts local until Save Profiles. Discard Changes restores the baseline. Apply This Layout previews and applies only the confirmed selection, including unsaved edits, through the validated stdin path. Preserve the baseline and all drafts. Discard never changes the active displays.

Remote Standard profiles use the same draft rules per editor. Capture from a fresh online inventory and allow manual creation offline. Replace only the named editor’s outputs. Keep unsaved work outside the sync document until Save profile. Apply a confirmed draft through the Manager stdin path with both control and configuration scopes. Keep the saved snapshot check for synchronized profiles and Dashboard.

Standard profile planning and CLI fallback ignore absent disabled outputs without editing the saved profile. Missing enabled outputs still block application.
