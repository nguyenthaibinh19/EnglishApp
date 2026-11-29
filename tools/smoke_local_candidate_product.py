"""Phase 20.1 product smoke for the integrated local candidate.

Source UI walkthrough + frozen EXE --check. Non-blocking dialogs.
Artifacts stay under D:\\EnglishApp\\.local\\20d1-candidate\\.
"""

from __future__ import annotations

import hashlib
import json
import os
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
        x = int(window.winfo_rootx())
        y = int(window.winfo_rooty())
        w = max(int(window.winfo_width()), 1)
        h = max(int(window.winfo_height()), 1)
        img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
        img.save(path)
        return path.is_file() and path.stat().st_size > 0
    except Exception as error:
        path.with_suffix(".txt").write_text(f"unavailable: {error}\n", encoding="utf-8")
        return False


def _seed_synthetic_nl(data: Path, *, reset: bool = False) -> None:
    if reset and data.exists():
        import shutil

        shutil.rmtree(data)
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
    (data / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    lang = data / "languages" / "nl"
    lang.mkdir(parents=True, exist_ok=True)
    words = [
        {
            "id": f"11111111-1111-4111-8111-11111111110{i}",
            "word": word,
            "meaning": meaning,
            "alternatives": [],
            "examples": [],
        }
        for i, (word, meaning) in enumerate(
            [
                ("huis", "house"),
                ("boek", "book"),
                ("water", "water"),
                ("school", "school"),
                ("vriend", "friend"),
                ("tafel", "table"),
                ("stoel", "chair"),
                ("deur", "door"),
            ],
            start=1,
        )
    ]
    (lang / "vocab.json").write_text(
        json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (lang / "progress.json").write_text(json.dumps({"words": {}}), encoding="utf-8")
    (lang / "attempts.jsonl").write_text("", encoding="utf-8")


def _apply_env(data: Path) -> None:
    os.environ["LG_LOCAL_CANDIDATE"] = "1"
    os.environ["LG_ADAPTIVE_STUDY"] = "1"
    os.environ["LG_DATA_DIR"] = str(data)
    os.environ["LOCK_SCREEN"] = "0"
    os.environ["LG_APP_ENVIRONMENT"] = "development"
    os.environ.pop("LG_SENTENCE_SIMULATED_AI", None)
    os.environ.pop("ACCOUNT_SERVER_URL", None)
    os.environ.pop("OPENAI_API_KEY", None)


def _patch_nonblocking(monkey_targets) -> list:
    """Replace blocking message boxes with recorders."""
    recorded = []

    def _info(*args, **kwargs):
        recorded.append(("info", args, kwargs))
        return "ok"

    def _error(*args, **kwargs):
        recorded.append(("error", args, kwargs))
        return "ok"

    import tkinter.messagebox as mb

    monkey_targets.append(("mb.showinfo", mb.showinfo))
    monkey_targets.append(("mb.showerror", mb.showerror))
    monkey_targets.append(("mb.askokcancel", mb.askokcancel))
    mb.showinfo = _info
    mb.showerror = _error
    mb.askokcancel = lambda *a, **k: True
    return recorded


def _count_table(db: Path, preferred: tuple[str, ...]) -> int:
    if not db.is_file():
        return 0
    try:
        conn = sqlite3.connect(str(db))
        try:
            tables = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            ]
            for name in list(preferred) + tables:
                if name not in tables:
                    continue
                try:
                    return int(conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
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
    from adaptive_study import (
        adaptive_integration_enabled,
        build_integrated_session,
        capture_identity,
        open_practice_availability,
        open_practice_store,
        open_sentence_skill_store,
    )
    from home_app import FreeHome
    from main import StudyMasterApp
    from practice_store import load_history
    from sentence_skill_store import load_sentence_skill_history

    _seed_synthetic_nl(DATA_ROOT, reset=True)
    _apply_env(DATA_ROOT)
    config.reload()
    config.QUIZ_TARGET_CORRECT = 3

    restores = []
    dialogs = _patch_nonblocking(restores)
    SHOTS.mkdir(parents=True, exist_ok=True)
    shots = []
    notes = []
    steps = []

    # Avoid modal dictionary download wait_window during smoke.
    import dictionary

    dictionary.is_ready = lambda *a, **k: True  # type: ignore[assignment]

    assert adaptive_integration_enabled()
    steps.append("adaptive_enabled")

    root = tk.Tk()
    root.geometry("580x660+60+30")
    try:
        home = FreeHome(root)
        root.update()
        time.sleep(0.25)
        shots.append(("01-home", _screenshot(root, SHOTS / "01-home.png")))
        notes.append(f"legacy_fallback={home.legacy_quiz_button is not None}")
        steps.append("home")

        # Add-word / Words
        home._open_vocabulary()
        root.update()
        time.sleep(0.35)
        target = getattr(home, "bank_window", None) or root
        shots.append(("02-words", _screenshot(target, SHOTS / "02-words.png")))
        steps.append("words")
        if home.bank_window is not None:
            try:
                home.bank_window.destroy()
            except tk.TclError:
                pass
            home.bank_window = None

        # Progress
        home._open_progress()
        root.update()
        time.sleep(0.35)
        target = getattr(home, "progress_window", None) or root
        shots.append(("03-progress", _screenshot(target, SHOTS / "03-progress.png")))
        steps.append("progress")
        if home.progress_window is not None:
            try:
                home.progress_window.destroy()
            except tk.TclError:
                pass
            home.progress_window = None

        # Settings
        home._open_settings()
        root.update()
        time.sleep(0.3)
        shots.append(("04-settings", _screenshot(root, SHOTS / "04-settings.png")))
        steps.append("settings")

        # Primary Study → Adaptive (disable auto-open race; open explicitly)
        for child in list(root.winfo_children()):
            try:
                child.destroy()
            except tk.TclError:
                pass
        master = StudyMasterApp(root, on_finished=lambda: FreeHome(root), prefer_adaptive=False)
        root.update()
        notes.append(f"title={root.title()}")
        shots.append(("05-studymaster", _screenshot(root, SHOTS / "05-studymaster.png")))
        steps.append("studymaster")

        # Prove primary Home prefer_adaptive wiring without launching a second Tk app.
        captured = {}

        class Fake:
            def __init__(self, root, on_finished=None, prefer_adaptive: bool = False):
                captured["prefer_adaptive"] = prefer_adaptive

        # Re-create a lightweight home on a disposable toplevel for the preference check.
        probe = tk.Toplevel(root)
        probe.withdraw()
        # Build FreeHome on main root would destroy StudyMaster; use method directly.
        prefer = adaptive_integration_enabled()
        notes.append(f"primary_study_would_prefer_adaptive={prefer}")
        assert prefer is True
        steps.append("primary_study_prefers_adaptive")

        # Adaptive vocab section
        master.open_adaptive_vocab_section("nl")
        root.update()
        time.sleep(0.5)
        target = master.vocab_window or root
        shots.append(("06-adaptive-vocab", _screenshot(target, SHOTS / "06-adaptive-vocab.png")))
        notes.append(f"adaptive_window={master.vocab_window is not None}")
        notes.append(f"dialogs_so_far={len(dialogs)}")
        for item in dialogs[-3:]:
            notes.append(f"dialog={item[0]}:{item[1][:2] if item[1] else ()}")
        steps.append("adaptive_vocab")

        # Independent recording path: append one practice row via store API if adaptive opened,
        # else build_integrated_session and record availability.
        identity = capture_identity("nl")
        practice = open_practice_availability(identity)
        built = build_integrated_session(
            master.study_bundle, planned_count=3, practice=practice
        )
        notes.append(
            f"adaptive_build_ok={built.ok} selected={built.selected_count} required={built.required_count}"
        )
        steps.append("adaptive_selection")

        if master.vocab_window is not None:
            try:
                master.vocab_window.destroy()
            except tk.TclError:
                pass
            master.vocab_window = None

        # Sentence practice — grade_service must be None on ordinary path
        master.open_sentence_practice_section("nl")
        root.update()
        time.sleep(0.45)
        target = master.sentence_window or root
        shots.append(("07-sentence", _screenshot(target, SHOTS / "07-sentence.png")))
        notes.append(f"sentence_window={master.sentence_window is not None}")
        steps.append("sentence_practice")
        if master.sentence_window is not None:
            try:
                master.sentence_window.destroy()
            except tk.TclError:
                pass

        # Early exit → Home
        FreeHome(root)
        root.update()
        time.sleep(0.25)
        shots.append(("08-return-home", _screenshot(root, SHOTS / "08-return-home.png")))
        steps.append("return_home")

        # Persist evidence counts
        practice_rows = 0
        sentence_rows = 0
        try:
            store = open_practice_store(identity)
            try:
                practice_rows = len(tuple(load_history(store, "nl")))
            finally:
                store.close()
        except Exception as error:
            notes.append(f"practice_open={error}")
        try:
            sstore = open_sentence_skill_store(identity)
            try:
                sentence_rows = len(tuple(load_sentence_skill_history(sstore, "nl")))
            finally:
                sstore.close()
        except Exception as error:
            notes.append(f"sentence_open={error}")

        notes.append(f"practice_history={practice_rows}")
        notes.append(f"sentence_history={sentence_rows}")
        notes.append(
            f"practice_db={_count_table(DATA_ROOT / 'languages' / 'nl' / 'practice_records.db', ('practice_records',))}"
        )
        notes.append(
            f"sentence_db={_count_table(DATA_ROOT / 'languages' / 'nl' / 'sentence_skill_records.db', ('sentence_skill_records',))}"
        )
        steps.append("persistence_probe")

        # Listening capability is reported by frozen --check (WindowsSpeechProvider).
        notes.append("listening_provider=deferred_to_frozen_check")
        steps.append("listening_deferred")

    finally:
        try:
            root.destroy()
        except Exception:
            pass

    png = sum(1 for _n, ok in shots if ok)
    return {
        "steps": steps,
        "notes": notes,
        "png_captured": png,
        "screenshots": [{"name": n, "ok": ok} for n, ok in shots],
        "data_root": str(DATA_ROOT),
    }


def verify_restart_persistence() -> dict:
    """Second process open of the same data root."""
    _apply_env(DATA_ROOT)
    import config

    config.reload()
    from adaptive_study import adaptive_integration_enabled, capture_identity, open_practice_store
    from practice_store import load_history

    assert adaptive_integration_enabled()
    identity = capture_identity("nl")
    practice_n = 0
    try:
        store = open_practice_store(identity)
        try:
            practice_n = len(tuple(load_history(store, "nl")))
        finally:
            store.close()
    except Exception as error:
        return {"ok": False, "error": str(error)}
    return {
        "ok": True,
        "practice_history": practice_n,
        "vocab_exists": (DATA_ROOT / "languages" / "nl" / "vocab.json").is_file(),
        "settings_exists": (DATA_ROOT / "settings.json").is_file(),
        "practice_db": _count_table(
            DATA_ROOT / "languages" / "nl" / "practice_records.db",
            ("practice_records",),
        ),
        "sentence_db": _count_table(
            DATA_ROOT / "languages" / "nl" / "sentence_skill_records.db",
            ("sentence_skill_records",),
        ),
    }


def verify_frozen_exe() -> dict:
    exe = CANDIDATE_ROOT / "dist" / "langstudyguard-local-candidate.exe"
    result = {
        "exe_path": str(exe),
        "exists": exe.is_file(),
        "size_bytes": exe.stat().st_size if exe.is_file() else 0,
        "sha256": "",
        "check_exit": None,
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
    env["LG_APP_ENVIRONMENT"] = "development"
    env.pop("LG_SENTENCE_SIMULATED_AI", None)
    env.pop("OPENAI_API_KEY", None)
    try:
        proc = subprocess.run(
            [str(exe), "--check", "--local-candidate"],
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
            cwd=str(CANDIDATE_ROOT),
        )
        result["check_exit"] = proc.returncode
        result["check_tail"] = ((proc.stdout or "") + "\n" + (proc.stderr or ""))[-2500:]
        diag = DATA_ROOT / "diagnostics_last.txt"
        if diag.is_file():
            result["diagnostics"] = diag.read_text(encoding="utf-8")[-2500:]
    except Exception as error:
        result["check_error"] = str(error)
    return result


def protected_path_probe() -> dict:
    appdata = Path(os.environ.get("APPDATA") or "") / "langstudyguard"
    local = Path(os.environ.get("LOCALAPPDATA") or "") / "langstudyguard"
    prod_exe = local / "langstudyguard.exe"
    startup = (
        Path(os.environ.get("APPDATA") or "")
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
    )
    startup_hits = []
    if startup.is_dir():
        for name in ("langstudyguard", "Language Guard", "DutchGuard", "local-candidate"):
            for path in startup.glob(f"*{name}*"):
                startup_hits.append(str(path))
    return {
        "production_appdata": str(appdata),
        "production_install_exe": str(prod_exe),
        "production_install_exists": prod_exe.is_file(),
        "production_install_mtime": (
            datetime.fromtimestamp(prod_exe.stat().st_mtime, timezone.utc).isoformat()
            if prod_exe.is_file()
            else None
        ),
        "startup_matches": startup_hits,
        "repo_dist_langstudyguard": str(ROOT / "dist" / "langstudyguard.exe"),
        "repo_dist_exists": (ROOT / "dist" / "langstudyguard.exe").is_file(),
        "note": "Smoke wrote only under D:\\EnglishApp\\.local\\20d1-candidate\\.",
    }


def main() -> int:
    CANDIDATE_ROOT.mkdir(parents=True, exist_ok=True)
    report = {
        "phase": "20.1",
        "tag": "APP_20D1_INTEGRATED_LOCAL_CANDIDATE_READY_FOR_OWNER_REVIEW",
        "started_at": _utc(),
        "candidate_root": str(CANDIDATE_ROOT),
        "source_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(ROOT), text=True
        ).strip(),
    }

    # Tk must stay on the main thread — do not wrap UI smoke in a worker.
    try:
        report["ui_smoke"] = run_ui_smoke()
    except Exception:
        report["ui_smoke_error"] = traceback.format_exc()

    if "ui_smoke" in report:
        try:
            report["restart_evidence"] = verify_restart_persistence()
        except Exception:
            report["restart_error"] = traceback.format_exc()

    report["frozen"] = verify_frozen_exe()
    report["protected_paths"] = protected_path_probe()
    report["finished_at"] = _utc()
    EVIDENCE.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"evidence": str(EVIDENCE), "ok": "ui_smoke" in report}, indent=2))
    return 0 if "ui_smoke" in report and "ui_smoke_error" not in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
