# stop-dev.ps1
# Stops the local backend and frontend development processes

Write-Host "Stopping FastAPI backend on port 8080..." -ForegroundColor Yellow
# Finds the process listening on port 8080 and terminates it
Get-NetTCPConnection -LocalPort 8080 -ErrorAction SilentlyContinue | 
    Select-Object -ExpandProperty OwningProcess | 
    ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }

Write-Host "Stopping frontend Vite/npm development server..." -ForegroundColor Yellow
# Stops Node processes running the frontend
Stop-Process -Name "node" -Force -ErrorAction SilentlyContinue

Write-Host "Development environment stopped successfully!" -ForegroundColor Green
