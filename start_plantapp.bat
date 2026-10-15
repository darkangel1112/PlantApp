@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_plantapp.ps1"
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo.
    echo PlantApp inditasi hiba. Reszletek a fenti uzenetben vagy a logs mappaban.
    pause
)
exit /b %RESULT%
