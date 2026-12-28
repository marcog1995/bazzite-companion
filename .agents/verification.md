# Verification checklist and package compatibility

### 1.6.1-experimental.1

Use the [focused checklist](checklist-161.md). Rebuild Remote before running the offline WebKit suite. Distinguish mobile emulation from physical device acceptance.

### 1.6.0-experimental.1

Use [the 1.6 checklist](checklist-160.md). Verify both workflow assets against their GitHub digests. Test discovery on the previous published Experimental version.

### 1.5.3-experimental.33 · Release channels and UI refinements

Run the isolated launcher round trip, startup server test, paired Wake request and both WebKit hosts. See [checklist-33](checklist-33.md).

### 1.5.3-experimental.32 · Interface consistency

Run the shared thumbnail, refresh and action identity scenarios in both hosts. Check startup combinations, minimized notification, both timer actions and the standalone 2000 ms hold. See [checklist-32](checklist-32.md).

### 1.5.3-experimental.30 · Shared launcher and controls

Exercise test_shared_apps_both_directions, both WebKit hosts, the update fixture and packaged .29 to .30 rotation. Include the offline and physical device checks in .agents/checklist-30.md.

### 1.5.3-experimental.29 · Remote and streaming

Check the direct and saved launch guards under simulated capture and recovery, legacy pins, clipboard symbols, launch rejection and retry, dashboard volume, profile saves, rotation and Mini Player visibility. Run the packaged .28 to .29 rotation test with working canvas presentation. Use a sufficiently large Xvfb screen for the Manager 3840 × 2160 check. Keep physical acceptance separate.

### 1.5.3-experimental.28 · Move View

Run the JavaScriptCore pan limits and Remote WebKit geometry fixture. Check the bottom field above the keyboard at Fit and 125%, Direct Pointer, retention on exit, recovery after occlusion and Reset View. Repeat on iPhone, iPad and Android with physical and virtual capture in both orientations.

### 1.5.3-experimental.27 · PWA video presentation

Run the JavaScriptCore steady and irregular cadence cases and packaged WebKit rotation test. Require a single full-size Apple PWA video sink, zero idle diagnostics callbacks, working Mini Player and unchanged lease. Compare continuous motion and input latency on physical iPad at 60 FPS and iPhone at 120 FPS, with Statistics off and on. Include static content, rotation, Safe Area, physical and virtual displays.

### 1.5.3-experimental.26 · Devices and guides

Verify the two separate device and shortcut guides in the installed text assets, embedded manual and ZIP. Check contextual links and the device card grid in the Manager WebKit suite.

### 1.5.3-experimental.25 · Interface acceptance

Both WebKit smoke runners execute tests/ui_interactions.js. Require nested and oversized disclosure checks, sticky header clearance, no text autofocus, default reentry, stable refresh, visible confirmed outcomes and retryable errors. Include streaming rotation, PWA upgrade and the six Remote viewport sizes. Record real hardware checks separately.

### 1.5.3-experimental.24 · Streaming Settings

Run webkit_streaming_rotation.py against the previous and current PYZ. Check focus events, collapsed panels, active selection, preview and pencil, temporary editing, sync rejection and retry, request order and replacement counts. Run RemoteTests.test_live_layout_reads_profile_committed_by_sync against isolated real configuration files. Verify physical recovery, mobile keyboard behavior and brief capture realignment separately on hardware.

### 1.5.3-experimental.20 · Streaming Profiles

Exercise tests/test_remote_layout.py, tests/test_remote_streaming.py, the Remote configuration test, JavaScriptCore and both WebKit editors. Verify .19 to .20 cache activation with the previous paired profile. On an authorized hardware setup check Keep Current Layout, Turn Off and Custom Layout, physical and virtual primary, a replaced connector, repeated rotations at fractional scale, crash recovery, pointer mapping, Safe Area and floating controls. Confirm the original physical timings and priorities after teardown.

## 4. Verification Checklist

When adding a required package resource, apply the new requirement from the release that introduced it. The payload inspector must validate each PYZ against its embedded release version so a maintenance build accepts the preceding valid launcher while enforcing the new resources on incoming releases. Verify both the incoming payload and the preceding installed launcher through the maintenance version check.

Run these checks on the integration branch before packaging or proposing a public release:

```bash
ruff check .
python3 remote/build.py
python3 remote/tests/jsc_model.py
npm --prefix remote test
python3 -m unittest discover -s tests -v
python3 remote/tests/webkit_smoke.py
python3 remote/tests/webkit_update_smoke.py
python3 remote/tests/webkit_input_layout.py
python3 remote/tests/webkit_streaming_rotation.py
# On a host with Gamescope and Xwayland, use an isolated headless compositor.
python3 -B tests/gamescope_text_smoke.py it us gb fr de es ru gr us:intl us:dvorak
python3 tests/webkit_manager_smoke.py
python3 tests/webkit_components_management.py
python3 tests/webkit_remote_guided_setup.py
python3 build_release.py --experimental
# On an isolated Linux test PC with uinput, after packaging
python3 -B tests/virtual_pad_smoke.py bazzite-companion-*.pyz
```

Run CI desktop tests as a non-root account with a private runtime directory. Isolate simulated dependency and graphics device probes from the build host. With a headless graphical environment, run each WebKitGTK suite using `env -u WAYLAND_DISPLAY GDK_BACKEND=x11 xvfb-run -a`. Rebuild the PWA after changes to its sources or bundled guide. Bump Manager, Decky and PWA together with the version in `sources/release.json`. Use `--stable` or `--experimental` to select a local build channel. Both branches use the same release metadata format. Validate the ZIP and PYZ, exclude collaboration files, and compare the public trees before publishing main. Check that the Decky package and linked installer version exactly match the Manager. Update the linked Game Mode, controller wake and Remote guides whenever their behavior or acceptance changes.

Use isolated accounts or test systems for service installation, display changes, external DNS and certificates. Set private XDG configuration, data, state, cache and runtime directories for nested compositor tests. A fixture verifies only the behavior it exercises. Record physical devices, browser versions, graphical sessions and network modes tested in `PLAN.md`. Describe omissions and open work in both the plan and the relevant product guide.

Keep maintainer-only helper scripts under `tools/` and out of the PYZ and release ZIP. The ZIP contains exactly one Manager PYZ at its top level and uses explicit documentation and profile lists. Keep the sources and the static Remote allowlist in sync. The build verifies both archives and the installed PWA identity and preserves previous version outputs. Leave other releases, third-party packages and historical attribution under their respective owners.
