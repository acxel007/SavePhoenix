# SavePhoenix • Windows Beta 04

[Español](README.md) · **English** · [Português](README.pt.md) · [Download ZIP](https://github.com/acxel007/SavePhoenix/archive/refs/heads/main.zip)

Back up PC game saves, try a different path in a game and restore previous progress. Free testing is open for a limited period with no end date set. This build has no expiration lock.

## First run

1. Extract the ZIP to a permanent folder. Install [Python 3.11 or newer](https://www.python.org/downloads/windows/) with Tk and the Python launcher.
2. Open **Iniciar.cmd**. Choose English at the top. The app remembers your selection for future launches and for **Demostracion.cmd**, an offline demo using temporary files. Windows controls may follow your system language.
3. Create two unrelated folders, SavesDemo and BackupDemo. Put a text file containing “Level 1” in SavesDemo. Use **Add game**, name the game Demo, then choose SavesDemo and BackupDemo. Decline direct Drive linking for this exercise.
4. Click **Back up now**, edit the text to “Level 2” and back up again. Select the earlier row and click **Restore selected version**. Verify the file says “Level 1”.

**Close the game before restoring. The entire save folder is replaced.** The old folder stays beside it with a .previa- suffix. Keep an independent copy. Never select a whole user profile or Documents folder. Use small, dedicated folders and trusted backups only. ZIPs are unencrypted and kept indefinitely.

## Playing and switching devices

Use the two checkboxes independently to restore before launch and back up on exit. Start the game's own EXE through SavePhoenix and keep the app open. Launchers that exit early can trigger a backup too soon.

For trial mode, pause other cloud services first. Choose **Back up and start trial mode**. After playing, close the game and select **End trial**. Yes restores the previous folder, No keeps your changes and Cancel continues the trial. Server progress and achievements are unaffected.

Use a dedicated synced folder per game and wait for sync to finish before switching devices. For direct Google Drive access, enable Drive API in [Google Cloud](https://console.cloud.google.com/), configure consent, add your test user and request the drive.file scope. Create a desktop OAuth client. Put its JSON next to Partidas.py as credentials.json on both PCs. Never share it. Run **PrepararGoogle.cmd**, then **Link Google Drive** before adding the game. Use the same account, project and game name on both devices. Changing languages does not rename games.

Sync both devices before resolving conflicts. On one device select a row marked Branch and choose **Continue from this branch**. Both backups remain available. Sync the other device before playing. Missing backups must be recovered before automatic restore can resume.

[Report a bug](https://github.com/acxel007/SavePhoenix/issues/new) with language, Windows and Python versions, game, steps and expected vs actual results. Remove personal paths, credentials and save data. Automated testing uses simulated Drive and UI controls. Real Windows and Google sign-in testing is still needed.
