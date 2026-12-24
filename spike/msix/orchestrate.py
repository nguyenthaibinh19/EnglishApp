"""EXPERIMENT. Drives the package on a throwaway Windows machine. Synthetic data only."""
import ctypes, glob, hashlib, json, os, re, shutil, sqlite3, subprocess, sys, time, traceback
from ctypes import wintypes
import comtypes, comtypes.client
from comtypes import GUID, HRESULT, IUnknown, COMMETHOD
from PIL import ImageGrab, Image

ROOT = os.getcwd()
OUT = os.path.join(ROOT, "results"); os.makedirs(OUT, exist_ok=True)
WORK = r"C:\lsgspike"; os.makedirs(WORK, exist_ok=True)
ROAM, LOCAL = os.environ["APPDATA"], os.environ["LOCALAPPDATA"]
DIRECT = os.path.join(ROAM, "langstudyguard")
INSTALLED = os.path.join(LOCAL, "langstudyguard", "langstudyguard.exe")
LINK = os.path.join(ROAM, r"Microsoft\Windows\Start Menu\Programs\Startup\langstudyguard.lnk")
V170 = os.path.join(WORK, "langstudyguard.exe")
V170_SHA = "4f442464800a93f4c0cc3fbb8660199f0add75c592fc815d197cd9214d4f32ae"
results, user32 = {}, ctypes.WinDLL("user32")
CODE = "tapviet-spike-42"


class Activation(IUnknown):
    _iid_ = GUID("{2e941141-7f97-4756-ba1d-9decde894a3d}")
    _methods_ = [COMMETHOD([], HRESULT, "ActivateApplication", (["in"], wintypes.LPCWSTR, "id"),
                 (["in"], wintypes.LPCWSTR, "args"), (["in"], ctypes.c_int, "options"),
                 (["out"], ctypes.POINTER(wintypes.DWORD), "pid"))]


def ps(command, timeout=300):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True, timeout=timeout)
    return (r.stdout + r.stderr).strip()


def launch(app, args=""):
    manager = comtypes.CoCreateInstance(GUID("{45BA127D-10A8-46EA-8AB7-56EA9078943C}"), interface=Activation)
    return manager.ActivateApplication(f"{family}!{app}", args, 0)


def alive(pid):
    return f'"{pid}"' in subprocess.run(["tasklist", "/fi", f"PID eq {pid}", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout


def running():
    out = ps("Get-CimInstance Win32_Process -Filter \"Name='langstudyguard.exe'\" | % { $_.ProcessId.ToString()+'|'+$_.ExecutablePath+'|'+$_.CommandLine }")
    return [x for x in out.splitlines() if x]


def kill():
    subprocess.run(["taskkill", "/f", "/im", "langstudyguard.exe"], capture_output=True); time.sleep(1)


def probe(mode, *rest, wait=60):
    out = os.path.join(WORK, f"{mode}-{time.time_ns()}.json")
    pid = launch("Probe", " ".join([mode, out, *rest]))
    end = time.time() + wait
    while time.time() < end and alive(pid):
        time.sleep(0.3)
    if not os.path.exists(out):
        return {"mode": mode, "error": "no answer", "still_running": alive(pid)}
    return json.load(open(out, encoding="utf-8"))


def shot(name):
    ImageGrab.grab(all_screens=True).save(os.path.join(OUT, name + ".png"))


def windows(pids=None):
    found = []
    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        pid = wintypes.DWORD(); user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pids is None or pid.value in pids:
            t, c, r = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(200), wintypes.RECT()
            user32.GetWindowTextW(h, t, 200); user32.GetClassNameW(h, c, 200); user32.GetWindowRect(h, ctypes.byref(r))
            found.append({"h": h, "title": t.value, "class": c.value, "visible": bool(user32.IsWindowVisible(h)),
                          "rect": [r.left, r.top, r.right, r.bottom], "topmost": bool(user32.GetWindowLongW(h, -20) & 8)})
        return True
    user32.EnumWindows(each, 0)
    return found


def shown(pid):
    return [w for w in windows({pid}) if w["visible"] and w["rect"][2] - w["rect"][0] > 50]


def click(x, y, right=False):
    user32.SetCursorPos(x, y); time.sleep(0.2)
    a, b = (8, 16) if right else (2, 4)
    user32.mouse_event(a, 0, 0, 0, 0); time.sleep(0.08); user32.mouse_event(b, 0, 0, 0, 0); time.sleep(0.8)


def key(vk):
    user32.keybd_event(vk, 0, 0, 0); user32.keybd_event(vk, 0, 2, 0); time.sleep(0.6)


def tree(folder):
    return {os.path.relpath(p, folder): hashlib.sha256(open(p, "rb").read()).hexdigest()
            for p in glob.glob(os.path.join(folder, "**"), recursive=True) if os.path.isfile(p)}


def step(name):
    def run(f):
        try:
            results[name] = f()
        except Exception:
            results[name] = {"error": traceback.format_exc()[-1500:]}
        print(f"\n### {name}\n" + json.dumps(results[name], indent=1, default=str, ensure_ascii=True), flush=True)
        json.dump(results, open(os.path.join(OUT, "results.json"), "w"), indent=1, default=str)
    return run


def lay_out(version):
    folder = os.path.join(WORK, "pkg-" + version)
    shutil.copytree(os.path.join(ROOT, "dist", "store"), folder)
    os.makedirs(os.path.join(folder, "Images"))
    icon = Image.open(os.path.join(ROOT, "data", "assets", "icon.png")).convert("RGBA")
    for name, size in (("StoreLogo", 50), ("Square150", 150), ("Square44", 44)):
        icon.resize((size, size)).save(os.path.join(folder, "Images", name + ".png"))
    text = open(os.path.join(ROOT, "spike", "msix", "AppxManifest.xml"), encoding="utf-8").read()
    open(os.path.join(folder, "AppxManifest.xml"), "w", encoding="utf-8").write(text.replace("@VERSION@", version))
    return folder


family = ""
package_folder = lay_out("1.8.0.0")
STATE = CACHE = ""


def store_settings(**values):
    path = os.path.join(STATE, "langstudyguard", "settings.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        old = json.load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        old = {}
    old.update(values)
    json.dump({k: v for k, v in old.items() if v is not None}, open(path, "w", encoding="utf-8"))


SIGNED_IN = dict(native="en", language="nl", study_languages=["nl"], account_token="synthetic-not-real",
                 account_username="synthetic", fox_reminder={"enabled": False})


@step("00 machine")
def _():
    return {"windows": ps("[Environment]::OSVersion.Version.ToString(); (Get-CimInstance Win32_OperatingSystem).Caption"),
            "python": sys.version, "files_in_build": sum(len(f) for _, _, f in os.walk(package_folder)),
            "bytes": sum(os.path.getsize(os.path.join(d, x)) for d, _, f in os.walk(package_folder) for x in f)}


@step("01 pack")
def _():
    kit = sorted(glob.glob(r"C:\Program Files (x86)\Windows Kits\10\bin\*\x64\makeappx.exe"))[-1]
    r = subprocess.run([kit, "pack", "/o", "/d", package_folder, "/p", os.path.join(WORK, "spike.msix")], capture_output=True, text=True)
    p = os.path.join(WORK, "spike.msix")
    return {"exit": r.returncode, "end": (r.stdout + r.stderr)[-400:], "msix_bytes": os.path.getsize(p) if os.path.exists(p) else None}


@step("02 store build without a package stops")
def _():
    p = subprocess.Popen([os.path.join(package_folder, "langstudyguard.exe")]); time.sleep(8)
    shot("02-no-package"); seen = shown(p.pid); kill()
    return {"windows": seen, "wrote_direct_data": os.path.exists(DIRECT), "installed_itself": os.path.exists(INSTALLED)}


@step("03 register")
def _():
    global family, STATE, CACHE
    said = ps(f"Add-AppxPackage -Register '{package_folder}\\AppxManifest.xml'")
    family = ps("(Get-AppxPackage LangStudyGuard.Spike).PackageFamilyName")
    STATE = os.path.join(LOCAL, "Packages", family, "LocalState")
    CACHE = os.path.join(LOCAL, "Packages", family, "LocalCache", "Roaming")
    return {"said": said, "family": family}


@step("04 facts")
def _():
    return probe("facts")


@step("05 first start on a clean account")
def _():
    pid = launch("App"); time.sleep(12); shot("05-first-start")
    r = {"alive": alive(pid), "windows": shown(pid), "processes": running(), "installed_itself": os.path.exists(INSTALLED),
         "startup_link": os.path.exists(LINK), "direct_data": os.path.exists(DIRECT),
         "local_state": sorted(tree(STATE))[:40], "redirected": sorted(tree(CACHE)) if os.path.exists(CACHE) else [],
         "startup": probe("startup", "look")}
    kill(); return r


@step("06 AppData rule for files")
def _():
    f = os.path.join(ROAM, "lsg-files"); os.makedirs(f)
    open(os.path.join(f, "old.txt"), "w").write("direct"); open(os.path.join(f, "settings.json"), "w").write("direct")
    p = probe("files", f); c = os.path.join(CACHE, "lsg-files")
    read = lambda d: {n: open(os.path.join(d, n)).read() for n in sorted(os.listdir(d))} if os.path.isdir(d) else None
    return {"probe": p, "real_folder": read(f), "private_folder": read(c)}


@step("07 crash in a database in real AppData")
def _():
    f = os.path.join(ROAM, "lsg-db"); os.makedirs(f); db = os.path.join(f, "s.db")
    c = sqlite3.connect(db); c.execute("create table t(id integer primary key,v text,pad blob)")
    c.executemany("insert into t(v,pad) values('old',zeroblob(3000))", [()] * 400); c.commit(); c.close()
    p = probe("crash", db); private = os.path.join(CACHE, "lsg-db")
    r = {"probe": p, "real_folder": sorted(os.listdir(f)), "private_folder": sorted(os.listdir(private)) if os.path.isdir(private) else None}
    copy = os.path.join(WORK, "copy.db"); shutil.copy(db, copy)
    for n in os.listdir(f):
        if n.endswith("-journal"): shutil.copy(os.path.join(f, n), copy + "-journal")
    try:
        c = sqlite3.connect(copy); r["direct_app_would_see"] = dict(c.execute("select v,count(*) from t group by v").fetchall()); c.close()
    except sqlite3.Error as e:
        r["direct_app_would_see"] = str(e)
    r["package_sees_later"] = probe("count", db)
    return r


@step("08 crash in a database in LocalState")
def _():
    f = os.path.join(STATE, "lsg-db"); os.makedirs(f); db = os.path.join(f, "s.db")
    c = sqlite3.connect(db); c.execute("create table t(id integer primary key,v text,pad blob)")
    c.executemany("insert into t(v,pad) values('old',zeroblob(3000))", [()] * 400); c.commit(); c.close()
    p = probe("crash", db)
    r = {"probe": p, "folder": sorted(os.listdir(f)), "after": probe("count", db)}
    shutil.rmtree(f); return r


@step("09 startup task")
def _():
    r = {"on": probe("startup", "on"), "off": probe("startup", "off")}
    key_ = rf"HKCU:\Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData\{family}\LangStudyGuardStartup"
    r["registry"] = ps(f"(Get-ItemProperty '{key_}' -EA SilentlyContinue | Select State,UserEnabledStartupOnce | ConvertTo-Json -Compress)")
    # State 1 is what Task Manager and Settings write when the user turns it off (observed, not documented).
    ps(f"Set-ItemProperty '{key_}' State 1")
    r["user_said_no_then_app_asks"] = probe("startup", "on")
    ps(f"Set-ItemProperty '{key_}' State 0")
    return r


@step("10 speech without PowerShell")
def _():
    return probe("speech")


@step("11 signed-in home, second start, close")
def _():
    kill(); store_settings(**SIGNED_IN)
    a = launch("App"); time.sleep(12); shot("11-home"); first = shown(a)
    b = launch("App"); time.sleep(6); r = {"first": first, "second_start_ended": a == b or not alive(b), "first_alive": alive(a), "processes": running()}
    shot("11-second")
    kill(); return r


@step("12 lock: never chosen, then chosen, exit without a code")
def _():
    r = {"enroll": probe("enroll", CODE)}
    a = launch("App", "--lock"); time.sleep(12); shot("12-lock-not-chosen"); r["not_chosen"] = shown(a); kill()
    store_settings(screen_lock=True)
    a = launch("App", "--lock"); time.sleep(14); shot("12-locked"); r["chosen"] = shown(a)
    w, h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    click(w - 80, h - 32); time.sleep(2); shot("12-exit-question"); r["question"] = shown(a)
    key(0x59); time.sleep(4)  # Y
    if alive(a):
        key(0x25); key(0x0D); time.sleep(4)
    shot("12-after-exit"); r["ended"] = not alive(a); kill()
    store_settings(screen_lock=False); return r


@step("13 fox off, then on: tray icon, close to tray, quit")
def _():
    class Id(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("h", wintypes.HWND), ("id", wintypes.UINT), ("g", ctypes.c_byte * 16)]
    def icon(pid):
        for w in windows({pid}):
            if w["class"].startswith("LangStudyGuardTray"):
                rect = wintypes.RECT(); i = Id(ctypes.sizeof(Id), w["h"], 1)
                hr = ctypes.windll.shell32.Shell_NotifyIconGetRect(ctypes.byref(i), ctypes.byref(rect))
                return {"window": w["h"], "registered": hr == 0, "hr": hr, "rect": [rect.left, rect.top, rect.right, rect.bottom]}
    r = {}
    a = launch("App"); time.sleep(11); r["icon_when_declined"] = icon(a); kill()
    store_settings(fox_reminder={"enabled": True, "minutes": 15})
    a = launch("App"); time.sleep(11); shot("13-fox-on"); r["icon_when_accepted"] = icon(a)
    main = [w for w in shown(a)][0]; user32.PostMessageW(main["h"], 0x10, 0, 0); time.sleep(3)
    r["after_close"] = {"alive": alive(a), "visible_windows": shown(a)}; shot("13-hidden")
    t = icon(a)["window"]; user32.PostMessageW(t, 0x8001, 0, 0x0202); time.sleep(3)
    r["after_icon_click"] = shown(a)
    user32.PostMessageW([w for w in shown(a)][0]["h"], 0x10, 0, 0); time.sleep(2)
    w, h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1); user32.SetCursorPos(w // 2, h // 2)
    user32.PostMessageW(t, 0x8001, 0, 0x0205); time.sleep(2); shot("13-menu")
    key(0x26); key(0x0D); time.sleep(5)  # last item: Quit
    r["after_quit"] = {"alive": alive(a), "tray_window_left": icon(a)}
    kill(); store_settings(fox_reminder={"enabled": False}); return r


@step("14 official v1.7.0 next to the Store build")
def _():
    got = hashlib.sha256(open(V170, "rb").read()).hexdigest(); assert got == V170_SHA, got
    env = {**os.environ, "HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9"}
    r = {"sha": got, "store_running_first": None}
    s = launch("App"); time.sleep(10)
    subprocess.Popen([V170], env=env); time.sleep(20); shot("14-both")
    r["store_first_then_v170"] = {"store_alive": alive(s), "processes": running(), "direct_installed": os.path.exists(INSTALLED)}
    subprocess.run(["taskkill", "/f", "/pid", str(s)], capture_output=True); time.sleep(2)
    r["probe_sees_direct"] = probe("facts").get("direct_running")
    b = launch("App"); time.sleep(8); shot("14-store-refuses"); r["store_after_v170"] = shown(b)
    kill(); r["probe_after_close"] = probe("facts").get("direct_running"); return r


@step("15 migration")
def _():
    # Synthetic study data, and synthetic secrets that must stay behind.
    base = os.path.join(DIRECT, "languages", "nl")
    json.dump([{"synthetic": i} for i in range(25)], open(os.path.join(base, "progress.json"), "w"))
    open(os.path.join(base, "attempts.jsonl"), "w").write("".join(json.dumps({"synthetic": i}) + "\n" for i in range(300)))
    os.makedirs(os.path.join(DIRECT, "accounts", "7"), exist_ok=True)
    open(os.path.join(DIRECT, "accounts", "7", "account_study.db"), "wb").write(b"SECRET-OUTBOX")
    json.dump({**SIGNED_IN, "account_token": "SECRET-TOKEN", "screen_lock": True, "fox_reminder": {"enabled": True}},
              open(os.path.join(DIRECT, "settings.json"), "w"))
    before = tree(DIRECT); store = os.path.join(STATE, "langstudyguard")
    shutil.rmtree(store)
    r = {"stopped": probe("migrate", "3"), "store_folder_after_stop": os.path.exists(store),
         "originals_same_after_stop": tree(DIRECT) == before}
    r["retry"] = probe("migrate"); new = tree(store)
    r["originals_same"] = tree(DIRECT) == before
    r["copies_same"] = all(before[n] == new[n] for n in new if n != "settings.json")
    r["copied"] = len(new); r["settings"] = json.load(open(os.path.join(store, "settings.json")))
    r["secrets_found"] = [n for n in new if b"SECRET" in open(os.path.join(store, n), "rb").read()]
    r["second_try"] = probe("migrate").get("error", "")[-120:]
    a = launch("App"); time.sleep(10); shot("15-after-migration"); kill()
    r["vocab_same_after_app_start"] = tree(store).get(r"languages\nl\vocab.json") == before[r"languages\nl\vocab.json"]
    r["originals_same_after_app_start"] = tree(DIRECT) == before; return r


@step("16 update while the app runs")
def _():
    store_settings(**SIGNED_IN); newer = lay_out("1.8.1.0")
    probe("startup", "on")
    a = launch("App"); time.sleep(9); before = tree(os.path.join(STATE, "langstudyguard", "languages"))
    r = {"plain": ps(f"Add-AppxPackage -Register '{newer}\\AppxManifest.xml'")[-500:], "app_alive": alive(a),
         "version": ps("(Get-AppxPackage LangStudyGuard.Spike).Version")}
    r["forced"] = ps(f"Add-AppxPackage -ForceApplicationShutdown -Register '{newer}\\AppxManifest.xml'")[-500:]
    time.sleep(3); r["app_alive_after_forced"] = alive(a); r["version_after"] = ps("(Get-AppxPackage LangStudyGuard.Spike).Version")
    r["data_same"] = tree(os.path.join(STATE, "langstudyguard", "languages")) == before
    r["startup_choice_after"] = probe("startup", "look"); r["processes"] = running(); kill(); return r


@step("17 certification kit")
def _():
    kit = r"C:\Program Files (x86)\Windows Kits\10\App Certification Kit\appcert.exe"
    full = ps("(Get-AppxPackage LangStudyGuard.Spike).PackageFullName"); report = os.path.join(WORK, "wack.xml")
    subprocess.run([kit, "reset"], capture_output=True, timeout=120)
    p = subprocess.run([kit, "test", "-packagefullname", full, "-reportoutputpath", report], capture_output=True, text=True, timeout=1500)
    if not os.path.exists(report):
        return {"exit": p.returncode, "said": (p.stdout + p.stderr)[-1500:]}
    text = open(report, encoding="utf-8", errors="replace").read(); shutil.copy(report, OUT)
    tests = re.findall(r'<TEST [^>]*NAME="([^"]+)"[^>]*?(?:OPTIONAL="(\w+)")?[^>]*>.*?<RESULT><!\[CDATA\[(\w+)', text, re.S)
    return {"overall": re.findall(r'OVERALL_RESULT="(\w+)"', text), "tests": tests, "messages": re.findall(r'<MESSAGE TEXT="([^"]{0,220})', text)[:40]}


@step("18 uninstall")
def _():
    before = tree(DIRECT); kill()
    said = ps("Get-AppxPackage LangStudyGuard.Spike | Remove-AppxPackage"); time.sleep(3)
    return {"said": said, "still_registered": ps("(Get-AppxPackage LangStudyGuard.Spike).Name"),
            "package_data_left": os.path.exists(STATE), "direct_data_same": tree(DIRECT) == before,
            "direct_app_left": os.path.exists(INSTALLED), "direct_startup_link_left": os.path.exists(LINK)}
