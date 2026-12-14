param(
    [switch]$Check,
    [switch]$Wake,
    [switch]$Observe
)

$ErrorActionPreference = 'Stop'
$ssh = (Get-Command ssh.exe -CommandType Application | Select-Object -First 1).Source
$options = @('-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=8')
$previousToken = $env:MOLE_API_TOKEN
$observeVariables = @('LANGFUSE_BASE_URL', 'LANGFUSE_PUBLIC_KEY', 'LANGFUSE_SECRET_KEY', 'MOLE_LANGFUSE_SSH_TUNNEL', 'NO_PROXY')
$previousObserve = @{}
$extras = @()
$observeOptions = @()
$tunnel = $null
$exitCode = 1

Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    # Require the listener to belong to this SSH process before using the token.
    $tunnelArguments = $options + @('-o', 'ExitOnForwardFailure=yes', '-N', '-L',
        '127.0.0.1:18890:127.0.0.1:18890')
    $ports = @(18890)
    if ($Observe) {
        $tunnelArguments += '-L', '127.0.0.1:13000:127.0.0.1:13000'
        $ports += 13000
    }
    $tunnelArguments += 'vps-codex'
    $tunnel = Start-Process -FilePath $ssh -ArgumentList $tunnelArguments -WindowStyle Hidden -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(12)
    $listenerOptions = @{LocalAddress = '127.0.0.1'; LocalPort = $ports; State = 'Listen'; OwningProcess = $tunnel.Id}
    do {
        if ($tunnel.HasExited) { throw 'No se pudo abrir el túnel SSH a vps-codex.' }
        $listener = Get-NetTCPConnection @listenerOptions -ErrorAction SilentlyContinue
        if ($listener -and @($listener).Count -eq $ports.Count) { break }
        Start-Sleep -Milliseconds 250
    } while ([DateTime]::UtcNow -lt $deadline)
    if (-not $listener -or @($listener).Count -ne $ports.Count) {
        throw 'El túnel SSH no abrió todos los puertos a tiempo.'
    }

    $token = & $ssh @options vps-codex 'cat /etc/mole-api/api-token'
    if ($LASTEXITCODE -ne 0 -or $token -isnot [string] -or $token -cnotmatch '^[0-9a-f]{64}$') {
        throw 'No se pudo obtener el token de FastAPI desde vps-codex.'
    }

    # Pass only the application token to the child. Keep it out of disk and stdout.
    $env:MOLE_API_TOKEN = $token
    if ($Observe) {
        $keys = & $ssh @options vps-codex 'grep "^LANGFUSE_INIT_PROJECT_.*_KEY=" /opt/mole-langfuse/.env | cut -d= -f2-'
        if ($LASTEXITCODE -ne 0 -or $keys.Count -ne 2 -or $keys[0] -cnotmatch '^pk-lf-[0-9a-f]+$' -or
            $keys[1] -cnotmatch '^sk-lf-[0-9a-f]+$') {
            throw 'No se pudieron leer las credenciales del proyecto de Langfuse.'
        }
        foreach ($name in $observeVariables) {
            $previousObserve[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
        }
        $env:LANGFUSE_PUBLIC_KEY = $keys[0]
        $env:LANGFUSE_SECRET_KEY = $keys[1]
        $env:LANGFUSE_BASE_URL = 'http://127.0.0.1:13000'
        $env:MOLE_LANGFUSE_SSH_TUNNEL = '1'
        $env:NO_PROXY = ('127.0.0.1,' + $env:NO_PROXY).TrimEnd(',')
        $extras += '--extra', 'telemetry'
        $observeOptions += '--langfuse'
    }
    if ($Check) {
        & uv run --locked @extras python -X utf8 -m mole.commands --remote-notes @observeOptions 'Resume las notas del proyecto'
    } else {
        $extras += '--extra', 'voice'
        $talkOptions = @('--commands', '--remote-notes') + $observeOptions
        if ($Wake) {
            $extras += '--extra', 'wake'
            $talkOptions += '--wake'
        }
        & uv run --locked @extras python -X utf8 -m mole talk @talkOptions
    }
    $exitCode = $LASTEXITCODE
} finally {
    $env:MOLE_API_TOKEN = $previousToken
    foreach ($name in $previousObserve.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previousObserve[$name], 'Process')
    }
    if ($null -ne $tunnel -and -not $tunnel.HasExited) {
        Stop-Process -InputObject $tunnel -ErrorAction SilentlyContinue
    }
    Pop-Location
}
exit $exitCode
