# Windows public backup

This project runs two seeded tenants, a Caddy proxy, and a judge page. It keeps its own Docker volumes and creates its own application keys and database passwords. Cached screening results are replayed. New interactive first-pass work uses mock AI and a second check needs a cached result.

## Start and check on Windows

Use Docker Desktop in Linux-container mode. From the checkout containing the release source and this directory, pass the full application revision to the PowerShell script.

```powershell
.\deploy\backup\start.ps1 -Release <full-commit-sha>
```

On first start the script writes four independent random credentials to `%LOCALAPPDATA%\PragmatiATS\backup\runtime.env`. Keep that file with this Windows installation so the existing database volumes remain usable. There is no need to copy credentials from the Pi. The script waits for both databases and APIs, seeds an empty tenant, and checks the judge page, version, ranked lists, and telemetry.

| Local URL | Service |
| --- | --- |
| `http://localhost:5380` | Backup judge page |
| `http://localhost:5381` | Carbon Bank |
| `http://localhost:5382` | Silico |

Use `-JudgePort`, `-CarbonPort`, and `-SilicoPort` to choose other loopback ports. The judge page and endpoint guide use the tenant links for the listener you open. The separate offline stack can keep its original ports `5301` and `5302`.


## Build over Windows SSH

Docker Desktop's credential helper can fail in an SSH session without an interactive Windows logon. For that session, use a fresh config for anonymous access to the public build images. This leaves the account's Docker config untouched.

```powershell
$backupDockerConfig = Join-Path $env:TEMP ('ats-backup-docker-' + [guid]::NewGuid())
New-Item -Path $backupDockerConfig -ItemType Directory | Out-Null
'{"auths":{"https://index.docker.io/v1/":{},"ghcr.io":{}}}' | Set-Content (Join-Path $backupDockerConfig 'config.json') -Encoding Ascii
$env:DOCKER_CONFIG = $backupDockerConfig
$env:DOCKER_HOST = 'npipe:////./pipe/dockerDesktopLinuxEngine'
$env:DOCKER_CONTEXT = $null
```

## Enable the public hosts

On Cloudflare, create a dedicated Windows backup tunnel. Route the following three public hostnames to `http://proxy:80` in that tunnel while preserving the incoming Host header.

| Public URL | Service |
| --- | --- |
| [ats-backup.vad37.com](https://ats-backup.vad37.com/) | Backup judge page and read-only endpoint guide |
| [ats-carbon-backup.vad37.com](https://ats-carbon-backup.vad37.com/) | Carbon Bank |
| [ats-silico-backup.vad37.com](https://ats-silico-backup.vad37.com/) | Silico |

Run the startup command with `-Public`. Enter the dedicated tunnel token at the hidden prompt, or supply it to the Windows process as `ATS_BACKUP_TUNNEL_TOKEN` through the deployment credential channel. The command sets the HTTPS origins used for reviewer links and starts the connector after the tenant smoke checks pass.

```powershell
.\deploy\backup\start.ps1 -Release <full-commit-sha> -Public
.\deploy\backup\verify.ps1 -Release <full-commit-sha> -Public
```

Run the public verification off the Windows host as well. Confirm that the API and web both report the expected revision, each ranked list has seeded candidates, and the judge links go to the two backup tenants. Send a backup demo shortlist to a mock reviewer and open the generated guest link at the backup tenant hostname.

## Check recovery

In a test window, stop and restart only the Windows connector while observing both sets of public URLs off-box. The backup URLs should lose their origin while the main URLs still work. Recheck the backup after the connector starts. To verify after reboot, check that Windows stays awake on AC power, Docker Desktop comes up under the intended account, and both public and localhost verification pass with the seeded data still present. During public operation, use `-PublicLinks` for localhost verification so it expects the public reviewer and sibling origins.
