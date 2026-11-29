"""Write the Owner one-click launcher under the 20d1-candidate root."""

from __future__ import annotations

from pathlib import Path

OUT = Path(r"D:\EnglishApp\.local\20d1-candidate")
LAUNCHER = OUT / "Launch-Local-Candidate.bat"
README = OUT / "OWNER-README.txt"

BAT = r"""@echo off
setlocal
cd /d "%~dp0"

set "EXE=%~dp0dist\langstudyguard-local-candidate.exe"
set "DATA=%~dp0data"

if not exist "%EXE%" (
  echo Local candidate EXE missing:
  echo   %EXE%
  echo Build with build_local_candidate_exe.bat from the review branch first.
  pause
  exit /b 1
)

if not exist "%DATA%" mkdir "%DATA%"

rem Explicit candidate identity before any settings load.
set "LG_LOCAL_CANDIDATE=1"
set "LG_ADAPTIVE_STUDY=1"
set "LG_DATA_DIR=%DATA%"
set "LOCK_SCREEN=0"
set "LG_APP_ENVIRONMENT=development"
set "LG_SENTENCE_SIMULATED_AI="
set "ACCOUNT_SERVER_URL="
set "OPENAI_API_KEY="

echo Language Guard — LOCAL CANDIDATE v1.6.0 (proposed)
echo Data: %DATA%
echo EXE : %EXE%
echo.
start "" "%EXE%" --local-candidate
endlocal
"""

OWNER = """Language Guard — Phase 20.1 Local Product Candidate (proposed v1.6.0)

ONE-CLICK LAUNCH
  Double-click: Launch-Local-Candidate.bat

WHAT THIS IS
  Isolated Windows candidate integrating Phase 19 Adaptive Study, PracticeRecord,
  Sentence Practice (honest non-fake AI), Words / Progress / Settings.
  Synthetic data only under .\\data\\

WHAT THIS IS NOT
  Not a public release. Not a replacement for installed v1.5.0.
  No production AppData, no production backend, no auto-updater, no Startup,
  no ScreenGuard lock, no live AI, no real account login.

PRIMARY STUDY
  Home → Start learning opens Adaptive Vocabulary when eligible.
  Legacy Quiz remains available as a fallback.

AFTER CLOSE / REOPEN
  Vocabulary, practice, and sentence history stay under .\\data\\

KNOWN LIMITATIONS
  - AI grading unavailable (honest ungraded for open writing)
  - No Cloud Sync for PracticeRecord / SentenceSkillRecord
  - Locked ScreenGuard Adaptive not activated
  - Dutch A1 sentence pack is author-curated / pending expert validation
"""


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "data").mkdir(parents=True, exist_ok=True)
    (OUT / "dist").mkdir(parents=True, exist_ok=True)
    (OUT / "screenshots").mkdir(parents=True, exist_ok=True)
    LAUNCHER.write_text(BAT, encoding="utf-8", newline="\r\n")
    README.write_text(OWNER, encoding="utf-8", newline="\r\n")
    print(f"Wrote {LAUNCHER}")
    print(f"Wrote {README}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
