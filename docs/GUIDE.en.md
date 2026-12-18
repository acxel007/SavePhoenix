# SavePhoenix · Move between a PC and Legion Go

[Español](GUIA.md) · [Home](../README.en.md) · [Validation notes](PRUEBAS.md)

![Historical screenshot: SavePhoenix Beta 07 on Windows](arcade.png)

## Set up each device

Extract the entire Windows x64 portable ZIP into a permanent folder. Run **SavePhoenix.exe**. Keep the executable together with the `runtime` and `app` folders. Python is bundled. GitHub’s source ZIP is for development.

Choose your language at the top right. **Medium window** restores the desktop layout. **F11** toggles full screen and **Escape** exits it. Minimize the window to keep monitoring. Toggle Windows startup to run minimized at sign-in. Toggle it again to turn it off before moving the application.

Close Beta 06 before upgrading. Back up your real saves and keep a private copy of `%USERPROFILE%\.partidas-pg.json`. Settings remain local to each PC. Never synchronize this file or the app directory.

## Test first

1. Create a dedicated folder outside the application. Put a text file containing “Level 1” inside.
2. Select **Add game**, enter “Demo”, choose **Manual only**, and add the folder. Leave the destinations blank. Save settings and back up now.
3. Change the file to “Level 2” and back up again. Select the first version and review the restore preview. After confirmation, verify “Level 1” is back and the prior folder is preserved beside it with a `.previa-…` suffix.

## Configure a game

Open **Game settings** or **Add game**. Use the same game name and a different device alias on each PC. The alias is shared with the history. Avoid personal information.

- **Executable.** Select the actual game EXE. Steam’s Properties → Installed Files → Browse can help locate it. Do not select a store client, updater or shortcut.
- **Saves.** Choose dedicated folders or individual files. Use the same logical IDs and types on both machines. Keep individual filenames identical. Local paths may differ. A folder restore replaces its entire contents. Avoid broad folders such as Documents, AppData or a game installation.
- **Suggestions.** On request the app checks Saved Games, Documents/My Games and the default Steam library. Verify the result or enter paths yourself.
- **Local history.** Leave blank for the default cache or select a dedicated local folder that stays available offline.
- **Mode.** Automatic on exit observes the game. Manual only waits for a backup request. Disabled pauses backup and sync for that profile.

## Choose one destination

**Local only.** Leave both cloud options empty.

**Google Drive for desktop.** Set the synced folder to a separate per-game directory available offline on both devices. Keep local history separate. An updated folder means delivery to that directory. Check actual upload and download completion in the provider.

**Direct Google Drive.** Enable the Drive API in Google Cloud and place the same desktop OAuth client JSON at `%LOCALAPPDATA%\SavePhoenix\credentials.json` on both PCs; none ships in the package. Use **Link Google Drive** to authorize once on each device. SavePhoenix attempts to reconnect in the background on startup; reauthorize if the session expires. In **Google Drive folder**, select the same app-visible folder on both PCs or create one. The limited `drive.file` permission does not list all of My Drive. Enable direct Drive per game and use the same configured game name on both computers so that they find the same per-game subfolder. Finish old transfers before switching folders; edit each old game profile and explicitly confirm the change. Existing Drive archives stay where they are.

Local profiles now live in SQLite per Windows user/device; the older JSON file is imported once and retained. Drive root preferences are stored per Google account. Use the same location IDs and types on both devices; order can differ. Legacy position-only multi-location restores are blocked. A compatible old single-location backup is still supported. This candidate has not yet been validated on real Windows with a real Drive account.

Changing destinations preserves the old archives in place. Complete pending transfers first. To migrate a shared Beta 06 directory, keep all ZIPs there, use it as the synced folder with a separate local history, then sync and review the history.

## Play and switch devices

1. Keep SavePhoenix running and open your game from Steam, Epic, GOG or your usual shortcut. Verify detection once.
2. Close all instances. The monitor checks every 3.5 seconds and waits at least seven seconds after confirmed absence. It saves locally first and retries pending transfers while idle.
3. Wait for upload confirmation before switching. On the other device, check SavePhoenix **before** opening the game. Automatic mode checks for versions while idle, normally every 90 seconds. Use the sync button to check sooner.
4. When **New version ready** appears, select **Apply new version**. This checks the local baseline again. If local progress changed, make a backup first. Starting the game externally never triggers a live replacement.
5. If both devices advanced, back up and sync both with games closed. Select the desired branch and continue from it on one device only. Both histories survive. Files from different saves are never combined.

## Recovery and support

Manual restore keeps your choice until you back up changed progress or re-enable pre-launch restore. Under **Automation**, start a trial to experiment and then roll back or keep changes. Pause competing game cloud services separately. Server data and achievements are outside the trial.

After interruption, access the profile again with the game closed. Keep all `.previa-`, `.interrumpida-` and `.savephoenix-` recovery files. Keep an independent backup. ZIPs are neither encrypted nor automatically removed. Removing individual versions can break history.

Select **Report a problem** for the [public issue form](https://github.com/acxel007/SavePhoenix/issues/new?template=fallo.yml). Use dummy names and reproduction steps. Do not attach saves, profiles, private paths, emails, client files or tokens. For a local diagnostic run `.\SavePhoenix.exe --self-test` in PowerShell and read `%LOCALAPPDATA%\SavePhoenix\self-test.txt`. No Google account is connected by this check.

## Private diagnostics

Close the game and choose **Report a problem**. Review the diagnostic, explain what happened, and optionally choose up to three PNG or JPG images (5 MiB each). Selected images are included as-is, so remove any sensitive details first. The diagnostic does not include save files, paths, Drive identifiers, or credentials. **Review and export** creates a local ZIP; nothing is sent. If you have a support address, **Open email draft** opens your email client. Attach the reviewed ZIP yourself and choose whether to send it. The GitHub form is public.
