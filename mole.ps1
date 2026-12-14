# Normal startup uses the configured desktop session without diagnostic flags.
& (Join-Path $PSScriptRoot 'scripts/talk-vps.ps1')
exit $LASTEXITCODE
