# Run once per minute under the Docker Desktop user's account using pwsh -NoProfile -File.
# Steady-state app updates only. Bootstrap the PC stack separately. Database migrations
# must be backward compatible. Database contents and credentials are never rolled back.
[CmdletBinding()]
param([string]$Repo = 'D:\projects\ats-split-hosts')
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$settings = Join-Path $env:LOCALAPPDATA 'PragmatiATS'
$envFile = Join-Path $settings 'primary.env'
$compose = @('compose','-p','ats-pc','--env-file',$envFile,'-f','deploy/compose.node.yml',
    '-f','deploy/compose.telemetry.yml','-f','deploy/compose.pc.yml')
$apps = @('api-carbon','api-silico','mcp','proxy')
$env:GIT_TERMINAL_PROMPT = '0'
$env:COMPOSE_PROFILES = ''
$env:COMPOSE_REMOVE_ORPHANS = '0'
function Invoke-Checked([string]$Tool, [string[]]$Parameters) {
    $output = & $Tool @Parameters 2>$null
    if ($LASTEXITCODE -ne 0) { throw "$Tool $($Parameters[0]) failed" }
    return $output
}
function Assert-Clean([string]$Expected) {
    if ((Invoke-Checked git @('status','--porcelain','--untracked-files=all')) -or
        (Invoke-Checked git @('rev-parse','HEAD')) -ne $Expected) { throw 'Checkout dirty or changed' }
}
function Assert-Connector {
    $state = Invoke-Checked docker @('inspect','--format','{{.State.Running}} {{with index .NetworkSettings.Networks "ats-pc_edge"}}attached{{end}}','ats-backup-cloudflared-1')
    if ($state -ne 'true attached') { throw 'Existing tunnel is not attached to ats-pc_edge' }
}
function Get-Origin([string]$Site,[string]$Path) {
    Invoke-Checked curl.exe @('-fsS','--noproxy','*','--max-time','4','-H',"Host: $Site.vad37.com","http://127.0.0.1:5390$Path")
}
function Assert-Ready([string]$Revision,[int]$Tries) {
    for ($i=0; $i -lt $Tries; $i++) {
        try {
            Assert-Connector
            foreach ($site in 'ats','ats-carbon','ats-silico') {
                if ((Get-Origin $site '/deploy-version') -ne $Revision) { throw 'Wrong web release' }
                if ($site -ne 'ats') {
                    $health = Get-Origin $site '/api/health' | ConvertFrom-Json
                    if (!$health.ok -or $health.commit -ne $Revision -or !$health.ai_on -or $health.ai_mode -ne 'anthropic' -or $health.degraded) { throw 'API not ready' }
                }
            }
            if ((Get-Origin 'ats' '/telemetry/api/health' | ConvertFrom-Json).database -ne 'ok') { throw 'Dashboard not ready' }
            if ((Invoke-Checked docker @('inspect','--format','{{.State.Health.Status}}','ats-pc-mcp-1')) -ne 'healthy') { throw 'MCP not ready' }
            return
        } catch { if ($i+1 -eq $Tries) { throw 'Origin health check failed' }; Start-Sleep -Seconds 4 }
    }
}
function Start-Apps {
    Invoke-Checked docker ($compose + @('up','-d','--no-build','--no-deps','--pull','never') + $apps) | Out-Null
}
function Update-Primary {
    $old = Invoke-Checked git @('rev-parse','HEAD')
    Assert-Clean $old
    $branch = Invoke-Checked git @('branch','--show-current')
    Invoke-Checked git @('fetch','--no-tags','https://github.com/VAD37/pragmati-ats.git','refs/heads/live:refs/remotes/origin/live') | Out-Null
    $next = Invoke-Checked git @('rev-parse','refs/remotes/origin/live')
    if ($old -eq $next) { Assert-Ready $old 1; return }
    Invoke-Checked git @('merge-base','--is-ancestor',$old,$next) | Out-Null
    Assert-Ready $old 2
    $images = @{}
    foreach ($app in $apps) {
        $tag = "ats-pc-${app}:rollback"
        $image = Invoke-Checked docker @('inspect','--format','{{.Image}}',"ats-pc-$app-1")
        Invoke-Checked docker @('image','tag',$image,$tag) | Out-Null
        $images[$app] = $tag
    }
    Assert-Clean $old
    Invoke-Checked git @('switch','--detach',$next) | Out-Null
    $started = $false
    try {
        $env:GIT_COMMIT = $next
        Invoke-Checked docker ($compose + @('config','--quiet')) | Out-Null
        Invoke-Checked docker ($compose + @('build') + $apps) | Out-Null
        Assert-Clean $next
        $started = $true
        Start-Apps
        Assert-Ready $next 36
        Assert-Clean $next
    } catch {
        $reason = $_.Exception.Message
        Assert-Clean $next
        if ($branch) { Invoke-Checked git @('switch',$branch) | Out-Null }
        else { Invoke-Checked git @('switch','--detach',$old) | Out-Null }
        Assert-Clean $old
        $env:GIT_COMMIT = $old
        foreach ($app in $apps) {
            Invoke-Checked docker @('image','tag',$images[$app],"ats-pc-${app}:latest") | Out-Null
        }
        if ($started) { Start-Apps }
        Assert-Ready $old 36
        throw "Update failed ($reason). Restored $old"
    }
    if ($branch) {
        Invoke-Checked git @('switch',$branch) | Out-Null
        Assert-Clean $old
        Invoke-Checked git @('merge','--ff-only',$next) | Out-Null
    }
    # Persist the release revision for subsequent manual Compose operations.
    $updated = (Get-Content -LiteralPath $envFile) -replace '^GIT_COMMIT=.*$', "GIT_COMMIT=$next"
    [IO.File]::WriteAllLines("$envFile.next", [string[]]$updated)
    [IO.File]::Move("$envFile.next", $envFile, $true)
    Write-Output "PC verified $next"
}
if (!(Test-Path -LiteralPath $envFile -PathType Leaf)) { throw 'Missing primary.env' }
$lock = [IO.File]::Open((Join-Path $settings 'deploy-pc.lock'),'OpenOrCreate','ReadWrite','None')
try {
    Push-Location -LiteralPath $Repo
    try { Update-Primary; "OK $(Get-Date -Format o) $(git rev-parse HEAD)" | Set-Content (Join-Path $settings 'deploy-pc.status') } catch { "Failed $(Get-Date -Format o) $($_.Exception.Message)" | Set-Content (Join-Path $settings 'deploy-pc.status'); throw } finally { Pop-Location }
} finally { $lock.Dispose() }
