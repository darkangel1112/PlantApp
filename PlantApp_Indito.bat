@echo off
chcp 65001 >nul 2>&1
setlocal EnableDelayedExpansion

title PlantApp - Inditas...

:: Projekt gyoker
set "APP_ROOT=%~dp0"
if "%APP_ROOT:~-1%"=="\" set "APP_ROOT=%APP_ROOT:~0,-1%"

set "BROWSER_ENTRY=%APP_ROOT%\browser.py"
set "PORT_CFG=%APP_ROOT%\plantapp_port.cfg"
set "DB_PATH=%APP_ROOT%\Nebih_offline_Tukor\data\nebih_mirror.sqlite"

echo.
echo  ============================================
echo    PlantApp  -  Inditas
echo  ============================================
echo.

:: ---------------------------------------------------------------
:: Port beolvasasa a cfg fajlbol (ha letezik), egyebkent 8501
:: ---------------------------------------------------------------
set "STREAMLIT_PORT=8501"
if exist "%PORT_CFG%" (
    set /p STREAMLIT_PORT=<"%PORT_CFG%"
    :: Szamjegy-ellenorzes: ha nem szam, visszall 8501-re
    echo !STREAMLIT_PORT!| findstr /R "^[0-9][0-9]*$" >nul 2>&1
    if errorlevel 1 (
        set "STREAMLIT_PORT=8501"
    )
)

set "APP_URL=http://localhost:!STREAMLIT_PORT!"

:: ---------------------------------------------------------------
:: Ellenorzom: fut-e mar a PlantApp ezen a porton?
:: ---------------------------------------------------------------
:check_running
netstat -ano 2>nul | findstr /R ":%STREAMLIT_PORT% " | findstr "LISTENING" >nul 2>&1
if %errorlevel% == 0 (
    echo  A !STREAMLIT_PORT!-es porton mar fut valami - megnyitom...
    timeout /t 1 /nobreak >nul
    start "" "!APP_URL!"
    goto :done
)

:: ---------------------------------------------------------------
:: Elso inditas: figyelmeztetés ha meg nincs adatbazis
:: ---------------------------------------------------------------
if not exist "%DB_PATH%" (
    echo.
    echo  ************************************************************
    echo  *               ELSO INDITAS FIGYELMEZTES                  *
    echo  *                                                          *
    echo  *  Az adatbazis meg ures! Az alkalmazas inditasa utan     *
    echo  *  a Karbantartas oldalon el kell inditani a              *
    echo  *  "Teljes tukrozest".                                     *
    echo  *                                                          *
    echo  *  AZ ELSO LETUKROZES 4-8 ORAT IS IGÉNYBE VEHET!         *
    echo  *  Ajanlos ejszakara hagyni futni.                        *
    echo  *                                                          *
    echo  ************************************************************
    echo.
    timeout /t 5 /nobreak >nul
)

:: ---------------------------------------------------------------
:: Streamlit indítása a kivalasztott porton
:: ---------------------------------------------------------------
:start_server
echo  Streamlit szerver inditasa a !STREAMLIT_PORT!-es porton...

powershell -WindowStyle Minimized -Command "Start-Process cmd -ArgumentList '/c cd /d ""%APP_ROOT%"" && python -m streamlit run ""%BROWSER_ENTRY%"" --server.port !STREAMLIT_PORT! --server.headless true' -WindowStyle Minimized"

:: ---------------------------------------------------------------
:: Varakozas amig a szerver felall (max 30 mp)
:: A port-foglaltság közben is figyelve van
:: ---------------------------------------------------------------
echo  Varakozas a szerver indulasara...
set "WAIT=0"
:wait_loop
timeout /t 2 /nobreak >nul
set /a WAIT+=1
netstat -ano 2>nul | findstr /R ":!STREAMLIT_PORT! " | findstr "LISTENING" >nul 2>&1
if %errorlevel% == 0 goto :open_browser

if !WAIT! GEQ 15 (
    echo.
    echo  Figyelmeztetes: 30 masodperc mulva sem indult el a szerver.
    echo  Lehet hogy a !STREAMLIT_PORT!-es portot kozben elfoglalta mas program.
    echo.
    goto :port_conflict
)
goto :wait_loop

:open_browser
echo  Bongeszo megnyitasa: !APP_URL!
timeout /t 1 /nobreak >nul
start "" "!APP_URL!"
goto :done

:: ---------------------------------------------------------------
:: PORT KONFLIKTUS: Keressunk szabad portot
:: ---------------------------------------------------------------
:port_conflict
echo  Szabad port keresese (8501-8510 tartomanyban)...
echo.

:: PowerShell-lel keressuk a szabad portokat
powershell -Command ^
    "$free = @(); foreach ($p in 8501..8510) { $busy = (netstat -ano 2>$null) -match ('^.*:' + $p + '\s.*LISTENING'); if (-not $busy) { $free += $p }; if ($free.Count -ge 5) { break } }; $free -join ','" ^
    > "%TEMP%\plantapp_freeports.txt" 2>nul

set "FREE_PORTS="
if exist "%TEMP%\plantapp_freeports.txt" (
    set /p FREE_PORTS=<"%TEMP%\plantapp_freeports.txt"
    del "%TEMP%\plantapp_freeports.txt" >nul 2>&1
)

if "!FREE_PORTS!"=="" (
    echo  HIBA: Nem talaltam szabad portot a 8501-8510 tartomanyban.
    echo  Zarj be mas alkalmazasokat es probald ujra.
    echo.
    pause
    exit /b 1
)

:: Szabad portok szétszedése és megjelenítése
set "IDX=0"
for %%P in (!FREE_PORTS!) do (
    set /a IDX+=1
    set "FREEPORT!IDX!=%%P"
)
set "MAX_IDX=!IDX!"

echo  Szabad portok:
set "IDX=0"
for %%P in (!FREE_PORTS!) do (
    set /a IDX+=1
    echo   !IDX!) %%P
)
echo.

:: Felhasználói választás
:port_choose
set "PORT_CHOICE="
set /p PORT_CHOICE="  Valassz portot (1-%MAX_IDX%, Enter=1): "
if "!PORT_CHOICE!"=="" set "PORT_CHOICE=1"

:: Validacio
set "VALID=0"
for /l %%i in (1,1,%MAX_IDX%) do (
    if "!PORT_CHOICE!"=="%%i" set "VALID=1"
)
if "!VALID!"=="0" (
    echo  Ervenytelen valasztas. Kerem adj meg egy szamot 1 es %MAX_IDX% kozott.
    goto :port_choose
)

:: Kivalasztott port beallitasa
set "STREAMLIT_PORT=!FREEPORT%PORT_CHOICE%!"
set "APP_URL=http://localhost:!STREAMLIT_PORT!"

:: Port mentese a cfg fajlba
echo !STREAMLIT_PORT!>"%PORT_CFG%"
echo  Port elmentve: !STREAMLIT_PORT! (kovetkezo indulaskor is ezt hasznalja)
echo.

:: Ujrainditjuk a szerveren a kivalasztott porton
goto :start_server

:done
echo.
echo  ============================================
echo   PlantApp elindult: !APP_URL!
echo   Port: !STREAMLIT_PORT! (mentve: plantapp_port.cfg)
echo   Leallitashoz zard be a hatteri CMD ablakot
echo  ============================================
echo.
timeout /t 5 /nobreak >nul

endlocal
exit /b 0
