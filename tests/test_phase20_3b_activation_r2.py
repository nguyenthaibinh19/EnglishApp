"""Phase 20.3B activation-safety preflight R2 — B4.1 / B3.1 / B5 / frozen anchor."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import app_environment
import config
import learning_runtime as lr


def _prod_identity(**overrides):
    base = {
        "is_production": True,
        "rc_smoke": False,
        "local_candidate": False,
        "isolated_rc": False,
        "build_channel": "production",
        "runtime_environment": "production",
        "is_non_production": False,
        "identity_error": "",
        "data_folder": "langstudyguard",
        "install_folder": "langstudyguard",
        "exe_basename": "langstudyguard.exe",
        "version": "1.5.0",
        "commit_sha": "test",
        "startup_link": "",
        "network_writes_allowed": True,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _rc_identity(**overrides):
    return _prod_identity(
        rc_smoke=True,
        data_folder="langstudyguard-rc",
        install_folder="langstudyguard-rc",
        exe_basename="langstudyguard-rc.exe",
        version="1.6.0",
        **overrides,
    )


def _release_base(tmp_path: Path) -> Path:
    base = tmp_path / "20d3-release"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _clear_activation_env(monkeypatch):
    for key in (
        "LG_RC_SMOKE",
        "LG_20D3_NETWORK_REFUSED",
        "LG_PRODUCTION_ADAPTIVE_READY",
        "LG_20D2_ISOLATED_RC",
        "LG_LOCAL_CANDIDATE",
        "LG_LOCKED_ADAPTIVE_READY",
        "LG_AUTHORIZED_RC_ROOT",
        "LG_TEST_RC_ANCHOR",
        "LG_DATA_DIR",
        "LG_ADAPTIVE_STUDY",
    ):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def _reset_activation_seams():
    lr._ACTIVATION_LSTAT = None
    lr._ACTIVATION_REALPATH = None
    lr._ACTIVATION_ISLINK = None
    lr._ACTIVATION_GET_FILE_ATTRIBUTES = None
    yield
    lr._ACTIVATION_LSTAT = None
    lr._ACTIVATION_REALPATH = None
    lr._ACTIVATION_ISLINK = None
    lr._ACTIVATION_GET_FILE_ATTRIBUTES = None


# --- B4.1 strict path inspection ---


def test_b41_dangling_final_symlink_refused(tmp_path, monkeypatch):
    """Dangling final symlink must be inspected (lstat success ⇒ refuse), not skipped."""
    base = tmp_path / "20d3-release"
    base.mkdir()
    link = base / "data"
    outside = tmp_path / "outside-target-missing"
    created = False
    try:
        link.symlink_to(outside, target_is_directory=True)
        created = True
    except OSError:
        # Inject seam: lstat succeeds, islink True (Windows without SeCreateSymbolicLink).
        real_lstat = os.lstat

        def fake_lstat(path):
            if os.path.normcase(os.path.abspath(path)) == os.path.normcase(
                os.path.abspath(str(link))
            ):
                return real_lstat(str(base))
            return real_lstat(path)

        lr._ACTIVATION_LSTAT = fake_lstat
        lr._ACTIVATION_ISLINK = lambda p: os.path.normcase(
            os.path.abspath(p)
        ) == os.path.normcase(os.path.abspath(str(link)))
    ok, detail = lr.resolve_activation_path(str(link), allow_missing_final=True)
    assert ok is False
    assert "symlink" in detail.lower() or "dangling" in detail.lower() or "link" in detail.lower()
    if not created:
        pytest.skip(
            "UNVERIFIED: real Windows dangling directory symlink creation unavailable; "
            "injected-seam control-flow covered"
        )


def test_b41_dangling_ancestor_link_refused(tmp_path):
    parent = tmp_path / "parent-link"
    leaf = parent / "data"
    created = False
    try:
        parent.symlink_to(tmp_path / "missing-ancestor", target_is_directory=True)
        created = True
    except OSError:
        real_lstat = os.lstat

        def fake_lstat(path):
            norm = os.path.normcase(os.path.abspath(path))
            if norm == os.path.normcase(os.path.abspath(str(parent))):
                return real_lstat(str(tmp_path))
            if norm == os.path.normcase(os.path.abspath(str(leaf))):
                raise FileNotFoundError(path)
            return real_lstat(path)

        lr._ACTIVATION_LSTAT = fake_lstat
        lr._ACTIVATION_ISLINK = lambda p: os.path.normcase(
            os.path.abspath(p)
        ) == os.path.normcase(os.path.abspath(str(parent)))
    ok, detail = lr.resolve_activation_path(str(leaf), allow_missing_final=True)
    assert ok is False
    assert "symlink" in detail.lower() or "dangling" in detail.lower() or "link" in detail.lower()
    if not created:
        pytest.skip(
            "UNVERIFIED: real Windows dangling ancestor symlink creation unavailable; "
            "injected-seam control-flow covered"
        )


def test_b41_injected_inspection_failure_refused(tmp_path):
    base = tmp_path / "20d3-release"
    base.mkdir()
    target = base / "data"
    target.mkdir()

    def boom_islink(path):
        if os.path.normcase(os.path.abspath(path)) == os.path.normcase(
            os.path.abspath(str(target))
        ):
            raise OSError("injected inspection failure")
        return os.path.islink(path)

    lr._ACTIVATION_ISLINK = boom_islink
    ok, detail = lr.resolve_activation_path(str(target), allow_missing_final=False)
    assert ok is False
    assert "inspection failed" in detail.lower()


def test_b41_injected_realpath_failure_refused(tmp_path):
    base = tmp_path / "20d3-release"
    base.mkdir()
    target = base / "data"
    target.mkdir()

    def boom_realpath(path):
        raise OSError("injected realpath failure")

    lr._ACTIVATION_REALPATH = boom_realpath
    ok, detail = lr.resolve_activation_path(str(target), allow_missing_final=False)
    assert ok is False
    assert "realpath" in detail.lower()


def test_b41_invalid_file_attributes_on_existing_refused(tmp_path):
    if os.name != "nt":
        pytest.skip("GetFileAttributesW is Windows-only")
    base = tmp_path / "20d3-release"
    base.mkdir()
    target = base / "data"
    target.mkdir()
    lr._ACTIVATION_GET_FILE_ATTRIBUTES = lambda _p: 0xFFFFFFFF
    ok, detail = lr.resolve_activation_path(str(target), allow_missing_final=False)
    assert ok is False
    assert "GetFileAttributesW" in detail or "failed" in detail.lower()


def test_b41_existing_nondirectory_refused(tmp_path):
    base = tmp_path / "20d3-release"
    base.mkdir()
    file_path = base / "data"
    file_path.write_text("not-a-dir", encoding="utf-8")
    ok, detail = lr.resolve_activation_path(str(file_path), allow_missing_final=False)
    assert ok is False
    assert "directory" in detail.lower()


def test_b41_valid_missing_final_under_validated_parent(tmp_path):
    base = tmp_path / "20d3-release"
    base.mkdir()
    missing = base / "data"
    ok, resolved = lr.resolve_activation_path(str(missing), allow_missing_final=True)
    assert ok is True
    assert Path(resolved) == Path(os.path.realpath(str(base))) / "data"


def test_b41_directory_junction_and_file_symlink(tmp_path):
    base = tmp_path / "20d3-release"
    base.mkdir()
    real_dir = tmp_path / "real-dir"
    real_dir.mkdir()
    junction = base / "data"
    file_target = tmp_path / "real-file.txt"
    file_target.write_text("x", encoding="utf-8")
    file_link = base / "file-link"

    junction_created = False
    file_link_created = False
    if os.name == "nt":
        try:
            import _winapi

            _winapi.CreateJunction(str(real_dir), str(junction))
            junction_created = True
        except Exception:
            pass
    try:
        file_link.symlink_to(file_target)
        file_link_created = True
    except OSError:
        pass

    if junction_created:
        ok_j, detail_j = lr.resolve_activation_path(str(junction), allow_missing_final=False)
        assert ok_j is False
        assert (
            "reparse" in detail_j.lower()
            or "symlink" in detail_j.lower()
            or "junction" in detail_j.lower()
        )
    else:
        # Injected reparse seam
        target = base / "injected-reparse"
        target.mkdir()
        lr._ACTIVATION_GET_FILE_ATTRIBUTES = lambda _p: 0x10 | 0x400  # DIR|REPARSE
        ok_j, detail_j = lr.resolve_activation_path(str(target), allow_missing_final=False)
        assert ok_j is False
        assert "reparse" in detail_j.lower()

    if file_link_created:
        ok_f, detail_f = lr.resolve_activation_path(
            str(file_link), allow_missing_final=False, require_directory=False
        )
        assert ok_f is False
        assert "symlink" in detail_f.lower() or "link" in detail_f.lower()
    else:
        pytest.skip(
            "UNVERIFIED: real Windows file symlink and/or directory junction creation "
            "partially unavailable; reparse injected branch covered"
            if not junction_created
            else "UNVERIFIED: real Windows file symlink creation unavailable"
        )


# --- B3.1 complete genuine production authorization ---


def test_b31_refused_mode_skips_migration_and_settings(monkeypatch, tmp_path):
    _clear_activation_env(monkeypatch)
    appdata = tmp_path / "Roaming"
    prod = appdata / "langstudyguard"
    legacy = appdata / "DutchGuard"
    prod.mkdir(parents=True)
    legacy.mkdir(parents=True)
    (legacy / "settings.json").write_text('{"account_token":"LEGACY"}', encoding="utf-8")
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.delenv("LG_DATA_DIR", raising=False)
    # Synthetic readiness marker refuses genuine production.
    monkeypatch.setenv("LG_PRODUCTION_ADAPTIVE_READY", "1")
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config, "environment_identity", lambda: _prod_identity())
    app_environment.reset_identity_cache()

    migrate_calls = []
    monkeypatch.setattr(
        config,
        "_migrate_user_data",
        lambda *a, **k: migrate_calls.append(a) or (_ for _ in ()).throw(
            AssertionError("migration must not run")
        ),
    )
    read_calls = []
    real_open = open

    def tracking_open(path, *a, **k):
        read_calls.append(str(path))
        return real_open(path, *a, **k)

    with pytest.raises(app_environment.EnvironmentIdentityError):
        config.data_dir()
    assert migrate_calls == []

    config.reload()
    assert config.data_root_error()
    assert config.ACCOUNT_TOKEN == ""
    # Migration never invoked; settings must not unlock production token path.
    assert migrate_calls == []


def test_b31_authorized_legacy_migration_idempotent(monkeypatch, tmp_path):
    _clear_activation_env(monkeypatch)
    appdata = tmp_path / "Roaming"
    prod = appdata / "langstudyguard"
    legacy = appdata / "DutchGuard"
    legacy.mkdir(parents=True)
    (legacy / "vocab.json").write_text("[]", encoding="utf-8")
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.delenv("LG_DATA_DIR", raising=False)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config, "environment_identity", lambda: _prod_identity())
    app_environment.reset_identity_cache()

    detail = config.data_dir()
    assert Path(detail) == prod.resolve()
    assert (prod / "vocab.json").is_file()
    # Second call is idempotent — existing file not overwritten.
    (prod / "vocab.json").write_text("[1]", encoding="utf-8")
    config.data_dir()
    assert (prod / "vocab.json").read_text(encoding="utf-8") == "[1]"


def test_b31_unauthorized_activation_mode_does_not_migrate(monkeypatch, tmp_path):
    _clear_activation_env(monkeypatch)
    appdata = tmp_path / "Roaming"
    legacy = appdata / "DutchGuard"
    legacy.mkdir(parents=True)
    (legacy / "secret.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config, "environment_identity", lambda: _rc_identity())
    app_environment.reset_identity_cache()
    migrate_calls = []
    monkeypatch.setattr(
        config, "_migrate_user_data", lambda *a, **k: migrate_calls.append(a)
    )
    with pytest.raises(app_environment.EnvironmentIdentityError):
        # RC without authorized roots refuses; must not migrate into AppData.
        config.data_dir()
    assert migrate_calls == []
    assert not (appdata / "langstudyguard" / "secret.json").exists()


# --- B5 unified startup refusal + sentinels ---


def _install_sentinels(monkeypatch):
    hits = []

    def fail(name):
        def _(*a, **k):
            hits.append(name)
            raise AssertionError(f"sentinel: {name} must not be called on refused activation")

        return _

    monkeypatch.setattr(config, "_migrate_user_data", fail("migration"))
    monkeypatch.setattr(config, "_read_settings", fail("settings_access"))
    return hits


def test_b5_rc_plus_synthetic_readiness_refuses_startup(monkeypatch, tmp_path):
    _clear_activation_env(monkeypatch)
    base = _release_base(tmp_path)
    data = base / "data"
    data.mkdir()
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(base))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(base))
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.setenv("LG_PRODUCTION_ADAPTIVE_READY", "1")
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config, "environment_identity", lambda: _rc_identity())
    app_environment.reset_identity_cache()
    hits = _install_sentinels(monkeypatch)

    err = lr.production_rc_isolation_error()
    assert err
    assert "conflict" in err.lower()
    assert lr.startup_activation_refusal()
    assert lr.resolve_learning_runtime_mode() == lr.LearningRuntimeMode.UNSUPPORTED

    config.reload()
    assert config.data_root_error()
    assert "settings_access" not in hits
    assert "migration" not in hits


def test_b5_rc_plus_local_candidate_marker_refuses(monkeypatch, tmp_path):
    _clear_activation_env(monkeypatch)
    base = _release_base(tmp_path)
    data = base / "data"
    data.mkdir()
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(base))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(base))
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.setenv("LG_LOCAL_CANDIDATE", "1")
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config, "environment_identity", lambda: _rc_identity())
    app_environment.reset_identity_cache()
    hits = _install_sentinels(monkeypatch)
    err = lr.startup_activation_refusal()
    assert err and "conflict" in err.lower()
    config.reload()
    assert config.data_root_error()
    assert hits == []


def test_b5_rc_plus_isolated_readiness_refuses(monkeypatch, tmp_path):
    _clear_activation_env(monkeypatch)
    base = _release_base(tmp_path)
    data = base / "data"
    data.mkdir()
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(base))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(base))
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.setenv("LG_20D2_ISOLATED_RC", "1")
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config, "environment_identity", lambda: _rc_identity())
    app_environment.reset_identity_cache()
    assert lr.startup_activation_refusal()
    assert lr.resolve_learning_runtime_mode() == lr.LearningRuntimeMode.UNSUPPORTED


def test_b5_invalid_rc_build_runtime_identity_refuses(monkeypatch, tmp_path):
    _clear_activation_env(monkeypatch)
    base = _release_base(tmp_path)
    data = base / "data"
    data.mkdir()
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(base))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(base))
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(
        config,
        "environment_identity",
        lambda: _rc_identity(build_channel="development", runtime_environment="staging"),
    )
    app_environment.reset_identity_cache()
    err = lr.production_rc_isolation_error()
    assert err
    assert "identity" in err.lower() or "build" in err.lower() or "runtime" in err.lower()


def test_b5_network_refused_outside_rc_runtime_refuses(monkeypatch):
    _clear_activation_env(monkeypatch)
    monkeypatch.setenv("LG_20D3_NETWORK_REFUSED", "1")
    monkeypatch.delenv("LG_RC_SMOKE", raising=False)
    monkeypatch.setattr(config, "is_frozen", lambda: False)
    err = lr.production_rc_isolation_error()
    assert err
    assert "network-refused" in err.lower() or "LG_20D3_NETWORK_REFUSED" in err
    assert lr.startup_activation_refusal()


def test_b5_missing_rc_anchor_refuses(monkeypatch, tmp_path):
    _clear_activation_env(monkeypatch)
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.delenv("LG_AUTHORIZED_RC_ROOT", raising=False)
    monkeypatch.delenv("LG_TEST_RC_ANCHOR", raising=False)
    monkeypatch.setattr(config, "is_frozen", lambda: False)
    monkeypatch.setattr(config, "environment_identity", lambda: _rc_identity())
    app_environment.reset_identity_cache()
    err = lr.production_rc_isolation_error()
    assert err
    assert (
        "anchor" in err.lower()
        or "LG_AUTHORIZED_RC_ROOT" in err
        or "LG_TEST_RC_ANCHOR" in err
    )


def test_b5_authorization_helper_exception_refuses(monkeypatch, tmp_path):
    _clear_activation_env(monkeypatch)
    base = _release_base(tmp_path)
    data = base / "data-connected"
    data.mkdir()
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(base))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(base))
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.delenv("LG_20D3_NETWORK_REFUSED", raising=False)
    monkeypatch.setattr(config, "is_frozen", lambda: True)

    def boom():
        raise RuntimeError("injected identity failure")

    monkeypatch.setattr(config, "environment_identity", boom)
    app_environment.reset_identity_cache()
    err = lr.production_rc_isolation_error()
    assert err
    assert (
        "failed" in err.lower()
        or "unavailable" in err.lower()
        or "injected identity" in err.lower()
    )


def test_b5_actual_main_sentinels_on_conflicting_claim(monkeypatch, tmp_path):
    """Real main() + real call sites; nonexistent APIs must fail setup (raising=True)."""
    import types
    from unittest.mock import MagicMock

    import account_client
    import account_sync_bootstrap
    import emergency_enroll
    import install
    import language_setup
    import main as main_mod
    import practice_store
    import sentence_skill_store
    import setup_wizard
    import study_data
    import ui_common
    import updater

    _clear_activation_env(monkeypatch)
    base = _release_base(tmp_path)
    (base / "dist").mkdir(parents=True, exist_ok=True)
    exe = base / "dist" / "langstudyguard-rc.exe"
    exe.write_bytes(b"MZ")
    data = base / "data"
    data.mkdir()
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(base))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(base))
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.setenv("LG_20D3_NETWORK_REFUSED", "1")
    monkeypatch.setenv("LG_PRODUCTION_ADAPTIVE_READY", "1")
    monkeypatch.setattr(config, "environment_identity", lambda: _rc_identity())
    app_environment.reset_identity_cache()

    home = types.ModuleType("home_app")
    home.FreeHome = MagicMock(name="FreeHome")
    monkeypatch.setitem(sys.modules, "home_app", home)

    hits = []
    dialogs = []

    def bomb(name):
        def _(*a, **k):
            hits.append(name)
            raise AssertionError(f"FORBIDDEN_STARTUP_CALL:{name}")

        return _

    for mod, name in (
        (config, "_migrate_user_data"),
        (config, "_read_settings"),
        (install, "prepare"),
        (install, "register_startup"),
        (account_client, "session_still_valid"),
        (account_sync_bootstrap, "maybe_start_account_sync"),
        (updater, "updates_allowed"),
        (updater, "prompt_if_needed"),
        (emergency_enroll, "offer"),
        (ui_common, "ScreenGuard"),
        (study_data, "open_study_data"),
        (practice_store, "open_guest_store"),
        (practice_store, "open_account_store"),
        (sentence_skill_store, "open_guest_sentence_skill_store"),
        (sentence_skill_store, "open_account_sentence_skill_store"),
        (setup_wizard, "run"),
        (language_setup, "run"),
    ):
        assert hasattr(mod, name), f"missing real API {mod.__name__}.{name}"
        monkeypatch.setattr(mod, name, bomb(f"{mod.__name__}.{name}"))
    home.FreeHome = bomb("home_app.FreeHome")
    monkeypatch.setattr(main_mod.tk, "Tk", lambda: MagicMock())
    monkeypatch.setattr(main_mod.messagebox, "showerror", lambda *a, **k: dialogs.append(a))
    monkeypatch.setattr(config, "_DATA_ROOT_ERROR", "")

    config.reload()
    assert config.data_root_error()
    assert "config._read_settings" not in hits
    assert main_mod.main() is None
    assert dialogs
    assert hits == []


def test_d1_nested_junction_must_not_copy_external(tmp_path):
    old = tmp_path / "legacy"
    new = tmp_path / "canonical"
    (old / "nested").mkdir(parents=True)
    (old / "nested" / "safe").write_text("safe", encoding="utf-8")
    external = tmp_path / "external"
    external.mkdir()
    sentinel = external / "sentinel.txt"
    sentinel.write_text("EXTERNAL_QA_SENTINEL", encoding="utf-8")
    redirect = old / "nested" / "redirect"
    created = subprocess.run(
        ["cmd.exe", "/d", "/c", "mklink", "/J", str(redirect), str(external)],
        capture_output=True,
        text=True,
    )
    if created.returncode != 0:
        pytest.skip("junction unavailable: " + created.stderr + created.stdout)
    status = config._migrate_user_data(str(old), str(new))
    assert (new / "nested" / "safe").read_text(encoding="utf-8") == "safe"
    assert not (new / "nested" / "redirect" / "sentinel.txt").exists()
    assert sentinel.read_text(encoding="utf-8") == "EXTERNAL_QA_SENTINEL"
    assert status["skipped_unsafe"]
    assert status["complete"] is False


def test_d_data_dir_refuses_incomplete_migration(monkeypatch, tmp_path):
    """data_dir must not return the production root after incomplete migration."""
    roam = tmp_path / "roam"
    legacy = roam / "DutchGuard"
    canonical = roam / "langstudyguard"
    legacy.mkdir(parents=True)
    canonical.mkdir()
    (legacy / "safe").write_text("safe", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret").write_text("external", encoding="utf-8")
    created = subprocess.run(
        ["cmd.exe", "/d", "/c", "mklink", "/J", str(legacy / "redirect"), str(outside)],
        capture_output=True,
        text=True,
    )
    if created.returncode != 0:
        pytest.skip("junction unavailable: " + created.stderr + created.stdout)
    monkeypatch.setenv("APPDATA", str(roam))
    monkeypatch.delenv("LG_DATA_DIR", raising=False)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(
        config,
        "environment_identity",
        lambda: _prod_identity(),
    )
    monkeypatch.setattr(
        lr,
        "authorize_genuine_production",
        lambda **k: (True, str(canonical)),
    )
    app_environment.reset_identity_cache()
    result = config.data_dir()
    assert result != str(canonical)
    assert "incomplete" in str(result).lower()
    # Path-like use must fail closed; reload must refuse startup.
    with pytest.raises(app_environment.EnvironmentIdentityError):
        os.fspath(result)
    config.reload()
    assert "incomplete" in (config.data_root_error() or "").lower()


def _load_smoke_module():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "tools" / "smoke_20d3_network_refused_rc.py"
    spec = importlib.util.spec_from_file_location("smoke_20d3_network_refused_rc_r2", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


# --- Frozen independent-anchor synthetic EXE layout ---


def _synthetic_frozen_exe(tmp_path: Path):
    base = tmp_path / "20d3-release"
    dist = base / "dist"
    dist.mkdir(parents=True)
    exe = dist / "langstudyguard-rc.exe"
    exe.write_bytes(b"MZ\0synthetic")
    return base, exe


def test_frozen_valid_exe_anchor(monkeypatch, tmp_path):
    base, exe = _synthetic_frozen_exe(tmp_path)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(base))
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(tmp_path / "decoy-20d3-release"))
    (tmp_path / "decoy-20d3-release").mkdir()
    ok, detail = lr.independent_release_rc_anchor(frozen=True)
    assert ok is True
    assert Path(detail) == base.resolve()
    ok2, detail2 = lr.authorized_release_rc_base(frozen=True)
    assert ok2 is True
    assert Path(detail2) == base.resolve()


def test_frozen_launcher_confirmation_mismatch(monkeypatch, tmp_path):
    base, exe = _synthetic_frozen_exe(tmp_path)
    decoy = tmp_path / "other" / "20d3-release"
    decoy.mkdir(parents=True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(decoy))
    monkeypatch.delenv("LG_TEST_RC_ANCHOR", raising=False)
    ok, detail = lr.authorized_release_rc_base(frozen=True)
    assert ok is False
    assert "match" in detail.lower() or "anchor" in detail.lower()


def test_frozen_both_env_vars_redirected_decoy_refused(monkeypatch, tmp_path):
    base, exe = _synthetic_frozen_exe(tmp_path)
    decoy = tmp_path / "decoy" / "20d3-release"
    (decoy / "data").mkdir(parents=True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(decoy))
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(decoy))
    monkeypatch.setenv("LG_DATA_DIR", str(decoy / "data"))
    monkeypatch.setenv("LG_20D3_NETWORK_REFUSED", "1")
    ok, detail = lr.validate_release_rc_data_root(str(decoy / "data"))
    assert ok is False
    assert "anchor" in detail.lower() or "match" in detail.lower()


def test_frozen_lg_test_rc_anchor_cannot_override(monkeypatch, tmp_path):
    base, exe = _synthetic_frozen_exe(tmp_path)
    other = tmp_path / "other-20d3-release"
    other.mkdir()
    # Rename would break basename — use another valid basename path
    other = tmp_path / "alt" / "20d3-release"
    other.mkdir(parents=True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(other))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(base))
    ok, detail = lr.independent_release_rc_anchor(frozen=True)
    assert ok is True
    assert Path(detail) == base.resolve()
    assert Path(detail) != other.resolve()


def test_frozen_invalid_exe_layout(monkeypatch, tmp_path):
    base = tmp_path / "20d3-release"
    wrong = base / "bin"
    wrong.mkdir(parents=True)
    exe = wrong / "langstudyguard-rc.exe"
    exe.write_bytes(b"MZ")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    ok, detail = lr.independent_release_rc_anchor(frozen=True)
    assert ok is False
    assert "dist" in detail.lower()


def test_frozen_unsafe_exe_ancestor_refused(monkeypatch, tmp_path):
    base = tmp_path / "20d3-release"
    dist = base / "dist"
    dist.mkdir(parents=True)
    exe = dist / "langstudyguard-rc.exe"
    exe.write_bytes(b"MZ")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    # Inject: base path component appears as symlink during resolve.
    lr._ACTIVATION_ISLINK = lambda p: os.path.normcase(
        os.path.abspath(p)
    ) == os.path.normcase(os.path.abspath(str(base)))
    ok, detail = lr.independent_release_rc_anchor(frozen=True)
    assert ok is False
    assert "symlink" in detail.lower() or "link" in detail.lower() or "invalid" in detail.lower()


# --- Smoke tooling classification (synthetic; no real EXE launch) ---


def test_smoke_classify_protected_mismatch_not_success():
    smoke = _load_smoke_module()
    out = smoke.classify_smoke_success(
        check_ok=True,
        protected_unchanged=False,
        protected_complete=True,
        activation_refusal=False,
        still_running=True,
        diagnostics_evidence_ok=True,
    )
    assert out["successful_diagnostics"] is False
    assert out["successful_initialization_claimed"] is False


def test_smoke_classify_activation_refusal_not_success():
    smoke = _load_smoke_module()
    out = smoke.classify_smoke_success(
        check_ok=True,
        protected_unchanged=True,
        protected_complete=True,
        activation_refusal=True,
        still_running=True,
        diagnostics_evidence_ok=False,
    )
    assert out["successful_diagnostics"] is False


def test_smoke_classify_process_alive_alone_not_initialization():
    smoke = _load_smoke_module()
    out = smoke.classify_smoke_success(
        check_ok=True,
        protected_unchanged=True,
        protected_complete=True,
        activation_refusal=False,
        still_running=True,
        diagnostics_evidence_ok=True,
    )
    assert out["successful_diagnostics"] is True
    assert out["successful_initialization_claimed"] is False


def test_smoke_classify_missing_diagnostics_evidence_not_success():
    smoke = _load_smoke_module()
    out = smoke.classify_smoke_success(
        check_ok=True,
        protected_unchanged=True,
        protected_complete=True,
        activation_refusal=False,
        still_running=True,
        diagnostics_evidence_ok=False,
    )
    assert out["successful_diagnostics"] is False


def test_smoke_layout_validation_before_mkdir(tmp_path):
    smoke = _load_smoke_module()
    base = tmp_path / "20d3-release"
    dist = base / "dist"
    dist.mkdir(parents=True)
    exe = dist / "langstudyguard-rc.exe"
    exe.write_bytes(b"MZ")
    ok, _detail = smoke.validate_layout_before_data_creation(base, exe)
    assert ok is True

    bad = tmp_path / "not-release"
    bad.mkdir()
    ok2, _ = smoke.validate_layout_before_data_creation(bad, bad / "dist" / "x.exe")
    assert ok2 is False
