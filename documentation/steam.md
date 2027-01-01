# Steam

In **Install & Updates**, select **Decky Plugin** in the Install Wizard or Manage Components. The plugin includes **Controller Mappings** and **Steam Integration**. Install Decky Loader separately and sign in to Steam. BC uses the local Steam client in Desktop and Game Mode. No Web API key or extra debugging port is required. Manager and Steam's Quick Access Menu can stay closed.

Open **Steam** in Manager or Remote. If Steam is closed, use **Launch Steam** here or in **Actions → Steam**. Remote needs **PC actions** to launch the client. Launch uses the current session and works while integration is offline. Wait for **Connected**. BC reconnects automatically. If Steam is running but integration is unavailable, expand **Connection details**. Pin **Steam** for the page or **Steam Controls** for a compact window. In Remote, grant **View Steam** to a trusted device first. Grant download control, installation and uninstallation separately as needed. Prefer HTTPS. A device with installation access can use bandwidth and disk space.

## Library

Search by title, filter by installation or ownership and sort by title or installed games first. Family access depends on the signed-in account. BC uses vertical Library Capsules from Steam's local cache. An icon means no compatible cover was found. Select **Install** beside a title. Check the game, choose a mounted Steam library and review free space. Each dialog starts with Steam's default when available. Choose **Cancel** to leave without sending a request or **Install** to confirm, even with one library. Steam checks required space during setup. Two libraries can use the same disk. If Steam requests license acceptance, a prerequisite or another decision, review the prompt in Steam. Check the queue before retrying an unconfirmed request.

**Launch** uses App Launcher. Remote requires **Apps and automation**. Check **Running** for the result. Close a game before choosing **Uninstall**. Confirming removes its local installation files. Check your saves first.

## Downloads

**Active Downloads** on Dashboard and **Downloads** share controls. A sent request is awaiting confirmation. An accepted installation can still be queued. Check the phase for completion or a reported error. The number beside the title shows queue order. Network bytes, disk speed and the estimated time remaining describe different parts of the operation. Verification and installation can continue after transfer reaches 100%.

Pause or resume the queue, hold one download, queue a deferred item, prioritize it or move it one position. Resume an individually held item explicitly before promoting it. A global pause stays in effect during a reorder. **Clear completed** removes a history entry. **Cancel installation** removes local files and requires confirmation and both download and uninstall permissions. It is available only for new installations tracked by BC in the current Steam session. Use Steam for other cancellations.

## Running

This tab shares detection with **Currently Playing**. Save progress before **Quit Game**. BC checks the active instance again. Remote requires PC actions. Currently Playing, Quit Game and App Launcher remain independent of Decky.

## Automations and Power Timer

Use the two simple queue actions in shortcuts or choose a game in a sequence step. An installation also needs a drive. Save a routine and register it to reuse a selection. Destructive operations are interactive only. Download events use changes observed while connected. An empty queue at startup or reconnection cannot establish completion. Paused, incomplete and unknown states do not satisfy **Steam Downloads inactive**. A lost connection can suppress an event.

Keep power decisions manual. Automatic power actions and timers are unavailable for download events and conditions, including Else branches and nested routines. Before enabling them, verify permanent write failures, cancellation, pause, transient idle queues, lost connections and Steam or Decky restarts with real downloads in both modes. Confirm that only successful installations can trigger a countdown and that new activity or lost evidence blocks the power operation without cancelling another owner’s timer. Starting another game or download does not cancel a manual timer.

## Troubleshooting

Open **Decky → Bazzite Companion → Steam Integration** and check Steam Client, BC Backend, subscriptions and last sync. After an update, wait for the plugin to reload. If a capability is missing, use Steam for that operation. Check the installed plugin and Manager backend versions in Install & Updates. Automation monitoring needs the Remote service running.
