[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^[0-9a-fA-F]{40}$')]
    [string]$Release,
    [ValidateRange(1024, 65535)][int]$JudgePort = 5380,
    [ValidateRange(1024, 65535)][int]$CarbonPort = 5381,
    [ValidateRange(1024, 65535)][int]$SilicoPort = 5382,
    [switch]$Public,
    [switch]$PublicLinks
)

$ErrorActionPreference = 'Stop'
$publicBases = @{
    judge = 'https://ats-backup.vad37.com'
    carbon = 'https://ats-carbon-backup.vad37.com'
    silico = 'https://ats-silico-backup.vad37.com'
}
$bases = @{
    judge = "http://localhost:$JudgePort"
    carbon = "http://localhost:$CarbonPort"
    silico = "http://localhost:$SilicoPort"
}
if ($Public) { $bases = $publicBases }
$linkBases = $bases
if ($PublicLinks) { $linkBases = $publicBases }

function Get-BackupPage($url, $cookie = '') {
    $headers = @{ 'Cache-Control' = 'no-cache' }
    if ($cookie) { $headers.Cookie = $cookie }
    Invoke-WebRequest -UseBasicParsing -Uri $url -Headers $headers -TimeoutSec 15
}

foreach ($site in 'judge', 'carbon', 'silico') {
    $served = (Get-BackupPage "$($bases[$site])/deploy-version").Content.Trim()
    if ($served -ne $Release) { throw "$site web revision was $served, expected $Release." }
}
$judge = (Get-BackupPage "$($bases.judge)/").Content
$agentGuide = (Get-BackupPage "$($bases.judge)/llms.txt").Content
$judgeLinks = @([regex]::Matches($judge, 'href="([^"]+)"') | ForEach-Object {
    [System.Net.WebUtility]::HtmlDecode($_.Groups[1].Value)
})
$guideLinks = @([regex]::Matches($agentGuide, '\]\(([^)\s]+)\)') | ForEach-Object {
    $_.Groups[1].Value
})
$expectedJudge = @('/llms.txt', '/deploy-version')
$expectedGuide = @()
foreach ($tenant in 'carbon', 'silico') {
    $origin = $bases[$tenant]
    $export = "$origin/api/telemetry/export?what=all&format=json"
    $expectedJudge += @("$origin/", $export)
    $expectedGuide += @("$origin/", $export, "$origin/api/telemetry/registry")
}
if ((Compare-Object -ReferenceObject $expectedJudge -DifferenceObject $judgeLinks) -or
    (Compare-Object -ReferenceObject $expectedGuide -DifferenceObject $guideLinks)) {
    throw "Judge or endpoint guide links did not match the origins served at $($bases.judge)."
}
foreach ($tenant in 'carbon', 'silico') {
    $base = $bases[$tenant]
    $peer = if ($tenant -eq 'carbon') { 'silico' } else { 'carbon' }
    $health = (Get-BackupPage "$base/api/health").Content | ConvertFrom-Json
    if (-not $health.ok -or $health.commit -ne $Release -or $health.ai_mode -ne 'mock') {
        throw "$tenant API health did not confirm revision $Release and mock AI."
    }
    $config = (Get-BackupPage "$base/api/tenant").Content | ConvertFrom-Json
    if ($config.ui.sibling.url -ne $linkBases[$peer]) { throw "$tenant sibling is routed incorrectly." }
    $app = (Get-BackupPage "$base/").Content
    if ($app -notmatch 'id="root"') { throw "$tenant SPA did not load." }

    $session = Invoke-WebRequest -UseBasicParsing -Uri "$base/api/session" -Method Post `
        -TimeoutSec 15 -ContentType 'application/json' -Body '{"role":"fde"}'
    $cookie = ((@($session.Headers['Set-Cookie'])[0]) -split ';', 2)[0]
    if ($cookie -notmatch '^ats_role=fde\.[0-9a-f]+$') { throw "$tenant did not issue a signed FDE session." }
    $jobs = (Get-BackupPage "$base/api/jobs" $cookie).Content | ConvertFrom-Json
    $job = $jobs | Where-Object { $_.cv_count -gt 0 } | Select-Object -First 1
    if (-not $job) { throw "$tenant has no seeded jobs with ranked candidates." }
    $ranked = (Get-BackupPage "$base/api/jobs/$($job.id)/ranked" $cookie).Content | ConvertFrom-Json
    if (-not $ranked.rows) { throw "$tenant returned an empty ranked list." }

    # Exports are cacheable. Vary the request so the public drill checks the origin.
    $probe = [guid]::NewGuid().ToString('N')
    $bundle = (Get-BackupPage "$base/api/telemetry/export?what=all&format=json&probe=$probe").Content | ConvertFrom-Json
    if ($bundle.meta.tenant -ne $tenant -or -not $bundle.registry) { throw "$tenant telemetry is missing or misrouted." }
    Write-Host "OK $tenant $base ($($health.commit), mock AI, seeded rankings, telemetry)"
}
Write-Host "OK judge $($bases.judge) ($Release, tenant demo and telemetry links)"
