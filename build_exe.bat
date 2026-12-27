@echo off
set "OLD_BUILD_KEPT="
cd /d "%~dp0"

set "PYEXE=%USERPROFILE%\miniconda3\python.exe"
if not exist "%PYEXE%" set "PYEXE=python"

rem An earlier build is kept under another name, so a failed build cannot be taken for a new one.
if exist "%~dp0dist\langstudyguard.exe" move /y "%~dp0dist\langstudyguard.exe" "%~dp0dist\langstudyguard.previous.exe" >nul
if exist "%~dp0dist\langstudyguard.exe" goto :fail
if exist "%~dp0dist\langstudyguard.zip" move /y "%~dp0dist\langstudyguard.zip" "%~dp0dist\langstudyguard.previous.zip" >nul
if exist "%~dp0dist\langstudyguard.zip" goto :fail
set "OLD_BUILD_KEPT=1"
if exist "%~dp0build_manifest.json" del /f /q "%~dp0build_manifest.json"
if exist "%~dp0build_manifest.json" goto :fail
if exist "%~dp0bundled_secrets.json" del /f /q "%~dp0bundled_secrets.json"
if exist "%~dp0bundled_secrets.json" goto :fail

echo Dang ghi cau hinh phat hanh, khong lay mat khau khan cap...
"%PYEXE%" app\bundle_secrets.py --channel production
if errorlevel 1 goto :fail

echo Dang cai PyInstaller...
"%PYEXE%" -m pip install pyinstaller
if errorlevel 1 goto :fail

echo Dang ghi build_manifest.json (channel=production)...
"%PYEXE%" tools\write_build_manifest.py --channel production --output "%~dp0build_manifest.json"
if errorlevel 1 goto :fail

echo Dang dong goi langstudyguard.exe ...
"%PYEXE%" -m PyInstaller DutchGuard.spec --noconfirm
if errorlevel 1 goto :fail

echo Dang nen langstudyguard.zip ...
if exist "%~dp0dist\langstudyguard.zip" del /f /q "%~dp0dist\langstudyguard.zip"
powershell -NoProfile -Command "Compress-Archive -LiteralPath '%~dp0dist\langstudyguard.exe' -DestinationPath '%~dp0dist\langstudyguard.zip' -Force"
if errorlevel 1 goto :fail
if not exist "%~dp0dist\langstudyguard.zip" goto :fail

echo.
echo Xong: %~dp0dist\langstudyguard.exe
echo Zip : %~dp0dist\langstudyguard.zip
exit /b 0

:fail
if defined OLD_BUILD_KEPT if exist "%~dp0dist\langstudyguard.exe" del /f /q "%~dp0dist\langstudyguard.exe"
if defined OLD_BUILD_KEPT if exist "%~dp0dist\langstudyguard.zip" del /f /q "%~dp0dist\langstudyguard.zip"
echo Dong goi that bai.
pause
exit /b 1
