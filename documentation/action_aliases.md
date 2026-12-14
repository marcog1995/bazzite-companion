# Aliases & SSH

Open **Actions → Aliases & SSH** to set short command names for installed actions. Action categories open by default and remember whether you collapse them, and unsaved alias edits stay intact while you switch between the Actions tabs. Names must start with a letter, contain only letters and numbers, and be unique regardless of capitalization. Use the search field to filter actions by name, category or alias. Configured aliases carry a **Configured** badge; unconfigured actions show **Not configured**. Select **Save aliases** to apply your changes.

Use these names in controller and keyboard mappings or run them from SSH. **Copy alias** copies the saved alias name and **Copy command** copies the full registered command; the full executable path stays under the collapsed **Full command** details when a valid alias exists. Paste the result into the remote command field in your SSH app. You can also enter a bare alias such as `AudioCycle` if Bazzite Companion's bin directory is on the remote shell's PATH.

**Restore default aliases** restores the included names after confirmation. **Additional SSH commands** groups other supported invocations into expandable categories and explains any inputs. **Download SSH PDF** exports the saved commands. [iPhone and iPad SSH](ios_ssh.md) · [Android SSH](android_ssh.md)

## SSH from a terminal

Install SSH support and the desired action module. Connect as the same desktop user. For example, with audio installed and its default alias assigned, run:

```sh
ssh USER@PC_ADDRESS '~/.local/share/bazzite-companion-manager/bin/AudioCycle'
```

The full path works in non-interactive SSH shells. For scripts and clients, `~/.local/share/bazzite-companion-manager/bin/bcm-action --catalog-json` prints the saved aliases, targets, availability and input requirements. Actions that accept text can read it from standard input. Changing Wi-Fi or switching sessions may interrupt a remote connection.
