param(
    [long]$DernierId = 0,
    [int]$DepuisMinutes = 0
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$ids = "(EventID=4625 or EventID=4624 or EventID=4720 or EventID=4732 or EventID=1102)"
if ($DernierId -gt 0) {
    $filtre = "*[System[$ids and (EventRecordID>$DernierId)]]"
} else {
    $ms = $DepuisMinutes * 60000
    $filtre = "*[System[$ids and TimeCreated[timediff(@SystemTime) <= $ms]]]"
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
    $compte = $c['TargetUserName']
    $logonType = $c['LogonType']
    if ($e.Id -eq 4624) {
        if ($logonType -notin @('2', '3', '10', '11')) { continue }
        if (-not $compte -or $compte.EndsWith('$') -or $compte -in @('SYSTEM', 'ANONYMOUS LOGON', 'LOCAL SERVICE', 'NETWORK SERVICE')) { continue }
    }
    [pscustomobject]@{
        record_id      = [long]$e.RecordId
        horodatage     = $e.TimeCreated.ToUniversalTime().ToString("o")
        code           = [string]$e.Id
        machine        = $env:COMPUTERNAME
        compte         = $compte
        acteur         = $c['SubjectUserName']
        membre         = $c['MemberName']
        type_connexion = $logonType
        ip_source      = $c['IpAddress']
        port           = $c['IpPort']
        station        = $c['WorkstationName']
        statut         = $c['Status']
        sous_statut    = $c['SubStatus']
        processus      = $c['ProcessName']
    }
}

ConvertTo-Json -InputObject @($liste) -Depth 3 -Compress
