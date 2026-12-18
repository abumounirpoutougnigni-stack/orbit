$ErrorActionPreference = "Stop"
$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Cible = Join-Path $Racine "dist\orbit-agent"

if (Test-Path $Cible) {
    Remove-Item $Cible -Recurse -Force
}

New-Item -ItemType Directory -Force (Join-Path $Cible "agent"), (Join-Path $Cible "commun"), (Join-Path $Cible "infra") | Out-Null

foreach ($f in @("agent\agent.py", "agent\collecte.ps1", "agent\fichiers.py", "agent\parefeu.py", "agent\tampon.py")) {
    Copy-Item (Join-Path $Racine $f) (Join-Path $Cible $f)
}
if (Test-Path (Join-Path $Racine "agent\ca.pem")) {
    Copy-Item (Join-Path $Racine "agent\ca.pem") (Join-Path $Cible "agent\ca.pem")
} else {
    Write-Warning "agent\ca.pem absent : pensez a le copier depuis le serveur avant d'installer sur le poste client."
}

foreach ($f in @("commun\__init__.py", "commun\signature.py", "commun\ordres.py")) {
    Copy-Item (Join-Path $Racine $f) (Join-Path $Cible $f)
}

Copy-Item (Join-Path $Racine "requirements-agent.txt") (Join-Path $Cible "requirements-agent.txt")
foreach ($f in @("infra\installer-agent.ps1", "infra\desinstaller.ps1", "infra\nettoyer-blocages.ps1")) {
    Copy-Item (Join-Path $Racine $f) (Join-Path $Cible $f)
}

Write-Host "Kit client pret dans : $Cible" -ForegroundColor Green
Write-Host "Copiez ce dossier sur une cle USB, puis sur chaque poste PME lancez :"
Write-Host '  powershell -ExecutionPolicy Bypass -File infra\installer-agent.ps1 -ServeurUrl "https://<IP_SERVEUR>:8000" -Jeton "<JETON>"'
