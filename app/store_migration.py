"""EXPERIMENT. Copy guest study data from the direct app. Originals are only read.

Allow-list only. Nothing here can carry an account token, an emergency code, a device id,
unsent sync changes, or a consent: none of those files or settings is on the list.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil

LANGUAGE_FILES = ("vocab.json", "progress.json", "attempts.jsonl")
SETTINGS = ("native", "language", "study_languages", "activities")
STAGING = "migration.partial"


def _digest(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def plan(source: str) -> list[str]:
    root = os.path.join(source, "languages")
    codes = sorted(os.listdir(root)) if os.path.isdir(root) else []
    return [
        os.path.join("languages", code, name)
        for code in codes
        for name in LANGUAGE_FILES
        if os.path.isfile(os.path.join(root, code, name))
    ]


def copy(source: str, target: str, *, after_file=None) -> dict:
    """``target`` appears complete or not at all. A failed try is removed by the next one."""
    if os.path.lexists(target):
        raise FileExistsError("the Store app already has data")
    staging = os.path.join(os.path.dirname(target), STAGING)
    shutil.rmtree(staging, ignore_errors=True)
    os.makedirs(staging)
    files = plan(source)
    for name in files:
        original, copied = os.path.join(source, name), os.path.join(staging, name)
        os.makedirs(os.path.dirname(copied), exist_ok=True)
        before = _digest(original)
        shutil.copyfile(original, copied)
        if not before == _digest(copied) == _digest(original):
            raise OSError(f"{name} changed while it was copied")
        if after_file:
            after_file(name)
    try:
        with open(os.path.join(source, "settings.json"), encoding="utf-8") as handle:
            old = json.load(handle)
    except FileNotFoundError:
        old = {}
    kept = {key: old[key] for key in SETTINGS if key in old}
    with open(os.path.join(staging, "settings.json"), "w", encoding="utf-8") as handle:
        json.dump(kept, handle)
    os.rename(staging, target)
    return {"files": files, "settings": sorted(kept)}
