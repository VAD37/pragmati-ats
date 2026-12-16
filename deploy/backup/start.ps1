# Start from Windows PowerShell or pwsh with Docker Desktop running Linux containers.
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^[0-9a-fA-F]{40}$')]
    [string]$Release,
    [ValidateRange(1024, 65535)][int]$JudgePort = 5380,
    [ValidateRange(1024, 65535)][int]$CarbonPort = 5381,
    [ValidateRange(1024, 65535)][int]$SilicoPort = 5382,
    [switch]$Public
)

$ErrorActionPreference = 'Stop'
if (($JudgePort, $CarbonPort, $SilicoPort | Sort-Object -Unique).Count -ne 3) {
    throw 'Use three distinct localhost ports.'
}

function New-BackupSecret {
    $bytes = New-Object byte[] 32
    $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $random.GetBytes($bytes)
        [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
    } finally {
        $random.Dispose()
    }
}

$stateDir = Join-Path $env:LOCALAPPDATA 'PragmatiATS\backup'
$envFile = Join-Path $stateDir 'runtime.env'
if (-not (Test-Path -LiteralPath $envFile)) {
    New-Item -Path $stateDir -ItemType Directory -Force | Out-Null
    $newEnv = Join-Path $stateDir ('runtime.' + [guid]::NewGuid() + '.tmp')
    try {
        $secretLines = foreach ($name in 'DB_CARBON', 'DB_SILICO', 'APP_CARBON', 'APP_SILICO') {
            "ATS_BACKUP_$name=$(New-BackupSecret)"
        }
        [System.IO.File]::WriteAllLines($newEnv, [string[]]$secretLines, [System.Text.Encoding]::ASCII)
        [System.IO.File]::Move($newEnv, $envFile)
    } finally {
        if (Test-Path -LiteralPath $newEnv) { Remove-Item -LiteralPath $newEnv }
    }
}

$composePath = Join-Path $PSScriptRoot 'compose.yml'
$composeArgs = @('compose', '-p', 'ats-backup', '-f', $composePath, '--env-file', $envFile)
function Invoke-BackupCompose {
    & docker @composeArgs @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose exited with code $LASTEXITCODE." }
}

$overrides = @{
    ATS_BACKUP_RELEASE = $Release.ToLowerInvariant()
    ATS_BACKUP_JUDGE_PORT = $JudgePort
    ATS_BACKUP_CARBON_PORT = $CarbonPort
    ATS_BACKUP_SILICO_PORT = $SilicoPort
    ATS_BACKUP_JUDGE_URL = "http://localhost:$JudgePort"
    ATS_BACKUP_CARBON_URL = "http://localhost:$CarbonPort"
    ATS_BACKUP_SILICO_URL = "http://localhost:$SilicoPort"
}
if ($Public) {
    $overrides.ATS_BACKUP_JUDGE_URL = 'https://ats-backup.vad37.com'
    $overrides.ATS_BACKUP_CARBON_URL = 'https://ats-carbon-backup.vad37.com'
    $overrides.ATS_BACKUP_SILICO_URL = 'https://ats-silico-backup.vad37.com'
}

$previous = @{}
foreach ($name in $overrides.Keys) {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name)
    [Environment]::SetEnvironmentVariable($name, [string]$overrides[$name])
}
$tokenName = 'ATS_BACKUP_TUNNEL_TOKEN'
$previous[$tokenName] = [Environment]::GetEnvironmentVariable($tokenName)

try {
    if ($Public -and -not $env:ATS_BACKUP_TUNNEL_TOKEN) {
        $token = Read-Host 'Token for the dedicated Windows backup tunnel' -AsSecureString
        if (-not $token.Length) { throw 'The public connector requires a tunnel token.' }
        $tokenPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($token)
        try {
            $env:ATS_BACKUP_TUNNEL_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($tokenPointer)
        } finally {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($tokenPointer)
            $token.Dispose()
        }
    }

    Invoke-BackupCompose config --quiet
    if (-not $Public) {
        $online = Invoke-BackupCompose --profile public ps --status running --services cloudflared
        if ($online -contains 'cloudflared') { throw 'The public connector is running. Use -Public to retain its HTTPS links.' }
    }
    Invoke-BackupCompose up --detach --build --wait --wait-timeout 240 proxy
    $countJobs = "import os, psycopg; conn = psycopg.connect(os.environ['DATABASE_URL']); print(conn.execute('SELECT count(*) FROM jobs').fetchone()[0])"
    foreach ($tenant in 'carbon', 'silico') {
        $jobCount = Invoke-BackupCompose exec -T "api-$tenant" python -c $countJobs
        if ($jobCount -notmatch '^\d+$') { throw "Could not determine the $tenant backup seed status." }
        if ([int]$jobCount -eq 0) {
            Write-Host "Seeding $tenant backup data."
            Invoke-BackupCompose exec -T "api-$tenant" python -m ats_core.reset
        }
    }
    & (Join-Path $PSScriptRoot 'verify.ps1') -Release $Release -JudgePort $JudgePort `
        -CarbonPort $CarbonPort -SilicoPort $SilicoPort -PublicLinks:$Public
    if ($Public) {
        Invoke-BackupCompose --profile public up --detach --no-deps cloudflared
        Write-Host 'Windows connector started. Verify the public hosts after DNS and ingress are ready.'
    }
} finally {
    foreach ($name in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previous[$name])
    }
}
