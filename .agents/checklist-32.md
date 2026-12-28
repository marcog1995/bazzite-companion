# Experimental 32 local acceptance

## Automated coverage

- Shared BC vectors and device refresh, saved and complete launcher results, fallback symbols and a decoded local PNG in both WebKit hosts.
- Manager and Quick Panel at 380 × 540 with nine choices. Run Actions covers Suspend, Shut down and cancellation. The existing timer service remains authoritative.
- Remote layout matrix, quick item ordering, action categories, editor state, session and input teardown. The existing standalone exit delay is 2000 ms. The update fixture checks the requested delay and cancellation events.
- Saved application changes in both directions, favorites and action IDs, restricted launchers, desktop and Steam icon lookup. Startup preference combinations, channel cache and minimized login notification use mocks.
- Recheck the rendered manual for unresolved Markdown links and bad anchors. Compare both archive builds and the nested launcher. See PLAN.md for results.

## Manual follow-up

- Confirm KDE startup to tray, notification delivery, light and dark native menus and Steam/Flatpak artwork on the target installation. Unsupported local artwork uses BC symbols.
- Exercise simultaneous edits from two paired physical devices, display and audio hotplug, a real sleep countdown and cancellation on a disposable test session.
- Check phone and tablet touch targets, safe insets and controller navigation in both orientations. Validate live PipeWire and packaged input on isolated hardware. Streaming acceptance here uses simulated video only.
