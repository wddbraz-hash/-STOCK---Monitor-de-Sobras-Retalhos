$ErrorActionPreference = "Stop"
$BaseDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ScriptPath = Join-Path $BaseDir "Start-Dashboard.ps1"

$lines = Get-Content $ScriptPath -Encoding UTF8
$cutIndex = ($lines | Select-String -Pattern '^\$listener\s*=').LineNumber - 1
$cleanCode = ($lines[0..($cutIndex - 1)]) -join "`r`n"

$tempFile = Join-Path $BaseDir "_temp_export.ps1"
[System.IO.File]::WriteAllText($tempFile, $cleanCode, [System.Text.Encoding]::UTF8)

try {
    & $tempFile
} finally {
    if (Test-Path $tempFile) { Remove-Item $tempFile -Force }
}
