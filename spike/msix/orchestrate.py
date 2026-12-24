"""EXPERIMENT. Drives the package on a throwaway Windows machine. Synthetic data only."""
import ctypes, glob, hashlib, json, os, re, shutil, sqlite3, subprocess, sys, time, traceback
from ctypes import wintypes
import base64, io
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
PHASE, KIND = sys.argv[1], os.environ.get("SPIKE_KIND") or open(os.path.join(WORK, "kind")).read().strip()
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
    exe = os.path.join(location(), "lsgprobe.exe")
    said = ps(f"Invoke-CommandInDesktopPackage -PackageFamilyName '{family}' -AppId App -Command '{exe}' -Args '{' '.join([mode, out, *rest])}'")
    end = time.time() + wait
    while time.time() < end:
        try:
            return json.load(open(out, encoding="utf-8"))
        except (OSError, ValueError):
            time.sleep(0.4)
    return {"mode": mode, "error": "no answer", "said": said[-400:]}


def location():
    return ps("(Get-AppxPackage LangStudyGuard.Spike).InstallLocation")


def shot(name):
    picture, buffer = ImageGrab.grab(all_screens=True).convert("RGB"), io.BytesIO()
    picture.save(buffer, "JPEG", quality=45)
    print(f"IMAGE {name} " + base64.b64encode(buffer.getvalue()).decode(), flush=True)  # synthetic screens only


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


def step(name, phase="main"):
    def run(f):
        if phase != PHASE:
            return
        try:
            results[name] = f()
        except Exception:
            results[name] = {"error": traceback.format_exc()[-1500:]}
        print(f"\n### {name}\n" + json.dumps(results[name], indent=1, default=str, ensure_ascii=True), flush=True)
        json.dump(results, open(os.path.join(OUT, f"results-{PHASE}.json"), "w"), indent=1, default=str)
    return run


def lay_out(version):
    folder = os.path.join(WORK, "pkg-" + version)
    if os.path.exists(folder):
        return folder
    shutil.copytree(os.path.join(ROOT, "dist", "store"), folder)
    os.makedirs(os.path.join(folder, "Images"))
    icon = Image.open(os.path.join(ROOT, "data", "assets", "icon.png")).convert("RGBA")
    for name, size in (("StoreLogo", 50), ("Square150", 150), ("Square44", 44)):
        icon.resize((size, size)).save(os.path.join(folder, "Images", name + ".png"))
    text = open(os.path.join(ROOT, "spike", "msix", "AppxManifest.xml"), encoding="utf-8").read()
    open(os.path.join(folder, "AppxManifest.xml"), "w", encoding="utf-8").write(text.replace("@VERSION@", version).replace(
        "@PUBLISHER@", "CN=LangStudyGuard Spike" + (", OID.2.25.311729368913984317654407730594956997722=1" if KIND == "installed" else "")))
    return folder


family = ""


def find_package():
    global family, STATE, CACHE
    family = ps("(Get-AppxPackage LangStudyGuard.Spike).PackageFamilyName")
    STATE = os.path.join(LOCAL, "Packages", family, "LocalState")
    CACHE = os.path.join(LOCAL, "Packages", family, "LocalCache", "Roaming")


package_folder = lay_out("1.8.0.0")
STATE = CACHE = ""
if PHASE == "after":
    find_package()


def pack(version):
    kit = sorted(glob.glob(r"C:\Program Files (x86)\Windows Kits\10\bin\*\x64\makeappx.exe"))[-1]
    p = os.path.join(WORK, f"spike-{version}.msix")
    r = subprocess.run([kit, "pack", "/o", "/d", lay_out(version), "/p", p], capture_output=True, text=True)
    return {"exit": r.returncode, "end": (r.stdout + r.stderr)[-200:], "file": p, "msix_bytes": os.path.getsize(p) if os.path.exists(p) else None}


def install(version, force=False):
    extra = " -ForceApplicationShutdown" if force else ""
    if KIND == "loose":
        return ps(f"Add-AppxPackage{extra} -Register '{lay_out(version)}\\AppxManifest.xml'")[-600:]
    return ps(f"Add-AppxPackage{extra} -AllowUnsigned -Path '{pack(version)['file']}'")[-600:]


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


@step("01 pack", "before")
def _():
    r = pack("1.8.0.0")
    if KIND == "installed":
        r["install"] = install("1.8.0.0")
        r["found"] = ps("Get-AppxPackage LangStudyGuard.Spike | Select PackageFullName,SignatureKind,InstallLocation | ConvertTo-Json -Compress")
    else:
        r["register"] = install("1.8.0.0")
    return r


@step("02 store build without a package stops")
def _():
    p = subprocess.Popen([os.path.join(package_folder, "langstudyguard.exe")]); time.sleep(8)
    shot("02-no-package"); seen = shown(p.pid); kill()
    return {"windows": seen, "wrote_direct_data": os.path.exists(DIRECT), "installed_itself": os.path.exists(INSTALLED)}


@step("03 register")
def _():
    said = ps(f"Add-AppxPackage -Register '{package_folder}\\AppxManifest.xml'") if KIND == "loose" else "already installed"
    find_package()
    return {"said": said, "family": family, "location": location(), "kind": ps("$p = Get-AppxPackage LangStudyGuard.Spike; \"$($p.SignatureKind) dev=$($p.IsDevelopmentMode)\"")}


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
    startup = os.path.join(ROAM, r"Microsoft\Windows\Start Menu\Programs\Startup")
    r = {"probe": p, "real_folder": read(f), "private_folder": read(c),
         "new_folder_is_real": os.path.exists(os.path.join(ROAM, "lsg-newdir")), "new_folder_is_private": os.path.exists(os.path.join(CACHE, "lsg-newdir")),
         "local_file_is_real": os.path.exists(os.path.join(LOCAL, "lsg-local.txt")),
         "startup_file_is_real": os.path.exists(os.path.join(startup, "lsg-test.url")),
         "registry_is_real": "package" in ps("(Get-ItemProperty HKCU:\\Software\\LsgSpike -EA SilentlyContinue).a"),
         "everything_private": sorted(tree(os.path.dirname(CACHE)))[:20]}
    if r["startup_file_is_real"]:
        os.remove(os.path.join(startup, "lsg-test.url"))
    return r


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


@step("10b diagnostics with today's PowerShell voices")
def _():
    kill(); launch("App", "--check"); time.sleep(25)
    path = os.path.join(STATE, "langstudyguard", "diagnostics_last.txt")
    return open(path, encoding="utf-8").read().splitlines() if os.path.exists(path) else "no report"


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
    aware = ctypes.c_int(); handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, a)
    r["dpi_awareness_call"] = ctypes.windll.shcore.GetProcessDpiAwareness(handle, ctypes.byref(aware)); r["dpi_awareness_of_app"] = aware.value
    subprocess.run(["taskkill", "/f", "/im", "explorer.exe"], capture_output=True); time.sleep(4)
    if "explorer.exe" not in subprocess.run(["tasklist"], capture_output=True, text=True).stdout:
        subprocess.Popen("explorer.exe")
    time.sleep(8); r["icon_after_explorer_restart"] = icon(a)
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
    r["v170_windows"] = [w for w in windows() if w["visible"] and w["class"] in ("TkTopLevel", "#32770")]
    r["v170_data_written"] = len(tree(DIRECT)) if os.path.isdir(DIRECT) else 0
    kill(); subprocess.Popen([INSTALLED if os.path.exists(INSTALLED) else V170], env=env); time.sleep(15); shot("14-v170-alone")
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


@step("16 update while the app runs", "after")
def _():
    store_settings(**SIGNED_IN)
    probe("startup", "on")
    a = launch("App"); time.sleep(9); before = tree(os.path.join(STATE, "langstudyguard", "languages"))
    r = {"plain": install("1.8.1.0"), "app_alive": alive(a),
         "version": ps("(Get-AppxPackage LangStudyGuard.Spike).Version")}
    r["forced"] = install("1.8.1.0", force=True)
    time.sleep(3); r["app_alive_after_forced"] = alive(a); r["version_after"] = ps("(Get-AppxPackage LangStudyGuard.Spike).Version")
    r["data_same"] = tree(os.path.join(STATE, "langstudyguard", "languages")) == before
    r["startup_choice_after"] = probe("startup", "look"); r["processes"] = running(); kill(); return r


@step("17 certification kit", "after")
def _():
    kit = r"C:\Program Files (x86)\Windows Kits\10\App Certification Kit\appcert.exe"
    full = ps("(Get-AppxPackage LangStudyGuard.Spike).PackageFullName"); report = os.path.join(WORK, "wack.xml")
    subprocess.run([kit, "reset"], capture_output=True, timeout=120)
    p = subprocess.run([kit, "test", "-packagefullname", full, "-reportoutputpath", report], capture_output=True, text=True, timeout=1500)
    if not os.path.exists(report):
        return {"exit": p.returncode, "said": (p.stdout + p.stderr)[-1500:]}
    text = open(report, encoding="utf-8", errors="replace").read(); shutil.copy(report, OUT)
    tests = re.findall(r'<TEST [^>]*NAME="([^"]+)"[^>]*?(?:OPTIONAL="(\w+)")?[^>]*>.*?<RESULT><!\[CDATA\[(\w+)', text, re.S)
    return {"overall": re.findall(r'OVERALL_RESULT="(\w+)"', text), "tests": tests, "messages": [m for m in re.findall(r'<MESSAGE TEXT="([^"]{0,260})', text) if "blocked executable" not in m and "Launch Process" not in m][:30], "blocked_count": text.count("blocked executable reference")}


@step("18 uninstall", "after")
def _():
    before = tree(DIRECT); kill()
    said = ps("Get-AppxPackage LangStudyGuard.Spike | Remove-AppxPackage"); time.sleep(3)
    return {"said": said, "still_registered": ps("(Get-AppxPackage LangStudyGuard.Spike).Name"),
            "package_data_left": os.path.exists(STATE), "direct_data_same": tree(DIRECT) == before,
            "direct_app_left": os.path.exists(INSTALLED), "direct_startup_link_left": os.path.exists(LINK)}
