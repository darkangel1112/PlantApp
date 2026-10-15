$ErrorActionPreference = "Stop"
$AppRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Port = 8501
if ($env:PLANTAPP_PORT) {
    $parsedPort = 0
    if ([int]::TryParse($env:PLANTAPP_PORT, [ref]$parsedPort) -and $parsedPort -ge 1024 -and $parsedPort -le 65535) {
        $Port = $parsedPort
    }
}

$PidFile = Join-Path $AppRoot ".plantapp-$Port.pid"
if (-not (Test-Path -LiteralPath $PidFile)) {
    Write-Host "PlantApp inditasi PID-fajl nem talalhato. Lehet, hogy a szerver mar leallt."
    exit 0
}

$serverId = 0
if (-not [int]::TryParse((Get-Content -LiteralPath $PidFile -Raw).Trim(), [ref]$serverId)) {
    Remove-Item -LiteralPath $PidFile -Force
    throw "A PlantApp PID-fajlja ervenytelen volt; eltavolitottam."
}

$process = Get-CimInstance Win32_Process -Filter "ProcessId = $serverId" -ErrorAction SilentlyContinue
if (-not $process) {
    Remove-Item -LiteralPath $PidFile -Force
    Write-Host "A PlantApp szerver mar leallt."
    exit 0
}

$commandLine = [string]$process.CommandLine
if ($commandLine.IndexOf("streamlit", [StringComparison]::OrdinalIgnoreCase) -lt 0 -or
    $commandLine.IndexOf((Join-Path $AppRoot "browser.py"), [StringComparison]::OrdinalIgnoreCase) -lt 0) {
    throw "Biztonsagi ellenorzes: a PID mar nem a PlantApp szervere; nem allitottam le."
}

Stop-Process -Id $serverId -Force
Remove-Item -LiteralPath $PidFile -Force
Write-Host "PlantApp szerver leallitva (127.0.0.1:$Port)."
