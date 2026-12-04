param(
    [int]$Tentatives = 5,
    [string]$Partage = "\\localhost\comptabilite",
    [string]$Compte = "labo_test"
)

Write-Host "Debut simulation ($Tentatives tentatives) - UTC :" (Get-Date).ToUniversalTime().ToString("o")

for ($i = 1; $i -le $Tentatives; $i++) {
    $mdp = "MauvaisMdpTest_$i"
    Write-Host "Tentative $i/$Tentatives..."
    net use $Partage /user:$Compte $mdp 2>&1 | Out-Null
}

Write-Host "Fin simulation - UTC :" (Get-Date).ToUniversalTime().ToString("o")
Write-Host "Verifiez maintenant le delai sur http://127.0.0.1:8000/"
