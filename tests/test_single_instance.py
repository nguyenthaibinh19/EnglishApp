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
            if self.windows.owners.get(mutex[1]) is self:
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
    assert second.wait_for_answer(0) and not second.owner
    windows.end(first)
    assert second.wait_for_answer(0) and second.owner and not second.problem


# --- Requests of a start that gave up, and requests answered late ---------------------


class FrozenApp:
    """An owner that answers only when the test says so."""

    def __init__(self, windows, *, before_answer=lambda: None):
        self.system = windows.process()
        self.instance = Instance(self.system, "app")
        assert self.instance.claim(["main.py"]) and self.instance.owner
        self.root = Root()
        self.asked = []
        self.before_answer = before_answer
        actions = {kind: self._action(kind) for kind in (SHOW, LOCK, CLOSE)}
        self.instance.serve(self.root, **actions)

    def _action(self, kind):
        def act():
            self.asked.append(kind)
            self.before_answer()
            return True

        return act

    def resumes(self):
        for _ in range(3):
            self.root.fire()
        return self.asked


@pytest.fixture
def frozen(windows, monkeypatch):
    monkeypatch.setattr(single_instance, "ANSWER_SECONDS", 0.05)
    return FrozenApp(windows)


def waiting_start(windows, *arguments):
    start = Instance(windows.process(), "app")
    assert start.claim(["main.py", *arguments]) and start.problem == SILENT
    return start


def test_nothing_happens_after_a_start_gave_up(windows, frozen):
    waiting_start(windows, "--lock").withdraw()
    assert frozen.resumes() == []


def test_nothing_happens_after_a_start_crashed(windows, frozen):
    start = waiting_start(windows, "--lock")
    windows.end(start._system)
    assert frozen.resumes() == []
    # What it left behind does not reach the owner together with the next request either.
    waiting_start(windows)
    assert frozen.resumes() == [SHOW]


@pytest.mark.parametrize("retries", [0, 1, 5])
def test_a_late_answer_counts_once(windows, frozen, retries):
    start = waiting_start(windows, "--lock")
    for _ in range(retries):
        assert start.wait_for_answer(0) and start.problem == SILENT
    assert frozen.resumes() == [LOCK]
    assert start.wait_for_answer(0) is False
    assert frozen.resumes() == [LOCK]


def test_answer_while_the_start_checks_again(windows, monkeypatch):
    """The start looks for its answer while the owner is still busy with the request."""
    monkeypatch.setattr(single_instance, "ANSWER_SECONDS", 0.05)
    seen = []
    app = FrozenApp(windows, before_answer=lambda: seen.append(start.wait_for_answer(0)))
    start = waiting_start(windows, "--lock")
    assert app.resumes() == [LOCK]
    assert seen == [True] and start.wait_for_answer(0) is False
    assert app.resumes() == [LOCK]


def test_a_new_lock_start_works_after_one_was_withdrawn(windows, frozen):
    waiting_start(windows, "--lock").withdraw()
    fresh = waiting_start(windows, "--lock")
    assert frozen.resumes() == [LOCK]
    assert fresh.wait_for_answer(0) is False


@pytest.mark.parametrize("first, second", [("--lock", "--lock"), ("--lock", None), (None, "--lock")])
def test_overlapping_starts_do_not_touch_each_others_request(windows, frozen, first, second):
    kinds = {"--lock": LOCK, None: SHOW}
    one = waiting_start(windows, *filter(None, [first]))
    two = waiting_start(windows, *filter(None, [second]))
    two.withdraw()  # it never got its turn, so this must leave the first one alone
    assert frozen.resumes() == [kinds[first]]
    assert one.wait_for_answer(0) is False

    one = waiting_start(windows, *filter(None, [first]))
    two = waiting_start(windows, *filter(None, [second]))
    one.withdraw()
    assert two.wait_for_answer(0) and two.problem == SILENT  # its turn starts here
    frozen.asked.clear()
    assert frozen.resumes() == [kinds[second]]
    assert two.wait_for_answer(0) is False


# Requests and answers belong to one start (F4): another process acts between two calls.


class Interrupted:
    """A process that lets something else happen right before or after its n-th call."""

    CALLS = ("mutex", "event", "event_exists", "set", "wait", "release")

    def __init__(self, process, number, act, *, after=False):
        self._process = process
        self._left = number
        self._act = act
        self._after = after
        self.acted = False

    def __getattr__(self, name):
        value = getattr(self._process, name)
        if name not in self.CALLS:
            return value

        def call(*args):
            self._left -= 1
            now = self._left == 0
            if now and not self._after:
                self.acted = True
                self._act()
            result = value(*args)
            if now and self._after:
                self.acted = True
                self._act()
            return result

        return call


class Crash(Exception):
    pass


def every_call(run):
    """``run(n)`` for the first, second, ... call until there is no n-th call any more."""
    number = 1
    while run(number):
        number += 1
        assert number < 200
    assert number > 5  # it did interrupt something


def test_owner_polls_when_the_turn_is_taken_after_a_crash(windows, frozen):
    """Case A of the review: the old LOCK must not count for the new SHOW."""
    crashed = waiting_start(windows, "--lock")
    windows.end(crashed._system)
    process = windows.process()
    wait = process.wait
    seen = []

    def wait_then_poll(handles, seconds):
        index = wait(handles, seconds)
        if index is not None and handles[index][1].endswith("-turn") and not seen:
            frozen.root.fire()
            seen.append(list(frozen.asked))
        return index

    process.wait = wait_then_poll
    start = Instance(process, "app")
    assert start.claim(["main.py"])
    assert seen == [[]]
    assert frozen.resumes() == [SHOW]
    assert start.wait_for_answer(0) is False


@pytest.mark.parametrize("ending", ["withdraws", "crashes"])
def test_answer_for_a_start_that_ended_is_not_for_the_next_one(windows, monkeypatch, ending):
    """Case B of the review: the first LOCK is still being handled when the second starts."""
    monkeypatch.setattr(single_instance, "ANSWER_SECONDS", 0.05)
    starts = []

    def during_the_first():
        if len(starts) == 1:
            if ending == "withdraws":
                starts[0].withdraw()
            else:
                windows.end(starts[0]._system)
            starts.append(waiting_start(windows, "--lock"))

    app = FrozenApp(windows, before_answer=during_the_first)
    starts.append(waiting_start(windows, "--lock"))
    app.root.fire()
    assert app.asked == [LOCK]
    second = starts[1]
    assert second.wait_for_answer(0) is True and second.problem == SILENT
    app.root.fire()
    assert app.asked == [LOCK, LOCK]
    assert second.wait_for_answer(0) is False
    assert app.resumes() == [LOCK, LOCK]


@pytest.mark.parametrize("after", [False, True])
@pytest.mark.parametrize("ending", ["withdraws", "crashes"])
@pytest.mark.parametrize("old, new", [("--lock", None), (None, "--lock"), ("--lock", "--lock")])
def test_owner_polls_at_any_moment_of_a_new_start(monkeypatch, after, ending, old, new):
    monkeypatch.setattr(single_instance, "ANSWER_SECONDS", 0)
    kinds = {"--lock": LOCK, None: SHOW}

    def run(number):
        windows = Windows()
        app = FrozenApp(windows)
        first = waiting_start(windows, *filter(None, [old]))
        if ending == "withdraws":
            first.withdraw()
        else:
            windows.end(first._system)
        process = Interrupted(windows.process(), number, app.root.fire, after=after)
        start = Instance(process, "app")
        waiting = start.claim(["main.py", *filter(None, [new])])
        while waiting:
            app.root.fire()
            waiting = start.wait_for_answer(0)
        assert app.resumes() == [kinds[new]], number
        assert app.instance.owner and not start.owner
        return process.acted

    every_call(run)


def test_start_crashes_at_any_moment(monkeypatch):
    monkeypatch.setattr(single_instance, "ANSWER_SECONDS", 0)

    def crash():
        raise Crash

    def run(number):
        windows = Windows()
        app = FrozenApp(windows)
        process = Interrupted(windows.process(), number, crash)
        try:
            Instance(process, "app").claim(["main.py", "--lock"])
        except Crash:
            windows.end(process._process)
            fresh = waiting_start(windows)
            assert app.resumes() == [SHOW], number
            assert fresh.wait_for_answer(0) is False
        return process.acted

    every_call(run)


@pytest.mark.parametrize("ending", ["withdraws", "crashes"])
def test_start_gives_up_at_any_moment_of_the_owner(monkeypatch, ending):
    """The next start gets its own answer, whenever the earlier one gave up."""
    monkeypatch.setattr(single_instance, "ANSWER_SECONDS", 0)

    def run(number):
        windows = Windows()
        app = FrozenApp(windows)
        first = waiting_start(windows, "--lock")
        starts = []
        before = []

        def give_up():
            before.append(len(app.asked))
            if ending == "withdraws":
                first.withdraw()
            else:
                windows.end(first._system)
            starts.append(waiting_start(windows, "--lock"))

        system = Interrupted(app.system, number, give_up)
        app.instance._system = system
        app.root.fire()
        if not starts:
            return False
        while starts[0].wait_for_answer(0):
            app.root.fire()
        # Exactly one more: the second request was carried out itself, and the first was
        # either carried out before it gave up, or not at all.
        assert len(app.resumes()) == before[0] + 1, number
        return True

    every_call(run)


def test_owner_that_ended_right_after_its_answer_is_not_replaced(windows, frozen):
    start = waiting_start(windows, "--lock")
    assert frozen.resumes() == [LOCK]
    windows.end(frozen.system)  # for example through the emergency exit
    assert start.wait_for_answer(0) is False and not start.owner


def test_owner_that_ends_while_it_works_on_a_request_is_replaced(windows, frozen):
    start = waiting_start(windows, "--lock")

    def end():
        windows.end(frozen.system)
        raise Crash

    frozen.before_answer = end
    with pytest.raises(Crash):
        frozen.root.fire()
    assert start.wait_for_answer(0) and start.owner


def test_giving_up_does_not_wait_for_a_busy_owner(windows, monkeypatch):
    monkeypatch.setattr(single_instance, "ANSWER_SECONDS", 0.05)
    times = []

    def busy():
        started = time.monotonic()
        start.withdraw()
        times.append(time.monotonic() - started)

    app = FrozenApp(windows, before_answer=busy)
    start = waiting_start(windows, "--lock")
    assert app.resumes() == [LOCK]
    assert times[0] < 0.05


def test_waiting_start_takes_over_and_serves_the_next_one(windows, frozen):
    start = waiting_start(windows, "--lock")
    other = waiting_start(windows, "--lock")
    windows.end(frozen.system)
    assert start.wait_for_answer(0) and start.owner
    asked = []
    root = Root()

    def lock():
        asked.append(LOCK)
        return True

    start.serve(root, show=lock, lock=lock, close=lock)
    root.fire()
    assert asked == []  # its own request is gone
    assert other.wait_for_answer(0) and not other.owner
    root.fire()
    assert asked == [LOCK]
    assert other.wait_for_answer(0) is False and not other.owner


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
    """``claim`` asks nothing there. A start that really locks asks afterwards (ADR-029)."""
    app = running_app(windows, session=1, answers=answers)
    second = Instance(windows.process(session=2), "app")
    assert second.claim(["main.py", *argv]) is True
    assert app.asked == [] and second.problem == OTHER_SESSION and not second.owner
    if argv:
        second.ask_to_close()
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
        self.withdrawn = 0

    def withdraw(self):
        self.withdrawn += 1

    def wait_for_answer(self, _seconds):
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


@pytest.mark.parametrize("ending", ["emergency", "timeout"])
def test_owner_that_recovers_after_the_locked_page_ended_does_not_lock(
    root, monkeypatch, windows, frozen, ending
):
    monkeypatch.setattr(emergency_credential, "lock_allowed", lambda: True)
    monkeypatch.setattr(start_blocked_app, "RETRY_MS", 20)
    if ending == "timeout":
        monkeypatch.setattr(start_blocked_app, "LOCKED_SECONDS", 0.2)
        monkeypatch.setattr(tk.Misc, "after", whole_milliseconds(tk.Misc.after))
    start = waiting_start(windows, "--lock")
    waits = []
    wait = start.wait_for_answer
    monkeypatch.setattr(start, "wait_for_answer", lambda s: waits.append(s) or wait(s))
    page = start_blocked_app.LockedWait(root, start)
    root.after(8000, root.quit)
    if ending == "emergency":
        monkeypatch.setattr(page.guard, "confirm_emergency_exit", lambda: True)
        root.after(150, page.button.invoke)
    else:
        root.after(500, root.quit)
    assert page.run() is False
    assert frozen.resumes() == []
    # No timer goes on asking, and a later start still works.
    count = len(waits)
    assert count > 1
    root.after(150, root.quit)
    root.mainloop()
    assert len(waits) == count and frozen.resumes() == []
    waiting_start(windows, "--lock")
    assert frozen.resumes() == [LOCK]


def test_owner_that_ends_after_the_timeout_is_not_replaced(root, monkeypatch, windows, frozen):
    """The page has opened up. It must not turn into a locked session by itself."""
    monkeypatch.setattr(emergency_credential, "lock_allowed", lambda: True)
    monkeypatch.setattr(start_blocked_app, "RETRY_MS", 20)
    monkeypatch.setattr(start_blocked_app, "LOCKED_SECONDS", 0.1)
    monkeypatch.setattr(tk.Misc, "after", whole_milliseconds(tk.Misc.after))
    start = waiting_start(windows, "--lock")
    page = start_blocked_app.LockedWait(root, start)
    root.after(300, lambda: windows.end(frozen.system))
    root.after(600, root.quit)
    assert page.run() is False
    assert not start.owner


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
    assert instance.withdrawn == 1
    assert shown == [start_blocked_app.message(problem)]


# --- A --lock start during language setup ------------------------------------------------


@pytest.fixture
def setup_run(root, tmp_path, monkeypatch):
    """Run the app's own start with the real language setup, up to the page it opens.

    ``steps`` run one after the other while the setup is on the screen.
    """
    import dictionary
    import home_app
    import main

    monkeypatch.setenv("LG_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(dictionary, "is_ready", lambda *_args: True)
    monkeypatch.setattr(main, "_lock_after_setup", False)
    monkeypatch.setattr(main, "_closed_for_new_start", False)
    credential = SimpleNamespace(usable=True)
    monkeypatch.setattr(emergency_credential, "lock_allowed", lambda: credential.usable)
    opened = []

    class Page:
        def __init__(self, window):
            opened.append(type(self).__name__)
            window.after(1, window.quit)

    class StudyPage(Page):
        pass

    class HomePage(Page):
        pass

    monkeypatch.setattr(main, "StudyMasterApp", StudyPage)
    monkeypatch.setattr(home_app, "FreeHome", HomePage)

    def run(*steps, allow_lock=True, argv=()):
        monkeypatch.setattr(sys, "argv", ["main.py", *argv])
        errors = []

        def step(left):
            try:
                left[0]()
            except Exception as error:
                errors.append(error)
                root.quit()
                return
            if left[1:]:
                root.after(50, lambda: step(left[1:]))

        root.after(300, lambda: step(list(steps)))
        watchdog = root.after(15000, root.quit)
        main._run_window(root, guest_trial=True, allow_lock=allow_lock)
        if not errors:
            try:
                root.after_cancel(watchdog)
            except tk.TclError:
                pass  # the app closed
        assert not errors, errors
        return opened

    run.credential = credential
    run.lock_start = lambda allow_lock=True: main._lock_for_new_start(root, allow_lock=allow_lock)
    run.press = lambda *labels: press(root, labels)
    run.finish = [
        lambda: press(root, ["English"]),
        lambda: pick_first_language(root),
        lambda: press(root, ["Start"]),
    ]
    return run


def all_widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from all_widgets(child)


def press(root, labels):
    import customtkinter

    buttons = [w for w in all_widgets(root) if isinstance(w, customtkinter.CTkButton)]
    [b for b in buttons if b.cget("text") in labels][0].invoke()


def pick_first_language(root):
    from tkinter import ttk

    box = [w for w in all_widgets(root) if isinstance(w, ttk.Combobox)][0]
    box.set(box.cget("values")[0])
    box.event_generate("<<ComboboxSelected>>")


def test_lock_start_during_setup_locks_when_the_setup_is_done(setup_run):
    answers = []
    request = lambda: answers.append(setup_run.lock_start())  # noqa: E731
    assert setup_run(request, request, *setup_run.finish) == ["StudyPage"]
    assert answers == [True, True]  # the other start may end
    assert config.language_setup_done()


def test_setup_without_a_lock_start_opens_home(setup_run):
    assert setup_run(*setup_run.finish) == ["HomePage"]


def test_emergency_exit_during_setup_cancels_the_lock(setup_run, monkeypatch, root):
    import ui_common

    monkeypatch.setattr(ui_common.ScreenGuard, "confirm_emergency_exit", lambda _self: True)
    emergency = lambda: setup_run.press("Thoát khẩn cấp / Emergency exit")  # noqa: E731
    assert setup_run(setup_run.lock_start, emergency) == []
    with pytest.raises(tk.TclError):
        root.winfo_exists()  # the app closed


def test_cancelled_emergency_exit_keeps_the_lock(setup_run, monkeypatch):
    import ui_common

    monkeypatch.setattr(ui_common.ScreenGuard, "confirm_emergency_exit", lambda _self: False)
    emergency = lambda: setup_run.press("Thoát khẩn cấp / Emergency exit")  # noqa: E731
    assert setup_run(setup_run.lock_start, emergency, *setup_run.finish) == ["StudyPage"]


@pytest.mark.parametrize("when", ["before", "during"])
def test_no_lock_after_setup_without_a_usable_code(setup_run, when):
    setup_run.credential.usable = when == "during"
    lose = lambda: setattr(setup_run.credential, "usable", False)  # noqa: E731
    assert setup_run(setup_run.lock_start, lose, *setup_run.finish) == ["HomePage"]


@pytest.mark.parametrize("argv", [(), ("--lock",)])
def test_no_lock_after_setup_where_it_is_not_allowed(setup_run, argv):
    """RC smoke and trial builds never open the locked page."""
    request = lambda: setup_run.lock_start(allow_lock=False)  # noqa: E731
    assert setup_run(request, *setup_run.finish, allow_lock=False, argv=argv) == ["HomePage"]


def test_no_lock_after_setup_when_the_lock_is_switched_off(setup_run, monkeypatch):
    monkeypatch.setattr(config, "LOCK_SCREEN", False)
    assert setup_run(setup_run.lock_start, *setup_run.finish) == ["HomePage"]


# --- Real processes of the app (Windows) --------------------------------------------

windows_only = pytest.mark.skipif(os.name != "nt", reason="Needs Windows.")
covers_the_screen = pytest.mark.skipif(
    os.environ.get("LG_TEST_SCREEN_LOCK") != "1",
    reason="Covers the screen: set LG_TEST_SCREEN_LOCK=1 on a separate desktop.",
)
START = 60


class App:
    def __init__(self, folder, number, *arguments, data=None, session=None):
        self.state_file = folder / f"state{number}.json"
        self.command_file = folder / f"command{number}"
        environment = {
            **os.environ,
            "LG_DATA_DIR": str(data or folder / "data"),
            "LG_APP_ENVIRONMENT": "development",
            "LOCK_SCREEN": "1",
        }
        if session is not None:
            environment["LG_TEST_SESSION"] = str(session)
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


def assert_does_not_lock_when_it_recovers(app):
    before = time.time()
    app.tell("resume")
    deadline = time.monotonic() + START
    while app.state().get("time", 0) < before + 1 and time.monotonic() < deadline:
        time.sleep(0.1)
    time.sleep(3)
    app.wait(owner=True, home=True, locked=False)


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
def test_real_lock_start_with_the_lock_turned_off(start):
    """Same session: the open page comes forward. Another session: nothing is closed."""
    config.set_screen_lock(False)
    first = start()
    first.wait(owner=True, home=True)
    start("--lock").ends()
    first.wait(owner=True, home=True, locked=False)
    other = start("--lock", session=99)
    other.wait(owner=False, problem=OTHER_SESSION, locked=False)
    other.process.kill()
    time.sleep(1)
    first.wait(owner=True, home=True, locked=False, requests=[LOCK])
    first.tell("quit")
    first.ends()


@windows_only
@covers_the_screen
def test_real_lock_start_from_another_session_takes_over(start):
    first = start()
    first.wait(owner=True, home=True)
    second = start("--lock", session=99)
    first.ends()
    second.wait(owner=True, locked=True)
    second.tell("emergency")
    second.ends()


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
def test_real_lock_start_during_language_setup(start, tmp_path):
    (tmp_path / "data" / "settings.json").unlink()
    first = start()
    first.wait(owner=True, home=False, locked=True)
    start("--lock").ends()
    assert first.runs()
    first.wait(owner=True, home=False, locked=True, study=False)
    first.tell("setup")
    first.wait(owner=True, home=False, locked=True, study=True)
    first.tell("emergency")
    first.ends()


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
    assert_does_not_lock_when_it_recovers(first)
    start("--lock").ends()  # a new request still works
    first.wait(owner=True, locked=True)


@windows_only
@covers_the_screen
def test_real_locked_page_opens_up_and_the_app_recovers(start):
    """With the real 60 seconds."""
    first = start()
    first.wait(owner=True, home=True)
    first.tell("freeze")
    time.sleep(1)
    second = start("--lock")
    second.wait(owner=False, problem=SILENT, locked=True)
    opened = time.monotonic() + start_blocked_app.LOCKED_SECONDS + 15
    while second.state().get("locked", True) and time.monotonic() < opened:
        time.sleep(0.5)
    second.wait(locked=False)
    assert_does_not_lock_when_it_recovers(first)
    second.tell("close")
    second.ends()
    start("--lock").ends()
    first.wait(owner=True, locked=True)


@windows_only
@covers_the_screen
def test_real_start_that_is_ended_while_the_app_is_frozen(start):
    """F4 case A: its --lock must not count for the normal start after it."""
    first = start()
    first.wait(owner=True, home=True)
    first.tell("freeze")
    time.sleep(1)
    second = start("--lock")
    second.wait(owner=False, problem=SILENT, locked=True)
    second.process.kill()
    second.process.wait(START)
    third = start()
    time.sleep(5)  # it waits up to 15 seconds for its answer
    first.tell("resume")
    third.ends()
    time.sleep(2)
    first.wait(owner=True, home=True, locked=False, requests=[SHOW])


@windows_only
@covers_the_screen
def test_real_answer_is_not_for_the_next_start(start):
    """F4 case B: the first --lock ends while the app is still working on it."""
    first = start()
    first.wait(owner=True, home=True)
    busy = first.command_file.with_suffix(".busy")
    busy.write_text("")
    second = start("--lock")
    working = first.command_file.with_suffix(".working")
    deadline = time.monotonic() + START
    while not working.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert working.exists()
    second.process.kill()
    second.process.wait(START)
    third = start("--lock")
    time.sleep(5)
    assert third.runs()
    busy.unlink()
    third.ends()
    first.wait(owner=True, locked=True, requests=[LOCK, LOCK])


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
