# LangStudyGuard v1.8.0

> Published on 2026-12-24: [GitHub Release v1.8.0](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.8.0). The release page also has the installation steps and SHA-256 values.

## New

- **The screen lock is your choice.** Settings on Home can turn it on or off. With the lock off, the app opens its normal Home page when Windows starts, you can leave a study page at any time, and you need no emergency code. If you already use the lock, nothing changes until you turn it off. A new learner is asked once.
- **Fox reminders.** If you say yes, a fox cycles along the top of the screen now and then with a word you have saved. About one visit in three asks you for the word instead. It stays away during study, in full-screen apps and when you are not at the computer. It does not change your progress or review dates. You can choose about every 60, 30 or 15 minutes, give the fox the day off, or turn it off in Settings.
- **An icon next to the clock while the fox is on.** Closing the window then leaves the app running. Click the icon to open the app. Right-click it to call the fox, give it the day off, or quit. Without the fox, closing the window ends the app as before.
- **Easier to find.** The app is now in the Start Menu: press the Windows key and type LangStudyGuard. This also works after an update. A new installation asks whether you want an icon on the desktop.

The lock and the fox are separate choices. Both stay on this computer and are not sent to your account.

## Changed

- If the app file was deleted but the shortcut that opens it with Windows was still there, the app could not be installed again. Now it can. Your words and progress are kept.
- If the settings file is damaged or cannot be read, the app does not lock the screen and the fox does not come.
- Emergency exit is shown only while the screen is really locked.

## Good to know

- Going back to v1.7.0 brings the lock back if this computer has an emergency code, because v1.7.0 does not know the new setting. Make sure you know your code first.
- Turning the lock off does not remove the Startup shortcut. The app still opens with Windows, without locking.
- If you deleted the Startup shortcut, the app does not create it again.
- To update, use the message inside the app. Starting a downloaded file does not replace an installed copy.
- The app looks for a new version when it starts. If the fox keeps it running for days, quit and open it to check.
- Updating from v1.6.1 or earlier can end with the message "Failed to load Python DLL". Close the message and open the app again yourself.
- The app is not signed, so Windows SmartScreen can show a warning.
- Memory use can grow while the app stays open for a long time. Quitting and opening it frees the memory.
