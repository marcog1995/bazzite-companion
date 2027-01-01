# Aliases & SSH

Open **Actions → Aliases & SSH** to review and edit automatically assigned short command names for installed actions. Existing aliases and explicit removals are kept. New actions receive unique aliases when registered. Every built-in and custom action category starts collapsed. During the same page visit, background refreshes keep categories you manually expand, and unsaved alias edits stay intact while you switch between the Actions tabs. Leaving the page or returning to the tab later resets all action categories and technical details to collapsed. Names must start with a letter, contain letters, numbers or hyphens, and be unique regardless of capitalization. Use the search field to filter actions by name, category or alias. Searching automatically reveals matching categories and results without overwriting your saved expansion choices, then restores those choices when the search is cleared. Configured aliases carry a **Configured** badge; unconfigured actions show **Not configured**. Select **Save aliases** in the sticky saving bar to apply your changes without scrolling through the catalog.

Each compact action row shows the action name, configuration status, editable alias field, **Copy Alias**, **Copy Command** and expandable **Technical details** with the full command and internal action ID. When an alias has unsaved changes, the row marks it clearly and shows the saved value separately from the pending edit. Use these names in controller and keyboard mappings or run them from SSH. In **Shortcuts** and **Automation** action selectors, each action appears once under its official readable name; you can still filter by alias without creating duplicate entries. Legacy saved mappings and automations that reference an alias ID continue to work and display the canonical readable name. **Copy Alias** copies the saved alias name and **Copy Command** copies the full registered command. Paste the result into the remote command field in your SSH app. You can also enter a bare alias such as `AudioCycle` if Bazzite Companion's bin directory is on the remote shell's PATH.

**Restore default aliases** restores the included names after confirmation. **Additional SSH commands** groups other supported invocations into expandable categories and explains any inputs. **Download SSH PDF** exports the saved commands. [iPhone and iPad SSH](ios_ssh.md) · [Android SSH](android_ssh.md)

## SSH from a terminal

Install SSH support and the desired action module. Connect as the same desktop user. For example, with audio installed and its default alias assigned, run:

```sh
ssh USER@PC_ADDRESS '~/.local/share/bazzite-companion-manager/bin/AudioCycle'
```

The full path works in non-interactive SSH shells. For scripts and clients, `~/.local/share/bazzite-companion-manager/bin/bcm-action --catalog-json` prints the saved aliases, targets, availability and input requirements. Actions that accept text can read it from standard input. Changing Wi-Fi or switching sessions may interrupt a remote connection.
