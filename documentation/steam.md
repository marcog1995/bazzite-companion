# Steam

BC reads local Steam libraries without a Web API key or password. In Manager, open **Steam**. In Remote, grant **View Steam** under **Paired Devices** to see this page and make it available in Quick Access. The library and download status are private. Only grant access to trusted devices.

## Library

Search by title or filter installed games to **Updates**. The page lists local Steam installations and available space by library. Two libraries can share the same disk. Missing disks, unreadable manifests and uninstalled purchases may be absent. Covers come from local Steam files.

**Launch** sends a request to the client in Desktop Mode or Game Mode. Steam may require login, updates or confirmation. Remote requires **Apps and automation** for launching. Check **Running** to see the result. To use a game in a sequence, save it in **App Launcher** first.

## Downloads

The list reflects the latest saved Steam manifest for each operation. A transfer bar shows bytes received out of the reported download size. Installation, staging or verification can continue after the bar fills. Steam may defer writing changes. Use Steam itself for live speed, queue order, installation, pause and resume. An empty list cannot certify that all work has finished.

**Active Downloads** appears alongside **Currently Playing** on the connected Dashboard for pending records written since the current Steam PID file was created or updated. Older paused records remain visible under Downloads with their report time. Open **Downloads** for details. Closing Steam or losing the connection makes live information unavailable.

## Running

This tab shares game detection with **Currently Playing**. When the active game can be identified, **Quit Game** checks the instance again. Save your progress first. Remote requires **PC actions** to quit. Steam game start and close events and running conditions remain available in Automations. A game closing says nothing about pending updates.

## Power Timer

BC cannot reliably distinguish a finished queue from canceled, paused or interrupted work using the manifest alone. There is no automatic shutdown, suspend or notification trigger for download completion. Check Steam before scheduling a Power Timer. New downloads and games do not cancel ordinary timers. Cancel the timer yourself if you need more time.
