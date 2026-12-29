# Verification and package compatibility

Rebuild Remote before both WebKit hosts. Include paired PWA activation and rotation from the previous package, a fresh and partial install, controller and keyboard holds, authenticated File Transfer without Clipboard, rollback and both removal modes. Check offline guides, startup and channel switching, retained drafts and viewer teardown. Record physical tests separately in [hardware acceptance](hardware.md).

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
python3 build_release.py --experimental --pyz-dir /var/home/Mugo/Projects/ --zip-dir /var/home/Mugo/Projects/
# On an isolated Linux test PC with uinput, after packaging
python3 -B tests/virtual_pad_smoke.py /var/home/Mugo/Projects/bazzite-companion-$(python3 -c 'import build_release; print(build_release.current_version())').pyz
```

Run CI desktop tests as a non-root account with a private runtime directory. Isolate simulated dependency and graphics device probes from the build host. With a headless graphical environment, run each WebKitGTK suite using `env -u WAYLAND_DISPLAY GDK_BACKEND=x11 xvfb-run -a`. Rebuild the PWA after changes to its sources or bundled guide. Bump Manager, Decky and PWA together with the version in `sources/release.json`. Use `--stable` or `--experimental` to select a local build channel. Both branches use the same release metadata format. Validate the ZIP and PYZ, exclude collaboration files, and compare the public trees before publishing main. Check that the Decky package and linked installer version exactly match the Manager. Update the linked Game Mode, controller wake and Remote guides whenever their behavior or acceptance changes.

Use isolated accounts or test systems for service installation, display changes, external DNS and certificates. Set private XDG configuration, data, state, cache and runtime directories for nested compositor tests. A fixture verifies only the behavior it exercises. Record physical devices, browser versions, graphical sessions and network modes tested in `PLAN.md`. Describe omissions and open work in both the plan and the relevant product guide.

Keep maintainer-only helper scripts under `tools/` and out of the PYZ and release ZIP. The ZIP contains exactly one Manager PYZ at its top level and uses explicit documentation and profile lists. Keep the sources and the static Remote allowlist in sync. The build verifies both archives and the installed PWA identity and preserves previous version outputs. Leave other releases, third-party packages and historical attribution under their respective owners.
