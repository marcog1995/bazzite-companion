# Steam

In **Install & Updates**, select **Decky Plugin** in the Install Wizard or Manage Components. The plugin includes **Controller Mappings** and **Steam Integration**. Install Decky Loader separately and sign in to Steam. BC uses the local Steam client in Desktop and Game Mode. No Web API key or extra debugging port is required. Manager and Steam's Quick Access Menu can stay closed.

Open **Steam** in Manager or Remote. If Steam is closed, use **Launch Steam** here or in **Actions → Steam**. Remote needs **PC actions** to launch the client. Launch uses the current session and works while integration is offline. Wait for **Connected**. BC reconnects automatically. If Steam is running but integration is unavailable, expand **Connection details**. Pin **Steam** for the page or **Steam Controls** for a compact window. In Remote, grant **View Steam** to a trusted device first. Grant download control, installation and uninstallation separately as needed. Prefer HTTPS. A device with installation access can use bandwidth and disk space.

## Library

Search by title, filter by installation or ownership and sort by title or installed games first. Family access depends on the signed-in account. BC uses vertical Library Capsules from Steam's local cache. An icon means no compatible cover was found. Select **Install** beside a title. Check the game, choose a mounted Steam library and review free space. Each dialog starts with Steam's default when available. Choose **Cancel** to leave without sending a request or **Install** to confirm, even with one library. Steam checks required space during setup. Two libraries can use the same disk. Library numbers follow Steam’s folder indices and can have gaps when a drive is offline. **Awaiting license acceptance** identifies a pending Steam wizard. Review and accept or decline each agreement in Steam on the PC. BC never accepts one for you. Return to Downloads to check whether the game entered the queue. Check the queue before retrying an unconfirmed request.

The **Play** button uses App Launcher. Remote requires **Apps and automation**. Check **Running** for the result. Close a game before choosing **Uninstall**. Confirming removes its local installation files. Check your saves first.

## Downloads

**Steam Status** on Dashboard shows one transfer, additional pending items and quick pause or resume controls. Open **Downloads** for the full queue. A sent request is awaiting confirmation. An accepted installation can still be queued. Check the phase for completion or a reported error. The number beside the title shows queue order. Steam reports **Overall** progress separately from **Transfer** bytes. The two can differ during allocation, download, installation and verification. Disk speed and the estimated time remaining are separate estimates. Verification and installation can continue after transfer reaches 100%.

Pause or resume the queue, hold one download, queue a deferred item, prioritize it or move it one position. Resume an individually held item explicitly before promoting it. A global pause stays in effect during a reorder. **Clear completed** removes a history entry. **Cancel Installation** removes local files and requires confirmation and both download and uninstall permissions. Library and Downloads offer it when Steam identifies a new installation, including after a reconnect. For updates, pause the transfer or manage it in Steam. If Steam cannot distinguish the two, BC withholds removal.

## Running

This tab shares detection with **Steam Status**. Save progress before **Quit Game**. Confirm runs **Quit active game**. Cancel sends no command. Remote requires PC actions. Running-game detection, Quit Game and App Launcher remain independent of Decky.

## Automations and Power Timer

Use the two simple queue actions in shortcuts or choose a game in a sequence step. An installation also needs a drive. Save a routine and register it to reuse a selection. Destructive operations are interactive only. Download events use changes observed while connected. An empty queue at startup or reconnection cannot establish completion. Paused, incomplete and unknown states do not satisfy **Steam Downloads inactive**. A lost connection can suppress an event.

Enable **Steam Downloads** in Desktop Notifications or in Remote notification preferences. The Remote service reads Steam Integration events even with both windows closed. BC combines the last title and queue completion in one alert. A detected license prompt needs action in Steam. Missing evidence after cancellation, restart or disconnection can prevent an alert. Saved notification automations continue to run independently.

In **Apps & Automation → Automations → Presets → Power Off After Downloads**, review the action and delay before saving. The default is shutdown after five minutes. Only an observed successful installation with the whole queue finished and Steam idle can start the shared Power Timer. A pause, error, cancellation, pending license or missing connection cannot establish success. Keep the timer as the only step. Other disruptive download rules remain unavailable.

**Warning** — Once started, the countdown continues even if Steam disconnects. The PC will perform the chosen action at expiry. A detected new download cancels this automation’s timer, but Steam activity while disconnected can go undetected. Disable or delete the rule to cancel its countdown. An existing manual timer or another rule’s timer is protected.

For a license prompt, open **Remote Input** or **Streaming** if authorized. Check the game and terms in Steam and respond there yourself.

## Troubleshooting

Open **Decky → Bazzite Companion → Steam Integration** and check Steam Client, BC Backend, subscriptions and last sync. After an update, wait for the plugin to reload. If a capability is missing, use Steam for that operation. Check the installed plugin and Manager backend versions in Install & Updates. Automation monitoring needs the Remote service running.
