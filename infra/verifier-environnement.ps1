Write-Host "=== Environnement Orbit ==="
$os = Get-CimInstance Win32_OperatingSystem
Write-Host ("Windows : " + $os.Caption + " " + $os.Version)
Write-Host ("Langue : " + (Get-WinSystemLocale).Name)
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Write-Host ("Administrateur : " + $admin)
Write-Host ("Python : " + (python --version 2>&1))
Write-Host ("Environnement virtuel actif : " + [bool]$env:VIRTUAL_ENV)
Write-Host "Paquets cles :"
python -m pip list 2>$null | Select-String -Pattern "^(fastapi|uvicorn|sqlalchemy|psycopg|pydantic|httpx|python-dotenv|PyYAML|pytest)\s"
Write-Host ("Commit Git : " + (git rev-parse --short HEAD))
Write-Host ("Fichiers modifies localement : " + @(git status --porcelain).Count)
Write-Host ("Fichier .env present : " + (Test-Path .env))
Write-Host ("Audit des connexions : " + ((auditpol /get /subcategory:"{0CCE9215-69AE-11D9-BED3-505054503030}") -join " "))