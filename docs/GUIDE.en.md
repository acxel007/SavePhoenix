# SavePhoenix · Move between a PC and Legion Go

[Español](GUIA.md) · [Home](../README.en.md) · [Validation notes](PRUEBAS.md)

![SavePhoenix Beta 07 running on Windows in Spanish](arcade.png)

## In-app help

Press **F1** for the quick guide. The three setup steps are **Game** (backup mode and executable), **Saves** (folders or files) and **Destination** (local only, synced folder or direct Google Drive). Finish with **Save settings**.

Select a history row to enable restore. The local baseline is the last version applied or backed up here. Your game may have changed since then. The preview shows totals and up to seven affected files. Restore stops if the local save changes before confirmation.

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
- **Saves.** Choose dedicated folders or individual files. Use the same order and types on both machines. Keep individual filenames identical. Local paths may differ. A folder restore replaces its entire contents. Avoid broad folders such as Documents, AppData or a game installation.
- **Suggestions.** On request the app checks Saved Games, Documents/My Games and the default Steam library. Verify the result or enter paths yourself.
- **Local history.** Leave blank for the default cache or select a dedicated local folder that stays available offline.
- **Mode.** Automatic on exit observes the game. Manual only waits for a backup request. Disabled pauses backup and sync for that profile.

## Choose one destination

**Local only.** Leave both cloud options empty.

**Google Drive for desktop.** Set the synced folder to a separate per-game directory available offline on both devices. Keep local history separate. An updated folder means delivery to that directory. Check actual upload and download completion in the provider.

**Direct Google Drive.** You need your own desktop OAuth client. Enable the Google Drive API in Google Cloud, set up consent and add your email as a test user if required. Create a desktop application OAuth client and save its JSON as `%LOCALAPPDATA%\SavePhoenix\credentials.json` on both systems. Select **Link Google Drive**, authorize in the browser, then enable direct Drive in the profile. Use the same client, account and game name on both systems. Leave the synced folder blank. SavePhoenix requests `drive.file` and stores the refresh token in Windows Credential Manager. Never share the JSON or token. Testing projects may need renewed authorization. [Google setup](https://developers.google.com/workspace/drive/api/quickstart/python).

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
