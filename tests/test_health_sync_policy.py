"""Expected sync state, flag sources and an unconfigured RPO."""

from __future__ import annotations

import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

import health_handoff
import health_monitor
from health_monitor import FAILED, SKIPPED, UNKNOWN, VERIFIED, HealthConfig

HETZNER = Path(__file__).resolve().parents[1] / "deploy" / "hetzner"


@pytest.fixture
def report():
    spec = importlib.util.spec_from_file_location("health_report_policy", HETZNER / "health_report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ON = {"readable": True, "value": "1"}
OFF = {"readable": True, "value": "0"}
ABSENT = {"readable": True, "value": None}
UNREADABLE = {"readable": False, "value": None}


@pytest.mark.parametrize(
    "expected, readings, status, detail",
    [
        # No policy configured: the established default expects off.
        ("", [ABSENT, ABSENT], VERIFIED, "off"),
        ("", [OFF, ABSENT], VERIFIED, "off"),
        ("", [ON, ABSENT], FAILED, "on"),
        ("", [ON, UNREADABLE], FAILED, "on"),
        ("off", [ABSENT, ABSENT], VERIFIED, "off"),
        ("off", [ON, ON], FAILED, "on"),
        ("off", [OFF, UNREADABLE], UNKNOWN, "unreadable"),
        # Sync expected on: an absent override is not an off reading.
        ("on", [ON, ABSENT, ABSENT], VERIFIED, "on-expected"),
        ("on", [ABSENT, ON], VERIFIED, "on-expected"),
        ("on", [OFF, ABSENT], FAILED, "off"),
        ("on", [ABSENT, ABSENT], FAILED, "unset"),
        ("on", [ON, UNREADABLE], UNKNOWN, "unreadable"),
        ("on", [OFF, UNREADABLE], FAILED, "off"),
        ("on", [{"readable": True, "value": "true"}], FAILED, "off"),
        # Contradicting sources fail under every policy.
        ("", [ON, OFF], FAILED, "conflict"),
        ("on", [ON, OFF], FAILED, "conflict"),
        ("off", [ON, OFF, UNREADABLE], FAILED, "conflict"),
        ("yes", [ON], UNKNOWN, "policy-invalid"),
    ],
)
def test_flag_is_compared_with_the_configured_policy(expected, readings, status, detail):
    found = health_monitor._flag({"flags": readings}, expected)
    assert (found.status, found.detail) == (status, detail)
    health_handoff.validate_request(
        {
            "v": 1,
            "channels": ["email"],
            "event": "check",
            "lines": [{"name": found.name, "status": found.status, "detail": found.detail}],
        }
    )


def test_unreadable_probe_is_unknown_under_every_policy():
    for expected in ("", "on", "off"):
        assert health_monitor._flag({}, expected).status == UNKNOWN


def _units(tmp_path: Path, monkeypatch, env: str, dropin: str | None = None) -> None:
    units = tmp_path / "units"
    (units / "language-guard.service.d").mkdir(parents=True)
    (units / "language-guard.service").write_text("[Service]\n", encoding="utf-8")
    if dropin is not None:
        (units / "language-guard.service.d" / "10.conf").write_text(dropin, encoding="utf-8")
    env_file = tmp_path / "server.env"
    env_file.write_text(env, encoding="utf-8")
    monkeypatch.setenv("SYSTEMD_UNIT_DIR", str(units))
    monkeypatch.setenv("HEALTH_ENV_FILE", str(env_file))
    monkeypatch.delenv("STUDY_SYNC_ENABLED", raising=False)


@pytest.mark.parametrize(
    "env, dropin, detail",
    [
        ("STUDY_SYNC_ENABLED=1\n", None, "on-expected"),
        ('STUDY_SYNC_ENABLED="1"\n', None, "on-expected"),
        ("export STUDY_SYNC_ENABLED=1 # live\n", None, "on-expected"),
        ("OTHER=1\n", "[Service]\nEnvironment=STUDY_SYNC_ENABLED=1\n", "on-expected"),
        ("STUDY_SYNC_ENABLED=1\n", "[Service]\n#Environment=STUDY_SYNC_ENABLED=0\n", "on-expected"),
        ("STUDY_SYNC_ENABLED=1\n", "[Service]\nEnvironment=STUDY_SYNC_ENABLED=0\n", "conflict"),
        ("STUDY_SYNC_ENABLED=1\nSTUDY_SYNC_ENABLED=0\n", None, "conflict"),
        ("STUDY_SYNC_ENABLED=\n", None, "off"),
        ("#STUDY_SYNC_ENABLED=1\n", None, "unset"),
    ],
)
def test_flag_sources_on_disk(report, tmp_path, monkeypatch, env, dropin, detail):
    _units(tmp_path, monkeypatch, env, dropin)
    assert health_monitor._flag({"flags": report._flags()}, "on").detail == detail


def _captured_config(report, monkeypatch) -> HealthConfig:
    seen = []

    def capture(mode, config, probes, senders, transport=None):
        seen.append(config)
        return health_monitor.HealthResult("OK", "", [], {}, "not-sent")

    monkeypatch.setattr(report.health_monitor, "run_health", capture)
    monkeypatch.setattr(report, "_probes", dict)
    assert report.main(["check"]) == 0
    return seen[0]


def test_policy_comes_from_the_unit_environment_only(report, tmp_path, monkeypatch):
    _units(tmp_path, monkeypatch, "STUDY_SYNC_ENABLED=1\nHEALTH_SYNC_EXPECTED=on\n")
    monkeypatch.delenv("HEALTH_SYNC_EXPECTED", raising=False)
    assert _captured_config(report, monkeypatch).sync_expected == ""
    monkeypatch.setenv("HEALTH_SYNC_EXPECTED", " On ")
    assert _captured_config(report, monkeypatch).sync_expected == "on"


def test_unit_templates_do_not_choose_a_policy():
    for name in ("language-guard-health-check.service", "language-guard-health-report.service"):
        assert "HEALTH_SYNC_EXPECTED" not in (HETZNER / name).read_text(encoding="utf-8")


def test_unconfigured_rpo_is_not_verified_and_a_missing_backup_still_fails(tmp_path):
    units = tmp_path / "units"
    units.mkdir()
    (units / "language-guard-sync-backup.timer").write_text("x", encoding="utf-8")
    (tmp_path / "study_sync.db").write_bytes(b"live")
    now = datetime.now(timezone.utc)
    config = HealthConfig(
        state_path="",
        witness_path=str(tmp_path / "witness"),
        accounts_backup_dir="",
        accounts_live_db="",
        sync_live_db=str(tmp_path / "study_sync.db"),
        sync_backup_dir=str(tmp_path / "study-sync"),
        systemd_dir=str(units),
    )
    missing = health_monitor._sync_backup(config, {}, now)
    assert (missing.status, missing.detail) == (FAILED, "missing-backup")
    (tmp_path / "study-sync").mkdir()
    (tmp_path / "study-sync" / "study-sync-20260101-000000-000001.db").write_bytes(b"x")
    present = health_monitor._sync_backup(config, {}, now)
    assert (present.status, present.detail) == (SKIPPED, "rpo-inactive")
    config.rpo_hours = 26
    assert health_monitor._sync_backup(config, {}, now).status == VERIFIED
