# SavePhoenix · Beta privada - Rescate 01 · Private test for 3–5 volunteers

[Español](TESTERS-PRIVADOS.md) · [Quick test in Spanish](../PRUEBA-RAPIDA.md) · [Full English guide](../GUIDE.en.md)

**Your goal in 10–15 minutes is to recover a made-up text file on your own.** You can stop at any time. The basic test requires a Windows 10 or 11 x64 PC. A USB drive, a second device and an upgrade are optional and may take longer. These steps still need testing on physical devices.

## Before you start

- Use the standard portable package you received privately. Extract everything into a new folder, open `SavePhoenix.exe` and record the version in the title, for example `Beta privada - Rescate 01`. GitHub’s **Code** ZIP contains source code. If Windows blocks the program, stop and note the block. Leave security protections enabled.
- Use a test Windows user and a new game profile. Another copy of the portable app shares the same Windows user’s settings. If Demo already exists or you see real data, stop and switch to a fresh test user.
- Leave Google disconnected. Google-Test is for the authorized maintainer only and must never be distributed. This test provides no public Drive access. Nobody should ask you for Google JSON files, passwords, tokens, absolute paths, account details or real saves.
- Metrics are voluntary. You can decline and use a clock. If enabled before adding the game, metrics summarize attempts, outcomes and duration ranges for this session. Exiting discards the summary. Minimizing keeps the session open. You can turn off and clear metrics in Settings. Delete exported files separately.

## Basic test

Time each task roughly from the first action to the visible result. If something fails, keep the files locally and fill in the checklist. Stop if you do not recognize a destination.

1. **Prepare · 2 min.** Create a new local folder named `DemoNivel` outside the app and synced folders. Save `nivel.txt` inside it with the text `Nivel 1`. Close the editor after every change.
2. **Add · 2 min.** Choose **Add** and enter `Demo`. Use **+ Folder** to select `DemoNivel`. Choose **When I click Back up now** and **Only on this PC**. Keep the default history and save without an executable. Demo should appear without asking for an account.
3. **Back up · 2 min.** Click **Back up now** and confirm the game is closed. Change the text to `Nivel 2`, close the editor and back up again. History should show two versions. Identify the second by date.
4. **Cancel and restore · 3 min.** Select the first version and click **Restore selected version**. Cancel and verify that `Nivel 2` remains. Close the editor. Repeat, check the destination is your test folder and confirm. Expect `Nivel 1` in the file, `Nivel 2` in the sibling folder ending in `.previa-…` and both versions in History.
5. **Repeat · 2 min.** Exit SavePhoenix completely and reopen it. With the editor closed, restore the second version. Verify `Nivel 2` and record both results.

In the profile with two versions, click **Recovery & USB → Import SavePhoenix ZIP**. Expect an empty-history warning before file selection. Close the warning and check that both versions remain.

## Optional checks

- **Physical USB drive.** Use **Recovery & USB → Export backup** to export the second version to an empty folder on the drive. Wait for success and safely eject it. Reconnect and check for a `PG-…zip` file. ZIPs are unencrypted. Keep the original private.
- **PC ↔ Legion Go.** On the second device use a test user, a fresh Demo profile, empty history and another `DemoNivel` folder with `nivel.txt` containing `Inicio`. Match the location ID using **Change ID**. Close the editor and use **Recovery & USB → Import SavePhoenix ZIP**. Expect `Inicio` until you explicitly restore the imported version. Verify `Nivel 2`. For the return trip, back up `Nivel 3` on the Legion Go, export to another USB folder and repeat on the PC under a fresh Windows user. Verify `Nivel 3` and check that the original user’s history is intact. Never clear history to import.
- **Remove or update the portable app.** Keep independent copies of the test text and backup ZIP. Exit the app. Only if saves and history are outside the app folder, rename that folder to simulate removal without deleting anything. Extract the standard package into a new folder and open it as the same user. Check Demo, the versions and one restore. Record “reinstall” for the same version. Only record “upgrade” if you received another authorized version and recorded both versions. Leave user data intact and run only one copy at a time.

## Private feedback form

Copy only this form into the private channel agreed with the person who invited you. Leave out personal information. Note any step where you needed help. Use **Pass / Fail / Blocked / Untested**.

| Detail or task | Result | Approximate time or details |
|---|---|---|
| Version and Windows 10/11 | | Optional device type, laptop / desktop / handheld |
| Add Demo | | |
| Back up | | |
| Cancel without changes | | |
| Restore and verify previous copy | | |
| Repeat after restarting | | |
| USB / outbound / return | | Record separately |
| Reinstall / upgrade | | Versions |
| Blocker or help | | Step, expected and actual result, whether it repeats |
| Free comment | | Which button or message would you change? |
| Optional anonymized screenshot | | Omit if unsure |

**Optional local report.** In **Report a problem → Review and export**, review the full text. Leave photos and metrics unchecked. Choose **Save local ZIP (text only)** with a new filename outside saves, imports, backups and synced folders. Open the ZIP and compare `diagnostico.txt` with the preview. If they differ, keep it private. To include active metrics with data, review the JSON and opt in separately. Review it again if it changes. Original photos may expose visible text and EXIF/GPS metadata. If you choose to share a screenshot, send only a separate anonymized copy with metadata removed. Nothing is sent automatically. There is no configured mailbox. Avoid the public GitHub form for this test.

## For the coordinator

Keep one anonymous form per participant and version. **Go** requires at least three distinct participants, documented repeat runs, recovery of 100% of the test data tried and zero open P1/P2 data loss or privacy issues. **No-go** if any criterion fails or evidence is missing. Document the incident, fix it and repeat the affected steps with fresh test data. Untested scenarios remain pending and cannot establish hardware compatibility.

### Facebook invitation · unpublished draft

> Looking for 3–5 volunteers with Windows 10 or 11 x64 to try SavePhoenix privately. Can you spend 10–15 minutes backing up and restoring a made-up text file and telling me where you got stuck? No games or Google account needed. USB and Legion Go are optional. If interested, message me privately without attachments or personal details.
