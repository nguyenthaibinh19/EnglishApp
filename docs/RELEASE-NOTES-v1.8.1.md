# LangStudyGuard v1.8.1

> Release candidate. This version is not published. Windows tests are still to be done, and the SHA-256 values are added only when the tested files exist.

## New

- **You see what syncs before you sign in.** Every sign-in form now says that words, notes, progress, study preferences and your exact right and wrong answers sync automatically. If you are already signed in, the app shows this text once after the update and starts syncing only after you choose Continue. Home can show it again with "What is synced?".
- **Online translation asks first.** The app sends a word or sentence to MyMemory, a translation service from another company, only after you choose "Allow online translation". It is off until then, also if you used an earlier version. Guest and each account decide separately on each computer. You can withdraw the permission in Settings, and studying offline works without it.
- **Your saved translations are your own.** New translations are kept apart for Guest and for each account. Settings can delete them. It can also delete the shared ones that earlier versions saved on this computer.
- **Use Guest from the first window.** You can start without an account. Guest data stays on this computer.

## Fixed

- **Answers were counted twice.** Answers that had already synced were added again to the progress shown on the computer, so a word could come back too late. Each synced answer now counts once.
- **Order of answers.** If the computer's clock went back, or two answers had the same second, the streak and the next review date could be wrong until the next sync. Answers now count in the order in which you gave them.
- **Statistics that are already wrong are corrected.** This happens when the app opens your account, without a connection in most cases. Your answers and words are not changed.
- **A very long answer no longer stops syncing.** An answer over 500 characters stays complete on that computer, and everything after it syncs. The account then shows "Partly synced" and names the word.

## Good to know

- The first time you look up a word that is not on this computer, the app may ask about online translation. If you say no, you can type the meaning yourself.
- Withdrawing the permission stops new requests. It does not delete what MyMemory already received.
- Saved translations are separate in the app but not encrypted. Somebody who uses the same Windows account can still open the files.
- A very long answer does not reach your other computers.
- In rare cases, an answer that was interrupted while it was syncing in an earlier version is still counted twice until the next sync.
- If the computer's clock is wrong, review dates follow that clock until the next sync.
- If the clock went back between many answers that have not synced yet, opening the account can take a few seconds longer until they sync.
- **Going back to v1.8.0** keeps your words, answers and settings, but brings the old behaviour back: online translation without asking, no text about syncing, double counting, and a long answer that stops syncing. Updating again corrects the statistics.
- To update, use the message inside the app. Starting a downloaded file does not replace an installed copy.
- Updating from v1.6.1 or earlier can end with the message "Failed to load Python DLL". Close the message and open the app again yourself.
- The app is not signed, so Windows SmartScreen can show a warning.
- Memory use can grow while the app stays open for a long time. Quitting and opening it frees the memory.
