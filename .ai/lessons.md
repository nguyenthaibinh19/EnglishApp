# Lessons

Durable engineering lessons from Phases 1–14. Prefer these over repeating past mistakes.

## Separation of concerns

- Avoid combining **persistence** with **selection** logic (Progress vs Scheduler).
- Domain logic should remain **testable without Tkinter**.
- Derived UI state (Home, Mistake Book, Daily Study labels) must not become another **source of truth**.

## Migrations and identity

- Compatibility wrappers + idempotent migration beat destructive all-at-once rewrites.
- **Stable identity should precede rich metadata** (UUID before enrichment / CEFR / cloud sync).
- When rewriting user files: atomic temp + fsync + replace; never truncate first.
- Second load must not regenerate IDs or duplicate Progress/attempts.

## AI and security

- Introduce an **AI provider abstraction before** local-model / StudyGuard-AI work.
- Production secrets stay on the server; desktop talks HTTP with tokens.

## Product semantics

- Mastery ≠ “accepted answer” (exact + no hint).
- Future SRS reviews must never be labeled **due**.
- Reading failure must not hard-block session completion after required vocab.

## Local speech

- Windows has two speech catalogs. A voice listed in System.Speech is not the same fact as a voice listed in Windows.Media.SpeechSynthesis.
- A locale map is not playback. Audible playback on one PC does not mean every study language has a voice.
- Learner text, voice id, and rate stay in environment data. The script stays fixed. Do not persist generated audio.
- A second `Tk()` in the same process is not a combined-suite pass.

## Third-party agent tools

- A proposed skill or local memory server is not project memory until a human accepts it. `.ai/` on GitHub remains the approved record.
- Inspect scripts, hooks, dependencies, licenses, and outbound data before any execution. Pin the reviewed commit. Do not download and execute an installer as the review.

## Windows installation

- `shutil.copy2` keeps the source timestamp, so an older executable can replace a newer install without looking newer.
- An installed launch must not recreate Startup. An external copy must not overwrite an existing install.
- Creating a `--lock` shortcut is not a test of that locked session or of Emergency Exit.

## Phase 20 activation and persistence

- An EXE filename, Git branch, or convenience `LG_DATA_DIR` is not production or RC authorization. Require the independent frozen layout anchor and matching launcher confirmation.
- Network-refused RC (`<base>/data`) and connected RC (`<base>/data-connected`) are different roots. Do not fall back from one to the other.
- Authorize before mkdir, migration, or settings. Refusal evidence must not create learner-data roots.
- Snapshot protected paths without following junctions/reparse points. A hash failure or incomplete walk is not proof that files were unchanged.
- Incomplete legacy migration must not present the authorized production root as success.
- Unlocked Adaptive in proposed v1.6.0 is not the same as locked Study. Public v1.5.0 remains the classic locked quiz.
- Historical FAIL/UNVERIFIED (symlink privilege, Gate 3 v1.5.0 reader closure, Layer 4 Brain staleness) stay visible after later documentation closeout.

## Engineering style

- Prefer a small pure module over a new framework.
- Tests should assert **behavior / invariants**, not private implementation details.
- Do not invent CI/CD, schemas, or features in docs that the repo does not support.
- Chat is disposable context; **repository memory** (`.ai/` + code + tests + Git) is durable.

## CustomTkinter & vocabulary semantics (PR #47)

- Exercise completion, practice history, authoritative `LearningAttempt`, and SRS mastery are distinct concepts; recognition/assisted answers and `FUTURE`/free-review rounds must not silently mutate SRS or enqueue outbox events.
- Exercise rotation must use monotonic event ordering over actual rendered kinds rather than fuzzy timestamp tolerances.
- In CustomTkinter `5.2.2`, `CTkOptionMenu.destroy()` leaves `_dropdown_menu` registered in `ScalingTracker`; isolate any private-API cleanup in `app/ui_foundation.py`, make it idempotent, and remove only that dropdown's bound callback (`cb.__self__ is dropdown`).
- Cancel `root.after(...)` jobs on container `<Destroy>` and stub `dictionary.is_ready` in isolated Tk lifecycle tests so modal dictionary-download `wait_window` calls do not hang `mainloop()`.

## Tk display traps (PR #57)

- `Text.dlineinfo()` returns `None` for a line that is not visible, so it cannot size a box that is too short. Count with `count(..., "update", "displaylines")`.
- CustomTkinter `5.2.2` scrolls 20 px per wheel notch on Windows. A widget that handles `<MouseWheel>` itself must pass the event on to the page's own handler, not call `yview_scroll` in units.
- A `ttk.Combobox` changes its value when the wheel passes over it. The class binding is removed in `ui_common.apply_theme`.
- Pack buttons before long labels and decoration: Tk shortens what is packed last.
- A test that waits on the main thread for a server thread in the same process can hang: if the garbage collector runs in the server thread, it destroys a leftover Tk font there, and Tk waits for the main thread. Seen in `test_login_api_compatibility.py` and `test_health_monitor.py`; adding any test file can move the timing. Check with `gc.collect()` on the main thread before the test. The app itself can freeze the same way when the window thread waits for a lock that a worker holds: since the B2 correction the app collects only on the window thread (`app/tk_lifetime.py`), which covers every lock. Tests and scripts that open a window without `main()` need `tk_lifetime.window_collection()` too. The older `config.pause_collection()` stays around the settings and preference locks. It counts pauses across threads; two independent pauses are not enough, because ending one ends the other (reproduced with real Tk on Linux).
- On one Windows PC, opening Tk while pytest captures output sometimes failed, even for an empty window; `--capture=no` did not fail. Cause not known.

## Deployment records (2026-12-25)

- PR #54 and PR #55 were live on 2026-12-22, but `.ai/` still said "not deployed" three days later, in more than ten files. An agent reading them could have recommended a second deployment. Record the Owner's evidence the same day, in [deployment_state.md](deployment_state.md) only, and link to it from everywhere else.
- "Merged", "released" and "deployed" drift apart quietly: `app/config.py` is part of both the desktop app and the backend set, so a desktop-only release changes a "backend file" on `main`.
- After a service moves to its own journal namespace, `journalctl -u <unit>` without `--namespace` can return nothing. An empty result then looks like a clean check.
