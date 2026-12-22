"""Accounts snapshot check: WAL snapshots, read failures and recovery.

Synthetic databases in temporary folders only.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
from datetime import datetime, timezone
from pathlib import Path

import pytest

import health_handoff
import health_monitor
from health_monitor import FAILED, VERIFIED, HealthConfig, SnapshotError

ROOT = Path(__file__).resolve().parents[1]
POSIX = sys.platform != "win32"
posix_only = pytest.mark.skipif(not POSIX, reason="POSIX permissions and locks")


@pytest.fixture(autouse=True)
def _no_retry_delay(monkeypatch):
    monkeypatch.setattr(health_monitor, "SNAPSHOT_RETRY_SECONDS", 0)


@pytest.fixture
def public_dir():
    """A folder that an unprivileged user can reach. ``tmp_path`` is 0700."""
    folder = Path(tempfile.mkdtemp(prefix="lg-snapshot-"))
    os.chmod(folder, 0o755)
    yield folder
    # A folder must be opened up before os.walk lists it.
    for current, names, _files in os.walk(folder):
        for name in names:
            os.chmod(os.path.join(current, name), 0o700)
    shutil.rmtree(folder)


def _backup_accounts():
    script = ROOT / "deploy" / "hetzner" / "backup_accounts.py"
    spec = importlib.util.spec_from_file_location("backup_accounts_snapshots", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _live(path: Path, journal: str) -> None:
    connection = sqlite3.connect(path)
    assert connection.execute(f"PRAGMA journal_mode={journal}").fetchone()[0] == journal.lower()
    connection.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)")
    connection.executemany("INSERT INTO users(name) VALUES (?)", [("synthetic" * 40,)] * 200)
    connection.commit()
    connection.close()


def _published(folder: Path, journal: str = "WAL") -> tuple[Path, Path]:
    """One snapshot made by the real producer. Returns (live, snapshot)."""
    live = folder / "live.db"
    _live(live, journal)
    backups = folder / "backups"
    assert _backup_accounts().backup_file(str(live), str(backups)) == 0
    return live, next(backups.glob("accounts-*.db"))


def _config(folder: Path, live: Path, snapshot: Path) -> HealthConfig:
    return HealthConfig(
        state_path=str(folder / "state" / "health.json"),
        witness_path=str(folder / "state" / "witness"),
        accounts_backup_dir=str(snapshot.parent),
        accounts_live_db=str(live),
        sync_live_db=str(folder / "study_sync.db"),
        sync_backup_dir=str(folder / "study-sync"),
        systemd_dir=str(folder / "systemd"),
        now=datetime.now(timezone.utc),
    )


def _check(config: HealthConfig) -> health_monitor.Check:
    result = health_monitor.run_health("check", config, {}, {})
    return next(item for item in result.checks if item.name == "accounts_integrity")


def _as_other_user(folder: Path, body: str) -> str:
    """Run ``body`` without root rights, on copies of the two monitor modules."""
    modules = folder / "modules"
    modules.mkdir(exist_ok=True)
    os.chmod(modules, 0o755)
    for name in ("health_monitor.py", "health_notify.py"):
        shutil.copyfile(ROOT / "app" / name, modules / name)
        os.chmod(modules / name, 0o644)
    options = {}
    if os.geteuid() == 0:
        options = {"user": 65534, "group": 65534, "extra_groups": []}
    code = f"import sys; sys.path.insert(0, {str(modules)!r})\n" + textwrap.dedent(body)
    try:
        done = subprocess.run(
            [sys.executable, "-B", "-c", code],
            capture_output=True,
            text=True,
            timeout=60,
            cwd=folder,
            **options,
        )
    except PermissionError:
        pytest.skip("the interpreter is not reachable by an unprivileged user")
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@posix_only
@pytest.mark.parametrize("journal, header", [("DELETE", (1, 1)), ("WAL", (2, 2))])
def test_clean_snapshot_verifies_unprivileged_in_a_read_only_folder(public_dir, journal, header):
    live, snapshot = _published(public_dir, journal)
    assert tuple(snapshot.read_bytes()[18:20]) == header
    before = snapshot.read_bytes()
    if os.geteuid() == 0:
        os.chown(snapshot, 65534, 65534)
    os.chmod(snapshot.parent, 0o555)
    out = _as_other_user(
        public_dir,
        f"""
        import os, sqlite3, health_monitor
        folder, path, live = {str(snapshot.parent)!r}, {str(snapshot)!r}, {str(live)!r}
        assert not os.access(folder, os.W_OK)
        try:
            c = sqlite3.connect("file:" + path + "?mode=ro", uri=True)
            c.execute("PRAGMA integrity_check").fetchone()
            print("path-open ok")
        except sqlite3.OperationalError:
            print("path-open refused")
        print(health_monitor.snapshot_integrity(path, live))
        """,
    ).splitlines()
    # The first line is the old way of opening the file. It is the defect.
    assert out == ["path-open ok" if journal == "DELETE" else "path-open refused", VERIFIED]
    assert snapshot.read_bytes() == before
    assert [item.name for item in snapshot.parent.iterdir()] == [snapshot.name]


@posix_only
def test_permission_repair_recovers_for_the_same_file(public_dir):
    live, snapshot = _published(public_dir)
    state = public_dir / "state"
    state.mkdir()
    config = _config(public_dir, live, snapshot)
    if os.geteuid() == 0:
        os.chown(state, 65534, 65534)
    body = f"""
        import health_monitor
        from datetime import datetime, timezone
        health_monitor.SNAPSHOT_RETRY_SECONDS = 0
        config = health_monitor.HealthConfig(**{ {**config.__dict__, 'now': None}!r})
        result = health_monitor.run_health("check", config, {{}}, {{}})
        found = next(c for c in result.checks if c.name == "accounts_integrity")
        print(found.status, found.detail)
        """
    os.chmod(snapshot, 0o000)
    inode, modified = snapshot.stat().st_ino, snapshot.stat().st_mtime_ns
    assert _as_other_user(public_dir, body) == "FAILED unreadable"
    os.chmod(snapshot, 0o644)
    assert (snapshot.stat().st_ino, snapshot.stat().st_mtime_ns) == (inode, modified)
    assert _as_other_user(public_dir, body) == f"VERIFIED {snapshot.name}"


@posix_only
def test_unreadable_folder_is_reported_and_does_not_stop_the_run(public_dir):
    live, snapshot = _published(public_dir)
    os.chmod(snapshot.parent, 0o000)
    out = _as_other_user(
        public_dir,
        f"""
        import health_monitor
        config = health_monitor.HealthConfig("", "", {str(snapshot.parent)!r}, {str(live)!r}, "", "", "")
        from datetime import datetime, timezone
        for item in health_monitor._accounts(config, {{}}, datetime.now(timezone.utc)):
            print(item.name, item.status, item.detail)
        """,
    )
    assert out.splitlines() == [
        "accounts_backup_age FAILED unreadable",
        "accounts_integrity FAILED unreadable",
    ]


def test_deployed_failed_cache_is_checked_again_without_cleanup(tmp_path):
    live, snapshot = _published(tmp_path)
    config = _config(tmp_path, live, snapshot)
    info = snapshot.stat()
    state = Path(config.state_path)
    state.parent.mkdir()
    # Exactly what the deployed collector wrote: no reason, four-part identity.
    legacy = f"{info.st_dev}:{info.st_ino}:{info.st_size}:{info.st_mtime_ns}"
    state.write_text(
        json.dumps(
            {
                "integrity": {"identity": legacy, "status": FAILED, "name": snapshot.name},
                "fingerprint": [["accounts_integrity", FAILED]],
            }
        ),
        encoding="utf-8",
    )
    assert _check(config).status == VERIFIED
    assert json.loads(state.read_text(encoding="utf-8"))["integrity"]["status"] == VERIFIED


def test_failed_result_is_not_reused_and_a_pass_is(tmp_path, monkeypatch):
    live, snapshot = _published(tmp_path)
    config = _config(tmp_path, live, snapshot)
    outcomes = [FAILED, FAILED, VERIFIED]
    calls = []

    def scripted(path, live_db):
        calls.append(path)
        return outcomes[len(calls) - 1]

    monkeypatch.setattr(health_monitor, "snapshot_integrity", scripted)
    seen = [_check(config) for _ in range(5)]
    assert [item.status for item in seen] == [FAILED, FAILED, VERIFIED, VERIFIED, VERIFIED]
    assert seen[0].detail == "integrity-failed"
    assert len(calls) == 3


def _hold(path: Path, statement: str) -> subprocess.Popen:
    code = (
        "import sqlite3,sys\n"
        "c=sqlite3.connect(sys.argv[1],isolation_level=None)\n"
        f"c.execute({statement!r})\n"
        "print('held',flush=True)\nsys.stdin.read()\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", code, str(path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert process.stdout.readline().strip() == "held"
    return process


@posix_only
@pytest.mark.parametrize("statement", ["BEGIN IMMEDIATE", "BEGIN EXCLUSIVE"])
def test_snapshot_held_by_a_writer_is_locked_then_recovers(tmp_path, statement):
    live, snapshot = _published(tmp_path, "DELETE")
    config = _config(tmp_path, live, snapshot)
    holder = _hold(snapshot, statement)
    try:
        assert _check(config) == health_monitor.Check("accounts_integrity", FAILED, "locked")
    finally:
        holder.communicate(timeout=20)
    assert _check(config).status == VERIFIED


def test_check_does_not_leave_a_lock_that_blocks_the_backup(tmp_path):
    live, snapshot = _published(tmp_path, "DELETE")
    assert health_monitor.snapshot_integrity(str(snapshot), str(live)) == VERIFIED
    writer = sqlite3.connect(snapshot, timeout=0)
    writer.execute("BEGIN EXCLUSIVE")
    writer.close()


def test_snapshot_that_finishes_during_the_run_is_not_an_incident(tmp_path, monkeypatch):
    live, snapshot = _published(tmp_path)
    config = _config(tmp_path, live, snapshot)
    finished = snapshot.read_bytes()
    snapshot.write_bytes(b"")
    waits = []

    def publish(seconds):
        waits.append(seconds)
        snapshot.write_bytes(finished)

    monkeypatch.setattr(health_monitor.time, "sleep", publish)
    assert _check(config).status == VERIFIED
    assert len(waits) == 1


def test_reserved_name_left_empty_is_a_failure_and_retries_are_bounded(tmp_path, monkeypatch):
    live, snapshot = _published(tmp_path)
    config = _config(tmp_path, live, snapshot)
    snapshot.write_bytes(b"")
    waits = []
    monkeypatch.setattr(health_monitor.time, "sleep", waits.append)
    assert _check(config) == health_monitor.Check("accounts_integrity", FAILED, "incomplete")
    assert len(waits) == health_monitor.SNAPSHOT_ATTEMPTS - 1


@pytest.mark.parametrize("suffix", ["-wal", "-journal"])
def test_snapshot_that_depends_on_a_sidecar_is_not_verified_or_changed(tmp_path, suffix):
    live, snapshot = _published(tmp_path)
    sidecar = Path(str(snapshot) + suffix)
    sidecar.write_bytes(b"pending frames")
    config = _config(tmp_path, live, snapshot)
    assert _check(config) == health_monitor.Check("accounts_integrity", FAILED, "sidecar")
    assert sidecar.read_bytes() == b"pending frames"


def test_committed_rows_that_live_only_in_the_wal_are_not_ignored(tmp_path):
    live, snapshot = _published(tmp_path)
    writer = sqlite3.connect(snapshot)
    writer.execute("INSERT INTO users(name) VALUES ('only-in-wal')")
    writer.commit()
    try:
        with pytest.raises(SnapshotError) as caught:
            health_monitor.snapshot_integrity(str(snapshot), str(live))
        assert caught.value.reason == "sidecar"
    finally:
        writer.close()


def test_file_replaced_or_rewritten_during_the_read_is_not_verified(tmp_path, monkeypatch):
    live, snapshot = _published(tmp_path)
    real_read = os.read

    def replace_after(descriptor, count):
        piece = real_read(descriptor, count)
        monkeypatch.setattr(health_monitor.os, "read", real_read)
        other = tmp_path / "other"
        other.write_bytes(snapshot.read_bytes())
        os.replace(other, snapshot)
        return piece

    if POSIX:
        monkeypatch.setattr(health_monitor.os, "read", replace_after)
        with pytest.raises(SnapshotError) as caught:
            health_monitor.snapshot_integrity(str(snapshot), str(live))
        assert caught.value.reason == "changed"
    assert health_monitor.snapshot_integrity(str(snapshot), str(live)) == VERIFIED


@posix_only
def test_rewrite_with_restored_size_and_time_is_checked_again(tmp_path):
    live, snapshot = _published(tmp_path)
    config = _config(tmp_path, live, snapshot)
    assert _check(config).status == VERIFIED
    info = snapshot.stat()
    with open(snapshot, "r+b") as handle:
        handle.seek(4096)
        handle.write(b"\xff" * 4096)
    os.utime(snapshot, ns=(info.st_atime_ns, info.st_mtime_ns))
    assert (snapshot.stat().st_size, snapshot.stat().st_mtime_ns) == (info.st_size, info.st_mtime_ns)
    assert _check(config).status == FAILED


def _damage(snapshot: Path, kind: str) -> None:
    content = bytearray(snapshot.read_bytes())
    if kind == "page":
        content[4096:8192] = b"\xff" * 4096
    elif kind == "truncated":
        del content[len(content) // 2 :]
    elif kind == "not-sqlite":
        content[:16] = b"x" * 16
    snapshot.write_bytes(content)


@pytest.mark.parametrize("kind", ["page", "truncated", "not-sqlite"])
def test_damaged_snapshot_fails_with_a_damage_code(tmp_path, kind):
    live, snapshot = _published(tmp_path)
    config = _config(tmp_path, live, snapshot)
    _damage(snapshot, kind)
    found = _check(config)
    assert found.status == FAILED
    assert found.detail in {"integrity-failed", "malformed"}


def test_symlink_and_live_hard_link_are_refused_with_codes(tmp_path):
    live, snapshot = _published(tmp_path)
    config = _config(tmp_path, live, snapshot)
    snapshot.unlink()
    try:
        os.symlink(live, snapshot)
    except OSError:
        pytest.skip("symlinks are not available")
    assert _check(config).detail == "symlink"
    snapshot.unlink()
    os.link(live, snapshot)
    before = live.read_bytes()
    assert _check(config).detail == "live-path"
    assert live.read_bytes() == before


def test_snapshot_removed_by_retention_during_the_listing_is_skipped(tmp_path, monkeypatch):
    live, snapshot = _published(tmp_path)
    config = _config(tmp_path, live, snapshot)
    real_listdir = os.listdir

    def listing(path):
        names = real_listdir(path)
        if os.path.abspath(path) == str(snapshot.parent):
            names.append("accounts-20200101-000000.db")
        return names

    monkeypatch.setattr(health_monitor.os, "listdir", listing)
    assert _check(config).status == VERIFIED


def test_oversized_snapshot_and_sqlite_errors_are_not_called_damage(tmp_path, monkeypatch):
    live, snapshot = _published(tmp_path)
    config = _config(tmp_path, live, snapshot)
    monkeypatch.setattr(health_monitor, "SNAPSHOT_MAX_BYTES", 10)
    assert _check(config).detail == "too-large"
    monkeypatch.undo()
    monkeypatch.setattr(health_monitor, "SNAPSHOT_RETRY_SECONDS", 0)

    def broken(*_args, **_kwargs):
        raise sqlite3.OperationalError("secret path /opt/private and user@example.com")

    monkeypatch.setattr(health_monitor.sqlite3, "connect", broken)
    found = _check(config)
    assert (found.status, found.detail) == (FAILED, "check-error")


@pytest.mark.parametrize(
    "reason",
    "missing unreadable symlink not-a-file live-path incomplete locked changed "
    "sidecar too-large malformed check-error integrity-failed".split(),
)
def test_every_code_passes_the_deployed_notifier_allowlist(reason):
    request = {
        "v": 1,
        "channels": ["email"],
        "event": "check",
        "lines": [{"name": "accounts_integrity", "status": FAILED, "detail": reason}],
    }
    assert health_handoff.validate_request(request)["lines"][0]["detail"] == reason
