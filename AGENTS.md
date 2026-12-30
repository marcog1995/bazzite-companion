# Bazzite Companion development

Read the [branch workflow](.agents/rules/bcm-experimental.md), [verification rules](.agents/verification.md) and each relevant row below before editing code, tests or guides. Update affected instructions and tests with contract changes. Keep coordination material on collaboration branches and outside releases.

| Scope | Required file |
| --- | --- |
| Listeners, pairing, TLS, DNS, ACME, integrations, push, PWA updates and offline sync | [remote](.agents/remote.md) |
| Streaming, display transactions, capture, recovery, geometry, floating controls and clipboard | [streaming](.agents/streaming.md) |
| Remote Input, Gamescope, keyboards, gamepads, controller wake, audio and hardware acceptance | [devices](.agents/devices.md) |
| Manager and Remote UI, permissions, navigation, guides, status, settings and media | [interfaces](.agents/interfaces.md) |
| Components, Ethernet wake, installation, Decky, cleanup, service state and File Transfer | [installation](.agents/installation.md) |
| Desktop integration, tray, Steam, apps, actions and automation | [desktop](.agents/desktop.md) |
| Quick Panel, themes, PiP, displays, CEC, shortcuts and device parity | [parity](.agents/parity.md) |
| Verification checklist and package compatibility | [verification](.agents/verification.md) |

## Module map

Use Python's standard library and existing Linux tools. Keep repository text and UI in English. Use Manager for the PC app and Remote for the web app. Preserve desktop, package, Decky, PWA and protocol identities.

- Follow the import order from bcm_paths and components through feature modules, manager_core, config_transaction, Manager features, manager_routes, manager_http and finally manager. Never import manager or hide a cycle with a local import. Register handlers in the route tables.
- Keep sources/manager.py an entry point. In manager_* modules, window owns native shells, state owns Dashboard, components/install/jobs/updates handle maintenance and actions/catalog own command execution. Use the named feature modules for profiles, references, devices, files, Remote, preferences and diagnostics.
- Register shipped modules in canonical_pyz_paths.json and the appropriate MANAGER_MODULES, WAKE_MODULES or BACKEND_HELPERS collection in components.py. Verify the installed backend and staged updater.
- Edit sources/ui/index.html and its pages, styles and ordered classic scripts. ui_build.assemble creates ui.html only for delivery. Use navigation.js for pages, tabs and contextual guides. Share companion.js and display-layout.js across hosts.
- Include remote/src/{app,ui,styles} fragments exactly once from their public entry. remote/build.py assembles before versioning and hashing. Use source_text for source checks and site_files for browser fixtures.

## Data boundaries

Keep private state atomic, use structured subprocess arguments and log only error types and code locations via bcm_log.record. Exclude credentials, invitations, addresses, photos, clipboard data and typed text from diagnostics and portable backups. Pass only the one-time browser_url code to external browsers. Verify ownership before modifying host resources. Keep recovery journals until verified restoration. Test in an isolated HOME with private XDG paths and patch module-level paths too.
