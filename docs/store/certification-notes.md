# Notes for certification

Paste the text below the line into Partner Center, **Submission options > Notes for certification**. Replace the two `[...]` places there. Never write the demo password in this repository.

Microsoft's guide does not name a length limit for this field. If Partner Center refuses the full text, use the short one at the end.

---

LangStudyGuard teaches words, reading and listening in seven languages. It is a normal desktop app (Win32, full trust). Please sign in, because the app starts with a sign-in page.

DEMO ACCOUNT
Email: [demo account]
Password: [demo password]
The account has AI access. The server at langstudyguard.com must be reachable.

FIRST START
1. Choose English, then sign in.
2. Choose a language to study, for example Dutch.
3. The app asks "Lock the screen to study?" You can choose either answer. Nothing is locked without a yes.
4. The app asks "Open the app when Windows starts?" You can choose either answer. The Windows startup task is off until you say yes.
5. The app asks whether the fox may bring words to the screen. You can choose either answer.

STUDY LOCK (optional, off by default)
Some learners want help to finish a lesson. If they turn this on, the study page fills the screen and stays in front until the lesson is done. They first make an emergency code.
How to test: in step 3 choose "Lock the screen", then "Set my own code", type a code twice and save. On Home, press "Start learning".
How to leave at any moment: press "Emergency exit" on the study page. Type the code and press OK, or press "Leave without the code" and then Yes. The lesson ends at once and the screen is free. No reason, wait or internet connection is needed.
To turn it off: Settings > Screen lock while studying.
The lock is an ordinary full-screen window. It installs no keyboard hook and changes no Windows setting or policy. It does not replace or disable Ctrl+Alt+Del, Task Manager, the Windows sign-in screen, updates or security software. Ending the app or signing out always frees the screen.

START WITH WINDOWS (optional, off by default)
The app uses a Windows startup task. Change it in the app under Settings > Start with Windows, or in Windows under Settings > Apps > Startup. If it is turned off in Windows, the app does not turn it on again.

FOX REMINDERS AND BACKGROUND (optional, off by default)
If the learner says yes, a small fox crosses the top of the screen now and then with one word from their list. It never takes the keyboard. While this is on, closing the window leaves the app running behind a fox icon in the notification area. Right-click the icon and choose "Quit the app" to end it. If the fox is off, closing the window ends the app.

GENERATIVE AI
AI writes readings, listening exercises, sentence corrections and word suggestions. The request goes through langstudyguard.com to OpenAI. Each of these places says "Written by AI. It can be wrong." and has "Report AI content", which opens an email to the developer.
How to test: finish a vocabulary lesson, then open the reading. The label and the report button are below the text.

OTHER
- runFullTrust: the app is a Python/Tk desktop program. It needs no other capability and no administrator rights.
- The app has no purchases, ads or analytics. It does not install or update itself.
- Uninstalling removes the app, its startup task and its local data. Data in the online account stays until the user asks to delete it on langstudyguard.com/account.
- Sound uses the voices installed in Windows. If the PC has no voice for a language, listening for that language is not available and the app says so.
- Privacy Policy: langstudyguard.com/privacy, linked on the sign-in page and in Settings.

---

**Short version** (under 2,000 characters)

Desktop app (Win32, full trust) to learn words, reading and listening. It starts with a sign-in page.
DEMO: [demo account] / [demo password]. It has AI access.
FIRST START: choose English, sign in, choose Dutch. The app then asks three separate questions: study lock, start with Windows, fox reminders. All three are off without a yes and can be changed in Settings.
STUDY LOCK (optional): the study page fills the screen until the lesson is done. To test, choose "Lock the screen", "Set my own code", then press "Start learning" on Home. To leave at any moment, press "Emergency exit", then type the code, or press "Leave without the code" and Yes. It is an ordinary full-screen window: no keyboard hook, no changed Windows setting. Ctrl+Alt+Del, Task Manager and sign-out keep working.
START WITH WINDOWS (optional): a Windows startup task, also visible in Windows Settings > Apps > Startup.
FOX (optional): a small fox crosses the top of the screen with a word. While on, closing the window keeps the app behind a fox icon in the notification area. Right-click it and choose "Quit the app" to end it.
GENERATIVE AI: readings, listening exercises, sentence corrections and word suggestions, through langstudyguard.com to OpenAI. Each is labelled "Written by AI. It can be wrong." and has "Report AI content", which opens an email to the developer.
runFullTrust: Python/Tk desktop program. No administrator rights, driver, service, ads, analytics or purchases.
Uninstalling removes the app, its startup task and its local data. Privacy Policy: langstudyguard.com/privacy
