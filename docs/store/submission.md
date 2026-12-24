# Making and submitting the Store package

The decision is [ADR-031](../../.ai/decisions/ADR-031-microsoft-store-distribution.md). Nothing in this repository uploads or submits anything. The Owner does that in Partner Center.

## What the Owner still has to do

**Before the package can be built**

1. Open Partner Center, LangStudyGuard, **Product identity**, and copy three values into `packaging/msix/identity.json`: `Package/Identity/Name`, `Package/Identity/Publisher` and `PublisherDisplayName`. They are public once the app is in the Store.
2. Review and merge the Store pull requests, in order. Decide the version number together with the direct release. One version belongs to one commit.

**Before submitting**

3. Test the package on your own PC or a second PC (list below).
4. Make a demo account with working AI, only for Microsoft. Keep it working as long as the app is in the Store. Put the password only in Partner Center.
5. Update the Privacy Policy: name the Microsoft Store as a way to get the app, and say what happens with an AI report sent by email. A lawyer or the Owner decides whether AI requests need their own opt-in under Store Policy 10.5.2. Today the app says in Settings what is sent, but does not ask separately.
6. Confirm that AI reports may go to the public support address, and read that mailbox. Policy 11.16 requires action on reports.
7. Check that the account type in Partner Center (individual or company) fits how you publish. See Policy 10.14.
8. Fill in the age rating questions and declarations, and add the listing text and pictures from [listing.md](listing.md) and the text from [certification-notes.md](certification-notes.md).
9. Submit to a **private audience** first. After a public release this is no longer possible.

## Build

On Windows with Python 3.13 and the Windows SDK, from a clean checkout of the approved commit:

```text
python -m pip install -r requirements.txt -r packaging/msix/requirements-store.txt
python packaging/msix/build_msix.py --version X.Y.Z
```

`.env` needs `ACCOUNT_SERVER_URL`, as for `build_exe.bat`. The script stops when an identity value is empty, the checkout has changes or the server address is missing. It writes to `dist-store`:

- `LangStudyGuard_X.Y.Z.0_x64.msix`, the file to upload. It is unsigned on purpose: the Store signs it.
- `package-record.json` with the SHA-256 of the package and of the EXE, the commit and the versions of the tools. Keep it with the release record. Two builds of one commit do not give the same hash, so upload exactly the file that was tested.

## Checks that run by themselves

`.github/workflows/store-package.yml` builds a package with a **test** identity on a throwaway machine, installs it, opens it, checks where data goes, runs the Windows App Certification Kit and uninstalls it. No required test of the kit may fail. Two results are known and optional:

- **Blocked executables: fails.** The kit finds names of system programs inside Python and Tcl. It matters only for Windows in S mode.
- **DPI awareness: warning.** The app does not declare it, exactly like the direct app. Text can look less sharp on a scaled screen.

## Test on a real PC before submitting

GitHub machines cannot check these. An unsigned package cannot simply be opened on a normal PC. The easiest way that changes no security setting is a private-audience submission, installed from the Store.

| Check | Expected |
|---|---|
| Install next to the direct app | The Store app asks to close the direct app, then offers to copy its study data. The direct app still has everything. |
| Say yes to "Open with Windows", then sign out and in | The app opens. It locks only when the lock is on. |
| Turn the app off in Windows Settings > Apps > Startup | The app shows this and does not turn it on again. |
| Lock on, start studying | Emergency exit works with the code, and with "Leave without the code". |
| Ctrl+Alt+Del, Task Manager, Win+L while locked | All work as usual. |
| Fox on, close the window | Icon in the notification area. The fox crosses. Quit ends the app. |
| Two screens, and a screen at 150% | The page is usable. Emergency exit is visible. |
| Sign in with account A, then B | Each sees only its own words. |
| A reading, Report AI content | The email opens with the report. |
| Uninstall | The app does not start with Windows any more. The direct app is untouched. |

## Policies

Checked against [Microsoft Store Policies 7.20](https://learn.microsoft.com/en-us/windows/apps/publish/store-policies), effective October 22, 2026.

| Policy | How the app meets it |
|---|---|
| 10.1.1 accurate description | The listing names the lock, startup, the fox and AI. |
| 10.2 no disabled safety features | The lock is a normal window. It uses no hooks or policies. |
| 10.2.7 clean uninstall | Windows removes the package, its data and its startup task. The app writes no shortcut, service or registry key of its own outside the package. |
| 10.2.8 consent for Windows changes | The startup task is off until the learner says yes, and uses the supported API. |
| 10.3.1 test account | Demo account in the certification notes. |
| 10.5.1 privacy policy | In Partner Center, on the sign-in page and in Settings. |
| 10.5.2 opt-in for personal data | Open point 5 above. |
| 11.16 live generative AI | Label at the AI text, report button, declaration and listing text. |
