@echo off
chcp 65001 >nul 2>&1
setlocal EnableDelayedExpansion

title PlantApp - Inditas...

:: Projekt gyoker = ennek a .bat fajlnak a mappaja
:: ~dp0 adja vissza az abszolut eleresi utat (zarojel-vege nelkul)
set "APP_ROOT=%~dp0"
:: Levagja a zaro backslash-t ha van
if "%APP_ROOT:~-1%"=="\" set "APP_ROOT=%APP_ROOT:~0,-1%"

set "STREAMLIT_PORT=8501"
set "APP_URL=http://localhost:%STREAMLIT_PORT%"
set "BROWSER_ENTRY=%APP_ROOT%\browser.py"

echo.
echo  ============================================
echo    PlantApp  -  Inditas
echo  ============================================
echo.

:: -------------------------------------------------
:: Ellenorzom, fut-e mar a szerver
:: -------------------------------------------------
netstat -ano 2>nul | findstr ":%STREAMLIT_PORT% " | findstr "LISTENING" >nul 2>&1
if %errorlevel% == 0 (
    echo  A szerver mar fut, megnyitom a bongeszoben...
    timeout /t 1 /nobreak >nul
    start "" "%APP_URL%"
    goto :done
)

:: -------------------------------------------------
:: Streamlit szerver inditasa hatterben
:: Kulos: az ekezetes utvonal miatt PowerShell-t hasznalunk
:: -------------------------------------------------
echo  Streamlit szerver inditasa...

powershell -WindowStyle Minimized -Command "Start-Process cmd -ArgumentList '/c cd /d """%APP_ROOT%""" && python -m streamlit run """%BROWSER_ENTRY%""" --server.port %STREAMLIT_PORT% --server.headless true' -WindowStyle Minimized"

:: -------------------------------------------------
:: Varakozas amig a szerver felall (max 30 mp)
:: -------------------------------------------------
echo  Varakozas a szerver indulasara...
set "WAIT=0"
:wait_loop
timeout /t 2 /nobreak >nul
set /a WAIT+=1
netstat -ano 2>nul | findstr ":%STREAMLIT_PORT% " | findstr "LISTENING" >nul 2>&1
if %errorlevel% == 0 goto :open_browser
if !WAIT! GEQ 15 (
    echo  Figyelmeztetes: 30 masodperc utan sem indult el a szerver.
    echo  Probalom megnyitni igy is...
    goto :open_browser
)
goto :wait_loop

:open_browser
echo  Bongeszo megnyitasa: %APP_URL%
timeout /t 1 /nobreak >nul
start "" "%APP_URL%"

:done
echo.
echo  ============================================
echo   PlantApp elindult: %APP_URL%
echo   Leallitashoz zard be a haatterbeli CMD ablakot
echo  ============================================
echo.
timeout /t 5 /nobreak >nul

endlocal
exit /b 0
