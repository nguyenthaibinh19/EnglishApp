"""One copy of the app for test_single_instance.py. Windows only, synthetic data.

Usage: python single_instance_child.py STATE_FILE COMMAND_FILE [app arguments]

Runs the real main.py. Writes what the window shows to STATE_FILE and does what
COMMAND_FILE says: "practice" (opens a quiz and answers one word), "question" (a Windows
message box), "freeze" (until "resume"), "setup" (finishes the language setup), "close"
(the button of an opened page), "quit", "emergency" (answers the real dialog with LG_TEST_CODE).
"""

import json
import os
import runpy
import sys
import time
import tkinter as tk

state_file, command_file = sys.argv[1:3]
arguments = sys.argv[3:]
repository = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
create = tk.Tk.__init__
requests = []  # what other starts asked for and this window did


def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


def write_state(root):
    instance = sys.modules["single_instance"].current()
    guard = getattr(root, "_screen_guard", None)
    state = {
        "pid": os.getpid(),
        "owner": instance.owner,
        "problem": instance.problem,
        "locked": bool(guard is not None and guard.enabled),
        "study": getattr(root, "_study_master", None) is not None,
        "home": getattr(root, "_free_home", None) is not None,
        "requests": requests,
        "time": time.time(),
    }
    with open(state_file + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(state, handle)
    try:
        os.replace(state_file + ".tmp", state_file)
    except PermissionError:
        pass  # the test is reading it


def answer_emergency(root):
    """Fill in the code once the dialog is there."""
    import customtkinter

    codes = [
        w
        for w in widgets(root)
        if isinstance(w, customtkinter.CTkEntry) and w.cget("show") == "*"
    ]
    dialog = codes and codes[-1].winfo_toplevel()
    buttons = [
        w
        for w in (widgets(dialog) if codes else ())
        if isinstance(w, customtkinter.CTkButton) and w.cget("text") in ("Đồng ý", "OK")
    ]
    if not buttons:
        root.after(200, lambda: answer_emergency(root))
        return
    codes[-1].insert(0, os.environ["LG_TEST_CODE"])
    buttons[0].invoke()


def press(root, *labels):
    import customtkinter

    for widget in widgets(root):
        if isinstance(widget, customtkinter.CTkButton) and widget.cget("text") in labels:
            widget.invoke()
            return
    raise AssertionError(f"no button {labels}")


def finish_setup(root):
    from tkinter import ttk

    press(root, "English")
    box = [w for w in widgets(root) if isinstance(w, ttk.Combobox)][0]
    box.set(box.cget("values")[0])
    box.event_generate("<<ComboboxSelected>>")
    root.update_idletasks()
    root.after(300, lambda: press(root, "Start"))


def practice(root):
    """The quiz that the mistake book opens, left unfinished after one answer."""
    from quiz_app import VocabQuizApp
    from study_data import open_study_data

    bundle = open_study_data("nl")
    quiz = VocabQuizApp(
        tk.Toplevel(root),
        store=bundle.vocab,
        progress=bundle.progress,
        quiz_entries=bundle.vocab.all()[:5],
        target=5,
        language_code="nl",
        required=False,
        locked=False,
        allow_manage=False,
    )
    quiz.answer_entry.insert(0, "synthetic answer")
    quiz._submit()


def obey(root, command):
    if command == "practice":
        root.after(1, lambda: practice(root))
    elif command == "question":
        from tkinter import messagebox

        root.after(1, lambda: messagebox.askyesno("Test", "Question?", parent=root))
    elif command == "freeze":
        while not os.path.exists(command_file):
            time.sleep(0.1)
        os.remove(command_file)
    elif command == "setup":
        finish_setup(root)
    elif command == "close":
        press(root, "Đóng", "Close")
    elif command == "quit":
        root.destroy()
    elif command == "emergency":
        root.after(500, lambda: answer_emergency(root))
        if hasattr(root, "_study_master"):
            root._study_master.emergency_exit_all()
        else:
            root._screen_guard.on_close_attempt()


def count_requests():
    """Note each request, and stay in it while COMMAND_FILE.busy exists."""
    instance_class = sys.modules["single_instance"].Instance
    serve = instance_class.serve
    if serve.__name__ == "counted":
        return  # a start that waited has a second window

    def noted(kind, action):
        def act():
            result = action()
            requests.append(kind)
            while os.path.exists(command_file + ".busy"):
                open(command_file + ".working", "w").close()
                time.sleep(0.05)
            return result

        return act

    def counted(self, root, **actions):
        serve(self, root, **{kind: noted(kind, act) for kind, act in actions.items()})

    instance_class.serve = counted


def created(self, *args, **kwargs):
    create(self, *args, **kwargs)
    import dictionary

    dictionary.is_ready = lambda *_args: True  # no download
    count_requests()

    def tick():
        write_state(self)
        command = ""
        if os.path.exists(command_file):
            with open(command_file, encoding="utf-8") as handle:
                command = handle.read().strip()
            os.remove(command_file)
        self.after(100, tick)
        if command:
            obey(self, command)

    self.after(100, tick)


if "LG_TEST_SESSION" in os.environ:  # as if started in another Windows session
    sys.path.insert(0, os.path.join(repository, "app"))
    import single_instance

    single_instance.WindowsSystem.session = lambda _self: int(os.environ["LG_TEST_SESSION"])
tk.Tk.__init__ = created
sys.argv = [os.path.join(repository, "main.py"), *arguments]
runpy.run_path(sys.argv[0], run_name="__main__")
