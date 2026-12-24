"""EXPERIMENT. Drives the reviewed Store code on a throwaway machine. Synthetic data only."""
import base64, ctypes, glob, hashlib, io, json, os, shutil, sqlite3, subprocess, sys, tempfile, time, traceback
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


def facts(root):
    nl = os.path.join(root, "languages", "nl"); read = lambda n: open(os.path.join(nl, n), encoding="utf-8").read()
    r = {"answers": len(read("attempts.jsonl").splitlines()) if os.path.exists(os.path.join(nl, "attempts.jsonl")) else None,
         "answers_sha": tree(nl).get("attempts.jsonl", "")[:16], "words": [w["id"] for w in json.loads(read("vocab.json"))],
         "progress": {k: (v["seen"], v["correct"], v["wrong"], v.get("due_at")) for k, v in json.loads(read("progress.json"))["words"].items()}}
    for db, table in (("practice_records.db", "practice_records"), ("sentence_skill_records.db", "sentence_skill_records")):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            for end in ("", "-journal", "-wal"):
                if os.path.exists(os.path.join(nl, db + end)): shutil.copyfile(os.path.join(nl, db + end), os.path.join(t, "x" + end))
            c = sqlite3.connect(os.path.join(t, "x"))
            r[table] = (c.execute("PRAGMA integrity_check").fetchone()[0], hashlib.sha256(repr(c.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()).encode()).hexdigest()[:16],
                        c.execute(f"SELECT count(*) FROM {table}").fetchone()[0]); c.close()
    return r


def brief(f): return {**f, "words": len(f["words"]), "progress": [len(f["progress"]), sum(v[0] for v in f["progress"].values())]}


def history(mode):
    kill(); shutil.rmtree(STATE, ignore_errors=True); shutil.rmtree(DIRECT, ignore_errors=True)
    seed = os.path.join(os.environ["RUNNER_TEMP"], "seed-" + mode)
    out = subprocess.run([sys.executable, "spike/msix/seed_history.py", mode], env={**os.environ, "LG_DATA_DIR": seed}, capture_output=True, text=True)
    if out.returncode: return {"seed": out.stderr[-900:]}
    shutil.copytree(seed, DIRECT); before, old = tree(DIRECT), facts(DIRECT)
    launch(); shot(mode + "-question"); empty = not os.path.exists(os.path.join(STATE, "languages")); key(ENTER); time.sleep(8); kill()
    new = facts(STATE)
    r = {"seed": out.stdout.strip()[-200:], "nothing_before_yes": empty, "old": brief(old), "new": brief(new), "same": {k: old[k] == new[k] for k in old},
         "account_folder": os.path.exists(os.path.join(STATE, "accounts")), "settings": settings(),
         "secrets": [n for n in tree(STATE) if b"SECRET" in open(os.path.join(STATE, n), "rb").read()]}
    # A start with a sign-in that is not real, to see the home page and Progress. No server knows it.
    settings(account_token="synthetic-not-real", account_username="synthetic", screen_lock=False, startup_answered=True)
    launch(); shot(mode + "-second-start"); h = u.FindWindowW(None, "LangStudyGuard"); u.SetWindowPos(h, 0, 0, 0, 0, 0, 5); time.sleep(1)
    click(344, 679); time.sleep(4); shot(mode + "-progress"); kill()
    r.update(same_after_second_start={k: old[k] == v for k, v in facts(STATE).items()}, originals_same=tree(DIRECT) == before); return r


for mode in ("guest", "account", "sent"):
    step("history " + mode)(lambda: history(mode))

kill(); print(ps(f"Get-AppxPackage {record['package_name']} | Remove-AppxPackage")); time.sleep(3)
print("### 6 uninstall", json.dumps({"state_left": os.path.exists(STATE), "startup_left": startup(), "direct_left": os.path.exists(DIRECT)}))
