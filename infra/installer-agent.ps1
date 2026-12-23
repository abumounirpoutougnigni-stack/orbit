#Requires -RunAsAdministrator
param(
    [string]$ServeurUrl = "",
    [string]$Jeton = "",
    [string]$DossierSurveille = "C:\labo\comptabilite_test",
    [string]$DossierCible = "C:\Program Files\Orbit",
    [switch]$Ici
)

$ErrorActionPreference = "Stop"
$Source = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

Write-Host "=== Installation automatisee Orbit Agent ===" -ForegroundColor Cyan

# 1. Arreter un eventuel Orbit-Agent en cours et copier vers C:\Program Files\Orbit
if (-not $Ici -and ($Source.TrimEnd("\") -ne $DossierCible.TrimEnd("\"))) {
    Write-Host "[1/6] Arret de l'ancien agent et copie des fichiers vers $DossierCible ..."
    Stop-ScheduledTask -TaskName "Orbit-Agent" -ErrorAction SilentlyContinue
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($DossierCible, [System.StringComparison]::OrdinalIgnoreCase) } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 1
    New-Item -ItemType Directory -Force $DossierCible | Out-Null
    Copy-Item -Path (Join-Path $Source "*") -Destination $DossierCible -Recurse -Force
    $Racine = $DossierCible
} else {
    Write-Host "[1/6] Utilisation du dossier courant : $Source"
    $Racine = $Source
}
Set-Location $Racine

# 2. Exclusion Windows Defender + synchronisation horloge
Write-Host "[2/6] Configuration Defender et horloge Windows..."
try {
    Add-MpPreference -ExclusionPath $Racine -ErrorAction Stop
} catch {
    Write-Warning "Exclusion Defender ignoree ($($_.Exception.Message))"
}
try {
    Start-Service w32time -ErrorAction SilentlyContinue
    w32tm /resync /force | Out-Null
} catch {
    Write-Warning "Synchronisation horloge ignoree."
}

# 3. Audit Windows 4625 (GUID universel independant de la langue)
Write-Host "[3/6] Activation de l'audit des connexions Windows (4625)..."
auditpol /set /subcategory:"{0CCE9215-69AE-11D9-BED3-505054503030}" /success:enable /failure:enable | Out-Null

# 4. Charger .env si pre-rempli par le portail SaaS
$FichierEnv = Join-Path $Racine ".env"
if (-not $ServeurUrl -and (Test-Path $FichierEnv)) {
    $LigneUrl = Get-Content $FichierEnv | Where-Object { $_ -match "^SERVEUR_URL=(.+)$" } | Select-Object -First 1
    if ($LigneUrl -match "^SERVEUR_URL=(.+)$") {
        $ServeurUrl = $Matches[1].Trim()
    }
}
if (-not $ServeurUrl) {
    $ServeurUrl = Read-Host "URL HTTPS du serveur Orbit (ex: https://api.orbit.cm ou https://192.168.1.216:8000)"
}
$ServeurUrl = $ServeurUrl.TrimEnd("/")

if (-not (Test-Path $FichierEnv)) {
@"
SERVEUR_URL=${ServeurUrl}
INTERVALLE_SECONDES=5
DOSSIER_SURVEILLE=${DossierSurveille}
"@ | Set-Content -Path $FichierEnv -Encoding utf8
}

# 5. Choisir Python Embeddable (0 FCFA, signe PSF) ou Python systeme + .venv
$PyEmbed = Join-Path $Racine "python\python.exe"
$PyWEmbed = Join-Path $Racine "python\pythonw.exe"
if (Test-Path $PyEmbed) {
    Write-Host "[4/6] Python Embeddable detecte (aucune installation Python requise)."
    $Py = $PyEmbed
    $PyW = if (Test-Path $PyWEmbed) { $PyWEmbed } else { $PyEmbed }
} else {
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
        throw "Python 3.12+ introuvable et aucun dossier python\ embeddable present."
    }
    if (-not (Test-Path ".venv\Scripts\python.exe")) {
        Write-Host "[4/6] Creation de l'environnement virtuel leger..."
        python -m venv .venv
    }
    $Py = Join-Path $Racine ".venv\Scripts\python.exe"
    $PyW = Join-Path $Racine ".venv\Scripts\pythonw.exe"
    & $Py -m pip install --upgrade pip -q
    & $Py -m pip install -r requirements-agent.txt -q
}

# 6. Enrolement automatique (jeton_installation.txt ou parametre -Jeton)
Write-Host "[5/6] Serveur cible : $ServeurUrl"
$FichierJeton = Join-Path $Racine "jeton_installation.txt"
if (-not (Test-Path "agent\secret.json")) {
    if (Test-Path $FichierJeton) {
        Write-Host "[5/6] Auto-enrolement via jeton_installation.txt..."
        & $Py "agent\agent.py" --enroler-fichier $FichierJeton
    } else {
        if (-not $Jeton) { $Jeton = Read-Host "Jeton d'enrolement" }
        Write-Host "[5/6] Enrolement du poste..."
        & $Py "agent\agent.py" --enroler $Jeton
    }
    if ($LASTEXITCODE -ne 0) {
        throw "L'enrolement a echoue (verifiez que SERVEUR_URL=$ServeurUrl est joignable)."
    }
} else {
    Write-Host "[5/6] Poste deja enrole (agent\secret.json present)."
    if (Test-Path $FichierJeton) { Remove-Item $FichierJeton -Force }
}

Write-Host "[6/6] Enregistrement de la tache planifiee Orbit-Agent (SYSTEM)..."
$Action = New-ScheduledTaskAction -Execute $PyW -Argument "agent\agent.py" -WorkingDirectory $Racine
$Trigger = New-ScheduledTaskTrigger -AtStartup
$Principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName "Orbit-Agent" -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null
Start-ScheduledTask -TaskName "Orbit-Agent"

Write-Host "`nOrbit Agent installe et demarre en arriere-plan (SYSTEM) !" -ForegroundColor Green
