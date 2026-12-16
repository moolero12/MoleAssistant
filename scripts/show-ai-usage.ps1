$ErrorActionPreference = 'Stop'

# The private token is read and used inside the VPS. Only the aggregate leaves it.
$query = @'
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

token = Path("/etc/mole-api/api-token").read_text(encoding="ascii").strip()
request = Request(
    "http://127.0.0.1:18890/metricas/ia",
    headers={"Authorization": "Bearer " + token},
)
with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
    print(response.read(16384).decode("utf-8"))
'@

$result = $query | ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 vps-codex 'python3 -'
if ($LASTEXITCODE -ne 0) { throw 'No se pudo consultar el informe de uso de IA.' }
$usage = $result | Out-String | ConvertFrom-Json
$usage.utc_date
$usage.providers | Format-Table provider,daily_limit,attempts,blocked,failures,unresolved,reported_tokens,mean_latency_ms
