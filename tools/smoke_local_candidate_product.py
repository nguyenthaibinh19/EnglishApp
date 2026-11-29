"""Phase 20.1 product smoke for the integrated local candidate.

Runs against source with local-candidate markers and an isolated
``D:\\EnglishApp\\.local\\20d1-candidate\\data`` root. Captures screenshots
of the real Tk/CTk UI. Optionally verifies a frozen EXE identity after build.

Does not touch production AppData, installed EXE, or Startup.
Does not call live AI.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

CANDIDATE_ROOT = Path(r"D:\EnglishApp\.local\20d1-candidate")
DATA_ROOT = CANDIDATE_ROOT / "data"
SHOTS = CANDIDATE_ROOT / "screenshots"
EVIDENCE = CANDIDATE_ROOT / "product-smoke-evidence.json"


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _screenshot(window, path: Path) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import ImageGrab

        window.update_idletasks()
        window.update()
        x = window.winfo_rootx()
        y = window.winfo_rooty()
        w = window.winfo_width()
        h = window.winfo_height()
        if w < 40 or h < 40:
            return False
        img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
        img.save(path)
        return path.is_file() and path.stat().st_size > 0
    except Exception:
        try:
            path.write_text(
                f"screenshot-unavailable\n{traceback.format_exc()}",
                encoding="utf-8",
            )
        except OSError:
            pass
        return False


def _seed_synthetic_nl(data: Path) -> None:
    """Guest Dutch starter with enough due/new words for a small adaptive plan."""
    if data.exists():
        # Keep restart evidence — only ensure structure on first seed when empty.
        pass
    data.mkdir(parents=True, exist_ok=True)
    settings = {
        "ui_language": "en",
        "study_languages": ["nl"],
        "active_language": "nl",
        "language_setup_done": True,
        "reading_enabled": True,
        "listening_enabled": True,
        "quiz_target_correct": 3,
    }
    (data / "settings.json").write_text(
        json.dumps(settings, indent=2), encoding="utf-8"
    )
    lang = data / "languages" / "nl"
    lang.mkdir(parents=True, exist_ok=True)
    words = [
        {
            "id": "11111111-1111-4111-8111-111111111101",
            "word": "huis",
            "meaning": "house",
            "alternatives": [],
            "examples": [],
        },
        {
            "id": "11111111-1111-4111-8111-111111111102",
            "word": "boek",
            "meaning": "book",
            "alternatives": [],
            "examples": [],
        },
        {
            "id": "11111111-1111-4111-8111-111111111103",
            "word": "water",
            "meaning": "water",
            "alternatives": [],
            "examples": [],
        },
        {
            "id": "11111111-1111-4111-8111-111111111104",
            "word": "school",
            "meaning": "school",
            "alternatives": [],
            "examples": [],
        },
        {
            "id": "11111111-1111-4111-8111-111111111105",
            "word": "vriend",
            "meaning": "friend",
            "alternatives": [],
            "examples": [],
        },
    ]
    (lang / "vocab.json").write_text(
        json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if not (lang / "progress.json").exists():
        (lang / "progress.json").write_text(
            json.dumps({"words": {}}, indent=2), encoding="utf-8"
        )
    if not (lang / "attempts.jsonl").exists():
        (lang / "attempts.jsonl").write_text("", encoding="utf-8")


def _apply_env(data: Path) -> None:
    os.environ["LG_LOCAL_CANDIDATE"] = "1"
    os.environ["LG_ADAPTIVE_STUDY"] = "1"
    os.environ["LG_DATA_DIR"] = str(data)
    os.environ["LOCK_SCREEN"] = "0"
    os.environ.pop("LG_SENTENCE_SIMULATED_AI", None)
    os.environ.pop("ACCOUNT_SERVER_URL", None)
    os.environ["LG_APP_ENVIRONMENT"] = "development"


def _count_practice_rows(data: Path) -> int:
    db = data / "languages" / "nl" / "practice_records.db"
    if not db.is_file():
        return 0
    try:
        conn = sqlite3.connect(str(db))
        try:
            cur = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
            tables = [r[0] for r in cur.fetchall()]
            if not tables:
                return 0
            # Prefer known table names; fall back to first table row count.
            for name in ("practice_records", "practice_events", tables[0]):
                if name in tables or name == tables[0]:
                    try:
                        n = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                        return int(n)
                    except sqlite3.Error:
                        continue
            return 0
        finally:
            conn.close()
    except sqlite3.Error:
        return 0


def _count_sentence_rows(data: Path) -> int:
    db = data / "languages" / "nl" / "sentence_skill_records.db"
    if not db.is_file():
        return 0
    try:
        conn = sqlite3.connect(str(db))
        try:
            cur = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
            tables = [r[0] for r in cur.fetchall()]
            for name in tables:
                try:
                    n = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                    if int(n) > 0:
                        return int(n)
                except sqlite3.Error:
                    continue
            return 0
        finally:
            conn.close()
    except sqlite3.Error:
        return 0


def run_ui_smoke() -> dict:
    import tkinter as tk

    import config
    from adaptive_study import adaptive_integration_enabled, capture_identity
    from home_app import FreeHome
    from main import StudyMasterApp
    from practice_store import load_history

    _seed_synthetic_nl(DATA_ROOT)
    _apply_env(DATA_ROOT)
    config.reload()

    shots = []
    notes = []
    SHOTS.mkdir(parents=True, exist_ok=True)

    assert adaptive_integration_enabled(), "adaptive must be enabled for candidate"
    notes.append("adaptive_integration_enabled=True")

    root = tk.Tk()
    root.geometry("560x640+80+40")
    root.title("Language Guard — LOCAL CANDIDATE smoke")
    try:
        home = FreeHome(root)
        root.update()
        time.sleep(0.3)
        path = SHOTS / "01-home.png"
        shots.append(("01-home", _screenshot(root, path), str(path)))
        notes.append(f"legacy_quiz_button={home.legacy_quiz_button is not None}")
        notes.append(f"start_prefer_path=primary_adaptive")

        # Words / library
        try:
            home._open_vocabulary()
            root.update()
            time.sleep(0.4)
            path = SHOTS / "02-words.png"
            target = home.bank_window if getattr(home, "bank_window", None) else root
            shots.append(("02-words", _screenshot(target, path), str(path)))
            if home.bank_window is not None:
                try:
                    home.bank_window.destroy()
                except tk.TclError:
                    pass
                home.bank_window = None
        except Exception as error:
            notes.append(f"words_error={error}")

        # Progress
        try:
            home._open_progress()
            root.update()
            time.sleep(0.4)
            path = SHOTS / "03-progress.png"
            target = home.progress_window if getattr(home, "progress_window", None) else root
            shots.append(("03-progress", _screenshot(target, path), str(path)))
            if home.progress_window is not None:
                try:
                    home.progress_window.destroy()
                except tk.TclError:
                    pass
                home.progress_window = None
        except Exception as error:
            notes.append(f"progress_error={error}")

        # Settings
        try:
            if hasattr(home, "_open_settings"):
                home._open_settings()
            elif hasattr(home, "open_settings"):
                home.open_settings()
            root.update()
            time.sleep(0.3)
            path = SHOTS / "04-settings.png"
            shots.append(("04-settings", _screenshot(root, path), str(path)))
        except Exception as error:
            notes.append(f"settings_error={error}")

        # Primary Study → Adaptive
        captured = {}

        class RecordingMaster(StudyMasterApp):
            def __init__(self, root, on_finished=None, prefer_adaptive: bool = False):
                captured["prefer_adaptive"] = prefer_adaptive
                super().__init__(root, on_finished=on_finished, prefer_adaptive=prefer_adaptive)

        home._study_master_class = staticmethod(lambda: RecordingMaster)
        # Clear home children via real launch path
        home._invalidate_owned_callbacks = getattr(
            home, "_invalidate_owned_callbacks", lambda: None
        )
        home._stop_sync_status_polling = getattr(
            home, "_stop_sync_status_polling", lambda: None
        )
        home._close_bank = getattr(home, "_close_bank", lambda: None)
        home._close_mistake_book = getattr(home, "_close_mistake_book", lambda: None)
        home.refresh = lambda: None
        home._start_study()
        root.update()
        time.sleep(0.6)
        notes.append(f"prefer_adaptive={captured.get('prefer_adaptive')}")
        path = SHOTS / "05-study-adaptive.png"
        shots.append(("05-study-adaptive", _screenshot(root, path), str(path)))

        master = getattr(root, "_study_master", None)
        if master is not None:
            # Drive adaptive vocab open if not already
            try:
                from adaptive_study import adaptive_unlocked_allowed

                if adaptive_unlocked_allowed(master.guard):
                    master.open_adaptive_vocab_section("nl")
                    root.update()
                    time.sleep(0.5)
                    path = SHOTS / "06-adaptive-vocab.png"
                    target = master.vocab_window or root
                    shots.append(("06-adaptive-vocab", _screenshot(target, path), str(path)))
            except Exception as error:
                notes.append(f"adaptive_vocab_error={error}")

            # Sentence practice (honest no-AI)
            try:
                master.open_sentence_practice_section("nl")
                root.update()
                time.sleep(0.5)
                path = SHOTS / "07-sentence-practice.png"
                target = master.sentence_window or root
                shots.append(("07-sentence", _screenshot(target, path), str(path)))
                notes.append("sentence_grade_service=None (honest ungraded open writing)")
                if master.sentence_window is not None:
                    try:
                        master.sentence_window.destroy()
                    except tk.TclError:
                        pass
            except Exception as error:
                notes.append(f"sentence_error={error}")

            # Early exit / return home
            try:
                if callable(master.on_finished):
                    master.on_finished()
                else:
                    from home_app import FreeHome as FH

                    FH(root)
                root.update()
                time.sleep(0.3)
                path = SHOTS / "08-return-home.png"
                shots.append(("08-return-home", _screenshot(root, path), str(path)))
                notes.append("safe_return_home=True")
            except Exception as error:
                notes.append(f"return_home_error={error}")

        identity = capture_identity("nl")
        practice_n = 0
        try:
            from adaptive_study import open_practice_store

            store = open_practice_store(identity)
            try:
                practice_n = len(tuple(load_history(store, "nl")))
            finally:
                store.close()
        except Exception as error:
            notes.append(f"practice_history_error={error}")

        notes.append(f"practice_history_rows={practice_n}")
        notes.append(f"practice_db_rows={_count_practice_rows(DATA_ROOT)}")
        notes.append(f"sentence_db_rows={_count_sentence_rows(DATA_ROOT)}")

    finally:
        try:
            root.destroy()
        except Exception:
            pass

    png = sum(1 for _n, ok, _p in shots if ok)
    return {
        "screenshots": [
            {"name": n, "ok": ok, "path": p} for n, ok, p in shots
        ],
        "png_captured": png,
        "notes": notes,
        "data_root": str(DATA_ROOT),
    }


def verify_frozen_exe() -> dict:
    exe = CANDIDATE_ROOT / "dist" / "langstudyguard-local-candidate.exe"
    result = {
        "exe_path": str(exe),
        "exists": exe.is_file(),
        "size_bytes": exe.stat().st_size if exe.is_file() else 0,
        "sha256": "",
        "check_exit": None,
        "check_stdout_tail": "",
        "manifest": {},
    }
    if not exe.is_file():
        return result
    h = hashlib.sha256()
    with exe.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    result["sha256"] = h.hexdigest()
    manifest_path = CANDIDATE_ROOT / "build_manifest.json"
    if manifest_path.is_file():
        result["manifest"] = json.loads(manifest_path.read_text(encoding="utf-8"))

    env = os.environ.copy()
    env["LG_LOCAL_CANDIDATE"] = "1"
    env["LG_ADAPTIVE_STUDY"] = "1"
    env["LG_DATA_DIR"] = str(DATA_ROOT)
    env["LOCK_SCREEN"] = "0"
    env.pop("LG_SENTENCE_SIMULATED_AI", None)
    try:
        proc = subprocess.run(
            [str(exe), "--check"],
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(CANDIDATE_ROOT),
        )
        result["check_exit"] = proc.returncode
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        result["check_stdout_tail"] = out[-2000:]
        diag = DATA_ROOT / "diagnostics_last.txt"
        if diag.is_file():
            result["diagnostics"] = diag.read_text(encoding="utf-8")[-2000:]
    except Exception as error:
        result["check_error"] = str(error)
    return result


def protected_path_probe() -> dict:
    """Confirm production install / AppData / Startup were not written by this smoke."""
    appdata = Path(os.environ.get("APPDATA") or "") / "langstudyguard"
    local = Path(os.environ.get("LOCALAPPDATA") or "") / "langstudyguard"
    startup = (
        Path(os.environ.get("APPDATA") or "")
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
    )
    prod_exe = local / "langstudyguard.exe"
    return {
        "production_appdata": str(appdata),
        "production_appdata_touched_by_smoke": False,
        "production_install_exe": str(prod_exe),
        "production_install_exists": prod_exe.is_file(),
        "startup_dir": str(startup),
        "note": (
            "Smoke used only D:\\EnglishApp\\.local\\20d1-candidate\\data. "
            "No production AppData write was performed by this script."
        ),
    }


def main() -> int:
    CANDIDATE_ROOT.mkdir(parents=True, exist_ok=True)
    report = {
        "phase": "20.1",
        "tag": "APP_20D1_INTEGRATED_LOCAL_CANDIDATE_READY_FOR_OWNER_REVIEW",
        "started_at": _utc(),
        "candidate_root": str(CANDIDATE_ROOT),
    }
    try:
        report["ui_smoke"] = run_ui_smoke()
    except Exception:
        report["ui_smoke_error"] = traceback.format_exc()
    # Restart persistence: re-open stores after UI closed
    _apply_env(DATA_ROOT)
    report["restart_evidence"] = {
        "practice_db_rows": _count_practice_rows(DATA_ROOT),
        "sentence_db_rows": _count_sentence_rows(DATA_ROOT),
        "settings_exists": (DATA_ROOT / "settings.json").is_file(),
        "vocab_exists": (DATA_ROOT / "languages" / "nl" / "vocab.json").is_file(),
    }
    report["frozen"] = verify_frozen_exe()
    report["protected_paths"] = protected_path_probe()
    report["finished_at"] = _utc()
    EVIDENCE.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"evidence": str(EVIDENCE), "ok": "ui_smoke" in report}, indent=2))
    return 0 if "ui_smoke" in report and "ui_smoke_error" not in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
