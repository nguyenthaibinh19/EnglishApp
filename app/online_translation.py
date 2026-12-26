"""Has this learner allowed online translation on this PC?

A request to MyMemory needs two things: the app may use it at all
(``dictionary.ONLINE_LOOKUP_ENABLED``) and the learner has said yes here.
This module holds only the second one.

The choice is kept in settings.json, apart for Guest and for each account. It is never
sent to an account. Everything that cannot be read as a clear yes counts as no.
"""

from __future__ import annotations

import itertools
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone

import config

# Raise this when the notice changes in a way that needs a new yes.
# 2: MyMemory may keep the text, and what taking the permission back does not do.
NOTICE_VERSION = 2

SETTINGS_KEY = "online_translation"  # {owner: {"allowed", "notice", "at"}}
GUEST = "guest"

ALLOWED = "allowed"
OFF = "off"  # the learner said no, or took the permission back
UNDECIDED = "undecided"  # never asked, an older notice, or a damaged answer
UNREADABLE = "unreadable"  # settings.json itself cannot be read

_revision = 0  # goes up with every decision, so an old permit cannot come back to life
_withdrawn_unsaved = set()  # taken back, but the file could not be written


_moments = itertools.count(1)


class OwnerChanged(Exception):
    """Another person is using the app than the one who was asked."""


@dataclass(frozen=True)
class Context:
    """Who pressed the button, and in which sign-in. Signing in again makes a new one."""

    owner: str
    session: int


@dataclass
class Permit:
    """One person's yes for one click. It is checked before sending and before showing."""

    context: Context
    revision: int
    clicked: int = field(compare=False)  # the ``moment`` of the click
    used: bool = field(default=False, compare=False)  # something was sent with it


def owner() -> str:
    """``guest``, ``account:<id>``, or an empty string when the account is not known."""
    if not config.account_token():
        return GUEST
    user_id = config.account_user_id()
    return f"account:{user_id}" if user_id > 0 else ""


def moment() -> int:
    """Goes up with every call. Tells whether a click came before or after a deletion."""
    return next(_moments)


def context() -> Context:
    return Context(owner(), config.account_auth_epoch())


def state(who: str = None) -> str:
    who = owner() if who is None else who
    if not who or who in _withdrawn_unsaved:
        return OFF
    try:
        table = config.settings_document().get(SETTINGS_KEY)
    except config.SettingsUnreadable:
        return UNREADABLE
    record = table.get(who) if isinstance(table, dict) else None
    if not isinstance(record, dict) or not _is_time(record.get("at")):
        return UNDECIDED
    if record.get("allowed") is False:
        return OFF
    notice = record.get("notice")
    if record.get("allowed") is True and type(notice) is int and notice == NOTICE_VERSION:
        return ALLOWED
    return UNDECIDED


def _is_time(value) -> bool:
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except (TypeError, ValueError):
        return False


def permit(asked_by: Context = None, clicked: int = None) -> Permit | None:
    """For the person who pressed the button, or None. Take it on that click.

    None as well when ``asked_by`` is no longer the person or the sign-in in use: the
    permission of whoever came after must not serve that click. ``clicked`` is its
    ``moment``, when the permit is taken later than the click.
    """
    now, revision = context(), _revision
    if asked_by is not None and asked_by != now:
        return None
    if state(now.owner) != ALLOWED:
        return None
    return Permit(now, revision, moment() if clicked is None else clicked)


def is_valid(given: Permit | None) -> bool:
    """Still the same person, the same sign-in and the same decision?"""
    return isinstance(given, Permit) and given == permit()


@contextmanager
def holding(given: Permit | None):
    """Yields ``is_valid``; until the block ends, no withdrawal or sign-in can be saved.

    For a short local write only: the settings lock is held.
    """
    with no_changes():
        yield is_valid(given)


@contextmanager
def no_changes():
    """Until the block ends, no sign-in, sign-out or decision can be saved."""
    with config._settings_access():
        yield


def decide(who: str, allowed: bool) -> None:
    """Save an explicit choice. Raises OSError when it was not saved.

    A "no" counts at once, also when saving fails: then until the app closes.
    """
    global _revision
    if not who or who != owner():
        raise OwnerChanged(who)
    _revision += 1
    if not allowed:
        _withdrawn_unsaved.add(who)
    with config.edit_readable_settings() as payload:
        table = payload.get(SETTINGS_KEY)
        table = dict(table) if isinstance(table, dict) else {}
        table[who] = {
            "allowed": bool(allowed),
            "notice": NOTICE_VERSION,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        payload[SETTINGS_KEY] = table
    _withdrawn_unsaved.discard(who)
