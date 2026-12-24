"""EXPERIMENT. Runs inside the package and writes what it saw to a JSON file."""
import json, os, sqlite3, sys, traceback
import distribution

mode, out, *rest = sys.argv[1:]
direct_roaming = os.environ.get("APPDATA")
say = {"mode": mode}


def facts():
    import ctypes
    import learning_runtime, single_instance
    distribution.enter()
    import config
    root = config.data_dir()
    say.update(
        family=distribution.package_family_name(), distribution=distribution.current(),
        exe=sys.executable, local_state=os.environ["APPDATA"], data_dir=root,
        data_dir_realpath=os.path.realpath(root),
        strict_path_check=learning_runtime.resolve_activation_path(root, allow_missing_final=True),
        production_root_check=learning_runtime.validate_genuine_production_data_root(),
        genuine_production=learning_runtime.authorize_genuine_production(),
        direct_name=single_instance.object_name(distribution.direct_data_root()),
        store_name=single_instance.object_name(root),
        direct_running=distribution.direct_app_running(),
        integrity_admin=bool(ctypes.windll.shell32.IsUserAnAdmin()),
        screen_lock_on_without_a_choice=config.screen_lock_on(),
        windows_dpi_awareness=ctypes.windll.user32.GetAwarenessFromDpiAwarenessContext(
            ctypes.c_void_p(ctypes.windll.user32.GetThreadDpiAwarenessContext())),
    )
    import updater
    say["github_updates_allowed"] = updater.updates_allowed()
    try:
        open(os.path.join(os.path.dirname(sys.executable), "x.tmp"), "w").close()
        say["package_folder"] = "writable"
    except OSError as error:
        say["package_folder"] = f"refused: {error}"


def files():
    folder = rest[0]
    with open(os.path.join(folder, "old.txt"), "a") as f:
        f.write(" +package")
    with open(os.path.join(folder, "new.txt"), "w") as f:
        f.write("package")
    with open(os.path.join(folder, "settings.json.tmp"), "w") as f:
        f.write("package")
    os.replace(os.path.join(folder, "settings.json.tmp"), os.path.join(folder, "settings.json"))
    say["settings_seen_inside"] = open(os.path.join(folder, "settings.json")).read()
    new_dir = os.path.join(direct_roaming, "lsg-newdir")
    os.makedirs(new_dir, exist_ok=True); open(os.path.join(new_dir, "a.txt"), "w").write("package")
    open(os.path.join(os.environ["LOCALAPPDATA"], "lsg-local.txt"), "w").write("package")
    link = os.path.join(direct_roaming, "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "lsg-test.url")
    open(link, "w").write("package")
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\LsgSpike") as k:
        winreg.SetValueEx(k, "a", 0, winreg.REG_SZ, "package")
    say["realpath_new"] = os.path.realpath(os.path.join(folder, "new.txt"))


def crash():
    c = sqlite3.connect(rest[0])
    c.execute("pragma cache_size=5")
    c.execute("begin")
    c.execute("update t set v='new'")
    say["journal_seen_inside"] = os.path.exists(rest[0] + "-journal")
    save()
    os._exit(9)


def count():
    c = sqlite3.connect(rest[0])
    say["rows"] = dict(c.execute("select v,count(*) from t group by v").fetchall())


def startup():
    import store_startup
    say["before"] = store_startup.state()
    if rest[0] == "on":
        say["asked"] = store_startup.ask_windows_to_enable()
    elif rest[0] == "off":
        say["off"] = store_startup.disable()
    say["after"] = store_startup.state()
    say["started_by_windows"] = store_startup.started_by_windows()


def speech():
    import asyncio
    from winrt.windows.media.speechsynthesis import SpeechSynthesizer
    voices = list(SpeechSynthesizer.all_voices)
    say["voices"] = [f"{v.language} {v.display_name}" for v in voices]

    async def talk():
        return (await SpeechSynthesizer().synthesize_text_to_stream_async("Hello")).size

    say["wav_bytes"] = asyncio.run(talk())


def enroll():
    distribution.enter()
    import config, emergency_credential
    os.makedirs(config.data_dir(), exist_ok=True)
    emergency_credential.begin_or_resume(chosen=rest[0])
    say["acknowledged"] = emergency_credential.acknowledge_current(rest[0])
    say["lock_allowed"] = emergency_credential.lock_allowed()
    say["protection"] = emergency_credential.active_protection().name


def migrate():
    distribution.enter()
    import store_migration
    target = os.path.join(os.environ["APPDATA"], "langstudyguard")
    seen = []

    def after(name):
        seen.append(name)
        if rest and len(seen) == int(rest[0]):
            say["stopped_after"] = seen
            save()
            os._exit(9)

    say.update(store_migration.copy(distribution.direct_data_root(), target, after_file=after))


def save():
    with open(out, "w", encoding="utf-8") as f:
        json.dump(say, f, indent=1, default=str)


try:
    globals()[mode]()
except BaseException:
    say["error"] = traceback.format_exc()[-1500:]
save()
