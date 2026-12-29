# 1.6.1 Experimental acceptance

## 1.6.2-experimental.1 follow-up

- Upgrade the paired 1.6.1-experimental.2 profile. Test Dark during Mini Player navigation, pending starts, both mode changes and a delayed stop. Check the original IndexedDB preference after failed resume for all three themes.
- Confirm the owner stays dark while waiting and during remote restoration. A restore-only client keeps its own theme. Verify both with real devices and repeat the Apple checks below.

## Earlier 1.6.1 builds

- For .6 check the .5 → .6 paired upgrade. Time both directions from the orientation signal to the resize request and from there to decoded playback. Check viewport-only changes, cancellation, consecutive turns, fixed modes, keyboard, overlays and both session switches.
- Use two streaming grants and one restricted device. Compare the remaining host lease, reject direct non-owner resume and unauthorized restore, and test competing restore, resume, expiry, failed recovery and subsequent start. Never expose the owner viewer identifiers to other devices.
- Verify installed iPhone and iPad separately across Light, Dark and System Default. Start in both orientations, rotate, repeat Mini Player expansion, return from background, reconnect and exit. Check status icons, top inset, logs and notifications. WebKitGTK cannot establish native bar colors.

- For .5 run the paired quick test, both WebKit hosts, reopen and packaged .4 → .5 rotation. Check distinct shortcuts, dark logs, cancellation, slow readiness, retry and display recovery. Keep the two-minute deadline through startup retries.
- Repeat real Desktop → Game → Desktop switches with saved quality and a virtual display. Check Sunshine, bridge shutdown and restoration after the return. Test installed iOS with Light, Dark and System Default from portrait and landscape, rotation, keyboard, overlays, foreground, reconnect and exit.

- Keep the capture orientation independent of keyboard space. Resolve Keep from live outputs, preserve restoration ownership and skip unavailable legacy mirror VRR without rewriting saved data. Quick starts and mode changes use the same validated start form.
- For .4 run remote/tests/webkit_streaming_quick.py, packaged rotation from .3, both WebKit hosts, the reopen fixture and the live layout rollback tests. Check explicit mode changes, duplicate taps, fixed rotation, both searches, Reset View and the three file controls.
- Verify Steam artwork, real file selection and suspension, iOS Home Screen status bar, Android orientation lock, Sunshine session changes and mirrored monitor recovery on hardware. Keep controller investigation read-only.

- Verify the Dashboard monitor with Steam tracking, Proton, missing environment, a launcher cgroup and its exit. Keep game automation independent of launcher apps and playback in Media Controls.
- Exercise four configurable actions, repeated keyboard holds, Quick Menu with a held button, pad teardown and packaged rotation with the previous paired profile.
- Check authenticated background grace and foreground renewal. Reopen a discarded client on the same peer, check the remaining lease, resume once and verify expiry and explicit restoration separately. Reject changed peers and stale generations.
- Run Remote WebKit with BC_STREAM_IDLE_TEST=1 and BC_STREAM_REOPEN_TEST=1 separately. Check Actions search, favorite toggles and File Transfer from Quick Controls. Verify the iOS status bar in both themes and orientations.
- Check timer reads against PC state, including shutdown, reentry and cancellation. Check scoped information reports and ordinary action notifications.
- Check repeated multi-touch input and one-finger scrolling, header Search, narrow guide tables, both themes, Navigation Menu typography and device icons. Verify the five manifest URLs and PNG sizes.
- Physical checks remain for iOS Home Screen focus, zoom, suspension, recovery, controller identity under Steam, KDE launches, real power scheduling, Android launcher updates and mobile touch input.
- Publish through the tag workflow only. Verify both public assets, their digests and detection from the previous Experimental package.
