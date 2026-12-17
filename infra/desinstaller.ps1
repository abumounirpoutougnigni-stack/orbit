#Requires -RunAsAdministrator
Write-Host "=== Arret et suppression des taches Orbit ===" -ForegroundColor Yellow

foreach ($tache in @("Orbit-Serveur", "Orbit-Agent")) {
    if (Get-ScheduledTask -TaskName $tache -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $tache -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $tache -Confirm:$false
        Write-Host "Tache supprimee : $tache"
    }
}

Get-NetFirewallRule -DisplayName "Orbit-Serveur-*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
Write-Host "Termine."
