# Start the API and the web app on this machine, each in its own window.
#   .\scripts\dev.ps1        then open http://localhost:5173/build
#
# SITING_LOCAL_ADMIN=1 turns on the Build screen's buttons (start, continue,
# approve). It is never set on the deployed service.
$repo = Split-Path -Parent $PSScriptRoot
Start-Process powershell -WorkingDirectory $repo -ArgumentList "-NoExit", "-Command",
    "`$env:SITING_LOCAL_ADMIN='1'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8080"
Start-Process powershell -WorkingDirectory "$repo\web" -ArgumentList "-NoExit", "-Command", "npm run dev"
Write-Host "API on http://localhost:8080 and the web app on http://localhost:5173/build"
