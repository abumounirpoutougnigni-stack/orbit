#Requires -RunAsAdministrator
param(
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Racine

Write-Host "=== Installation automatisee Orbit Serveur ===" -ForegroundColor Cyan

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.12+ introuvable dans le PATH."
}
if (-not (Get-Command mkcert -ErrorAction SilentlyContinue)) {
    throw "mkcert introuvable. Installez-le avec : winget install FiloSottile.mkcert"
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[1/6] Creation de l'environnement virtuel..."
    python -m venv .venv
}

$Py = Join-Path $Racine ".venv\Scripts\python.exe"
$Uvicorn = Join-Path $Racine ".venv\Scripts\uvicorn.exe"

Write-Host "[2/6] Installation des dependances serveur..."
& $Py -m pip install --upgrade pip -q
& $Py -m pip install -r requirements.txt -q

$IpLocale = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {
    $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" -and $_.InterfaceAlias -notmatch "VMware|NordLynx|OpenVPN|Bluetooth"
} | Select-Object -First 1).IPAddress
if (-not $IpLocale) { $IpLocale = "127.0.0.1" }
$Passerelle = (Get-NetRoute -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue | Select-Object -First 1).NextHop

if (-not (Test-Path ".env")) {
    Write-Host "[3/6] Generation du fichier .env..."
    $MdpDb = Read-Host "Mot de passe PostgreSQL de l'utilisateur orbit"
    $CleFernet = & $Py -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    $CleAgents = & $Py -c "import secrets; print(secrets.token_hex(32))"
    $TgToken = Read-Host "Jeton Telegram Bot (laisser vide si non configure)"
    $TgChat = Read-Host "ID Telegram (laisser vide si non configure)"
    @"
DATABASE_URL=postgresql+psycopg://orbit:${MdpDb}@127.0.0.1:5432/orbit_dev
SERVEUR_URL=https://${IpLocale}:${Port}
INTERVALLE_SECONDES=5
CLE_FERNET=${CleFernet}
CLE_AGENTS=${CleAgents}
TELEGRAM_BOT_TOKEN=${TgToken}
TELEGRAM_CHAT_IDS=${TgChat}
"@ | Set-Content -Path ".env" -Encoding utf8
} else {
    Write-Host "[3/6] Fichier .env deja present (conserve)."
}

Write-Host "[4/6] Certificat HTTPS (mkcert) et pare-feu..."
mkcert -install
New-Item -ItemType Directory -Force "serveur\certs" | Out-Null
mkcert -cert-file "serveur\certs\serveur.pem" -key-file "serveur\certs\serveur-key.pem" localhost 127.0.0.1 ::1 $IpLocale
Copy-Item "$(mkcert -CAROOT)\rootCA.pem" "agent\ca.pem" -Force

Remove-NetFirewallRule -DisplayName "Orbit-Serveur-$Port" -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName "Orbit-Serveur-$Port" -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow | Out-Null

Write-Host "[5/6] Protection des adresses critiques et creation compte..."
if ($IpLocale -ne "127.0.0.1") { & $Py -m serveur.proteger $IpLocale "serveur" 2>$null }
if ($Passerelle) { & $Py -m serveur.proteger $Passerelle "passerelle" 2>$null }

$CreerCompte = Read-Host "Creer un compte administrateur maintenant ? (o/n)"
if ($CreerCompte -eq "o") {
    $NomUser = Read-Host "Nom d'utilisateur (ex: gerant)"
    & $Py -m serveur.creer_utilisateur --nom $NomUser --role technicien
}

Write-Host "[6/6] Enregistrement de la tache planifiee Orbit-Serveur..."
$ArgsUvicorn = "serveur.app.main:app --host 0.0.0.0 --port $Port --ssl-keyfile serveur\certs\serveur-key.pem --ssl-certfile serveur\certs\serveur.pem"
$Action = New-ScheduledTaskAction -Execute $Uvicorn -Argument $ArgsUvicorn -WorkingDirectory $Racine
$Trigger = New-ScheduledTaskTrigger -AtStartup
$Principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName "Orbit-Serveur" -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null
Start-ScheduledTask -TaskName "Orbit-Serveur"

Write-Host "`nOrbit Serveur installe et demarre !" -ForegroundColor Green
Write-Host "Dashboard : https://localhost:${Port}/alertes.html (ou https://${IpLocale}:${Port})"
Write-Host "Pour deployer un poste PME, copiez agent\ca.pem sur le poste et lancez infra\installer-agent.ps1."
