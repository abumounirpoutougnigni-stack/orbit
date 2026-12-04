param(
    [long]$DernierId = 0,
    [int]$DepuisMinutes = 0
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if ($DernierId -gt 0) {
    $filtre = "*[System[(EventID=4625) and (EventRecordID>$DernierId)]]"
} else {
    $ms = $DepuisMinutes * 60000
    $filtre = "*[System[(EventID=4625) and TimeCreated[timediff(@SystemTime) <= $ms]]]"
}

try {
    $evenements = Get-WinEvent -LogName Security -FilterXPath $filtre -ErrorAction Stop
} catch {
    if ($_.FullyQualifiedErrorId -like "*NoMatchingEventsFound*") { exit 0 }
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}

$liste = foreach ($e in ($evenements | Sort-Object RecordId)) {
    $xml = [xml]$e.ToXml()
    $c = @{}
    foreach ($d in $xml.Event.EventData.Data) { $c[$d.Name] = $d.'#text' }
    [pscustomobject]@{
        record_id      = [long]$e.RecordId
        horodatage     = $e.TimeCreated.ToUniversalTime().ToString("o")
        code           = [string]$e.Id
        machine        = $env:COMPUTERNAME
        compte         = $c['TargetUserName']
        type_connexion = $c['LogonType']
        ip_source      = $c['IpAddress']
        port           = $c['IpPort']
        station        = $c['WorkstationName']
        statut         = $c['Status']
        sous_statut    = $c['SubStatus']
        processus      = $c['ProcessName']
    }
}

ConvertTo-Json -InputObject @($liste) -Depth 3 -Compress