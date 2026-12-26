# SavePhoenix · Beta privada - Rescate 01 · Windows x64

**New in Rescate 01.** Add opens the game editor directly. In the Drive library you can explicitly restore a current or older eligible cached version even when the new-version checkbox is disabled. Settings distinguishes startup registration from Windows permission.

**This branch contains source code and guides.** The green **Code → Download ZIP** button downloads source code. There is no public installer here. To test the app, extract `SavePhoenix-BetaPrivada-Rescate01-Windows-x64.zip` and open `SavePhoenix.exe`.

Manual backup works without an executable. Local history is created automatically. If it already contains backups, PG import warns you before opening the file picker. To recover one of those backups, choose **Restore selected version**. Never clear history to import.

PG backup ZIPs accept only unencrypted STORED or DEFLATED entries. This check leaves existing backups unchanged and adds no size limit for saves.

If a process check is interrupted, the monitor waits for a confirmed close again. Local reports distinguish monitor and automatic backup errors. A failed profile write is retried using the verified ZIP if saves are unchanged. This build also fixes an intermittent crash when reopening the Drive Library.

[Private volunteer test kit · 10–15 min](docs/voluntarios/TESTERS-PRIVADOS.en.md)

**Protecting saves.** Before import or restore, SavePhoenix rejects corrupt or duplicate PG indexes and ambiguous paths. The 16 MiB limit applies only to `index.json`. After an interrupted multi-location restore, recovery checks the journal, destinations and previous copies before moving files. If a check fails, keep the game closed, preserve the files and journal, and regain access to all locations before retrying.

**Seven languages** · Español · English · Português (Brasil) · Français · Deutsch · 简体中文 · 日本語

On Linux with a simulated active game, mean CPU use ranged from 0.29% to 0.72% of one core across profile counts, with about 33 MiB resident memory. No ZIP, backup, copy, sync or network operations occurred while the game was active or its state was unknown. Windows and Legion Go measurements are pending. Screenshots may show earlier versions.

Use **Find known saves → Choose by title without Steam** for Stardew Valley, Factorio, Cyberpunk 2077, The Witcher 3, Hades II, Fallout 4, Baldur's Gate 3 (Public), Skyrim (2011), Hades and Transistor. The catalog includes ten titles. Check the suggested path. Use **+ Folder** or **+ Files** for other games. If Drive asks for authorization, check the local ZIP, reconnect the same account and verify the folder before syncing.

**Beta volunteers.** Use local or USB backups with Google disconnected. The standard package contains no OAuth client. Never request or share the JSON file, tokens or credentials.

**Authorized maintainer only.** If a client is missing, choose **Settings → Google Drive → Import Google OAuth client** and select the original Desktop JSON without renaming it. Keep it out of packages for others. Updating under the same Windows user preserves profiles and the previously imported local client. If you change clients, authorize the same account again and verify the destination. In External/Testing, the Drive refresh token expires after 7 days.

**Rescate 01** lets you review local reports and opt into photos and metrics separately. No mailbox is configured and nothing is sent automatically. Google-Test is restricted to authorized maintainer testing. Physical Windows tests remain pending.

[**Step-by-step PC and Legion Go guide**](docs/GUIDE.en.md) · [PC ↔ Legion Go and USB test](docs/PRUEBAS.md)

Use **F11** for full screen and **Esc** to return to the medium window. In Game settings choose automatic, manual or disabled. Use a private local cache and a separate synced folder. Before playing on the other PC, wait for New version ready, then apply it while the game is closed.

[Español](README.md) · **English** · [Português](README.pt.md) · [Français](docs/GUIDE.fr.md) · [Deutsch](docs/GUIDE.de.md) · [简体中文](docs/GUIDE.zh-CN.md) · [日本語](docs/GUIDE.ja.md)

Back up PC game saves, including manually installed games. SavePhoenix works with save files; it does not change game licensing. This development candidate is not a public release.

**Code → Download ZIP** is source code, not the Windows executable. To run the source, use Python 3.11+ with Tcl/Tk and open `Iniciar.cmd`. To build the portable ZIP, see the [build guide](build_windows/README.md).

1. Extract the entire portable ZIP into a permanent folder and open **SavePhoenix.exe**. Keep the executable and bundled folders together; no separate Python installation is needed for the portable package.
2. Create separate sample save and backup folders. Add them as a game, save two versions of a sample file, and try restoring the first version with the game closed. SavePhoenix keeps the previous folder beside the restored folder as `.previa-…`.
3. **Authorized maintainer only.** Choose either a shared offline-ready folder with Drive for desktop or direct Drive. The following sign-in steps apply to direct Drive only. Check the local Drive setup above. Previously imported clients take priority. Select **Connect with Google** to authorize once on each device. SavePhoenix attempts to reconnect in the background on startup; reauthorize if the session expires. In **Settings → Google Drive**, select the same app-visible folder on both PCs or create one. The limited `drive.file` permission does not list all of My Drive. Enable direct Drive on the first PC and link the backup through **Drive library** on the second. Finish old transfers before switching folders; edit each old game profile and explicitly confirm the change. Existing Drive archives stay where they are.

Profiles are stored in local SQLite per Windows user/device; Drive roots are separate per Google account. Existing JSON profiles are imported once without altering the original file. Match logical location IDs across devices rather than list order. Old positional multi-location restores are blocked; a compatible single location is still supported. Select **Report a problem** in the app to open GitHub; do not attach private data.

### Automatic backups from Steam or shortcuts

In the game preferences, select the real game executable (not Steam.exe or a shortcut), enable backup after exit, and leave SavePhoenix running or minimized. Launch the game normally; SavePhoenix backs it up after detecting that all matching processes have stopped. Confirm activation under **Settings → Windows startup** to have it open minimized at sign-in. Automatic detection never applies a remote save over a game that has started. Sync and restore with the game closed before switching devices.

Manual restores are respected when you next launch the game from the app. Make a new backup or turn automatic restore off and back on to resume it. Keep an independent copy of any real saves, do not run competing cloud restore tools for the same game, and wait for sync before switching devices. SavePhoenix keeps conflicting saves; it cannot merge gameplay progress. ZIP backups are not encrypted or automatically pruned. This beta needs hands-on validation on real Windows and Google Drive accounts. The source package includes `Revisar.cmd` to run the automated tests.
