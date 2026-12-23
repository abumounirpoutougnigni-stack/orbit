param(
    [switch]$AvecPythonEmbed,
    [switch]$Zip,
    [string]$PythonVersion = "3.12.8"
)

$ErrorActionPreference = "Stop"
$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Cible = Join-Path $Racine "dist\orbit-agent"
$Cache = Join-Path $Racine "dist\cache"

if (Test-Path $Cible) {
    Remove-Item $Cible -Recurse -Force
}

New-Item -ItemType Directory -Force (Join-Path $Cible "agent"), (Join-Path $Cible "commun"), (Join-Path $Cible "infra") | Out-Null

foreach ($f in @("agent\agent.py", "agent\bouclier.py", "agent\collecte.ps1", "agent\fichiers.py", "agent\parefeu.py", "agent\tampon.py", "agent\maj_client.py")) {
    Copy-Item (Join-Path $Racine $f) (Join-Path $Cible $f)
}
foreach ($opt in @("agent\ca.pem", "agent\maj_publique.pem")) {
    if (Test-Path (Join-Path $Racine $opt)) {
        Copy-Item (Join-Path $Racine $opt) (Join-Path $Cible $opt)
    }
}
if (-not (Test-Path (Join-Path $Racine "agent\ca.pem"))) {
    Write-Warning "agent\ca.pem absent : mode TLS public (Let's Encrypt) ou copiez ca.pem pour un reseau local."
}

foreach ($f in @("commun\__init__.py", "commun\signature.py", "commun\ordres.py", "commun\maj.py")) {
    Copy-Item (Join-Path $Racine $f) (Join-Path $Cible $f)
}

Copy-Item (Join-Path $Racine "requirements-agent.txt") (Join-Path $Cible "requirements-agent.txt")
Copy-Item (Join-Path $Racine "infra\installer.bat") (Join-Path $Cible "installer.bat")
foreach ($f in @("infra\installer-agent.ps1", "infra\desinstaller.ps1", "infra\nettoyer-blocages.ps1")) {
    Copy-Item (Join-Path $Racine $f) (Join-Path $Cible $f)
}

if ($AvecPythonEmbed) {
    New-Item -ItemType Directory -Force $Cache | Out-Null
    $ArchiveNom = "python-$PythonVersion-embed-amd64.zip"
    $ArchiveChemin = Join-Path $Cache $ArchiveNom
    if (-not (Test-Path $ArchiveChemin)) {
        $Url = "https://www.python.org/ftp/python/$PythonVersion/$ArchiveNom"
        Write-Host "Telechargement de Python Embeddable officiel ($Url)..." -ForegroundColor Cyan
        Invoke-WebRequest -Uri $Url -OutFile $ArchiveChemin
    }
    $DossierPy = Join-Path $Cible "python"
    Expand-Archive -Path $ArchiveChemin -DestinationPath $DossierPy -Force

    # Activer site-packages et le dossier parent (..) dans python3XX._pth
    $Pth = Get-ChildItem -Path $DossierPy -Filter "python*._pth" | Select-Object -First 1
    if ($Pth) {
        $Lignes = Get-Content $Pth.FullName | ForEach-Object { $_ -replace "^#\s*import site", "import site" }
        $Lignes = @("..") + $Lignes
        $Lignes | Set-Content -Path $Pth.FullName -Encoding ascii
    }

    $SitePackages = Join-Path $DossierPy "Lib\site-packages"
    New-Item -ItemType Directory -Force $SitePackages | Out-Null
    $PipPy = Join-Path $Racine ".venv\Scripts\python.exe"
    if (-not (Test-Path $PipPy)) { $PipPy = "python" }
    $PyMinor = ($PythonVersion.Split(".")[0..1] -join ".")
    Write-Host "Installation des dependances agent (Python $PyMinor) dans python\Lib\site-packages..." -ForegroundColor Cyan
    & $PipPy -m pip install -r (Join-Path $Racine "requirements-agent.txt") --target $SitePackages --python-version $PyMinor --platform win_amd64 --only-binary=:all: --upgrade -q
}

if ($Zip) {
    $ArchiveModele = Join-Path $Racine "dist\Orbit-Agent-modele.zip"
    if (Test-Path $ArchiveModele) { Remove-Item $ArchiveModele -Force }
    Compress-Archive -Path (Join-Path $Cible "*") -DestinationPath $ArchiveModele -Force
    Write-Host "Archive modele prete : $ArchiveModele" -ForegroundColor Green
}

Write-Host "Kit client pret dans : $Cible" -ForegroundColor Green
Write-Host "Sur un poste PME, double-cliquez sur installer.bat (ou clic droit -> Executer en tant qu'administrateur)."
