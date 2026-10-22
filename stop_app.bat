@echo off
setlocal
set "L2_PROJECT_FOLDER=%~dp0"
set "L2_STOP_CHECK="
if /I "%~1"=="--check" set "L2_STOP_CHECK=1"

powershell.exe -NoProfile -Command "$ErrorActionPreference = 'Stop'; try { $project = $env:L2_PROJECT_FOLDER; $python = Join-Path $project '.venv\Scripts\python.exe'; $entry = Join-Path $project 'app.py'; $listeners = @(Get-NetTCPConnection -LocalPort 5000 -State Listen -ErrorAction SilentlyContinue); if ($listeners.Count -eq 0) { Write-Host 'The app is already stopped.'; exit 0 }; foreach ($serverId in ($listeners.OwningProcess | Select-Object -Unique)) { $server = Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $serverId); $command = $server.CommandLine; if (-not $command -or -not $command.Contains($python) -or -not ($command.Contains($entry) -or $command -match '(^|[\s\x22])app\.py([\s\x22]|$)')) { throw 'Port 5000 belongs to another application. It has been left running.' }; if ($env:L2_STOP_CHECK -eq '1') { Write-Host ('Found this project server (process ' + $serverId + '). Check only; nothing stopped.') } else { Stop-Process -Id $serverId; Write-Host 'L2 Event Validator stopped.' } } } catch { Write-Host ('Could not stop the app: ' + $_.Exception.Message); exit 1 }"

set "stop_result=%ERRORLEVEL%"
if /I "%~1"=="--check" exit /b %stop_result%
pause
exit /b %stop_result%
