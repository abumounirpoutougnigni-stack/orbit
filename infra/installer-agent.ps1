#Requires -RunAsAdministrator
param(
    [string]$ServeurUrl = "",
    [string]$Jeton = "",
    [string]$DossierSurveille = "C:\labo\comptabilite_test"
)

$ErrorActionPreference = "Stop"
$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Racine

Write-Host "=== Installation automatisee Orbit Agent ===" -ForegroundColor Cyan

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.12+ introuvable dans le PATH."
}
if (-not (Test-Path "agent\ca.pem")) {
    throw "Fichier agent\ca.pem introuvable. Copiez-le depuis le PC serveur avant de lancer l'installation."
}

if (-not $ServeurUrl) { $ServeurUrl = Read-Host "URL HTTPS du serveur Orbit (ex: https://192.168.1.216:8000)" }
$ServeurUrl = $ServeurUrl.TrimEnd("/")

Write-Host "[1/5] Activation de l'audit Windows (connexions)..."
auditpol /set /subcategory:"{0CCE9215-69AE-11D9-BED3-505054503030}" /success:enable /failure:enable | Out-Null

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[2/5] Creation de l'environnement virtuel leger..."
    python -m venv .venv
}

$Py = Join-Path $Racine ".venv\Scripts\python.exe"
$PyW = Join-Path $Racine ".venv\Scripts\pythonw.exe"

Write-Host "[3/5] Installation des dependances agent..."
& $Py -m pip install --upgrade pip -q
& $Py -m pip install -r requirements-agent.txt -q

@"
SERVEUR_URL=${ServeurUrl}
INTERVALLE_SECONDES=5
DOSSIER_SURVEILLE=${DossierSurveille}
"@ | Set-Content -Path ".env" -Encoding utf8

if (-not (Test-Path "agent\secret.json")) {
    if (-not $Jeton) { $Jeton = Read-Host "Jeton d'enrolement a usage unique" }
    Write-Host "[4/5] Enrolement du poste..."
    & $Py "agent\agent.py" --enroler $Jeton
} else {
    Write-Host "[4/5] Poste deja enrole (agent\secret.json present)."
}

Write-Host "[5/5] Enregistrement de la tache planifiee Orbit-Agent..."
$Action = New-ScheduledTaskAction -Execute $PyW -Argument "agent\agent.py" -WorkingDirectory $Racine
$Trigger = New-ScheduledTaskTrigger -AtStartup
$Principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName "Orbit-Agent" -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null
Start-ScheduledTask -TaskName "Orbit-Agent"

Write-Host "`nOrbit Agent installe et demarre en arriere-plan (SYSTEM) !" -ForegroundColor Green
