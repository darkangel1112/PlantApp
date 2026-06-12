@echo off

setlocal EnableDelayedExpansion

:: ============================================================
::  PlantApp – Windows indítószkript
::  Ellenőrzi a függőségeket, telepíti ha kell, majd elindítja
::  a Streamlit szervert és megnyitja a böngészőt.
:: ============================================================

title PlantApp – Indítás...

:: Projekt gyökér - jelenlegi mappa
set "APP_ROOT=."

set "BROWSER_ENTRY=browser.py"
set "REQUIREMENTS=requirements.txt"
set "STREAMLIT_PORT=8501"
set "APP_URL=http://localhost:%STREAMLIT_PORT%"

echo.
echo  ╔══════════════════════════════════════════════╗
echo  ║         🌿  PlantApp  –  Indítás             ║
echo  ╚══════════════════════════════════════════════╝
echo.

:: ─────────────────────────────────────────────
:: 1. Python ellenőrzése
:: ─────────────────────────────────────────────
echo [1/5] Python ellenőrzése...

:: Megpróbálunk először 'python', majd 'python3' parancsot
set "PYTHON_CMD="
where python >nul 2>&1
if %errorlevel% == 0 (
    for /f "tokens=*" %%v in ('python --version 2^>^&1') do set "PY_VER=%%v"
    set "PYTHON_CMD=python"
    goto :python_found
)
where python3 >nul 2>&1
if %errorlevel% == 0 (
    for /f "tokens=*" %%v in ('python3 --version 2^>^&1') do set "PY_VER=%%v"
    set "PYTHON_CMD=python3"
    goto :python_found
)

:: Python nincs telepítve
echo.
echo  ❌  Python nem található a PATH-ban!
echo.
echo  A PlantApp futtatásához Python 3.9 vagy újabb szükséges.
echo  Letöltés: https://www.python.org/downloads/
echo.
echo  Kérlek:
echo    1) Telepítsd a Pythont (jelöld be az "Add to PATH" opciót!)
echo    2) Indítsd újra ezt a szkriptet.
echo.
set /p "OPEN_PY=Megnyissam a Python letöltési oldalt? (i/n): "
if /i "!OPEN_PY!"=="i" start https://www.python.org/downloads/
echo.
pause
exit /b 1

:python_found
echo     ✅  !PY_VER! (!PYTHON_CMD!)

:: Verzió ellenőrzés (min. 3.9)
for /f "tokens=2 delims= " %%v in ('!PYTHON_CMD! --version 2^>^&1') do set "PY_FULL=%%v"
for /f "tokens=1,2 delims=." %%a in ("!PY_FULL!") do (
    set "PY_MAJOR=%%a"
    set "PY_MINOR=%%b"
)
if !PY_MAJOR! LSS 3 goto :python_too_old
if !PY_MAJOR! == 3 if !PY_MINOR! LSS 9 goto :python_too_old
goto :python_version_ok

:python_too_old
echo.
echo  ⚠️  Python !PY_FULL! túl régi. Legalább Python 3.9 szükséges.
echo  Kérlek frissítsd: https://www.python.org/downloads/
echo.
pause
exit /b 1

:python_version_ok

:: ─────────────────────────────────────────────
:: 2. pip ellenőrzése
:: ─────────────────────────────────────────────
echo [2/5] pip ellenőrzése...
!PYTHON_CMD! -m pip --version >nul 2>&1
if %errorlevel% neq 0 (
    echo     ⚠️  pip nem elérhető, megpróbálom feltelepíteni...
    !PYTHON_CMD! -m ensurepip --upgrade >nul 2>&1
    !PYTHON_CMD! -m pip --version >nul 2>&1
    if !errorlevel! neq 0 (
        echo     ❌  pip telepítése sikertelen. Kérlek manuálisan telepítsd.
        pause
        exit /b 1
    )
)
echo     ✅  pip elérhető

:: ─────────────────────────────────────────────
:: 3. Python csomagok ellenőrzése / telepítése
:: ─────────────────────────────────────────────
echo [3/5] Python csomagok ellenőrzése...

:: Ellenőrzöm, hogy a főbb csomagok megvannak-e
set "PACKAGES_OK=1"
set "MISSING_PACKAGES="

!PYTHON_CMD! -c "import streamlit" >nul 2>&1
if %errorlevel% neq 0 ( set "PACKAGES_OK=0" & set "MISSING_PACKAGES=!MISSING_PACKAGES! streamlit" )

!PYTHON_CMD! -c "import playwright" >nul 2>&1
if %errorlevel% neq 0 ( set "PACKAGES_OK=0" & set "MISSING_PACKAGES=!MISSING_PACKAGES! playwright" )

!PYTHON_CMD! -c "import bs4" >nul 2>&1
if %errorlevel% neq 0 ( set "PACKAGES_OK=0" & set "MISSING_PACKAGES=!MISSING_PACKAGES! beautifulsoup4" )

!PYTHON_CMD! -c "import pandas" >nul 2>&1
if %errorlevel% neq 0 ( set "PACKAGES_OK=0" & set "MISSING_PACKAGES=!MISSING_PACKAGES! pandas" )

!PYTHON_CMD! -c "import requests" >nul 2>&1
if %errorlevel% neq 0 ( set "PACKAGES_OK=0" & set "MISSING_PACKAGES=!MISSING_PACKAGES! requests" )

!PYTHON_CMD! -c "import pikepdf" >nul 2>&1
if %errorlevel% neq 0 (
    echo     ℹ️  pikepdf nem található ^(opcionális - PDF merge funkció nélkül is fut^)
)

if "!PACKAGES_OK!"=="1" (
    echo     ✅  Minden szükséges Python csomag megvan
    goto :check_playwright_browser
)

:: Hiányzó csomagok
echo.
echo  ⚠️  Hiányzó Python csomagok:!MISSING_PACKAGES!
echo.
set /p "INSTALL_PKGS=Telepítsem a hiányzó csomagokat? (i/n): "
if /i not "!INSTALL_PKGS!"=="i" (
    echo  Telepítés kihagyva. Az alkalmazás esetleg nem fog működni.
    goto :check_playwright_browser
)

echo.
echo  📦  Csomagok telepítése a requirements.txt alapján...
!PYTHON_CMD! -m pip install -r "%REQUIREMENTS%" --quiet
if %errorlevel% neq 0 (
    echo.
    echo  ❌  Telepítés sikertelen! Ellenőrizd az internet kapcsolatot.
    echo  Próbáld meg manuálisan: pip install -r requirements.txt
    pause
    exit /b 1
)
echo     ✅  Csomagok telepítve

:: ─────────────────────────────────────────────
:: 4. Playwright böngésző ellenőrzése
:: ─────────────────────────────────────────────
:check_playwright_browser
echo [4/5] Playwright böngésző ellenőrzése...

:: Playwright chromium cache ellenőrzés
set "PW_CHROMIUM_OK=0"
for /f "tokens=*" %%p in ('!PYTHON_CMD! -c "import playwright; import os; print(os.path.join(os.path.dirname(playwright.__file__), 'driver'))" 2^>nul') do (
    if exist "%%p\package\chromium-*\chrome-win\chrome.exe" set "PW_CHROMIUM_OK=1"
    if exist "%%p\package\chromium-*\chrome.exe" set "PW_CHROMIUM_OK=1"
)

:: Alternatív ellenőrzés az LOCALAPPDATA-ban
if "!PW_CHROMIUM_OK!"=="0" (
    if exist "%LOCALAPPDATA%\ms-playwright\chromium-*\chrome-win\chrome.exe" set "PW_CHROMIUM_OK=1"
)
:: Playwright 1.x ellenőrzés
if "!PW_CHROMIUM_OK!"=="0" (
    !PYTHON_CMD! -m playwright install --dry-run chromium >nul 2>&1
    if !errorlevel! == 0 (
        :: dry-run sikerült, de ez nem jelenti, hogy telepítve van
        :: megpróbálunk futtatni egy egyszerű tesztet
        !PYTHON_CMD! -c "from playwright.sync_api import sync_playwright; p=sync_playwright().__enter__(); b=p.chromium.launch(); b.close(); p.__exit__(None,None,None)" >nul 2>&1
        if !errorlevel! == 0 set "PW_CHROMIUM_OK=1"
    )
)

if "!PW_CHROMIUM_OK!"=="1" (
    echo     ✅  Playwright Chromium elérhető
    goto :start_server
)

echo     ⚠️  Playwright Chromium böngésző nem található
echo.
echo  A Playwright böngészőt a scraper/pipeline funkciókhoz kell.
echo  ^(Az offline böngészéshez nem szükséges.^)
echo.
set /p "INSTALL_PW=Telepítsem a Playwright Chromium-ot? ^(i/n^): "
if /i "!INSTALL_PW!"=="i" (
    echo  📥  Playwright Chromium letöltése ^(néhány száz MB^)...
    !PYTHON_CMD! -m playwright install chromium
    if !errorlevel! neq 0 (
        echo     ⚠️  Playwright telepítés sikertelen - a scraper funkciók nem lesznek elérhetők
    ) else (
        echo     ✅  Playwright Chromium telepítve
    )
) else (
    echo     ℹ️  Playwright kihagyva - a scraper funkciók nem lesznek elérhetők
)

:: ─────────────────────────────────────────────
:: 5. Streamlit szerver indítása
:: ─────────────────────────────────────────────
:start_server
echo [5/5] Streamlit szerver indítása...

:: Ellenőrizzük, hogy a port foglalt-e már
netstat -ano | findstr ":%STREAMLIT_PORT% " | findstr "LISTENING" >nul 2>&1
if %errorlevel% == 0 (
    echo     ℹ️  A %STREAMLIT_PORT%-es port már foglalt - feltételezem a szerver már fut
    echo     🌐  Megnyitom a böngészőt...
    timeout /t 1 /nobreak >nul
    start "" "%APP_URL%"
    goto :done
)

:: Szerver indítása háttérben
echo     🚀  Streamlit indítása: %APP_URL%
start "PlantApp-Server" /min cmd /c "!PYTHON_CMD! -m streamlit run "%BROWSER_ENTRY%" --server.port %STREAMLIT_PORT% --server.headless true"

:: Várakozás amíg a szerver feláll (max 30 mp)
echo     ⏳  Várakozás a szerver indulására...
set "WAIT_COUNT=0"
:wait_loop
timeout /t 2 /nobreak >nul
set /a WAIT_COUNT+=1
netstat -ano | findstr ":%STREAMLIT_PORT% " | findstr "LISTENING" >nul 2>&1
if %errorlevel% == 0 goto :server_ready
if !WAIT_COUNT! GEQ 15 (
    echo.
    echo     ⚠️  A szerver 30 másodperc után sem indult el.
    echo     Ellenőrizd a PlantApp-Server ablakot a hibák miatt.
    echo     Próbálom így is megnyitni a böngészőt...
    goto :open_browser
)
goto :wait_loop

:server_ready
echo     ✅  Szerver fut a %STREAMLIT_PORT%-es porton

:open_browser
echo     🌐  Böngésző megnyitása: %APP_URL%
timeout /t 1 /nobreak >nul
start "" "%APP_URL%"

:done
echo.
echo  ════════════════════════════════════════════════
echo   ✅  PlantApp elindult: %APP_URL%
echo   ℹ️  A szerver fut a háttérben (PlantApp-Server)
echo   ℹ️  Bezáráshoz zárd be a PlantApp-Server ablakot
echo  ════════════════════════════════════════════════
echo.

endlocal
exit /b 0
