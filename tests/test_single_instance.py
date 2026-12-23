"""One running copy of the app for each data folder."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace

import pytest

import app_environment
import config
import emergency_credential
import install
import single_instance
import start_blocked_app
from single_instance import CLOSE, DENIED, LOCK, OTHER_SESSION, SHOW, SILENT, Instance

REPOSITORY = Path(__file__).resolve().parents[1]


# --- The decision, with a double for Windows -------------------------------------


class Windows:
    """Named objects shared by several "processes"."""

    def __init__(self):
        self.changed = threading.Condition()
        self.owners = {}  # mutex name -> process
        self.set_events = set()
        self.names = {}  # process -> names it keeps open
        self.denied = False

    def process(self, session=1):
        return Process(self, session)

    def end(self, process):
        """What Windows does when a process ends or crashes."""
        with self.changed:
            self.owners = {name: p for name, p in self.owners.items() if p is not process}
            self.names.pop(process, None)
            self.changed.notify_all()


class Process:
    def __init__(self, windows, session_number):
        self.windows = windows
        self.number = session_number
        windows.names[self] = set()

    def mutex(self, name):
        if self.windows.denied:
            raise single_instance.AccessDenied(5, "denied")
        return ("mutex", name)

    def event(self, name):
        self.windows.names[self].add(name)
        return ("event", name)

    def event_exists(self, name):
        return any(name in names for names in self.windows.names.values())

    def set(self, event):
        with self.windows.changed:
            self.windows.set_events.add(event[1])
            self.windows.changed.notify_all()

    def wait(self, handles, seconds):
        def take():
            for index, (kind, name) in enumerate(handles):
                if kind == "event" and name in self.windows.set_events:
                    self.windows.set_events.discard(name)
                    return index
                if kind == "mutex" and self.windows.owners.get(name, self) is self:
                    self.windows.owners[name] = self
                    return index
            return None

        deadline = time.monotonic() + seconds
        with self.windows.changed:
            while True:
                index = take()
                left = deadline - time.monotonic()
                if index is not None or left <= 0:
                    return index
                self.windows.changed.wait(left)

    def release(self, mutex):
        with self.windows.changed:
            del self.windows.owners[mutex[1]]
            self.windows.changed.notify_all()

    def session(self):
        return self.number

    def let_others_take_the_foreground(self):
        pass


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(single_instance, "ANSWER_SECONDS", 0.5)
    return Windows()


class Root:
    """A window whose timer the test fires."""

    def __init__(self):
        self.jobs = []

    def bind(self, *_args, **_kwargs):
        pass

    def after(self, _delay, action):
        self.jobs.append(action)
        return action

    def fire(self):
        jobs, self.jobs = self.jobs, []
        for job in jobs:
            job()


def running_app(windows, *, session=1, answers=True):
    """An owner whose window keeps polling. ``.asked`` lists what others asked for."""
    system = windows.process(session)
    owner = Instance(system, "app")
    assert owner.claim(["main.py"]) and owner.owner
    app = SimpleNamespace(system=system, instance=owner, asked=[], stop=threading.Event())
    root = Root()

    def action(kind):
        def act():
            app.asked.append(kind)
            if not answers:
                app.stop.set()
                windows.end(system)  # it closes, and Windows frees the mutex
            return answers

        return act

    owner.serve(root, show=action(SHOW), lock=action(LOCK), close=action(CLOSE))

    def loop():
        while not app.stop.wait(0.01):
            root.fire()

    app.thread = threading.Thread(target=loop, daemon=True)
    app.thread.start()
    return app


@pytest.mark.parametrize("argv, asked", [([], SHOW), (["--lock"], LOCK)])
def test_second_start_asks_the_first_and_ends(windows, argv, asked):
    app = running_app(windows)
    second = Instance(windows.process(), "app")
    assert second.claim(["main.py", *argv]) is False
    assert not second.owner and app.asked == [asked] and app.instance.owner
    app.stop.set()


def test_second_start_takes_over_when_the_first_has_to_close(windows):
    app = running_app(windows, answers=False)
    second = Instance(windows.process(), "app")
    assert second.claim(["main.py", "--lock"]) is True
    assert second.owner and not second.problem and app.asked == [LOCK]


def test_start_after_a_crash_is_the_owner(windows):
    first = windows.process()
    assert Instance(first, "app").claim(["main.py"])
    windows.end(first)
    second = Instance(windows.process(), "app")
    assert second.claim(["main.py"]) and second.owner


def test_silent_owner_is_reported_and_ownership_follows_when_it_ends(windows):
    first = windows.process()
    Instance(first, "app").claim(["main.py"])  # it never polls: frozen
    second = Instance(windows.process(), "app")
    assert second.claim(["main.py", "--lock"]) is True
    assert not second.owner and second.problem == SILENT
    assert second.ask_again(0) and not second.owner
    windows.end(first)
    assert second.ask_again(0) and second.owner and not second.problem


def test_other_folders_do_not_block_each_other(windows):
    assert Instance(windows.process(), "production").claim(["main.py"])
    staging = Instance(windows.process(), "staging")
    assert staging.claim(["main.py"]) and staging.owner


def test_diagnostics_stay_available_without_ownership(windows, monkeypatch):
    app = running_app(windows)
    check = Instance(windows.process(), "app")
    assert check.claim(["main.py", "--check"]) is True
    assert not check.owner and not check.problem and app.asked == []
    monkeypatch.setattr(single_instance, "_current", check)
    assert not single_instance.may_change_data() and not config._may_change_data()
    app.stop.set()


def test_access_denied_never_opens_the_data(windows):
    windows.denied = True
    second = Instance(windows.process(), "app")
    assert second.claim(["main.py", "--lock"]) is True
    assert not second.owner and second.problem == DENIED


@pytest.mark.parametrize(
    "argv, answers, asked, problem",
    [
        ([], True, [], OTHER_SESSION),
        (["--lock"], True, [CLOSE], OTHER_SESSION),  # its page is locked, so it stays
        (["--lock"], False, [CLOSE], ""),
    ],
)
def test_app_open_in_another_windows_session(windows, argv, answers, asked, problem):
    app = running_app(windows, session=1, answers=answers)
    second = Instance(windows.process(session=2), "app")
    assert second.claim(["main.py", *argv]) is True
    assert app.asked == asked and second.problem == problem
    assert second.owner is (not problem)
    app.stop.set()


def test_release_hands_over_and_stops_changes(windows, monkeypatch):
    first = Instance(windows.process(), "app")
    first.claim(["main.py"])
    monkeypatch.setattr(single_instance, "_current", first)
    assert single_instance.may_change_data()
    single_instance.release()
    assert not single_instance.may_change_data()
    second = Instance(windows.process(), "app")
    assert second.claim(["main.py"]) and second.owner


def test_installer_releases_before_it_starts_the_installed_copy():
    source = Path(install.__file__).read_text(encoding="utf-8")
    assert source.count("subprocess.Popen([dest]") == 1
    assert source.index("single_instance.release()") < source.index("subprocess.Popen([dest]")


# --- The data folder ---------------------------------------------------------------


@pytest.mark.parametrize(
    "channel, rc, folder",
    [
        ("production", False, "langstudyguard"),
        ("production", True, "langstudyguard-rc"),
        ("staging", False, "langstudyguard-staging"),
        ("development", False, "langstudyguard-dev"),
        (None, False, "langstudyguard-staging"),
    ],
)
def test_data_root_of_packaged_builds_is_the_identity_folder(
    tmp_path, monkeypatch, channel, rc, folder
):
    manifest = channel and app_environment.BuildManifest(
        channel=channel, version="1", commit_sha="synthetic", built_at=""
    )
    monkeypatch.setattr(app_environment, "is_frozen", lambda: True)
    monkeypatch.setattr(app_environment, "load_build_manifest", lambda *_args: manifest)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.delenv("LG_DATA_DIR", raising=False)
    monkeypatch.delenv("LG_APP_ENVIRONMENT", raising=False)
    if rc:
        monkeypatch.setenv("LG_RC_SMOKE", "1")
    assert single_instance.data_root() == str(tmp_path / folder)
    identity = app_environment.resolve_identity(manifest=manifest, frozen=True)
    assert identity.data_folder == folder
    assert not (tmp_path / folder).exists()


@pytest.mark.parametrize("environment", ["", "development", "staging"])
def test_data_root_from_source_is_the_config_folder(tmp_path, monkeypatch, environment):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("LG_APP_ENVIRONMENT", environment)
    monkeypatch.delenv("LG_DATA_DIR", raising=False)
    app_environment.reset_identity_cache()
    try:
        expected = config.data_dir()
    finally:
        app_environment.reset_identity_cache()
    assert os.path.normcase(single_instance.data_root()) == os.path.normcase(expected)


def test_explicit_folder_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("LG_DATA_DIR", str(tmp_path / "mine"))
    assert single_instance.data_root() == str(tmp_path / "mine")
    assert not (tmp_path / "mine").exists()


def test_paths_to_one_folder_share_a_name(tmp_path):
    folder = tmp_path / "Data"
    folder.mkdir()
    name = single_instance.object_name(str(folder))
    assert single_instance.object_name(str(folder) + os.sep) == name
    assert single_instance.object_name(str(tmp_path / "x" / ".." / "Data")) == name
    assert single_instance.object_name(str(tmp_path / "Other")) != name
    link = tmp_path / "link"
    if os.name == "nt":
        assert single_instance.object_name(str(folder).upper()) == name
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(folder)])
        if not link.exists():
            pytest.skip("Junctions are not available here.")
    else:
        link.symlink_to(folder)
    assert single_instance.object_name(str(link)) == name


def test_claim_does_not_import_config(tmp_path):
    script = (
        "import sys; sys.path.insert(0, sys.argv[1]); import single_instance;"
        "single_instance.object_name(single_instance.data_root());"
        "assert not {'config', 'account_store', 'learning_runtime'} & set(sys.modules)"
    )
    subprocess.run(
        [sys.executable, "-c", script, str(REPOSITORY / "app")], cwd=tmp_path, check=True
    )
    source = (REPOSITORY / "app" / "main.py").read_text(encoding="utf-8")
    assert source.index("single_instance.claim()") < source.index("import config")


def test_a_process_without_ownership_does_not_copy_old_data(tmp_path, monkeypatch):
    import learning_runtime

    current = tmp_path / "langstudyguard"
    (tmp_path / "DutchGuard").mkdir()
    (tmp_path / "DutchGuard" / "vocab.json").write_text("[]")
    identity = SimpleNamespace(
        runtime_environment="production",
        identity_error="",
        rc_smoke=False,
        local_candidate=False,
        isolated_rc=False,
        data_folder="langstudyguard",
    )
    monkeypatch.setattr(config, "environment_identity", lambda: identity)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(
        learning_runtime, "authorize_genuine_production", lambda **_: (True, str(current))
    )
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.delenv("LG_DATA_DIR", raising=False)
    monkeypatch.setattr(single_instance, "_current", SimpleNamespace(owner=False))
    assert config.data_dir() == str(current)
    assert not current.exists()


# --- The page for a start that cannot get the data ----------------------------------


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("No display for Tk.")
    yield window
    try:
        window.destroy()
    except tk.TclError:
        pass


class Blocked:
    """``answers``: what each new request gives: None (silent), "owner" or "done"."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.problem = SILENT
        self.owner = False

    def ask_again(self, _seconds):
        answer = self.answers.pop(0) if self.answers else None
        self.owner = answer == "owner"
        return answer != "done"


@pytest.fixture
def locked_page(root, monkeypatch):
    monkeypatch.setattr(emergency_credential, "lock_allowed", lambda: True)
    monkeypatch.setattr(start_blocked_app, "RETRY_MS", 20)
    root.after(8000, root.quit)
    return lambda *answers: start_blocked_app.LockedWait(root, Blocked(*answers))


@pytest.mark.parametrize("answer, owner", [("owner", True), ("done", False)])
def test_locked_page_ends_when_the_other_copy_answers(locked_page, answer, owner):
    page = locked_page(None, None, answer)
    assert page.guard.locks_the_user()
    assert page.run() is owner
    assert page.instance.answers == []


def test_emergency_exit_works_from_the_first_moment(locked_page, monkeypatch):
    page = locked_page()
    monkeypatch.setattr(page.guard, "confirm_emergency_exit", lambda: True)
    page.root.after(1, page.button.invoke)
    started = time.monotonic()
    assert page.run() is False
    assert time.monotonic() - started < 3


def test_emergency_exit_does_not_go_on_as_the_owner(locked_page, monkeypatch):
    page = locked_page()

    def confirm():
        page.owner = True  # the other copy ended while the code was typed
        return True

    monkeypatch.setattr(page.guard, "confirm_emergency_exit", confirm)
    page.root.after(1, page.button.invoke)
    assert page.run() is False


def test_locked_page_opens_up_by_itself(locked_page, monkeypatch):
    monkeypatch.setattr(start_blocked_app, "LOCKED_SECONDS", 0.2)
    monkeypatch.setattr(tk.Misc, "after", whole_milliseconds(tk.Misc.after))
    page = locked_page()
    page.root.after(600, page.button.invoke)  # no code asked now
    assert page.run() is False
    assert not page.guard.locks_the_user()
    assert page.button.cget("text") == config.ui("Đóng", "Close")


def whole_milliseconds(after):
    return lambda self, delay, *args: after(self, delay if delay == "idle" else int(delay), *args)


@pytest.mark.parametrize("problem", [DENIED, SILENT, OTHER_SESSION])
def test_start_without_lock_only_explains(root, monkeypatch, problem):
    shown = []
    monkeypatch.setattr(
        start_blocked_app.messagebox, "showwarning", lambda _title, text, **_: shown.append(text)
    )
    instance = Blocked()
    instance.problem = problem
    assert start_blocked_app.resolve(instance, lock=problem != SILENT) is False
    assert shown == [start_blocked_app.message(problem)]


# --- Real processes of the app (Windows) --------------------------------------------

windows_only = pytest.mark.skipif(os.name != "nt", reason="Needs Windows.")
covers_the_screen = pytest.mark.skipif(
    os.environ.get("LG_TEST_SCREEN_LOCK") != "1",
    reason="Covers the screen: set LG_TEST_SCREEN_LOCK=1 on a separate desktop.",
)
START = 60


class App:
    def __init__(self, folder, number, *arguments, data=None):
        self.state_file = folder / f"state{number}.json"
        self.command_file = folder / f"command{number}"
        environment = {
            **os.environ,
            "LG_DATA_DIR": str(data or folder / "data"),
            "LG_APP_ENVIRONMENT": "development",
            "LOCK_SCREEN": "1",
        }
        self.output = open(folder / f"output{number}.txt", "w+", encoding="utf-8")
        self.process = subprocess.Popen(
            [
                sys.executable,
                str(REPOSITORY / "tests" / "single_instance_child.py"),
                str(self.state_file),
                str(self.command_file),
                *arguments,
            ],
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=self.output,
            stderr=subprocess.STDOUT,
        )

    def state(self):
        try:
            return json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def wait(self, **expected):
        deadline = time.monotonic() + START
        while time.monotonic() < deadline:
            state = self.state()
            if state and all(state[key] == value for key, value in expected.items()):
                return state
            assert self.process.poll() is None, f"ended early\n{self.text()}"
            time.sleep(0.1)
        raise AssertionError(f"{expected} not reached: {self.state()}\n{self.text()}")

    def tell(self, command):
        temporary = self.command_file.with_suffix(".tmp")
        temporary.write_text(command, encoding="utf-8")
        os.replace(temporary, self.command_file)

    def ends(self):
        try:
            code = self.process.wait(START)
        except subprocess.TimeoutExpired:
            raise AssertionError(f"still running: {self.state()}\n{self.text()}") from None
        assert code == 0, self.text()

    def text(self):
        self.output.flush()
        return Path(self.output.name).read_text(encoding="utf-8", errors="replace")

    def runs(self):
        return self.process.poll() is None


@pytest.fixture
def start(tmp_path, monkeypatch):
    """Start copies of the real app. The data folder has languages and a real code."""
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_APP_ENVIRONMENT", "development")
    config.save_language_choices("en", ["nl"])
    code = emergency_credential.begin_or_resume()
    assert emergency_credential.acknowledge_current(code)
    monkeypatch.setenv("LG_TEST_CODE", code)
    apps = []

    def new(*arguments, **options):
        apps.append(App(tmp_path, len(apps), *arguments, **options))
        return apps[-1]

    yield new
    for app in apps:
        if app.runs():
            app.process.kill()
            app.process.wait(START)
        app.output.close()


@windows_only
def test_real_second_start_ends_and_the_first_stays(start):
    first = start()
    first.wait(owner=True, home=True)
    start().ends()
    assert first.runs()
    first.wait(owner=True, home=True, locked=False)
    first.tell("quit")
    first.ends()


@windows_only
def test_real_start_after_a_crash(start):
    first = start()
    first.wait(owner=True, home=True)
    first.process.kill()
    second = start()
    second.wait(owner=True, home=True)


@windows_only
def test_real_folders_and_their_aliases(start, tmp_path):
    first = start()
    first.wait(owner=True, home=True)
    other = tmp_path / "other"
    other.mkdir()
    start(data=other).wait(owner=True)
    start(data=str(tmp_path / "other" / ".." / "DATA")).ends()
    assert first.runs()


@windows_only
def test_real_diagnostics_while_the_app_is_open(start):
    first = start()
    first.wait(owner=True, home=True)
    check = start("--check")
    check.ends()
    assert "Python" in check.text()
    assert first.runs()


@windows_only
@covers_the_screen
def test_real_lock_start_locks_the_open_app(start):
    first = start()
    before = first.wait(owner=True, home=True, locked=False)
    start("--lock").ends()
    after = first.wait(owner=True, home=False, locked=True)
    assert after["pid"] == before["pid"]
    for arguments in [(), ("--lock",)]:
        start(*arguments).ends()
        first.wait(owner=True, locked=True)
    first.tell("emergency")
    first.ends()


@windows_only
@covers_the_screen
def test_real_lock_start_takes_over_when_a_question_is_open(start):
    first = start()
    first.wait(owner=True, home=True)
    first.tell("question")
    time.sleep(2)
    second = start("--lock")
    first.ends()
    second.wait(owner=True, locked=True)
    second.tell("emergency")
    second.ends()


@windows_only
@covers_the_screen
@pytest.mark.parametrize("question", [False, True])
def test_real_lock_start_keeps_the_answers_of_an_unfinished_quiz(start, tmp_path, question):
    first = start()
    first.wait(owner=True, home=True)
    first.tell("practice")
    saved = tmp_path / "data" / "languages" / "nl"
    deadline = time.monotonic() + START
    while not (saved / "attempts.jsonl").exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    time.sleep(1)
    attempts = (saved / "attempts.jsonl").read_text(encoding="utf-8")
    words = json.loads((saved / "progress.json").read_text(encoding="utf-8"))["words"]
    assert attempts.count("\n") == 1 and sum(w["seen"] for w in words.values()) == 1
    if question:
        first.tell("question")
        time.sleep(2)
    second = start("--lock")
    if question:
        first.ends()
        locked = second
    else:
        second.ends()
        locked = first
    locked.wait(owner=True, home=False, locked=True)
    locked.tell("emergency")
    locked.ends()
    assert (saved / "attempts.jsonl").read_text(encoding="utf-8") == attempts
    after = json.loads((saved / "progress.json").read_text(encoding="utf-8"))["words"]
    assert after == words


@windows_only
@covers_the_screen
def test_real_lock_start_keeps_the_locked_language_setup(start, tmp_path):
    (tmp_path / "data" / "settings.json").unlink()
    first = start()
    first.wait(owner=True, home=False, locked=True)
    start("--lock").ends()
    assert first.runs()
    first.wait(owner=True, home=False, locked=True)


@windows_only
@covers_the_screen
def test_real_frozen_app_and_emergency_exit(start, tmp_path):
    first = start()
    first.wait(owner=True, home=True)
    first.tell("freeze")
    time.sleep(1)
    before = {p.name: p.read_bytes() for p in (tmp_path / "data").iterdir() if p.is_file()}
    second = start("--lock")
    second.wait(owner=False, problem=SILENT, locked=True)
    second.tell("emergency")
    second.ends()
    assert first.runs()  # never ended by force
    after = {p.name: p.read_bytes() for p in (tmp_path / "data").iterdir() if p.is_file()}
    assert after == before


@windows_only
@covers_the_screen
def test_real_frozen_app_that_is_closed_later(start):
    first = start()
    first.wait(owner=True, home=True)
    first.tell("freeze")
    time.sleep(1)
    second = start("--lock")
    second.wait(owner=False, problem=SILENT, locked=True)
    first.process.kill()  # what the learner does in Task Manager
    second.wait(owner=True, problem="", locked=True)
    second.tell("emergency")
    second.ends()
