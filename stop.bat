@echo off
title Stop Hospital Bed Management System
echo Stopping HBMS servers on ports 5000 and 3000...

powershell -NoProfile -Command "$ports = @(5000, 3000); foreach ($p in $ports) { Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue; Write-Host ('Stopped PID ' + $_.OwningProcess + ' on port ' + $p) } }"

echo Done.
pause
