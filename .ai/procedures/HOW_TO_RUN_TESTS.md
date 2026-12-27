# How to run tests

## Commands

From the repository (with project `app/` on `PYTHONPATH` as the existing scripts expect — typically run as today):

```text
python -m pytest
python app/smoke_test.py
```

Developer convenience: `start_dutch_guard.bat` runs the app, not the test suite.

## Expectations

Both suites should pass before a normal code phase is considered complete.

## Full suite on Linux

These tests need more than `requirements.txt`, `requirements-server.txt` and `requirements-dev.txt`:

| Tests | What they need |
| --- | --- |
| Windows of the app | `python3-tk` and an X display, such as `xvfb-run` |
| `test_ctk_keyboard.py`, `test_study_card_ui.py`, `test_study_card_corrections.py` | Also a window manager, such as `openbox`. Run only these files with it: `test_fox_reminder.py` can crash inside Tk 8.6.14 when one is running. |
| `test_offbox_recovery_poc.py` | `restic` 0.19.x on `PATH` |
| `test_phase20_2_production_readiness.py`, `test_public_beta_deploy_and_rollback.py` | The full Git history with its tags, not a shallow clone |
| Three tests in `test_vps_lemmatize_deploy_preflight.py` | Root, `umask 022`, a `guard` user, and a `--basetemp` below folders that only root can write to, so not `/tmp`. Two of them also need the synthetic `app_live` folder to belong to `guard`. |

Tests that need `msvcrt`, `cmd` or PowerShell fail on Linux. They are pending until they run on Windows, not passed.

## Rules

- Tests must **not** modify real user AppData (`%APPDATA%\langstudyguard\` etc.).
- Prefer `tmp_path`, fakes, and in-memory providers.
- No real OpenAI / production VPS / live dictionary network calls in unit tests.
- `app/smoke_test.py` is retained alongside pytest; it is not a substitute for focused unit tests.
- Exact pytest count is a **snapshot**, not an invariant — see [current_state.md](../current_state.md).

## Related

- [invariants.md](../invariants.md) — test isolation
- [lessons.md](../lessons.md)
