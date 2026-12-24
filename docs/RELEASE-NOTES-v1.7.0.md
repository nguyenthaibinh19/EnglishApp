# LangStudyGuard v1.7.0

> Published on 2026-12-24: [GitHub Release v1.7.0](https://github.com/nguyenthaibinh19/EnglishApp/releases/tag/v1.7.0). The release page also has the installation steps and SHA-256 values.

## New

- **New look.** The app matches langstudyguard.com: the same colours, fonts and fox, with the canal street along the foot of the main and lesson pages. Home and StudyMaster are built around your next step. The app writes its name as LangStudyGuard.
- **Your own language first.** The app asks for your own language before you sign in, then for the languages you study. You can change it at any time and open pages follow at once. The choice is kept in your account, so a sync no longer changes it back.
- **Reading questions.** Long questions and answers are shown in full. True / False / Not Given shows each label once, and you can click the words to answer. On small screens, Check answers and Emergency exit stay visible.
- **Scrolling.** The mouse wheel moves further and works over question text. It no longer changes an answer in a drop-down list by accident.

## Fixed

- **Settings.** Two changes at the same moment no longer undo each other. If the settings file cannot be written for a moment, a change made on another computer is not lost.
- **Sync.** The app could stop responding while it was syncing. Sync also stopped after a file error; now it waits and tries again.
- **Screen lock and updates.** An update no longer interrupts a locked study session. It is offered when the session ends. The emergency exit works as before.
- **Updates.** The app opens again by itself after an update. This works for updates from v1.7.0 on.
- **One app at a time.** Opening the app again brings the open window forward. Two copies can no longer overwrite each other's data.

## Good to know

- Updating from v1.6.1 or earlier can end with the message "Failed to load Python DLL". Close the message and open the app again yourself. In our upgrade test, vocabulary and progress were preserved.
- The app is not signed, so Windows SmartScreen can show a warning.
- Word meanings that are already saved are not translated when you change your own language.
- Memory use can grow while the app stays open for a long time. Closing and opening it frees the memory.
- v1.6.1 does not check for a second copy. Close it before you open v1.7.0 by hand. The built-in update does this for you.
- After going back to v1.6.1, you may have to choose your own language again.
