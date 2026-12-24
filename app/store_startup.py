"""EXPERIMENT. Start with Windows in the Store build. Windows owns the state."""

from __future__ import annotations

import asyncio

TASK_ID = "LangStudyGuardStartup"


async def _task():
    from winrt.windows.applicationmodel import StartupTask

    return await StartupTask.get_async(TASK_ID)


def state() -> str:
    return asyncio.run(_task()).state.name


def ask_windows_to_enable() -> str:
    """Only after the learner said yes in the app: Windows shows no question itself."""

    async def work():
        return (await (await _task()).request_enable_async()).name

    return asyncio.run(work())


def disable() -> str:
    async def work():
        task = await _task()
        task.disable()
        return (await _task()).state.name

    return asyncio.run(work())


def started_by_windows() -> bool:
    from winrt.windows.applicationmodel import AppInstance
    from winrt.windows.applicationmodel.activation import ActivationKind

    arguments = AppInstance.get_activated_event_args()
    return arguments is not None and arguments.kind == ActivationKind.STARTUP_TASK
