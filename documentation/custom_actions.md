# Custom Actions

1. Open **Actions → Custom Actions**. Registered actions are listed first; in **Add Action**, choose **Import Script**.
2. Select a trusted executable text script with a shebang (`#!`). Give the action a name and category.
3. Optionally add fixed arguments or create additional action variants for the same imported script.
4. Assign an alias under **Actions → Aliases & SSH**, then use it in controller, keyboard or SSH shortcuts. Use the **Add Variant** or **Register Existing Script** methods in the same **Add Action** workflow for other script actions.

The Manager copies the file into its managed actions folder; deleting the source file does not remove the imported script. Keep scripts under 384 KiB. Only import code you trust. Select **Run Actions** to preview or run a registered action. Actions in use must be unassigned before removal.
