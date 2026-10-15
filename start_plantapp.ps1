$ErrorActionPreference = "Stop"
$AppRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppScript = Join-Path $AppRoot "browser.py"
$Port = 8501

if ($env:PLANTAPP_PORT) {
    $parsedPort = 0
    if (-not [int]::TryParse($env:PLANTAPP_PORT, [ref]$parsedPort) -or $parsedPort -lt 1024 -or $parsedPort -gt 65535) {
        Write-Host "HIBA: A PLANTAPP_PORT erteke 1024 es 65535 kozotti portszam legyen."
        exit 1
    }
    $Port = $parsedPort
}

$Url = "http://127.0.0.1:$Port"
$HealthUrl = "$Url/_stcore/health"
$PidFile = Join-Path $AppRoot ".plantapp-$Port.pid"

function Get-PortListener {
    return Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
}

function Test-PlantAppHealth {
    try {
        $response = Invoke-WebRequest -Uri $HealthUrl -UseBasicParsing -TimeoutSec 2
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

try {
    $listener = Get-PortListener
    if ($listener -and (Test-PlantAppHealth)) {
        $existing = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)" -ErrorAction SilentlyContinue
        $commandLine = if ($existing) { [string]$existing.CommandLine } else { "" }
        if ($commandLine.IndexOf($AppScript, [StringComparison]::OrdinalIgnoreCase) -ge 0) {
            Write-Host "A PlantApp mar fut: $Url"
            Start-Process $Url
            exit 0
        }
        throw "A $Port-es porton egy masik alkalmazas valaszol. Allitsd at a PLANTAPP_PORT valtozot, vagy zarj be masik szervert."
    }
    if ($listener) {
        throw "A $Port-es port mar foglalt, de nem a PlantApp szolgaltat rajta. Allitsd at a PLANTAPP_PORT valtozot."
    }

    if (-not (Test-Path -LiteralPath $AppScript)) {
        throw "Nem talalom az alkalmazas belepesi pontjat: $AppScript"
    }

    $venvPython = Join-Path $AppRoot ".venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $venvPython) {
        $Python = $venvPython
    } else {
        $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
        if (-not $pythonCommand) {
            $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
        }
        if (-not $pythonCommand) {
            throw "Python nem talalhato. Telepitsd a Pythont, majd futtasd az install.bat fajlt."
        }
        $Python = $pythonCommand.Source
    }

    Push-Location $AppRoot
    try {
        & $Python -c "import streamlit" 2>$null
        if ($LASTEXITCODE -ne 0) {
            throw "A Streamlit nincs telepitve ebben a Python-kornyezetben. Futtasd az install.bat fajlt."
        }
    } finally {
        Pop-Location
    }

    $logDir = Join-Path $AppRoot "logs"
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $stdoutLog = Join-Path $logDir "server_$stamp.out.log"
    $stderrLog = Join-Path $logDir "server_$stamp.err.log"
    $arguments = "-m streamlit run `"$AppScript`" --server.address 127.0.0.1 --server.port $Port --server.headless true --browser.gatherUsageStats false"

    $server = Start-Process -FilePath $Python -ArgumentList $arguments -WorkingDirectory $AppRoot `
        -WindowStyle Hidden -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog -PassThru
    Set-Content -LiteralPath $PidFile -Value $server.Id -Encoding Ascii
    Write-Host "PlantApp szerver indul: $Url"

    $ready = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        Start-Sleep -Seconds 1
        if (Test-PlantAppHealth) {
            $ready = $true
            break
        }
        if (-not (Get-Process -Id $server.Id -ErrorAction SilentlyContinue)) {
            $tail = if (Test-Path $stderrLog) { (Get-Content $stderrLog -Tail 20) -join [Environment]::NewLine } else { "" }
            throw "A Streamlit szerver leallt indulaskor. $tail"
        }
    }

    if (-not $ready) {
        $tail = if (Test-Path $stderrLog) { (Get-Content $stderrLog -Tail 20) -join [Environment]::NewLine } else { "" }
        throw "A szerver 60 masodperc alatt nem valt elerhetove. Naplo: $stderrLog $tail"
    }

    Write-Host "A szerver fut; megnyitom a bongeszot: $Url"
    Start-Process $Url
} catch {
    Write-Host "HIBA: $($_.Exception.Message)"
    exit 1
}
