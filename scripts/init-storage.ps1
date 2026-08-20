param(
  [switch]$SkipComposeUp
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $ProjectRoot

function Assert-NativeSuccess([string]$Step) {
  if ($LASTEXITCODE -ne 0) {
    throw "$Step failed with exit code $LASTEXITCODE."
  }
}

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $VenvPython) {
  $PythonExe = $VenvPython
} else {
  $PythonExe = (Get-Command python -ErrorAction Stop).Source
}
Write-Host ("    Storage Python: " + $PythonExe) -ForegroundColor DarkGray

if ($SkipComposeUp) {
  Write-Host "==> Using existing MySQL, Neo4j, Elasticsearch and Milvus containers..." -ForegroundColor Cyan
} else {
  Write-Host "==> Starting MySQL, Neo4j, Elasticsearch and Milvus..." -ForegroundColor Cyan
  docker compose up -d mysql neo4j elasticsearch milvus-etcd milvus-minio milvus
  Assert-NativeSuccess "docker compose up"
}

Write-Host "==> Waiting for databases..." -ForegroundColor Cyan
$MySQLContainer = if ($env:MYSQL_CONTAINER_NAME) { $env:MYSQL_CONTAINER_NAME } else { "xh-job-mysql" }
$Neo4jContainer = if ($env:NEO4J_CONTAINER_NAME) { $env:NEO4J_CONTAINER_NAME } else { "xh-job-neo4j" }
$ESContainer = if ($env:ES_CONTAINER_NAME) { $env:ES_CONTAINER_NAME } else { "xh-job-elasticsearch" }
$MilvusContainer = if ($env:MILVUS_CONTAINER_NAME) { $env:MILVUS_CONTAINER_NAME } else { "xh-milvus" }
$ready = $false
for ($i = 0; $i -lt 60; $i++) {
  $states = docker inspect --format '{{.State.Health.Status}}' $MySQLContainer $Neo4jContainer $ESContainer $MilvusContainer 2>$null
  Assert-NativeSuccess "docker inspect database health"
  if ($states.Count -eq 4 -and ($states | Where-Object { $_ -ne "healthy" }).Count -eq 0) {
    $ready = $true
    break
  }
  Start-Sleep -Seconds 2
}
if (-not $ready) {
  throw "MySQL/Neo4j/Elasticsearch did not become healthy in time. Run 'docker compose ps' for details."
}

function Invoke-StorageSyncViaDocker {
  # Runs Python storage sync scripts inside a temporary container on the
  # compose network.  This bypasses Docker Desktop port-forwarding issues
  # (vpnkit hangs with certain protocols) and is the recommended path on
  # Windows.
  $network = docker inspect $MySQLContainer --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}' 2>$null
  if (-not $network) { throw "Cannot determine Docker network for $MySQLContainer" }
  Write-Host "    Running storage sync via Docker (network: $network)..." -ForegroundColor DarkGray
  Write-Host "    Installing packages then syncing (output follows; first run can take several minutes)..." -ForegroundColor DarkGray

  $syncScript = @"
import subprocess, sys
print('pip install storage deps...', flush=True)
subprocess.check_call([sys.executable, '-m', 'pip', 'install',
    'pymysql', 'neo4j', 'sqlalchemy', 'elasticsearch>=8.13,<9',
    'python-dateutil', 'pydantic', 'pydantic-settings'])
print('bootstrap_storage --sync...', flush=True)
subprocess.check_call([sys.executable, 'scripts/bootstrap_storage.py', '--sync'])
print('sync_mysql_to_es --auto...', flush=True)
subprocess.check_call([sys.executable, 'scripts/sync_mysql_to_es.py', '--auto'])
print('docker storage sync done', flush=True)
"@

  $syncScriptBytes = [System.Text.Encoding]::UTF8.GetBytes($syncScript)
  $syncScriptBase64 = [Convert]::ToBase64String($syncScriptBytes)

  docker run --rm --network $network `
    -v "${ProjectRoot}:/workspace" `
    -v "xh-talentmatch-pip-cache:/root/.cache/pip" `
    -w /workspace `
    -e PYTHONUNBUFFERED=1 `
    -e MYSQL_URL="mysql+pymysql://root:password@$($MySQLContainer):3306/job_kg?charset=utf8mb4" `
    -e NEO4J_URI="bolt://$($Neo4jContainer):7687" `
    -e NEO4J_USERNAME="neo4j" `
    -e NEO4J_PASSWORD="password123" `
    -e ES_HOST="http://$($ESContainer):9200" `
    python:3.11-slim `
    bash -c "echo '$syncScriptBase64' | base64 -d | python3 -"
  if ($LASTEXITCODE -ne 0) { throw "Storage sync via Docker failed (exit $LASTEXITCODE)" }
}

# Run storage sync scripts.  Tries the host Python first; if it fails
# (e.g. Docker Desktop port-forwarding is broken), it retries inside a
# temporary container on the compose network so inter-container
# communication bypasses the host port-forwarder entirely.
$syncViaDocker = $false
try {
  Write-Host "==> Incrementally synchronizing MySQL and Neo4j snapshots..." -ForegroundColor Cyan
  $ErrorActionPreference = "Stop"
  & $PythonExe scripts/bootstrap_storage.py --sync
  if ($LASTEXITCODE -ne 0) { throw "exit code $LASTEXITCODE" }
  Write-Host "    (host path)" -ForegroundColor DarkGray
} catch {
  Write-Host "    Host path failed: $_" -ForegroundColor Yellow
  $syncViaDocker = $true
}

if (-not $syncViaDocker) {
  try {
    Write-Host "==> Synchronizing MySQL job_postings to Elasticsearch..." -ForegroundColor Cyan
    $ErrorActionPreference = "Stop"
    & $PythonExe scripts/sync_mysql_to_es.py --auto
    if ($LASTEXITCODE -ne 0) { throw "exit code $LASTEXITCODE" }
    Write-Host "    (host path)" -ForegroundColor DarkGray
  } catch {
    Write-Host "    Host path failed: $_" -ForegroundColor Yellow
    $syncViaDocker = $true
  }
}

if ($syncViaDocker) {
  Write-Host "==> Running storage sync via Docker (bypasses host port-forwarding)..." -ForegroundColor Cyan
  Invoke-StorageSyncViaDocker
}

Write-Host "    Storage initialization complete." -ForegroundColor Green
