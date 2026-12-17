param(
    [switch]$Check,
    [switch]$Wake = $true,
    [switch]$NoWake,
    [switch]$Observe = $true,
    [switch]$NoObserve,
    [switch]$CalendarDemo
)

$ErrorActionPreference = 'Stop'
if ($CalendarDemo -and ($Check -or -not $Observe -or $NoObserve)) {
    throw 'La demo de calendario necesita la aplicación de escritorio con Langfuse activo.'
}
$ssh = (Get-Command ssh.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
$options = @('-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=8')
$previousToken = $env:MOLE_API_TOKEN
$observeVariables = @('LANGFUSE_BASE_URL', 'LANGFUSE_PUBLIC_KEY', 'LANGFUSE_SECRET_KEY', 'MOLE_LANGFUSE_SSH_TUNNEL', 'MOLE_LANGFUSE_CALENDAR_DEMO', 'NO_PROXY')
$previousObserve = @{}
$extras = @()
$observeOptions = @()
$notesOptions = @()
$apiTunnel = $null
$speechTunnel = $null
$langfuseTunnel = $null
$exitCode = 1

function Open-SshForward([int]$Port) {
    # Require the listener to belong to this SSH process before using the token.
    $tunnelArguments = $options + @('-o', 'ExitOnForwardFailure=yes', '-N', '-L',
        "127.0.0.1:${Port}:127.0.0.1:${Port}", 'vps-codex')
    $tunnel = Start-Process -FilePath $ssh -ArgumentList $tunnelArguments -WindowStyle Hidden -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(12)
    $listenerOptions = @{LocalAddress = '127.0.0.1'; LocalPort = $Port; State = 'Listen'; OwningProcess = $tunnel.Id}
    try {
        do {
            if ($tunnel.HasExited) { throw "No se pudo abrir el túnel SSH en el puerto $Port." }
            if (Get-NetTCPConnection @listenerOptions -ErrorAction SilentlyContinue) { return $tunnel }
            Start-Sleep -Milliseconds 250
        } while ([DateTime]::UtcNow -lt $deadline)
        throw "El túnel SSH no abrió el puerto $Port a tiempo."
    } catch {
        if (-not $tunnel.HasExited) {
            Stop-Process -InputObject $tunnel -ErrorAction SilentlyContinue
        }
        throw
    }
}

function Test-LangfuseReverseForward {
    $PSNativeCommandUseErrorActionPreference = $false
    & $ssh @options vps-codex 'curl -fsS --noproxy 127.0.0.1 --max-time 2 http://127.0.0.1:13001/api/public/health >/dev/null 2>&1'
    return ($LASTEXITCODE -eq 0)
}

function Open-LangfuseReverseForward {
    # Another M.O.L.E. session may already provide this loopback route.
    # Only return processes started here so cleanup never stops a shared tunnel.
    if (Test-LangfuseReverseForward) { return }

    $tunnelArguments = $options + @('-o', 'ExitOnForwardFailure=yes', '-N', '-R',
        '127.0.0.1:13001:127.0.0.1:13000', 'vps-codex')
    $tunnel = Start-Process -FilePath $ssh -ArgumentList $tunnelArguments -WindowStyle Hidden -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(12)
    try {
        do {
            if ($tunnel.HasExited) { break }
            if (Test-LangfuseReverseForward) {
                if (-not $tunnel.HasExited) { return $tunnel }
                return
            }
            Start-Sleep -Milliseconds 250
        } while ([DateTime]::UtcNow -lt $deadline)
        if ($tunnel.HasExited -and (Test-LangfuseReverseForward)) { return }
        throw 'El VPS no pudo llegar a Langfuse en el PC.'
    } catch {
        if (-not $tunnel.HasExited) {
            Stop-Process -InputObject $tunnel -ErrorAction SilentlyContinue
        }
        throw
    }
}

Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    try {
        if (-not $ssh) { throw 'No se encontró el cliente SSH.' }
        $apiTunnel = Open-SshForward 18890
        $token = & $ssh @options vps-codex 'cat /etc/mole-api/api-token'
        if ($LASTEXITCODE -ne 0 -or $token -isnot [string] -or $token -cnotmatch '^[0-9a-f]{64}$') {
            throw 'No se pudo obtener el token de FastAPI desde vps-codex.'
        }

        # Keep session credentials in the process environment and out of stdout.
        $env:MOLE_API_TOKEN = $token
        $notesOptions += '--remote-notes'
    } catch {
        if ($Check -or $CalendarDemo) { throw }
        Write-Warning 'El VPS no está disponible. Puedes usar los comandos locales.'
    }

    if ($Observe -and -not $NoObserve) {
        try {
            $localConfig = '.mole/langfuse-local/.env'
            if (Test-Path -LiteralPath $localConfig -PathType Leaf) {
                $null = Invoke-RestMethod -Uri 'http://127.0.0.1:13000/api/public/health' -TimeoutSec 3
                $local = Get-Content -LiteralPath $localConfig -Raw -Encoding utf8 | ConvertFrom-StringData
                $keys = @($local.LANGFUSE_INIT_PROJECT_PUBLIC_KEY, $local.LANGFUSE_INIT_PROJECT_SECRET_KEY)
                if ($null -ne $apiTunnel) {
                    try {
                        $langfuseTunnel = Open-LangfuseReverseForward
                    } catch {
                        if ($CalendarDemo) { throw }
                        Write-Warning 'Langfuse recibirá las trazas del PC. El VPS no pudo conectar con él.'
                    }
                }
            } else {
                if ($CalendarDemo) { throw 'La demo requiere el Langfuse local del proyecto.' }
                # A separate forward keeps notes available if the remote telemetry port fails.
                if ($null -eq $apiTunnel) { throw 'No hay conexión SSH disponible.' }
                $langfuseTunnel = Open-SshForward 13000
                $keys = & $ssh @options vps-codex 'grep "^LANGFUSE_INIT_PROJECT_.*_KEY=" /opt/mole-langfuse/.env | cut -d= -f2-'
                if ($LASTEXITCODE -ne 0) { throw 'No se pudieron leer las credenciales de Langfuse.' }
            }
            if ($keys.Count -ne 2 -or $keys[0] -cnotmatch '^pk-lf-[0-9a-f]+$' -or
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
            $env:MOLE_LANGFUSE_CALENDAR_DEMO = if ($CalendarDemo) { '1' } else { '0' }
            if ($CalendarDemo) { Write-Host 'Demo de calendario activa para esta sesión de M.O.L.E.' }
            $env:NO_PROXY = ('127.0.0.1,' + $env:NO_PROXY).TrimEnd(',')
            $extras += '--extra', 'telemetry'
            $observeOptions += '--langfuse'
        } catch {
            if ($CalendarDemo) { throw }
            Write-Warning 'Langfuse no está disponible. Se guardarán métricas locales.'
            $observeOptions += '--metrics'
        }
    }
    if ($Check) {
        & uv run --locked @extras python -X utf8 -m mole.commands @notesOptions @observeOptions 'Resume las notas del proyecto'
    } else {
        $extras += '--extra', 'voice'
        $talkOptions = @('--commands', '--prepare-models') + $notesOptions + $observeOptions
        if ($notesOptions.Count -gt 0) {
            $talkOptions += @('--remote-calendar', '--remote-research', '--remote-interpretation')
            try {
                # Speech uses a separate loopback forward so it cannot block notes setup.
                $speechTunnel = Open-SshForward 18891
                $talkOptions += '--remote-speech'
            } catch {
                Write-Warning 'La síntesis dinámica no está disponible. Los clips locales siguen disponibles.'
            }
        }
        if ($Wake -and -not $NoWake) {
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
    foreach ($tunnel in @($speechTunnel, $langfuseTunnel, $apiTunnel)) {
        if ($null -ne $tunnel -and -not $tunnel.HasExited) {
            Stop-Process -InputObject $tunnel -ErrorAction SilentlyContinue
        }
    }
    Pop-Location
}
exit $exitCode
