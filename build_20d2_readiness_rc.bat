@echo off
cd /d "%~dp0"

set "PYEXE=%USERPROFILE%\miniconda3\python.exe"
if not exist "%PYEXE%" set "PYEXE=python"

set "OUT=D:\EnglishApp\.local\20d2-readiness\rc"
set "DIST=%OUT%\dist"
set "WORK=%OUT%\build-work"
set "MANIFEST=%OUT%\build_manifest.json"

echo === Language Guard Phase 20.2 ISOLATED readiness RC ===
echo Output: %OUT%
echo Does NOT write to dist\langstudyguard.exe or dist-rc\
echo Does NOT touch the installed v1.5.0
echo Network-disabled isolated RC (not production-connected RC smoke)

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

echo Dang dong goi langstudyguard-20d2-rc.exe ...
"%PYEXE%" -m PyInstaller LangStudyGuard20d2Rc.spec --noconfirm --distpath "%DIST%" --workpath "%WORK%"
if errorlevel 1 goto :fail

echo Dang nen zip ...
if exist "%DIST%\langstudyguard-20d2-rc.zip" del /f /q "%DIST%\langstudyguard-20d2-rc.zip"
powershell -NoProfile -Command "Compress-Archive -LiteralPath '%DIST%\langstudyguard-20d2-rc.exe' -DestinationPath '%DIST%\langstudyguard-20d2-rc.zip' -Force"
if errorlevel 1 goto :fail

echo.
echo Xong: %DIST%\langstudyguard-20d2-rc.exe
echo Zip : %DIST%\langstudyguard-20d2-rc.zip
echo Production dist\ and dist-rc\ were NOT modified.
exit /b 0

:fail
echo Dong goi 20d2 readiness RC that bai.
exit /b 1
