# SavePhoenix · Windows Beta 07

[**Step-by-step PC and Legion Go guide**](docs/GUIDE.en.md) · [Validation notes](docs/PRUEBAS.md)

Use **F11** for full screen and **Esc** to return to the medium window. In Game settings choose automatic, manual or disabled. Use a private local cache and a separate synced folder. Before playing on the other PC, wait for New version ready, then apply it while the game is closed.

[Español](README.md) · **English** · [Português](README.pt.md)

Back up PC game saves, keep previous versions, and move your progress between a PC and a Legion Go.

**Code → Download ZIP** is source code, not the Windows executable. To run the source, use Python 3.11+ with Tcl/Tk and open `Iniciar.cmd`. To build the portable ZIP, see the [build guide](build_windows/README.md).

1. Extract the entire portable ZIP into a permanent folder and open **SavePhoenix.exe**. Keep the executable and bundled folders together; no separate Python installation is needed for the portable package.
2. Create separate sample save and backup folders. Add them as a game, save two versions of a sample file, and try restoring the first version with the game closed. SavePhoenix keeps the previous folder beside the restored folder as `.previa-…`.
3. For cloud use, choose a backup folder synced by Google Drive for desktop or configure a desktop OAuth client for **Link Google Drive**. Direct Drive access uses the same account, OAuth client and game name on both devices. See [LEEME.txt](LEEME.txt) for setup.

### Automatic backups from Steam or shortcuts

In the game preferences, select the real game executable (not Steam.exe or a shortcut), enable backup after exit, and leave SavePhoenix running or minimized. Launch the game normally; SavePhoenix backs it up after detecting that all matching processes have stopped. Enable start with Windows in SavePhoenix to have it open minimized at sign-in. Automatic detection never applies a remote save over a game that has started. Sync and restore with the game closed before switching devices.

Manual restores are respected when you next launch the game from the app. Make a new backup or turn automatic restore off and back on to resume it. Keep an independent copy of any real saves, do not run competing cloud restore tools for the same game, and wait for sync before switching devices. SavePhoenix keeps conflicting saves; it cannot merge gameplay progress. ZIP backups are not encrypted or automatically pruned. This beta needs hands-on validation on real Windows and Google Drive accounts. The source package includes `Revisar.cmd` to run the automated tests.
