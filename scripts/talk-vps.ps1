param(
    [switch]$Check,
    [switch]$Wake
)

$ErrorActionPreference = 'Stop'
$ssh = (Get-Command ssh.exe -CommandType Application | Select-Object -First 1).Source
$options = @('-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=8')
$previousToken = $env:MOLE_API_TOKEN
$tunnel = $null
$exitCode = 1

Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    # Require the listener to belong to this SSH process before using the token.
    $tunnelArguments = $options + @('-o', 'ExitOnForwardFailure=yes', '-N', '-L',
        '127.0.0.1:18890:127.0.0.1:18890', 'vps-codex')
    $tunnel = Start-Process -FilePath $ssh -ArgumentList $tunnelArguments -WindowStyle Hidden -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(12)
    $listenerOptions = @{LocalAddress = '127.0.0.1'; LocalPort = 18890; State = 'Listen'; OwningProcess = $tunnel.Id}
    do {
        if ($tunnel.HasExited) { throw 'No se pudo abrir el túnel SSH a vps-codex.' }
        $listener = Get-NetTCPConnection @listenerOptions -ErrorAction SilentlyContinue
        if ($listener) { break }
        Start-Sleep -Milliseconds 250
    } while ([DateTime]::UtcNow -lt $deadline)
    if (-not $listener) { throw 'El túnel SSH no abrió el puerto local 18890 a tiempo.' }

    $token = & $ssh @options vps-codex 'cat /etc/mole-api/api-token'
    if ($LASTEXITCODE -ne 0 -or $token -isnot [string] -or $token -cnotmatch '^[0-9a-f]{64}$') {
        throw 'No se pudo obtener el token de FastAPI desde vps-codex.'
    }

    # Pass only the application token to the child. Keep it out of disk and stdout.
    $env:MOLE_API_TOKEN = $token
    if ($Check) {
        & uv run --locked python -X utf8 -m mole.commands --remote-notes 'Resume las notas del proyecto'
    } else {
        $extras = @('--extra', 'voice')
        $talkOptions = @('--commands', '--remote-notes')
        if ($Wake) {
            $extras += '--extra', 'wake'
            $talkOptions += '--wake'
        }
        & uv run --locked @extras python -X utf8 -m mole talk @talkOptions
    }
    $exitCode = $LASTEXITCODE
} finally {
    $env:MOLE_API_TOKEN = $previousToken
    if ($null -ne $tunnel -and -not $tunnel.HasExited) {
        Stop-Process -InputObject $tunnel -ErrorAction SilentlyContinue
    }
    Pop-Location
}
exit $exitCode
