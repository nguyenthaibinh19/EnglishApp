@echo off
REM Phase 20.3A network-refused production-shaped RC trial.
REM NOT a successful live production-connected smoke.
REM Does NOT touch installed v1.5.0, Startup, ScreenGuard lock, or production AppData.

set "ROOT=D:\EnglishApp\.local\20d3-release"
set "DATA=%ROOT%\data"
set "EXE=%ROOT%\dist\langstudyguard-rc.exe"

if not exist "%EXE%" (
  echo Missing EXE: %EXE%
  echo Build with build_20d3_production_rc.bat first.
  exit /b 1
)

if not exist "%DATA%" mkdir "%DATA%"

set "LG_AUTHORIZED_RC_ROOT=%ROOT%"
set "LG_DATA_DIR=%DATA%"
set "LG_RC_SMOKE=1"
set "LG_20D3_NETWORK_REFUSED=1"
REM Never set production account tokens for this trial.

echo Launching 20d3 network-refused RC trial
echo EXE: %EXE%
echo Data: %DATA%
echo NOTE: This is NOT a live production-connected smoke.
start "" "%EXE%" --rc-smoke
