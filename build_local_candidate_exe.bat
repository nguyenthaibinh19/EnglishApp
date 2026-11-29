@echo off
cd /d "%~dp0"

set "PYEXE=%USERPROFILE%\miniconda3\python.exe"
if not exist "%PYEXE%" set "PYEXE=python"

set "OUT=D:\EnglishApp\.local\20d1-candidate"
set "DIST=%OUT%\dist"
set "WORK=%OUT%\build-work"
set "MANIFEST=%OUT%\build_manifest.json"

echo === Language Guard LOCAL CANDIDATE build (Phase 20.1) ===
echo Output: %OUT%
echo Does NOT write to dist\langstudyguard.exe
echo Does NOT touch the installed v1.5.0

if not exist "%OUT%" mkdir "%OUT%"
if not exist "%DIST%" mkdir "%DIST%"
if not exist "%WORK%" mkdir "%WORK%"

echo Dang cai PyInstaller...
"%PYEXE%" -m pip install pyinstaller
if errorlevel 1 goto :fail

echo Dang ghi build_manifest.json (channel=development, version=1.6.0)...
"%PYEXE%" tools\write_build_manifest.py --channel development --version 1.6.0 --output "%MANIFEST%"
if errorlevel 1 goto :fail
copy /Y "%MANIFEST%" "%~dp0build_manifest.json" >nul
if errorlevel 1 goto :fail

echo Dang ghi cau hinh development, khong lay mat khau khan cap...
"%PYEXE%" app\bundle_secrets.py --channel development
if errorlevel 1 goto :fail
copy /Y "%~dp0bundled_secrets.json" "%OUT%\bundled_secrets.json" >nul

echo Dang dong goi langstudyguard-local-candidate.exe ...
"%PYEXE%" -m PyInstaller LangStudyGuardLocalCandidate.spec --noconfirm --distpath "%DIST%" --workpath "%WORK%"
if errorlevel 1 goto :fail

echo Dang nen zip ...
if exist "%DIST%\langstudyguard-local-candidate.zip" del /f /q "%DIST%\langstudyguard-local-candidate.zip"
powershell -NoProfile -Command "Compress-Archive -LiteralPath '%DIST%\langstudyguard-local-candidate.exe' -DestinationPath '%DIST%\langstudyguard-local-candidate.zip' -Force"
if errorlevel 1 goto :fail

echo.
echo Xong: %DIST%\langstudyguard-local-candidate.exe
echo Zip : %DIST%\langstudyguard-local-candidate.zip
echo Production dist\langstudyguard.exe was NOT modified.
exit /b 0

:fail
echo Dong goi local candidate that bai.
exit /b 1
