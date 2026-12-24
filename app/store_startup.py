"""Start with Windows in the Microsoft Store app (ADR-031).

Windows owns the state, shows it in its own Settings and has the last word. The app only
asks Windows to change it after the learner said so. Calls can take a moment: use them from
a worker (``ui_common.run_async``).
"""

from __future__ import annotations

import asyncio
import traceback

import config

TASK_ID = "LangStudyGuardStartup"  # also in packaging/msix/AppxManifest.xml
_SECONDS = 15

ON = ("ENABLED", "ENABLED_BY_POLICY")
OFF = "DISABLED"
OFF_IN_WINDOWS = "DISABLED_BY_USER"
BY_POLICY = ("ENABLED_BY_POLICY", "DISABLED_BY_POLICY")


async def _change(wanted: bool | None) -> str:
    from winrt.windows.applicationmodel import StartupTask

    task = await StartupTask.get_async(TASK_ID)
    if wanted is True and task.state.name == OFF:
        return (await task.request_enable_async()).name
    if wanted is False and task.state.name == "ENABLED":
        task.disable()
        task = await StartupTask.get_async(TASK_ID)
    return task.state.name


def _run(wanted: bool | None) -> str:
    return asyncio.run(asyncio.wait_for(_change(wanted), _SECONDS))


def state() -> str:
    return _run(None)


def set_enabled(wanted: bool) -> str:
    """Returns what is really in force. Off in Windows Settings cannot be changed here."""
    return _run(wanted)


def started_by_windows() -> bool:
    from winrt.windows.applicationmodel import AppInstance
    from winrt.windows.applicationmodel.activation import ActivationKind

    arguments = AppInstance.get_activated_event_args()
    return arguments is not None and arguments.kind == ActivationKind.STARTUP_TASK


def mark_windows_start(argv: list) -> None:
    """A start by Windows counts as ``--lock``, like the Startup shortcut of the direct app.

    That only locks when the learner turned the screen lock on.
    """
    try:
        if "--lock" not in argv and started_by_windows():
            argv.append("--lock")
    except Exception:
        traceback.print_exc()  # an ordinary start, never a locked one


def question_open() -> bool:
    try:
        return "startup_answered" not in config.settings_document()
    except config.SettingsUnreadable:
        return False


def note_answer() -> None:
    with config.edit_readable_settings() as payload:
        payload["startup_answered"] = True
