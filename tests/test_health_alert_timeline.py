"""Message counts per channel over simulated days. No provider is called.

Each run loads a fresh copy of the collector, as systemd does, so the state
file is the only memory between runs. Requests pass the notifier's own check.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

import health_handoff
import health_notify
import sync_restore_verify

APP = Path(health_handoff.__file__).resolve().parent
AMSTERDAM = ZoneInfo("Europe/Amsterdam")
CHANNELS = ("telegram", "email")
DAY20, DAY21, DAY22, DAY23 = (date(2026, 12, day) for day in (20, 21, 22, 23))


def at(day: date, clock: str) -> datetime:
    return datetime.combine(day, time.fromisoformat(clock), timezone.utc)


class Timeline:
    """Production schedule on synthetic files."""

    def __init__(self, folder: Path, sync_expected: str = "on"):
        self.folder = folder
        self.accounts = folder / "accounts"
        self.sync = folder / "study-sync"
        self.units = folder / "units"
        for path in (self.accounts, self.sync, self.units):
            path.mkdir()
        for unit in ("backup", "verify"):
            (self.units / f"language-guard-sync-{unit}.timer").write_text("x", encoding="utf-8")
        self.state = folder / "state.json"
        self.result = folder / "result.json"
        self.live_sync = folder / "study_sync.db"
        self.live_sync.write_bytes(b"live")
        self.sync_expected = sync_expected
        self.probes = {
            "service": "active",
            "public_health": "Language Guard account server is running.",
            "disk": (100, 10),
            "flags": [{"readable": True, "value": "1"}, {"readable": True, "value": None}],
        }
        self.rejecting: set[str] = set()
        self.sent: list[tuple[datetime, str, str, dict]] = []

    def _module(self):
        spec = importlib.util.spec_from_file_location("fresh_health_monitor", APP / "health_monitor.py")
        module = importlib.util.module_from_spec(spec)
        import sys

        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        module.SNAPSHOT_RETRY_SECONDS = 0
        return module

    def run(self, mode: str, now: datetime):
        module = self._module()
        config = module.HealthConfig(
            state_path=str(self.state),
            witness_path=str(self.folder / "witness"),
            accounts_backup_dir=str(self.accounts),
            accounts_live_db=str(self.folder / "live-accounts.db"),
            sync_live_db=str(self.live_sync),
            sync_backup_dir=str(self.sync),
            systemd_dir=str(self.units),
            verify_result_path=str(self.result),
            now=now,
        )
        if hasattr(config, "sync_expected"):
            config.sync_expected = self.sync_expected

        def transport(channels, envelope, heartbeat):
            if not channels:
                return health_handoff.HandoffResult({})
            health_handoff.validate_request(
                {"v": 1, "channels": list(channels), "heartbeat": heartbeat, **envelope}
            )
            lines = {line["name"]: (line["status"], line["detail"]) for line in envelope["lines"]}
            results = {}
            for channel in channels:
                accepted = channel not in self.rejecting
                results[channel] = (
                    health_notify.PROVIDER_ACCEPTED if accepted else health_notify.PROVIDER_REJECTED
                )
                if accepted:
                    self.sent.append((now, channel, envelope["event"], lines))
            return health_handoff.HandoffResult(results)

        return module.run_health(mode, config, self.probes, {}, transport=transport)

    def account_backup(self, now: datetime, damaged: bool = False) -> Path:
        path = self.accounts / f"accounts-{now:%Y%m%d-%H%M%S}.db"
        os.chmod(self.accounts, 0o755)
        connection = sqlite3.connect(path)
        # Production switched accounts.db to WAL on 21 December, after that day's backup.
        connection.execute(f"PRAGMA journal_mode={'WAL' if now.date() > DAY21 else 'DELETE'}")
        connection.execute("CREATE TABLE users (id INTEGER)")
        connection.commit()
        connection.close()
        if damaged:
            path.write_bytes(b"not a database, synthetic")
        os.utime(path, (now.timestamp(), now.timestamp()))
        os.chmod(self.accounts, 0o555)
        return path

    def sync_backup(self, now: datetime) -> Path:
        path = self.sync / f"study-sync-{now:%Y%m%d-%H%M%S}-000001.db"
        path.write_bytes(f"synthetic {now}".encode())
        os.utime(path, (now.timestamp(), now.timestamp()))
        return path

    def verify(self, now: datetime, status: str = "VERIFIED") -> None:
        newest = Path(sync_restore_verify._newest_candidate(str(self.sync)))
        info = newest.stat()
        self._module().note_sync_verify_result(
            str(self.result),
            status,
            backup_name=newest.name,
            backup_bytes=info.st_size,
            backup_mtime_ns=info.st_mtime_ns,
            backup_sha256=sync_restore_verify.file_sha256(str(newest)),
            checked_at=f"{now:%Y-%m-%dT%H:%M:%SZ}",
        )

    def day(self, day: date, *, damaged=False, verify="VERIFIED", hooks=None) -> None:
        """One UTC day: backups, verifier, a check every 30 minutes, one report."""
        local = lambda hour: datetime.combine(day, time(hour), AMSTERDAM).astimezone(timezone.utc)
        jobs = [
            (at(day, "03:19:23"), lambda now: self.account_backup(now, damaged)),
            (at(day, "04:50:00"), self.sync_backup),
            (local(9), lambda now: self.run("report", now)),
        ]
        if verify:
            jobs.append((local(8) + timedelta(seconds=2), lambda now: self.verify(now, verify)))
        for clock, job in (hooks or {}).items():
            jobs.append((at(day, clock), lambda now, job=job: job()))
        jobs += [
            (at(day, "00:00") + timedelta(minutes=30 * slot, seconds=20), lambda now: self.run("check", now))
            for slot in range(48)
        ]
        for now, job in sorted(jobs, key=lambda item: item[0]):
            job(now)

    def settle(self, day: date) -> None:
        """A finished ordinary day, then forget its messages."""
        self.day(day)
        self.sent.clear()

    def counts(self, day: date) -> dict:
        found = Counter(channel for now, channel, _event, _lines in self.sent if now.date() == day)
        return {channel: found[channel] for channel in CHANNELS}

    def events(self, channel: str = "email") -> list[str]:
        return [f"{now:%d %H:%M} {event}" for now, name, event, _lines in self.sent if name == channel]

    def lines(self, moment: str, channel: str = "email") -> dict:
        return next(
            lines for now, name, _event, lines in self.sent
            if name == channel and f"{now:%d %H:%M}" == moment
        )


@pytest.fixture
def timeline(tmp_path):
    line = Timeline(tmp_path)
    yield line
    os.chmod(line.accounts, 0o755)


def both(count: int) -> dict:
    return {"telegram": count, "email": count}


def test_healthy_days_send_only_the_daily_report(timeline):
    timeline.settle(DAY20)
    timeline.day(DAY21)
    timeline.day(DAY22)
    assert timeline.events() == ["21 08:00 report", "22 08:00 report"]
    assert timeline.counts(DAY21) == timeline.counts(DAY22) == both(1)
    assert timeline.lines("22 08:00")["sync_flag"] == ("VERIFIED", "on-expected")


@pytest.mark.parametrize("first", [date(2026, 10, 23), date(2027, 3, 26)])
def test_daylight_saving_changes_do_not_add_or_remove_a_message(timeline, first):
    timeline.settle(first)
    for offset in range(1, 5):
        day = first + timedelta(days=offset)
        timeline.day(day)
        assert timeline.counts(day) == both(1)
    assert {event.split()[-1] for event in timeline.events()} == {"report"}


def test_pending_backup_is_shown_as_unverified(timeline):
    timeline.settle(DAY20)
    seen = []
    timeline.day(DAY21, hooks={"05:10": lambda: seen.append(timeline.run("check", at(DAY21, "05:10")))})
    check = next(item for item in seen[0].checks if item.name == "sync_verify")
    assert (check.status, check.detail) == ("UNKNOWN", "awaiting-scheduled-verify")
    assert seen[0].overall == "UNKNOWN"


def test_unrelated_persistent_failure_does_not_repeat_the_daily_cycle(timeline):
    """The production condition on 21 December: one check fails all the time."""
    timeline.sync_expected = ""
    timeline.settle(DAY20)
    timeline.day(DAY21)
    timeline.day(DAY22)
    assert timeline.events() == ["21 08:00 report", "22 08:00 report"]
    assert timeline.lines("22 08:00")["sync_flag"] == ("FAILED", "on")


def test_account_failure_during_pending_sync_alerts_once_and_recovers_once(timeline):
    timeline.settle(DAY21)
    timeline.day(DAY22, damaged=True)
    # The sync check passes at 07:00. That neither sends nor closes anything.
    assert timeline.events() == ["22 03:30 check", "22 08:00 report"]
    assert timeline.lines("22 08:00")["accounts_integrity"] == ("FAILED", "malformed")
    assert timeline.lines("22 08:00")["sync_verify"][0] == "VERIFIED"
    timeline.day(DAY23)
    assert timeline.events()[2:] == ["23 03:30 recovery", "23 08:00 report"]
    assert timeline.counts(DAY22) == timeline.counts(DAY23) == both(2)


def test_new_incident_while_the_scheduled_check_is_pending_is_immediate(timeline):
    timeline.settle(DAY21)
    timeline.day(DAY22, hooks={"05:40": lambda: timeline.probes.update(service="failed")})
    assert timeline.events() == ["22 06:00 check", "22 08:00 report"]


def test_persistent_incident_is_announced_once_across_restarts(timeline):
    timeline.settle(DAY20)
    for day in (DAY21, DAY22, DAY23):
        timeline.day(day, damaged=True)
    assert timeline.events() == [
        "21 03:30 check", "21 08:00 report", "22 08:00 report", "23 08:00 report",
    ]


def test_rejected_channel_is_retried_until_accepted_without_repeating_the_other(timeline):
    timeline.settle(DAY21)
    timeline.rejecting = {"email"}
    timeline.day(DAY22, damaged=True, hooks={"04:40": timeline.rejecting.clear})
    assert timeline.events("telegram") == ["22 03:30 check", "22 08:00 report"]
    assert timeline.events("email") == ["22 05:00 check", "22 08:00 report"]


def test_rejected_report_is_retried_by_the_next_check(timeline):
    timeline.settle(DAY21)
    timeline.day(
        DAY22,
        hooks={"07:50": lambda: timeline.rejecting.add("email"), "08:10": timeline.rejecting.clear},
    )
    assert timeline.events("telegram") == ["22 08:00 report"]
    assert timeline.events("email") == ["22 08:30 check"]


def test_overdue_verification_alerts_after_the_existing_deadline(timeline):
    timeline.settle(DAY21)
    timeline.day(DAY22, verify=None)
    # Deadline 10:00 Amsterdam. The report before it already shows the state.
    assert timeline.events() == ["22 08:00 report", "22 09:00 check"]
    assert timeline.lines("22 08:00")["sync_verify"] == ("UNKNOWN", "awaiting-scheduled-verify")
    assert timeline.lines("22 09:00")["sync_verify"] == ("UNKNOWN", "stale")


def test_failed_verification_alerts_and_its_recovery_leaves_other_incidents_open(timeline):
    timeline.settle(DAY21)
    timeline.day(DAY22, damaged=True, verify="FAILED")
    assert timeline.events() == ["22 03:30 check", "22 07:00 check", "22 08:00 report"]
    timeline.day(DAY23, damaged=True)
    assert timeline.events()[3:] == ["23 07:00 recovery", "23 08:00 report"]
    assert timeline.lines("23 07:00")["accounts_integrity"] == ("FAILED", "malformed")
    assert ["accounts_integrity", "FAILED:damaged"] in json.loads(timeline.state.read_text())["fingerprint"]


def test_recovery_does_not_hide_a_new_incident_in_the_same_run(timeline):
    timeline.settle(DAY21)
    timeline.probes["service"] = "failed"
    timeline.run("check", at(DAY21, "23:59"))
    timeline.probes.update(service="active", disk=(100, 97))
    timeline.run("check", at(DAY22, "00:01"))
    assert timeline.events() == ["21 23:59 check", "22 00:01 check"]


def test_first_backup_without_earlier_evidence_is_not_treated_as_pending(timeline):
    timeline.account_backup(at(DAY22, "03:19"))
    timeline.sync_backup(at(DAY22, "04:50"))
    result = timeline.run("check", at(DAY22, "05:00"))
    assert next(c for c in result.checks if c.name == "sync_verify").detail == "never-run"
    assert timeline.counts(DAY22) == both(1)


def _tamper_recorded(line: Timeline) -> None:
    recorded = line.sync / json.loads(line.result.read_text())["backup_name"]
    info = recorded.stat()
    recorded.write_bytes(b"?" * info.st_size)
    os.utime(recorded, ns=(info.st_mtime_ns, info.st_mtime_ns))


def _remove_recorded(line: Timeline) -> None:
    (line.sync / json.loads(line.result.read_text())["backup_name"]).unlink()


def _empty_newest(line: Timeline) -> None:
    Path(sync_restore_verify._newest_candidate(str(line.sync))).write_bytes(b"")


def _older_than_the_pass(line: Timeline) -> None:
    newest = sync_restore_verify._newest_candidate(str(line.sync))
    old = at(DAY21, "05:00").timestamp()
    os.utime(newest, (old, old))


def _no_verify_timer(line: Timeline) -> None:
    (line.units / "language-guard-sync-verify.timer").unlink()


@pytest.mark.parametrize(
    "change", [_tamper_recorded, _remove_recorded, _empty_newest, _older_than_the_pass, _no_verify_timer]
)
def test_only_an_expected_new_backup_is_quiet(timeline, change):
    timeline.settle(DAY21)
    timeline.sync_backup(at(DAY22, "04:50"))
    timeline.run("check", at(DAY22, "05:00"))
    assert timeline.sent == []
    change(timeline)
    result = timeline.run("check", at(DAY22, "05:30"))
    assert next(c for c in result.checks if c.name == "sync_verify").detail == "stale"
    assert timeline.events() == ["22 05:30 check"]


def test_missing_sync_backups_fail(timeline):
    timeline.settle(DAY21)
    for path in timeline.sync.iterdir():
        path.unlink()
    timeline.run("check", at(DAY22, "05:00"))
    assert timeline.lines("22 05:00")["sync_backup"] == ("FAILED", "missing-backup")


def test_could_not_check_and_proven_damage_are_separate_incidents(timeline):
    timeline.settle(DAY21)
    snapshot = timeline.account_backup(at(DAY22, "03:19"))
    sound = snapshot.read_bytes()
    os.chmod(timeline.accounts, 0o755)
    journal = Path(str(snapshot) + "-journal")
    moments = iter(at(DAY22, "03:30") + timedelta(minutes=30 * step) for step in range(9))
    check = lambda: timeline.run("check", next(moments))
    journal.write_bytes(b"x")
    check(), check()
    assert timeline.events() == ["22 03:30 check"]
    journal.unlink()
    snapshot.write_bytes(b"damaged")
    check(), check()
    assert timeline.events()[1:] == ["22 04:30 check"]
    # Alternating reasons do not produce a stream of messages.
    journal.write_bytes(b"x")
    check()
    journal.unlink()
    check()
    assert len(timeline.events()) == 2
    snapshot.write_bytes(sound)
    check(), check()
    assert timeline.events()[2:] == ["22 06:30 recovery"]


def test_repeated_report_does_not_swallow_a_new_incident(timeline):
    timeline.settle(DAY21)
    timeline.run("report", at(DAY22, "08:00"))
    timeline.probes["service"] = "failed"
    timeline.run("report", at(DAY22, "08:05"))
    timeline.run("check", at(DAY22, "08:30"))
    timeline.run("check", at(DAY22, "09:00"))
    assert timeline.events() == ["22 08:00 report", "22 08:30 check"]


def test_deployed_state_recovers_once_without_cleanup(timeline):
    """State as the deployed collector left it on 22 December after 07:00 UTC."""
    timeline.settle(DAY21)
    snapshot = timeline.account_backup(at(DAY22, "03:19:23"))
    timeline.sync_backup(at(DAY22, "04:50"))
    timeline.verify(at(DAY22, "07:00:02"))
    info = snapshot.stat()
    state = json.loads(timeline.state.read_text())
    state["integrity"] = {
        "identity": f"{info.st_dev}:{info.st_ino}:{info.st_size}:{info.st_mtime_ns}",
        "status": "FAILED",
        "name": snapshot.name,
    }
    state["fingerprint"] = [
        ["account_service", "VERIFIED"], ["public_health", "VERIFIED"],
        ["accounts_backup_age", "VERIFIED"], ["accounts_integrity", "FAILED"],
        ["disk", "VERIFIED"], ["sync_flag", "FAILED"], ["sync_database", "VERIFIED"],
        ["sync_backup", "VERIFIED"], ["sync_verify", "VERIFIED"],
    ]
    timeline.state.write_text(json.dumps(state))
    for clock in ("10:30", "11:00", "11:30"):
        timeline.run("check", at(DAY22, clock))
    assert timeline.events() == ["22 10:30 recovery"]
    assert timeline.lines("22 10:30")["accounts_integrity"][0] == "VERIFIED"
    assert timeline.lines("22 10:30")["sync_flag"] == ("VERIFIED", "on-expected")
