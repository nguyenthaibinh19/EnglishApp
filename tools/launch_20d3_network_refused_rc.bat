@echo off
REM Phase 20.3A network-refused production-shaped RC trial.
REM NOT a successful live production-connected smoke.
REM Does NOT touch installed v1.5.0, Startup, ScreenGuard lock, or production AppData.
REM Trust: frozen EXE under ROOT\dist is the independent RC anchor; LG_AUTHORIZED_RC_ROOT confirms it.
REM Phase 20.3B R2: validate EXE + ROOT layout BEFORE creating data directories.

set "ROOT=D:\EnglishApp\.local\20d3-release"
set "DATA=%ROOT%\data"
set "EXE=%ROOT%\dist\langstudyguard-rc.exe"

for %%I in ("%ROOT%") do set "ROOT_BASE=%%~nxI"
if /I not "%ROOT_BASE%"=="20d3-release" (
  echo Refused: ROOT basename must be 20d3-release, got %ROOT_BASE%
  exit /b 1
)

if not exist "%ROOT%" (
  echo Missing ROOT: %ROOT%
  echo Do not create data roots before the authorized EXE layout exists.
  exit /b 1
)

if not exist "%EXE%" (
  echo Missing EXE: %EXE%
  echo Build with build_20d3_production_rc.bat first.
  echo Do not create data roots before the authorized EXE layout exists.
  exit /b 1
)

for %%I in ("%EXE%") do set "EXE_DIR=%%~dpI"
for %%I in ("%EXE_DIR%\.") do set "DIST_NAME=%%~nxI"
if /I not "%DIST_NAME%"=="dist" (
  echo Refused: EXE must live under ROOT\dist\
  exit /b 1
)

REM Data directory created only after ROOT/EXE layout checks above.
if not exist "%DATA%" mkdir "%DATA%"

set "LG_AUTHORIZED_RC_ROOT=%ROOT%"
set "LG_DATA_DIR=%DATA%"
set "LG_RC_SMOKE=1"
set "LG_20D3_NETWORK_REFUSED=1"
REM Never set production account tokens for this trial.
REM Do not set LG_TEST_RC_ANCHOR for frozen launches.

echo Launching 20d3 network-refused RC trial
echo EXE: %EXE%
echo Authorized RC root: %ROOT%
echo Data: %DATA%
echo NOTE: This is NOT a live production-connected smoke.
start "" "%EXE%" --rc-smoke
