$regles = Get-NetFirewallRule -DisplayName "Orbit-bloc-*" -ErrorAction SilentlyContinue
if (-not $regles) {
    Write-Host "Aucune regle Orbit a supprimer."
    exit 0
}
$regles | ForEach-Object { Write-Host ("Suppression : " + $_.DisplayName) }
$regles | Remove-NetFirewallRule
Write-Host "Termine."
