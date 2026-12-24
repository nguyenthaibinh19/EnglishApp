"""What the fox carries and when it comes. No window code here.

The fox helps the learner remember, apart from studying: nothing in this module reads
or writes progress, attempts or the review schedule. Any word of the study language may
come, old or new, with the same chance.

The choices belong to this PC, like the voice. They are never synced.
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass
from datetime import date

import config
from text_utils import display_word, match_answer
from vocab_identity import entry_id
from vocabulary_model import entry_meaning

SETTINGS_KEY = "fox_reminder"
FEW, MEDIUM, MANY = 60, 30, 15  # minutes between two visits
ASK_CHANCE = 1 / 3
NOT_AGAIN = 5  # the last words shown stay away
AWAY_SECONDS = 5 * 60


@dataclass(frozen=True)
class FoxSettings:
    enabled: bool = False  # only after the learner said yes
    minutes: int = MEDIUM
    resting: bool = False  # until midnight
    unanswered: bool = False  # the learner has not said yes or no yet
    readable: bool = True


@dataclass(frozen=True)
class Visit:
    word: str
    meaning: str
    ask: bool
    entry: dict
    language_code: str

    def accepts(self, answer: str) -> bool:
        """The same check as in the quiz: a missing article or accent still counts."""
        verdict, _form = match_answer(
            answer, self.entry, config.TYPO_TOLERANCE, language_code=self.language_code
        )
        return verdict in ("exact", "near")


def _table(settings: dict) -> dict:
    raw = settings.get(SETTINGS_KEY)
    return dict(raw) if isinstance(raw, dict) else {}


def read_settings(today: date | None = None) -> FoxSettings:
    """Anything unclear means that the fox stays away. Never writes."""
    try:
        document = config.settings_document()
    except config.SettingsUnreadable:
        return FoxSettings(readable=False)
    table = _table(document)
    minutes = table.get("minutes")
    return FoxSettings(
        enabled=table.get("enabled") is True,
        minutes=minutes if minutes in (FEW, MEDIUM, MANY) else MEDIUM,
        resting=table.get("rest_day") == (today or date.today()).isoformat(),
        # A damaged value or a lost file may have held a "no": do not ask again.
        unanswered=isinstance(document.get(SETTINGS_KEY, {}), dict)
        and "enabled" not in table
        and not config.choices_were_lost(),
    )


def not_saved_text() -> str:
    return config.ui(
        "Chưa lưu được lựa chọn của bạn, nên chưa có gì thay đổi. Hãy thử lại sau.",
        "Your choice could not be saved, so nothing has changed. Please try again later.",
    )


def _change(**values) -> None:
    """Raises OSError when nothing was saved. A damaged settings file is left as it is."""
    with config.edit_readable_settings() as payload:
        payload[SETTINGS_KEY] = {**_table(payload), **values}


def set_enabled(enabled: bool) -> None:
    # Turning the fox on again also ends today's rest.
    _change(enabled=bool(enabled), rest_day=None)


def set_minutes(minutes: int) -> None:
    if minutes not in (FEW, MEDIUM, MANY):
        raise ValueError(f"unknown fox interval: {minutes!r}")
    _change(minutes=minutes)


def rest_today(today: date | None = None) -> None:
    _change(rest_day=(today or date.today()).isoformat())


def delay_seconds(minutes: int, rng=random) -> float:
    """Time to the next visit: around ``minutes``, never on the dot."""
    return minutes * 60 * rng.uniform(0.7, 1.3)


class Bag:
    """Draws the next word and remembers the last few."""

    def __init__(self, rng=random):
        self._rng = rng
        self._recent = deque(maxlen=NOT_AGAIN)

    def draw(self, entries, language_code: str, *, ask: bool | None = None) -> Visit | None:
        """None when no word has a meaning to show."""
        ready = [e for e in entries if display_word(e).strip() and entry_meaning(e).strip()]
        if not ready:
            return None
        keys = [(language_code, entry_id(e) or display_word(e)) for e in ready]
        # A short list repeats sooner, but not the same word twice in a row.
        keep = min(NOT_AGAIN, len(set(keys)) - 1)
        recent = list(self._recent)[-keep:] if keep else []
        index = self._rng.choice([i for i, key in enumerate(keys) if key not in recent])
        self._recent.append(keys[index])
        entry = ready[index]
        return Visit(
            word=display_word(entry).strip(),
            meaning=entry_meaning(entry).strip(),
            ask=self._rng.random() < ASK_CHANCE if ask is None else ask,
            entry=entry,
            language_code=language_code,
        )
