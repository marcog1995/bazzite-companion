# Shortcuts

Open **Shortcuts** in Manager to assign actions to controller buttons or keyboard combinations. To rename a device or change its wake permissions, open [Devices & Wake](devices.md).

Search **Controller Mappings** or **Keyboard** and filter by enabled state. Saving includes rows hidden by filters.

Use the integrated search field directly above each action selector to filter grouped actions by readable name, category or technical alias. Filtering never changes the current selection or selects the first result automatically. **Switch to Desktop Mode** keeps the existing `PlasmaDesktop` binding and any assigned alias. To reuse an action with parameters, configure and save a routine first.

## Controller mappings

1. Install **Controller Input** under **System Management → Install & Updates → Input Methods**.
2. Open **Shortcuts → Controller Mappings** and select the controller in **Controller (used for editing mappings)**. **Preferred Controller** only chooses the default controller used in Decky and quick selection.
3. Add or expand a mapping. Select an **Action** and two or three buttons, then set the hold time and cooldown. A new shortcut uses the action's name until you edit it.
4. To copy equivalent shortcuts to the other controller profiles, enable **Synchronize mappings across controllers**. Select **Save controller mappings**.

A three-button combination may include a two-button shortcut. A yellow overlap warning is informational: the longer combination takes priority if its third button is pressed in time. Exact duplicate combinations are not allowed.

Use **Open dry-run reader** to check buttons without running actions. Open **Shortcuts → Reference & PDF** for a printable copy. Use **Export all controllers** to back up all four controller profiles as JSON.

In Game Mode, use **Decky → View Mappings** to consult shortcuts or **Open Mapping Editor** to edit them, if the plugin is installed. A shortcut whose feature is not installed stays saved but cannot run.

## Keyboard shortcuts

Avoid **Ctrl + Alt + F1–F12**. Linux can switch to another virtual terminal (TTY) before Manager receives the keys, leaving the desktop inaccessible. Manager warns beside **Keybind** and still allows saving. Depending on system settings, **Ctrl + Alt** with **Esc**, **Backspace** or **Delete** can force a window to close, end the graphical session or open logout controls. Avoid these combinations while recording.

Install **Keyboard Shortcuts** and the feature you want to control. For commands that require an alias, see [Aliases & SSH](action_aliases.md). Open **Shortcuts → Keyboard** to see names, actions, key combinations and enabled states. Expand a row to edit it, choose a letter or F1–F12 with two or three of Ctrl, Alt and Shift, or select **Record Shortcut** and press the combination directly. Press Escape to cancel recording. Recording rejects combinations with fewer than two modifiers or a duplicate assignment, and while recording or editing it does not activate registered actions. Enable the shortcut and select **Save keyboard shortcuts**. The listener reloads saved changes automatically. It runs as your user with access to the input devices, never as root. Check overlap warnings against KDE global shortcuts if another application also responds.

Hold the main key with the exact modifiers for **Hold Time** (100–15000 ms, subject to the action minimum). Release early to cancel. Cooldown limits repeated launches separately. The nine defaults leave Ctrl+C and Ctrl+V to your applications. If keyboard settings disappear, the listener keeps its last valid settings until restart. Restore defaults explicitly to replace missing settings.

Use **Export keyboard** to back up your shortcuts before restoring defaults.

## Shortcut reference

Open **Shortcuts → Reference & PDF**. The **PDF Export Sections** checkboxes select any combination of installed control methods for **Download selected PDF**, independently from the **Saved Mappings Preview** selector below. The preview shows one section at a time at full width. SSH Commands previews are grouped by category with copy buttons for saved aliases and registered commands.

Saved applications appear as **Apps: application name**. Renaming one in App Launcher preserves the shortcut. Removing the saved app also removes its direct shortcut assignments.
