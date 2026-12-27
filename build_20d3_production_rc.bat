@echo off
set "OLD_BUILD_KEPT="
cd /d "%~dp0"

set "PYEXE=%USERPROFILE%\miniconda3\python.exe"
if not exist "%PYEXE%" set "PYEXE=python"

set "OUT=D:\EnglishApp\.local\20d3-release"
set "DIST=%OUT%\dist"
set "WORK=%OUT%\build-work"
set "MANIFEST=%OUT%\build_manifest.json"
set "DATA=%OUT%\data"

echo === Language Guard Phase 20.3A PRODUCTION-SHAPED RC ===
echo Output: %OUT%
echo Does NOT write to dist\langstudyguard.exe or dist-rc\
echo Does NOT touch installed v1.5.0, Startup, or production AppData
echo Does NOT reuse 20d2-readiness RC artifacts

if not exist "%OUT%" mkdir "%OUT%"
if not exist "%DIST%" mkdir "%DIST%"
if not exist "%WORK%" mkdir "%WORK%"
if not exist "%DATA%" mkdir "%DATA%"

rem An earlier build is kept under another name, so a failed build cannot be taken for a new one.
if exist "%DIST%\langstudyguard-rc.exe" move /y "%DIST%\langstudyguard-rc.exe" "%DIST%\langstudyguard-rc.previous.exe" >nul
if exist "%DIST%\langstudyguard-rc.exe" goto :fail
if exist "%DIST%\langstudyguard-rc.zip" move /y "%DIST%\langstudyguard-rc.zip" "%DIST%\langstudyguard-rc.previous.zip" >nul
if exist "%DIST%\langstudyguard-rc.zip" goto :fail
set "OLD_BUILD_KEPT=1"
if exist "%~dp0build_manifest.json" del /f /q "%~dp0build_manifest.json"
if exist "%~dp0build_manifest.json" goto :fail
if exist "%~dp0bundled_secrets.json" del /f /q "%~dp0bundled_secrets.json"
if exist "%~dp0bundled_secrets.json" goto :fail

echo Dang ghi cau hinh production RC, khong lay mat khau khan cap...
"%PYEXE%" app\bundle_secrets.py --channel production
if errorlevel 1 goto :fail
copy /Y "%~dp0bundled_secrets.json" "%OUT%\bundled_secrets.json" >nul

echo Dang cai PyInstaller...
"%PYEXE%" -m pip install pyinstaller
if errorlevel 1 goto :fail

echo Dang ghi build_manifest.json (channel=production, version=1.6.0)...
"%PYEXE%" tools\write_build_manifest.py --channel production --version 1.6.0 --output "%MANIFEST%"
if errorlevel 1 goto :fail
copy /Y "%MANIFEST%" "%~dp0build_manifest.json" >nul
if errorlevel 1 goto :fail

echo Dang dong goi langstudyguard-rc.exe ...
"%PYEXE%" -m PyInstaller LangStudyGuard20d3Rc.spec --noconfirm --distpath "%DIST%" --workpath "%WORK%"
if errorlevel 1 goto :fail

echo Dang nen zip ...
if exist "%DIST%\langstudyguard-rc.zip" del /f /q "%DIST%\langstudyguard-rc.zip"
powershell -NoProfile -Command "Compress-Archive -LiteralPath '%DIST%\langstudyguard-rc.exe' -DestinationPath '%DIST%\langstudyguard-rc.zip' -Force"
if errorlevel 1 goto :fail
if not exist "%DIST%\langstudyguard-rc.zip" goto :fail

echo.
echo Xong: %DIST%\langstudyguard-rc.exe
echo Zip : %DIST%\langstudyguard-rc.zip
echo Data: %DATA%
echo Production dist\ and dist-rc\ were NOT modified.
exit /b 0

:fail
if defined OLD_BUILD_KEPT if exist "%DIST%\langstudyguard-rc.exe" del /f /q "%DIST%\langstudyguard-rc.exe"
if defined OLD_BUILD_KEPT if exist "%DIST%\langstudyguard-rc.zip" del /f /q "%DIST%\langstudyguard-rc.zip"
echo Dong goi 20d3 production RC that bai.
exit /b 1
