@echo off
setlocal
set "DIR=%~dp0"
set "URL=http://localhost:8765/"

powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $r = Invoke-WebRequest -Uri '%URL%api/health' -TimeoutSec 2 -UseBasicParsing; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
if %errorlevel% neq 0 (
    echo Iniciando servidor do Painel ARDIS Stock...
    start "ARDIS Stock Dashboard" /min powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%DIR%Start-Dashboard.ps1" -Port 8765
    powershell -NoProfile -ExecutionPolicy Bypass -Command "for ($i=0; $i -lt 20; $i++) { try { $r = Invoke-WebRequest -Uri '%URL%api/health' -TimeoutSec 1 -UseBasicParsing; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Milliseconds 300 }"
)

start "" "%URL%"
