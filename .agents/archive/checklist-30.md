# Experimental 30 acceptance

V = implemented and verified within the named test environment. M = implemented, manual verification pending. N = incomplete. See PLAN.md for commands, evidence and artifacts.

## 1. App Launcher
- V Shared Saved and All Applications lists, All/Games/Apps and combined search in both, game/application classification, compact Play, star, rename and removal, Running only for detected processes. Both hosts run tests/ui_interactions.js.
- V Bounded results, separate header and controls, all nine Quick Panel choices at 380 × 540 and the Remote viewport matrix. Rejected launch allows retry. Quick pickers stay launch-only.
- M Check phone keyboards, extreme safe areas, long names and actual Steam and desktop launches during physical and virtual capture. Automated capture and recovery checks use mocks.

## 2. Shared data
- V Trace the PC store, legacy IDs, owner filters, register/list/run/remove, catalog stamp, local watcher and stale view. Test add, rename and delete from each side, stale editor and deleted ID rejection, duplicate handling, binding continuity and the same open picker refreshing without restart.
- V Other shared actions and shortcuts use the existing registry and sync protocol. Keep offline drafts separate. App changes require an online PC. Test the existing offline and paired PWA upgrade scenarios.
- M Two physical clients, missed notifications during disconnect, simultaneous edits and Quick Panel refresh against an installed service. Confirm the deleted app stays absent after reconnect.

## 3. Action availability
- V Shared app choices for routines, schedules and profiles, including a simulated Portal 2. Full labels in place of generated aliases. Preserve saved IDs, signatures, assignments and reviewed permissions. Test registry updates, custom actions and system choices. Keep nested routines out of routines and non-audio commands out of the stream-start trigger.
- M Verify the live Decky selector and controller navigation. Check generated actions via Favorites, Actions and Quick Access categories. Quick Access retains the permission-filtered tool and category model.

## 4–6. Editors and player
- V Use the live pad renderer, QAM availability and coordinate space with folding tools. WebKit compares streaming key rectangles with the editor and changes Appearance. Check storage and existing orientation preferences.
- V Shared Function Bar command buttons, text-only keys, F1–12 fit, compact settings, sizing and orientation. Check save and cancellation.
- V Tucked Mini Player drag, edge clamping and tap suppression, restore, expand and same-lease playback in packaged WebKit.
- M Check physical rotation, touch targets, system keyboard occlusion, safe areas, saved layouts and real controller input on iOS, iPadOS and Android.

## 7. Opening states
- V Review dedicated panels. Open Game Mode Display and HDMI-CEC, populated named categories and diagnostic warnings or failures on entry. Keep Uncategorized, empty groups, passed checks, hardware diagnostics, service management and advanced wake settings closed. Preserve explicit choices on refresh. Test Manager at narrow and wide sizes.
- M Confirm device discovery on the target hardware and actual HDMI-CEC adapter behavior.

## 8. Moonlight
- V Trace the installed v3.0.2 stream.js debug event and mirrored connection text. Hide routine progress in the same-origin presentation, preserve the original Show Logs output, warnings and terminal error observer. Exercise progress, visible details and final failure in WebKit. Document temporary log lifetime.
- M Inspect the upstream dialog during a real connection, including transient network warnings, light and dark styling, safe areas and device rotation.

## 9. Symbols
- V Separate automation, View Controls, Move View, display selection, menu, actions and casting paths. Use gamepad and application symbols in launchers and selectors. Verify unique paths, button fit and supported host builds.
- M Inspect small-size readability and contrast in each theme and live Decky.

## 10. Cleanup
- V Global legacy wake-name scan, bug report and issue template, Manager native dialog scan, shared themed questions and cancellation, and all three Remote display requests on entry. Keep horizontal Apps & Automation tab navigation and scrolling.

## 11–12. Acceptance and local packaging
- V Isolated regression matrix, guides, changelog, coordination, local experimental manifest, Remote build and reproducible PYZ and ZIP outside Git. No push, publication, installation or issue mutation.
- M Real hardware, controller navigation, live PipeWire, uinput on an isolated PC and actual streaming as detailed above.
