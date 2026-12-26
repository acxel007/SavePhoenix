# SavePhoenix · Beta privada - Perfil 01 · Move between a PC and Legion Go

**Perfil 01.** After accepting the terms, enter an optional name on the first tour step and choose **Next**. You may leave it blank or skip the tour. Open the avatar → **Current user → Edit name** to change it. Connect Google from this menu. Local mode and each account have separate names on this PC. Use a nickname such as Luna because it appears in the USB folder. Changes apply to future exports without moving saves or changing accounts. When you first connect Google manually, edit the suggested local name and choose **Save name** or **Skip**. The choice stays on this PC for that account. Skipping prevents repeat prompts.

Manual backup works without an executable. Local history is created automatically. If it already contains backups, PG import warns you before opening the file picker. To recover one of those backups, choose **Restore selected version**. Never clear history to import.

PG backup ZIPs accept only unencrypted STORED or DEFLATED entries. This check leaves existing backups unchanged and adds no size limit for saves.

## First launch on the development branch

The delivered Preparacion 02 portable keeps its original start screen. In Perfil 01, choose a language and read the full private test terms and privacy notice (beta-2). These drafts still need legal review and approval before any public distribution. **Exit without accepting** or close the window to leave without recording acceptance, before monitoring or Google connection starts. To participate, tick the box and choose **Accept and continue**. Metrics remain off and optional.

Review the same text under **Settings → Beta terms and privacy**. Closing the first tour with X exits without marking it skipped. Close the tour before playing because it pauses monitoring and sync. The tour highlights six controls without running a backup or restore. Use **Back**, **Next**, **Finish** or **Skip**. Tab moves focus and Esc skips the tour. Replay it from **Settings → Tour**. The accepted revision and whether you finished or skipped are stored locally. A new revision prompts again, including on PCs with existing profiles.

On return, choose **Add game** to get started or **Back up now** with the intended profile selected and game closed. Complete any pending review before starting minimized. Google remains optional.

Español · English · Português (Brasil) · Français · Deutsch · 简体中文 · 日本語

**Protecting saves.** Before import or restore, SavePhoenix rejects corrupt or duplicate PG indexes and ambiguous paths. The 16 MiB limit applies only to `index.json`. After an interrupted multi-location restore, recovery checks the journal, destinations and previous copies before moving files. If a check fails, keep the game closed, preserve the files and journal, and regain access to all locations before retrying.

On Linux with a simulated active game, mean CPU use ranged from 0.29% to 0.72% of one core across profile counts, with about 33 MiB resident memory. No ZIP, backup, copy, sync or network operations occurred while the game was active or its state was unknown. Windows and Legion Go measurements are pending. [Method and results](PRUEBAS.md). Screenshots may show earlier versions.

[Español](GUIA.md) · [Home](../README.en.md) · [PC ↔ Legion Go and USB test](PRUEBAS.md)

[Private PC ↔ Legion Go and USB test](PRUEBAS.md)

**Beta volunteers.** Use local or USB backups with Google disconnected. The standard package contains no OAuth client. Never request or share the JSON file, tokens or credentials.

**Authorized maintainer only.** If a client is missing, choose **Settings → Google Drive → Import Google OAuth client** and select the original Desktop JSON without renaming it. Keep it out of packages for others. Updating under the same Windows user preserves profiles and the previously imported local client. If you change clients, authorize the same account again and verify the destination.

**Google is optional.** The standard ZIP ships without credentials. Google-Test is reserved for authorized maintainer testing. For an **External** OAuth project in **Testing**, the Drive refresh token expires after **7 days**. If prompted to authorize again, first verify the local ZIP in History. Reconnect the same account, check the folder and retry sync. Confirm that the local copy remains available. Expired or revoked access pauses retries for that session until you select **Current user → Connect with Google**. If offline, restore connectivity. For a 403, check permissions and quota.

## Local profiles

For games, choose **Add → Add game**.

1. Close the program using the data. Under **Add**, choose **Application** for a project or **Files/documents** for documents. Enter a unique name and choose a dedicated folder or a single file on a fixed local disk. Check the source and history paths. The selection stays fixed for that profile.
2. Select **Back up now** while the application is closed. SavePhoenix does not detect or launch that program. These profiles do not enable Drive, Steam alerts, Windows startup or automatic transfers. Game settings remain independent.
3. In **History**, choose a version and **Restore selected version**. Check the changes and destination. Confirming replaces the entire selection and retains any previous state beside it. If versions conflict, keep the files intact for review.
4. Export a ZIP manually or import into a new profile with empty history, the same category, profile name and selection type. For a single file, keep its filename as well. Create a dummy destination file if needed. Importing does not apply the snapshot.

**ZIPs are unencrypted.** Broad paths, links and recognizable browser, secret and lock filenames are rejected. The filter cannot identify every private file or guarantee a closed application. Review the contents. Avoid full profiles, live databases and synced folders. Restoring data does not reinstall software.

## Set up each device

Extract the entire Windows x64 portable ZIP into a permanent folder. Run **SavePhoenix.exe**. Keep the executable together with the `runtime` and `app` folders. Python is bundled. GitHub’s source ZIP is for development.

Choose Spanish, English, Brazilian Portuguese, French, German, Simplified Chinese or Japanese at the top right. **Medium window** restores the desktop layout. **F11** toggles full screen and **Escape** exits it. Minimize the window to keep monitoring. Under **Settings → Windows startup**, confirm the path to start minimized at sign-in for your user, even without games. You can also disable it there or repair an outdated path after moving the entire portable folder.

**Registered** confirms the saved command. To test actual startup, check **Windows Settings → Apps → Startup**, close SavePhoenix, restart Windows and sign in. Check that it appears minimized. If Windows disabled the entry, enable it there. For an unknown entry, check for another installation. SavePhoenix leaves it untouched.

Close Beta 06 before upgrading. Back up your real saves and keep a private copy of `%USERPROFILE%\.partidas-pg.json`. Settings remain local to each PC. Never synchronize this file or the app directory.

## Test first

1. Create a dedicated folder outside the application. Put a text file containing “Level 1” inside.
2. Select **Add game**, enter “Demo”, choose **When I click Back up now**, and add the folder. Keep **Only on this PC** selected. Save settings and back up now.
3. Change the file to “Level 2” and back up again. Select the first version and review the restore preview. After confirmation, verify “Level 1” is back and the prior folder is preserved beside it with a `.previa-…` suffix.

## Configure a game

Open **Game settings** or **Add game**. For Drive games, link the backup from the library on the second PC. Use a different device alias on each PC. The alias is shared with the history. Avoid personal information.

### Game settings in Perfil 01

![Spanish game editor showing a missing save location and Only on this PC selected](configurar-juego.png)

*Actual Linux app with fictional data. Earlier portable builds retain their original fields.*

1. Enter a name and choose when to back up. **Automatic on exit** uses the actual game executable to monitor the process. It works without Google.
2. **1. Where the game saves your progress** — use **+ Folder** or **+ Files** to add at least one save location. If you only know the executable, try **Find known saves**. Avoid the installation folder and the ZIP destination.
3. **2. Where SavePhoenix stores backups** — keep **Only on this PC** for automatic local history. **Advanced options** lets you customize that path. For **Sync backups → On this PC + Google Drive**, connect Google from the main window. The app remembers your account folder or asks you to choose one. No cloud path is needed. Use **Synced folder (advanced)** for OneDrive or Drive for desktop.
4. Select **Save settings**. With the game closed, back up now and check **History**.

- **Executable.** Select the actual game EXE. Steam’s Properties → Installed Files → Browse can help locate it. Do not select a store client, updater or shortcut.
- **Saves.** Choose dedicated folders or individual files. Use the same logical IDs and types on both machines. Keep individual filenames identical. Local paths may differ. A folder restore replaces its entire contents. Avoid broad folders such as Documents, AppData or a game installation.
- **Find known saves → Browse local folders and Steam (advanced)** keeps the previous local search. Only this advanced option checks all three sources together — Saved Games, Documents/My Games and the default Steam library. Verify the result or enter paths yourself.
- **Local history.** Leave blank for the default cache or select a dedicated local folder that stays available offline.
- **When to back up.** Automatic on exit observes the game. When I click Back up now waits for a backup request. Disabled pauses backup and sync for that profile.

### Find known saves · Windows prototype

1. Close the game. Under **Add → Add game**, use **+ Folder** or **+ Files** directly if you know the path. **Find known saves** opens the options without checking Steam. Cancel to leave your entries unchanged.
2. We recommend **Choose by title without Steam** for any store. Select one title and press **Find folder**. Only its standard Windows folder is checked. A match may come from an old installation. You do not need Steam or a game ID.
3. To check local Steam manifests, select **Find installed Steam games (optional)**. Each suggestion requires a catalog title, a single complete installation for its AppID and an existing save folder.

Saving rechecks the suggested path. Only the installed-game search rechecks the Steam installation. For backup on exit, choose the game's actual `.exe` file.

In either mode, select the result and read the full path and official source in the scrollable panel. Click **Review folder** and confirm only if it is your save. **No** is the default. Double-clicking never confirms. Your existing name and locations are preserved. For progress alone in Hades, Hades II or Transistor, cancel and use **+ Files** to avoid including settings and logs.

The links point to Steam and each game's official instructions.

- [Stardew Valley](https://store.steampowered.com/app/413150/) · `413150` · [`%APPDATA%\StardewValley\Saves`](https://www.stardewvalley.net/missing-corrupt-save-file-troubleshooting-guide/)
- [Factorio](https://store.steampowered.com/app/427520/) · `427520` · [`%APPDATA%\Factorio\saves`](https://wiki.factorio.com/Application_directory)
- [Cyberpunk 2077](https://store.steampowered.com/app/1091500/) · `1091500` · [`%USERPROFILE%\Saved Games\CD Projekt Red\Cyberpunk 2077`](https://support.cdprojektred.com/en/cyberpunk%20/pc/sp-technical/issue/1706/where-are-my-game-saves-located)
- [The Witcher 3: Wild Hunt](https://store.steampowered.com/app/292030/) · `292030` · [`%USERPROFILE%\Documents\The Witcher 3\gamesaves`](https://support.cdprojektred.com/en/witcher-3/pc/sp-technical/issue/2599/how-do-i-perform-a-clean-install-of-the-game-1)
- [Hades II](https://store.steampowered.com/app/1145350/) · `1145350` · [`%USERPROFILE%\Saved Games\Hades II`](https://www.supergiantgames.com/faqs/hades-ii/)
- [Fallout 4](https://store.steampowered.com/app/377160/) · `377160` · [`%USERPROFILE%\Documents\My Games\Fallout4\Saves`](https://help.bethesda.net/app/answers/detail/a_id/33403/)
- [Baldur's Gate 3](https://store.steampowered.com/app/1086940/) · `1086940` · [`%LOCALAPPDATA%\Larian Studios\Baldur's Gate 3\PlayerProfiles\Public\Savegames\Story`](https://larian.com/support/faqs/retrieving-requested-files_81)
- [The Elder Scrolls V: Skyrim (2011)](https://store.steampowered.com/app/72850/) · `72850` · [`%USERPROFILE%\Documents\My Games\Skyrim\Saves`](https://help.bethesda.net/app/answers/detail/a_id/30598/)
- [Hades](https://store.steampowered.com/app/1145360/) · `1145360` · [`%USERPROFILE%\Documents\Saved Games\Hades`](https://www.supergiantgames.com/faqs/hades/)
- [Transistor](https://store.steampowered.com/app/237930/) · `237930` · [`%USERPROFILE%\Documents\Saved Games\Transistor`](https://www.supergiantgames.com/faqs/transistor/)

Perfil 01 includes ten games. Preparacion 02 includes the first six and Feedback 01 only Stardew Valley and Factorio. Windows must identify the current profile’s [standard folders](https://learn.microsoft.com/en-us/windows/desktop/shell/knownfolderid) on a fixed local drive.

- Baldur’s Gate 3 suggestions are limited to `Public` under `C:/Users/<user>/AppData/Local`. Select any other profile manually. Profiles are never enumerated.
- Skyrim refers to the original 2011 edition. Choose the folder manually for Special Edition.
- If you use `/alternatesavemount` in Hades or the Microsoft Store version saves elsewhere, manually select the active folder. An old folder may still exist.
- For [Borderlands 3](https://support.borderlands.com/hc/es/articles/40344330367251-Transferir-archivos-de-guardado-de-Borderlands-3-entre-Epic-y-Steam-en-PC), select only the account subfolder for your platform. Avoid including the entire `SaveGames` folder. Red Dead Redemption 2 also requires manual selection because a common progress subfolder has not been verified.

Confirm the folder only if it belongs to your game. Remove the previous suggestion to choose another. Review the profile and select **Save settings**. Choose **Only on this PC** for local use without Google credentials. Previewing a suggestion never backs up or restores data.

The catalog checks a standard local Windows path without opening saves or accessing the internet. An existing folder may be empty. For custom paths, redirected profiles, links or other games from Steam, Epic, GOG or elsewhere, use **+ Folder** or **+ Files** manually.

## Choose one destination

Under **When to back up**, choose **When I click Back up now** for on-demand backups. The executable is optional for this choice and required for backups on exit or linking from the library. **Sync backups** allows version transfers without enabling backup on exit.

- **Only on this PC** creates local history automatically. Close the game and click **Back up now**. Confirm the game is closed if you did not specify an executable. This new profile sends nothing to Drive, a synced folder or USB.
- **Automatic on exit + Only on this PC** uses the actual game executable for local backups. **On exit when launched from SavePhoenix** only covers sessions started from the app.
- **Sync backups** supports both button and automatic backups. Choose a destination below. Complete pending transfers before switching. Previous histories remain in place.

**Synced folder (advanced).** For OneDrive or Google Drive for desktop, set the synced folder to a separate per-game directory available offline on both devices. Keep local history separate. An updated folder means delivery to that directory. Check actual upload and download completion in the provider.

**On this PC + Google Drive.** Check the local Drive setup above. Previously imported clients take priority. Select **Current user → Connect with Google** to authorize once on each device. SavePhoenix attempts to reconnect in the background on startup; reauthorize if the session expires. In **Settings → Google Drive → Change folder**, select the same app-visible folder on both PCs or create one. The limited `drive.file` permission does not list all of My Drive. Enable direct Drive for each game on the first PC. Use the library on the second PC to link an existing backup. Finish old transfers before switching folders; edit each old game profile and explicitly confirm the change. Existing Drive archives stay where they are.

**With the game closed, you can use Back up now.** SavePhoenix verifies the local ZIP first. Pending sync means delivery is still unconfirmed. Windows can retry in the background. Use **Sync and refresh history** to exchange existing versions now. This action neither captures a new save nor automatically applies a download. For synced folders, also check upload completion in your provider.

### Automatic Drive folders

1. When you connect or switch accounts yourself, a welcome dialog appears if the account has no destination. Select **Create or use SavePhoenix** to look for the account’s own folder. If missing, select **Confirm creation**. You can also select **Choose an existing folder** from those visible to the app or create one with another name. Closing before confirmation keeps you signed in and local backups available. Background reconnection skips the welcome dialog.
2. Use the same local Google configuration and account on the second PC. Automatic setup checks the private folder marker and ignores unrelated folders with the same name. If older or ambiguous destinations appear, compare their IDs and select the original. Existing backups stay in place.
3. Saving a new direct Drive game prepares its folder in the background. A ready folder means the destination exists. To check upload, back up, sync and verify the version in Drive. If setup fails, the profile stays local. Setup retries on reconnection or after a minute when idle on Windows.

**Settings → Google Drive → Change folder** is at the top beside the avatar, even with no games. If the saved folder cannot be verified, check connectivity and permissions before choosing another. SavePhoenix keeps the previous destination until you select one. Account switching and sign-out stay in the avatar menu.

Example layout — `SavePhoenix/Game/PG-version.zip`. Each version contains all locations with their IDs, types and internal layout. Local-only, application and document profiles are excluded.

Each new game created with direct Drive has a distinct identity. Use **Drive library** on the second PC. Recreating the title manually cannot recover the identity required for ZIP import.

Local profiles now live in SQLite per Windows user/device; the older local profile JSON file is imported once and retained. Drive root preferences are stored per Google account. Use the same location IDs and types on both devices; order can differ. Legacy position-only multi-location restores are blocked. A compatible old single-location backup is still supported. This candidate has not yet been validated on real Windows with a real Drive account.

Changing destinations preserves the old archives in place. Complete pending transfers first. To migrate a shared Beta 06 directory, keep all ZIPs there, use it as the synced folder with a separate local history, then sync and review the history.

### Manage your Google account

Select the avatar in the upper-right corner. Under **Current user**, check the confirmed email address and selected folder before syncing. SavePhoenix remembers your avatar separately for each account and for local mode.

![Spanish avatar menu with a fictional account and the switch, sign out and create account actions](google-account-menu.png)

*Actual Linux interface with a fictional account and simulated Google responses.*

| Action | Result |
| --- | --- |
| **Switch Google account** | Choose an account in your browser. Cancelling or failing authorization keeps the previous session. The new account uses its own folder. Switch back to sync games linked to the original account. |
| **Sign out** | Wait for transfers to finish, then confirm. SavePhoenix blocks automatic reconnection on this PC and tries to remove the active account’s local credential. The block remains in effect even if you see a credential store warning. Profiles, saves and local backups are kept. |
| **Create a Google account** | Register on Google’s website, then return to SavePhoenix and select **Current user → Connect with Google**. Never enter your Google password in the app. |

Signing out affects only SavePhoenix on this PC. It leaves your browser session and other devices connected.

## Recover a save on a second PC

**Before you start**, finish syncing the first PC and close the game on both computers. Install the game on the second PC and connect SavePhoenix to the same Google account. In **Settings → Google Drive → Change folder**, select the original folder. Creating another folder with the same name gives it a different identity.

### 1. Find the backup

Open **Drive library**. SavePhoenix checks metadata in the selected folder to match the archive ID to the account, folder and game. This step leaves your saves untouched and downloads no archives. For identical titles, compare the IDs beside them. If unsure, check the source before proceeding.

![Drive library showing the fictional Órbita DEMO game and the Link game button](drive-library.png)

*Actual Spanish interface on Linux with simulated Drive data. The code beside the title identifies the game.*

### If you already synced on this PC with an older build

Perfil 01 offers **Repair link** when local IDs are missing and the account, destination, game and unique Drive folder match. Close the game, check the profile and confirm. Only missing local IDs are filled in. The repair never downloads, moves or restores saves. If identities differ, check the account in the avatar menu and the folder under **Settings → Google Drive**. Keep the original profile and ZIP files.

In Perfil 01 the row is rechecked in place. If verification fails, address the issue and click **Refresh**. This rechecks links and clears previous selections without syncing or restoring. If authorization expired, close the library and reconnect Google Drive. **Profile linked** confirms the local link. **Ready to restore** shows the version and destination paths. Check them before confirming. **Select all ready games** excludes blocked games. The previously delivered Exportacion 01 portable still requires closing and reopening the library.

If downloads are missing, close the library and check the game history. **Sync and refresh history** can download ZIPs from Drive and upload local ZIPs. Use it only if you want that exchange. If local progress changed or versions conflict, keep both versions and review the history before continuing.

**Restore one game.** A disabled checkbox excludes the game from bulk restoration of new versions. Having the ZIP in History does not guarantee that your active save matches it. For a linked game with complete, conflict-free history, close the game, choose a version by UTC date and ID (latest first) and select **Restore this version**. Review the paths and changes before confirming. Existing progress is backed up and verified in a local `Previa-…` subfolder of the history folder, outside SavePhoenix sync. The game keeps your manual choice. Canceling leaves saves untouched. You can also review **History**. Check **Game settings** if the executable is missing. **Optional Steam** is only for installation alerts and is not required for recovery.

### Optional Steam alerts on Windows

1. In this revision, choose **Settings → Enable Steam alerts** with the correct account and folder. Alerts are off by default. Once enabled, open **Drive library** and locate the correct backup. Select **Optional Steam · AppID**, enter the number after `/app/` in the Steam store address and confirm. Only the AppID is added as private metadata on the game's Drive folder. To correct it, click **Steam** beside the number, remove the association and click **Refresh**. Older backups require explicit association.
2. On the receiving device, choose the same account and folder and select **Enable Steam alerts** in **Settings**. The previous Exportacion 01 portable had this setting in the library. Select **Disable Steam alerts** to stop them while keeping the associations.
3. Keep SavePhoenix open. While idle it checks existing and new installations about once a minute. Associations added on another PC may take ten minutes to appear. It checks Steam's registered local libraries and manifests for linked AppIDs only. Alerts require a complete installation, a unique match and online verification. Titles are never used for matching.
4. **Yes** opens the library with that backup first. **No** dismisses the alert for this device, account, folder and association. **Cancel** postpones it until SavePhoenix restarts. The alert never downloads or applies saves or starts a game. Continue with linking and review below. For Epic, manual installations or missed detections, open the library manually.

### 2. Link the local installation

Select **Link game**. You can rename the local profile without breaking the link. Choose the game executable on this PC and use **+ Folder** or **+ Files** to select its save locations. If a path is missing, check the [location guide in Spanish](UBICACIONES.md) and browse manually. Avoid broad folders and paths copied from another computer.

Use **Change ID** to match location IDs and types to the first PC. Select **Save settings** and confirm the IDs. The profile starts with **Sync backups** and **When I click Back up now**. You confirm the mapping here. SavePhoenix checks the archive contents after download.

### Selective recovery

The screenshot above shows an earlier version of the library.

1. When backups are found in the selected folder, SavePhoenix offers to open the library once per account on this device. Decline and open **Drive library** later if you prefer. The invitation only reads metadata.
2. For each **Setup required** entry, link the local installation as described above. For an existing profile check its executable and destinations in **Game settings**. Close the library and select **Sync and refresh history** for each linked profile. This can also upload pending local copies. Reopen the library.
3. All boxes start unchecked. **Ready** requires a verified link, matching history, one compatible new version, a closed game and unchanged local progress. If versions conflict, review both and keep an independent backup before deciding.
4. Check individual games or choose **Select all ready games**. Choose **Restore selected games**, review the names and versions and confirm. Keep games closed. SavePhoenix rechecks each game in turn and preserves the previous state when applying a version.
5. Review every row before playing. If the account changes or the connection drops, check the destination and reopen the library. Completed restores remain in place. If saving a profile failed, check it before retrying.

### 3. Download and review before applying

Select **Sync and refresh history** to fetch the archives into the local cache. Review the history. When **New version ready** appears, keep the game closed and select **Apply new version**. This step can replace local saves. If this computer already has progress, keep an independent copy first.

![Second PC displaying New version ready and the Apply new version button for Órbita DEMO](drive-ready.png)

*The same simulated test after syncing. No save has been applied.*

| What you see | What to do |
| --- | --- |
| Library verification failed | Check the network, account and Drive folder. Reopen the library. |
| No verifiable backups | Check that uploads finished on the first PC. Legacy backups without a verifiable identity stay hidden. Keep their ZIPs and use the original profile without migrating it. |
| Mismatched IDs or local changes | Review the locations and protect local progress before replacing anything. |
| Two branches | Sync both devices. Review [Recovery and support](#recovery-and-support) before selecting a branch. |

## Recover an older save from USB or a local drive

1. Configure the game with **one save location** and close it. Under **History → Import existing save**, choose the exact old save folder or a file for a single-file profile. Avoid the entire drive and installation directory. Use **Import PG backup (.zip)** for a SavePhoenix ZIP.
2. Check the game, source, destination and counts of new, changed and removed files. Confirm and wait for **Local copy verified** before unplugging USB. The original stays intact. The unencrypted copy goes under `.savephoenix-imports` in your home directory, outside normal history, Drive and automatic transfers.
3. Under **Restore imported save**, select an **Imported save** by local date, time and size. Click **Review copy** and confirm only if you want to replace the **entire** save at that location. To recover previous progress, choose **Pre-restore backup** from the same list.
4. Check your progress. **Back up now** adds a normal version if anything changed. After restoration, backup on exit and syncing follow the profile settings.

If the save folder is missing after reinstalling, start the game, save once, close it and check the destination before retrying. SavePhoenix will not create an unverified path.

For games with ZIP saves (such as Factorio), confirm these are native saves. SavePhoenix checks entry names and attributes and preserves the entire file without extracting it. Do not use this option for transport archives. Nested or encrypted ZIPs and archives with a top-level `index.json` are rejected.

Only use trusted saves. Links, recognizable programs and sensitive data are rejected. Filtering cannot guarantee safety or game compatibility. Generic ZIPs and multiple save locations are unsupported.

## Transfer one backup as a ZIP without Google

Close the game, choose its profile and select **one row** in **History**. Select **Export backup** and choose an existing folder on the PC or a USB drive outside save and history folders. Wait for verification to finish before unplugging the drive.

![Spanish History tab showing the second of three versions selected and the Export backup and Import backup buttons](portable-zip.png)

*Actual Linux interface with three fictional saves.*

The `PG-*.zip` file contains one independent version. It needs no earlier ZIPs. Relative save paths, the timestamp, checksums, game ID and location IDs are retained for compatibility checks. The device alias, Google account and configured absolute paths are omitted. **The ZIP is unencrypted.** Check what the game stores in its own files before sharing. Android can store or transport the ZIP. Restore PC saves on a PC.

### Recover the backup on another PC

1. Keep the ZIP filename unchanged. Create a local profile for the same game using its original profile name, **Only on this PC**, an empty history and no sync. Paths may differ. Match the original location types and IDs.
2. Under **History**, select **Import PG backup (.zip)** and choose a trusted ZIP. Confirm the import. This only adds the version to history. If game, location or integrity checks fail, verify the source. Older ZIPs without a game ID cannot use this transfer.
3. Review the imported version. To replace local saves, choose **Restore selected version**, review the paths and changes, then confirm. SavePhoenix keeps the previous state.

If the history already contains versions, use a separate local profile on a clean PC. Keep your existing backups. Export is manual and requires temporary space on the PC and free space at the destination.

## External backup on exit in Windows

1. Create a folder for the game on your external drive outside save, history and synced folders. Keep local history on the PC.
2. Under **Automation**, select the executable and enable backup on exit. Enable detection for Steam and other shortcuts. Without detection, start the game from SavePhoenix.
3. Select **External backup on exit**, choose the existing folder and confirm the game and path. Keep SavePhoenix open. On exit, it verifies the local backup first, then exports a standalone ZIP in the background. Wait for confirmation before disconnecting the drive.
4. **External backup pending** means at least one version still needs copying. Reconnect the same drive, check the folder and free space on both disks. With games closed, SavePhoenix retries about 30 seconds after a failure. Pending versions survive restarts. To disable, select the same button and confirm. This clears the queue and keeps all files.

The portable app uses the Windows volume ID. The drive letter can change. Another drive assigned the old letter will not receive backups. Configure the destination again if formatting changes its ID. Choose a local volume with a drive letter. Running from source requires Python 3.12 or later. Missing folders are never created. Avoid links and network shares.

ZIPs are unencrypted. SavePhoenix verifies each file before publishing it and keeps existing versions. Sudden removal may leave a `.partial` file, which cannot be used for recovery. If a local version is damaged or contains restricted filenames, check it with **Export backup**. Drive and manual export work independently. Use **Import PG backup (.zip)** as described above to recover progress.

## Play and switch devices

1. Keep SavePhoenix running and open your game from Steam, Epic, GOG or your usual shortcut. Verify detection once.
2. Close all instances. The monitor checks every 3.5 seconds and waits at least seven seconds after confirmed absence. It saves locally first and retries pending transfers while idle.
3. Wait for upload confirmation before switching. On the other device, check SavePhoenix **before** opening the game. Automatic mode checks for versions while idle, normally every 90 seconds. Use the sync button to check sooner.
4. When **New version ready** appears, select **Apply new version**. This checks the local baseline again. If local progress changed, make a backup first. Starting the game externally never triggers a live replacement.
5. If both devices advanced, back up and sync both with games closed. Select the desired branch and continue from it on one device only. Both histories survive. Files from different saves are never combined.

## Recovery and support

Manual restore keeps your choice until you back up changed progress or re-enable pre-launch restore. Under **Automation**, start a trial to experiment and then roll back or keep changes. Pause competing game cloud services separately. Server data and achievements are outside the trial.

After interruption, access the profile again with the game closed. Keep all `.previa-`, `.interrumpida-` and `.savephoenix-` recovery files. Keep an independent backup. ZIPs are neither encrypted nor automatically removed. Removing individual versions can break history.

Select **Report a problem** for the [public issue form](https://github.com/acxel007/SavePhoenix/issues/new?template=fallo.yml). Use dummy names and reproduction steps. Do not attach saves, profiles, private paths, emails, client files or tokens. For the updated development build, use the [PowerShell check](PRUEBA-RAPIDA.md#autodiagnóstico-del-portable-de-desarrollo). Require exit code 0, the expected version, a UTC timestamp within this run and PASS. Disregard older reports, especially after a write failure. This check does not connect to Google.

## Private diagnostics

Close the game and choose **Report a problem**. Review the diagnostic, explain what happened, and optionally choose up to three PNG or JPG images (5 MiB each). The ZIP contains only text by default. To include originals, check the box in the preview after reviewing visible details and EXIF metadata, which may reveal your location. The diagnostic does not include save files, paths, Drive identifiers, or credentials. **Review and export** creates a local ZIP; nothing is sent. If you have a support address, **Open email draft** opens your email client. Attach the reviewed ZIP yourself and choose whether to send it. The GitHub form is public.

In **Review and export**, check your comment in `diagnostico.txt`. When metrics are enabled and have data, open the **Local metrics** tab to review `metricas.json`. Only its own checkbox includes it, independently of photos. Review again if approved metrics change. Choose an unsynced local folder. Clearing or disabling metrics leaves exported ZIPs in place. The minimal interruption report never includes metrics.

**Where to save the report.** Choose an unsynced local folder outside saves, imports, histories and backup destinations. This check covers both report ZIPs and the standalone metrics JSON. If a configured external drive is disconnected or cannot be verified, reconnect the correct drive or check its destination before retrying. SavePhoenix cannot detect every third-party sync tool. No mailbox is configured and nothing is sent automatically.

## Optional local metrics

To spot slow steps, enable metrics before adding or configuring a game. Closing the options dismisses the invitation for this session. For help, use **Report a problem** in the main window even if you declined. The summary is never attached automatically.

In **Beta privada - Perfil 01**, metrics consent and counts last for the current session only. Each time you reopen SavePhoenix the notice returns with metrics off, even if previously enabled. Exporting saves a local file without sending the summary to anyone. Ignore the notice, select **Not now**, or use **View options**. You can also open **Settings → Local metrics**. **Enable for this session** counts subsequent actions only. Closing the dialog without enabling metrics leaves every feature available.

Up to 1,000 manual actions are aggregated in memory. The summary contains the app version and rows with operation, result, duration range and count. Operations are `add` (add game), `configure` (edit game), `backup`, `sync` (sync or refresh history), `restore` and `import`. Results are `ok`, `error` and `cancel`. Batch restoration counts once. Any skipped item or failure counts as an error.

Durations include time spent deciding in dialogs. Adding a game is timed from choosing Game. Ranges in seconds are under 1, 1 to under 5, 5 to under 30, 30 to under 120, and 120 or more. Play time and automatic tasks are excluded. No names, IDs, paths, accounts, error text, screenshots or exact timestamps are recorded.

**Clear metrics** resets the totals and continues counting. **Turn off and clear** also stops measurement. Exiting discards the session. Minimizing keeps it open. Nothing is sent and including the summary in a diagnostic report is optional. To keep the previewed JSON, choose **Export summary**, select a new file in an unsynced local folder outside saves and backups, and confirm. Delete exported files separately.

## Possible unexpected exit

A local marker can indicate that a previous session did not end normally. It cannot identify the cause. If SavePhoenix starts minimized, the notice waits for you to restore the window.

- **Review report** shows the current version and `POSSIBLE_UNCLEAN_EXIT`. Saving creates a local text-only ZIP and clears the notice. Nothing is sent.
- **Remind me later** or closing keeps a single notice for the next start. **Dismiss notice** clears it without exporting.
- To add details voluntarily, open **Report a problem** separately.

The marker stores only state. Detection may fail if it cannot be read or updated. A startup failure may leave a generic code and version in `startup-error-v1.txt`. The app does not read or attach historical logs.

## Copy the Drive library to USB

1. Close games and check the account and Drive folder. Open **Drive library → Export library to USB**. No checkboxes are needed. This covers every verifiable version of the listed games, including branches and games not configured here. Progress not yet uploaded is excluded.
2. Check the profile name under **Current user → Edit name** before exporting. Use up to 24 characters without an email or path. Create or select a private subfolder outside saves, histories and synced folders. The disk root is not accepted. Confirm the game count and destination. Original ZIPs are unencrypted and can contain personal data. Keep the folder private.
3. Wait for the result before unplugging. **Cancel** can wait for an ongoing read. Verified ZIPs remain after interruption. The summary separates privacy skips from invalid or duplicate entries. Review skipped versions in Drive before retrying. If space runs out, a file exceeds the FAT32 limit or the disk disconnects, check the result and retry on a suitable disk. Each attempt creates a new folder.
4. Look under `SavePhoenix/Luna-date-time-suffix/Game-ID/versions/PG-….zip`. Import one PG into a compatible manual local profile with a matching game key, matching locations and empty history. Review and confirm restoration separately.

The profile’s `index.json` contains `schema: 1`, `complete` and `archives`. Treat a missing index or false flag as incomplete. Each record includes the game folder, PG key, dated version, relative path, SHA-256 and logical slots. An optional `hint` suggests a catalog root and relative path only for single-folder games associated with a known title. Never trust the index to authorize writes. On another PC, use the known-save search and confirm the local location or select it manually. This version does not import the index or change original archives or live saves.
