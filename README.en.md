# SavePhoenix · Windows Beta 07

[Español](README.md) · **English** · [Português](README.pt.md)

Back up PC game saves, keep previous versions, and move your progress between a PC and a Legion Go.

**Code → Download ZIP** is source code, not the Windows executable. To run the source, use Python 3.11+ with Tcl/Tk and open `Iniciar.cmd`. To build the portable ZIP, see the [build guide](build_windows/README.md).

1. Extract the entire portable ZIP into a permanent folder and open **SavePhoenix.exe**. Keep the executable and bundled folders together; no separate Python installation is needed for the portable package.
2. Create separate sample save and backup folders. Add them as a game, save two versions of a sample file, and try restoring the first version with the game closed. SavePhoenix keeps the previous folder beside the restored folder as `.previa-…`.
3. For cloud use, choose a backup folder synced by Google Drive for desktop or configure a desktop OAuth client for **Link Google Drive**. Direct Drive access uses the same account, OAuth client and game name on both devices. See [LEEME.txt](LEEME.txt) for setup.

### Check before restoring

Close the game, select a version and click **Verify and compare**. SavePhoenix checks each file against the SHA-256 stored in that ZIP and previews new, changed and unchanged files. Local-only files will remain in the sibling `.previa-…` folder after restoration. Verification detects accidental damage, not authorship. If the contents change after the preview, review them again. A backup with an invalid local base creates a fresh full copy and preserves the damaged ZIP. A broken index can still block automatic restoration. Recover the original ZIP from an independent copy before syncing again.

### Automatic backups from Steam or shortcuts

In the game preferences, select the real game executable (not Steam.exe or a shortcut), enable backup after exit, and leave SavePhoenix running or minimized. Launch the game normally; SavePhoenix backs it up after detecting that all matching processes have stopped. Enable start with Windows in SavePhoenix to have it open minimized at sign-in. Automatic detection never applies a remote save over a game that has started. Sync and restore with the game closed before switching devices.

Manual restores are respected when you next launch the game from the app. Make a new backup or turn automatic restore off and back on to resume it. Keep an independent copy of any real saves, do not run competing cloud restore tools for the same game, and wait for sync before switching devices. SavePhoenix keeps conflicting saves; it cannot merge gameplay progress. ZIP backups are not encrypted or automatically pruned. This beta needs hands-on validation on real Windows and Google Drive accounts. The source package includes `Revisar.cmd` to run the automated tests.
