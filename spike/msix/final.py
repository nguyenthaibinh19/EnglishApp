"""EXPERIMENT. Drives the reviewed Store code on a throwaway machine. Synthetic data only."""
import base64, ctypes, glob, hashlib, io, json, os, subprocess, sys, time, traceback
from ctypes import wintypes
import comtypes, comtypes.client
from comtypes import GUID, HRESULT, IUnknown, COMMETHOD
from PIL import ImageGrab
sys.path.insert(0, "app")
u = ctypes.WinDLL("user32"); ROAM, LOCAL = os.environ["APPDATA"], os.environ["LOCALAPPDATA"]
DIRECT = os.path.join(ROAM, "langstudyguard"); CODE = "tapviet-spike-42"


class Activation(IUnknown):
    _iid_ = GUID("{2e941141-7f97-4756-ba1d-9decde894a3d}")
    _methods_ = [COMMETHOD([], HRESULT, "ActivateApplication", (["in"], wintypes.LPCWSTR, "id"),
                 (["in"], wintypes.LPCWSTR, "args"), (["in"], ctypes.c_int, "options"),
                 (["out"], ctypes.POINTER(wintypes.DWORD), "pid"))]


def ps(c):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", c], capture_output=True, text=True, timeout=300)
    return (r.stdout + r.stderr).strip()


def launch(args="", wait=12):
    m = comtypes.CoCreateInstance(GUID("{45BA127D-10A8-46EA-8AB7-56EA9078943C}"), interface=Activation)
    pid = m.ActivateApplication(f"{family}!App", args, 0); time.sleep(wait); return pid


def alive(pid):
    return f'"{pid}"' in subprocess.run(["tasklist", "/fi", f"PID eq {pid}", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout


def kill():
    subprocess.run(["taskkill", "/f", "/im", "langstudyguard.exe"], capture_output=True); time.sleep(1.5)


def shot(name):
    p, b = ImageGrab.grab().convert("RGB"), io.BytesIO(); p.save(b, "JPEG", quality=55)
    print(f"IMAGE {name} " + base64.b64encode(b.getvalue()).decode(), flush=True)


def key(vk, n=1):
    for _ in range(n):
        u.keybd_event(vk, 0, 0, 0); time.sleep(0.04); u.keybd_event(vk, 0, 2, 0); time.sleep(0.35)


def text(s):
    for c in s:
        k = u.VkKeyScanW(ord(c)); u.keybd_event(k & 255, 0, 0, 0); u.keybd_event(k & 255, 0, 2, 0); time.sleep(0.04)
    time.sleep(0.3)


def click(x, y):
    u.SetCursorPos(x, y); time.sleep(0.2); u.mouse_event(2, 0, 0, 0, 0); time.sleep(0.08); u.mouse_event(4, 0, 0, 0, 0); time.sleep(1)


def tree(f):
    return {os.path.relpath(p, f): hashlib.sha256(open(p, "rb").read()).hexdigest() for p in glob.glob(os.path.join(f, "**"), recursive=True) if os.path.isfile(p)}


def startup():
    return ps(rf"(Get-ItemProperty 'HKCU:\Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData\{family}\LangStudyGuardStartup' -EA SilentlyContinue).State")


def settings(**new):
    p = os.path.join(STATE, "settings.json"); old = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    if new:
        old.update(new); json.dump(old, open(p, "w", encoding="utf-8"))
    return {k: v for k, v in old.items() if "token" not in k}


def step(name):
    def run(f):
        try: r = f()
        except Exception: r = {"error": traceback.format_exc()[-900:]}
        print(f"### {name}\n{json.dumps(r, indent=1, ensure_ascii=True)}", flush=True)
    return run


record = json.load(open("dist-store/package-record.json"))
print(ps(f"Add-AppxPackage -AllowUnsigned -Path dist-store/{record['file']}"))
family = ps(f"(Get-AppxPackage {record['package_name']}).PackageFamilyName")
STATE = os.path.join(LOCAL, "Packages", family, "LocalState", "langstudyguard")
TAB, ENTER = 9, 13


@step("1 copy question")
def _():
    base = os.path.join(DIRECT, "languages", "nl"); os.makedirs(base); os.makedirs(os.path.join(DIRECT, "accounts", "7"))
    json.dump(json.load(open("data/starters/nl.json", encoding="utf-8")) if os.path.exists("data/starters/nl.json") else json.load(open("data/vocab.json", encoding="utf-8")), open(os.path.join(base, "vocab.json"), "w"))
    json.dump({"words": {}, "days": {}}, open(os.path.join(base, "progress.json"), "w")); open(os.path.join(base, "attempts.jsonl"), "w").write('{"synthetic": 1}\n')
    open(os.path.join(DIRECT, "accounts", "7", "account_study.db"), "wb").write(b"SECRET-OUTBOX")
    json.dump({"native": "en", "language": "nl", "study_languages": ["nl"], "account_token": "SECRET-TOKEN", "screen_lock": True, "fox_reminder": {"enabled": True}}, open(os.path.join(DIRECT, "settings.json"), "w"))
    before = tree(DIRECT); launch(); shot("1-copy-question"); key(ENTER); time.sleep(8); shot("1-after-copy")
    new = tree(STATE)
    r = {"originals_same": tree(DIRECT) == before, "copied": sorted(new), "settings": settings(),
         "secrets": [n for n in new if b"SECRET" in open(os.path.join(STATE, n), "rb").read()]}
    kill(); return r


@step("2 consent questions")
def _():
    settings(account_token="synthetic-not-real", account_username="synthetic", fox_reminder={"enabled": False})
    pid = launch(); shot("2-lock-question"); r = {"startup_before": startup()}
    click(272, 148); shot("2-code-source"); click(218, 159)
    click(218, 184); text(CODE); click(218, 267); text(CODE); shot("2-code"); click(351, 361); time.sleep(3); shot("2-startup-question")
    click(100, 65); key(TAB); key(ENTER); time.sleep(8); shot("2-home")
    r.update(settings=settings(), startup_after=startup(), alive=alive(pid)); kill(); return r


@step("3 locked page and exit without the code")
def _():
    if settings().get("screen_lock") is not True: return {"skipped": "no lock choice"}
    pid = launch("--lock", 14); shot("3-locked"); w, h = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    r = {"screen": [w, h], "alive": alive(pid)}
    click(942, 736); shot("3-exit"); click(520, 432); time.sleep(1); shot("3-sure")
    key(ord("Y")); time.sleep(4); shot("3-after"); r["alive_after"] = alive(pid); kill(); return r


@step("4 settings")
def _():
    def look(name):
        launch(); h = u.FindWindowW(None, "LangStudyGuard"); u.SetWindowPos(h, 0, 0, 0, 0, 0, 5); time.sleep(1)
        click(475, 679); time.sleep(3); d = u.FindWindowW(None, "Settings"); u.SetWindowPos(d, 0, 200, 0, 0, 0, 5); time.sleep(1); u.SetCursorPos(480, 300)
        for i in range(4):
            shot(f"4-{name}-{i}")
            for _ in range(6): u.mouse_event(0x800, 0, 0, ctypes.c_ulong(-120 & 0xFFFFFFFF), 0); time.sleep(0.1)
            time.sleep(1)
        kill()
    look("yes"); r = {"startup": startup()}
    ps(rf"Set-ItemProperty 'HKCU:\Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData\{family}\LangStudyGuardStartup' State 1")
    look("off-in-windows"); r["startup_after"] = startup(); return r


@step("5 the direct app is open")
def _():
    import single_instance
    k = ctypes.WinDLL("kernel32"); k.CreateMutexW.restype = ctypes.c_void_p; k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    k.CreateMutexW(None, True, single_instance.object_name(DIRECT))
    pid = launch(); shot("5-direct-open"); a = alive(pid); kill()
    pid = launch("--lock"); shot("5-direct-open-lock"); return {"asks": a, "windows_start_alive": alive(pid)}


kill(); print(ps(f"Get-AppxPackage {record['package_name']} | Remove-AppxPackage")); time.sleep(3)
print("### 6 uninstall", json.dumps({"state_left": os.path.exists(STATE), "startup_left": startup(), "direct_left": os.path.exists(DIRECT)}))
