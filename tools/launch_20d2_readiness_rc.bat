@echo off
REM Isolated Phase 20.2 readiness RC launcher (Owner trial).
REM Does NOT touch installed v1.5.0, Startup, or production AppData.

set "ROOT=D:\EnglishApp\.local\20d2-readiness\rc"
set "DATA=%ROOT%\data"
set "EXE=%ROOT%\dist\langstudyguard-20d2-rc.exe"

if not exist "%EXE%" (
  echo Missing EXE: %EXE%
  echo Build with build_20d2_readiness_rc.bat first.
  exit /b 1
)

if not exist "%DATA%" mkdir "%DATA%"

set "LG_DATA_DIR=%DATA%"
set "LG_PRODUCTION_ADAPTIVE_READY=1"
set "LG_20D2_ISOLATED_RC=1"
set "LG_ADAPTIVE_STUDY=1"
REM Never set production account tokens. Network writes are refused at runtime.

echo Launching isolated 20d2 RC
echo EXE: %EXE%
echo Data: %DATA%
start "" "%EXE%" --20d2-isolated-rc
