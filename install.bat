@echo off
chcp 65001 >nul 2>&1
setlocal EnableDelayedExpansion

title PlantApp - Telepito

set "APP_ROOT=%~dp0"
if "%APP_ROOT:~-1%"=="\" set "APP_ROOT=%APP_ROOT:~0,-1%"

echo.
echo  ============================================================
echo    PlantApp  -  Telepito
echo  ============================================================
echo.
echo  Ez a script ellenorzi es telepiti az osszes szukseges
echo  fuggoseget a PlantApp mukodesehez.
echo.

:: ---------------------------------------------------------------
:: 1. Python ellenorzese
:: ---------------------------------------------------------------
echo  [1/4] Python ellenorzese...
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo  HIBA: Python nem talalhato!
    echo.
    echo  Telepitsd a Python 3.9 vagy ujabb verziojat:
    echo  https://www.python.org/downloads/
    echo.
    echo  FONTOS: Telepiteskor pipald be az "Add Python to PATH" opciót!
    echo.
    pause
    exit /b 1
)

:: Python verzio ellenorzese (min. 3.9)
for /f "tokens=2 delims= " %%V in ('python --version 2^>^&1') do set "PY_VER=%%V"
for /f "tokens=1,2 delims=." %%A in ("!PY_VER!") do (
    set "PY_MAJOR=%%A"
    set "PY_MINOR=%%B"
)
if !PY_MAJOR! LSS 3 (
    echo  HIBA: Python 3.9+ szukseges, talalt: !PY_VER!
    pause
    exit /b 1
)
if !PY_MAJOR! EQU 3 if !PY_MINOR! LSS 9 (
    echo  HIBA: Python 3.9+ szukseges, talalt: !PY_VER!
    pause
    exit /b 1
)
echo    OK - Python !PY_VER! talalhato
echo.

:: ---------------------------------------------------------------
:: 2. pip ellenorzese
:: ---------------------------------------------------------------
echo  [2/4] pip ellenorzese...
python -m pip --version >nul 2>&1
if errorlevel 1 (
    echo  pip nem talalhato, probalok telepiteni...
    python -m ensurepip --upgrade
    if errorlevel 1 (
        echo  HIBA: pip telepitese sikertelen.
        pause
        exit /b 1
    )
)
echo    OK - pip elerheto
echo.

:: ---------------------------------------------------------------
:: 3. Python csomagok telepitese
:: ---------------------------------------------------------------
echo  [3/4] Python csomagok telepitese (requirements.txt)...
echo    Ez eloszor tobbe ideig tarthat...
echo.
python -m pip install --user -r "%APP_ROOT%\requirements.txt" --quiet --progress-bar on
if errorlevel 1 (
    echo.
    echo  HIBA: Csomagok telepitese sikertelen!
    echo  Ellenorizd az internetkapcsolatot es probald ujra.
    pause
    exit /b 1
)
echo.
echo    OK - csomagok telepitve
echo.

:: ---------------------------------------------------------------
:: 4. Playwright Chromium telepitese
:: ---------------------------------------------------------------
echo  [4/4] Playwright Chromium telepitese...
echo    Ez is eloszor tobbe ideig tarthat (~150 MB letoltes)...
echo.
python -m playwright install chromium
if errorlevel 1 (
    echo.
    echo  HIBA: Playwright Chromium telepitese sikertelen!
    echo  Probald kezzel: python -m playwright install chromium
    pause
    exit /b 1
)
echo.
echo    OK - Playwright Chromium telepitve
echo.

:: ---------------------------------------------------------------
:: Befejezés
:: ---------------------------------------------------------------
echo  ============================================================
echo    Telepites SIKERES!
echo  ============================================================
echo.
echo  Az alkalmazas indito: PlantApp_Indito.bat
echo.
echo  ************************************************************
echo  *                    FONTOS FIGYELMEZTES                   *
echo  *                                                          *
echo  *  Az ELSO INDITAS utan a Karbantartas oldalon el kell    *
echo  *  inditani a "Teljes tukrozest".                         *
echo  *                                                          *
echo  *  AZ ELSO LETUKROZES 4-8 ORAT IS IGÉNYBE VEHET!         *
echo  *  Ajanlos ejszakara hagyni futni, mikoztben a szamitogep  *
echo  *  bekapcsolva marad.                                      *
echo  *                                                          *
echo  ************************************************************
echo.
pause
endlocal
exit /b 0
