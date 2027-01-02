# Verification and packaging

Use [Contributing](../CONTRIBUTING.md) and the [CI matrix](../.github/workflows/ci.yml) for commands, dependencies, fixtures and display size. Run as a non-root user with temporary HOME and private XDG paths. Isolate service, dependency and graphics probes. Rebuild Remote before WebKit. Include webkit_streaming_quick.py and migration from the preceding package. Test hardware and live network behavior separately on authorized systems.

On a host with Gamescope and Xwayland run `python3 -B tests/gamescope_text_smoke.py it us gb fr de es ru gr us:intl us:dvorak`. For hold changes run tools/sync_hold_policy.py. Use tests/virtual_pad_smoke.py with a packaged PYZ only on an isolated uinput host.

Use sources/release.json for all versions and update changelog.md. Build twice in independent temporary directories and compare bytes. Normal local experimental output uses:

```bash
python3 build_release.py --experimental --pyz-dir /var/home/Mugo/Projects/ --zip-dir /var/home/Mugo/Projects/
```

Use fixed_entry for archive members. Verify CRC, the single top-level PYZ in the ZIP, allowlisted docs and profiles, Decky version, Remote identity and service worker integrity. Exclude developer tools and notes. Validate new requirements against the embedded version. Preserve desktop-*.js entries required by installed inspectors. Check installed_versions with both launchers and test upgrade with staged modules.

Keep ZIP and PYZ staging in the chosen format. GitHub updates require matching channel, version and asset digest. Show provenance for local files. Keep CI checkout ownership exceptions command-local and workspace-specific. Publish only verified workflow artifacts. Do not add signing keys.

For 1.6.7-experimental.1 test migration from 1.6.7-experimental, pending licenses, restart with queued installs and updates, verified game exit, disabled mouse rediscovery and streaming editor placement. For 1.6.7-experimental check migration from 1.6.6-experimental and Steam reconnection with both panels closed. Keep tests free of real power and installation actions on the host. For 1.6.5-experimental the unnumbered revision sorts before .1. Earlier desktop updaters require a direct package download. Check 1.6.6-experimental WebKit migration from 1.6.5-experimental.7 and check compact Else and retry controls in both hosts. For older migrations check 1.6.4-experimental.4 and 1.5.0. Hardware acceptance remains pending for Bluetooth playback across Desktop login, streaming audio and game termination.

For 1.6.7-experimental.2 verify migration from .1, both action routes with a disposable child, inactive views with Steam alerts, shared preset editing and the blocked power preset. Distinguish WebKitGTK simulations from physical iOS and Steam acceptance.

For 1.6.7-experimental.3 exercise the shared history geometry and disclosure refresh tests, both Manager themes and the tablet and phone WebKit fixtures. Verify the .2 to .3 update on the same origin. Check keyboard focus, touch targets, safe areas and long audio options on physical Apple devices separately.

Run `python3 -B remote/tests/release_bootstrap.py PATH_TO_PYZ` under WebKitGTK with Node available before accepting any package. Repeat with the installed remote-app directory. Require successful module linking, matching build IDs and a rendered Dashboard without script errors or unhandled rejections. Check upgrades from both mic-test builds and all four antigravity builds, including recovery from the broken third build.
