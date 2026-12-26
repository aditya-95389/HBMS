@echo off
title Stop Hospital Bed Management System
echo Stopping HBMS servers on ports 5000 and 3000...

powershell -NoProfile -Command "$ports = @(5000, 3000); foreach ($p in $ports) { Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.OwningProcess -gt 0 } | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue; Write-Host ('Stopped PID ' + $_ + ' on port ' + $p) } }"

echo Done.
pause
