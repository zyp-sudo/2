# XH-202621 one-click launcher
# DEFAULT: stop old project processes, start current workspace code.
# Set REUSE_RUNNING_APP_SERVICES=true to re-use running services.
$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
Set-Location $ProjectRoot

$LocalEnv = Join-Path $ProjectRoot "scripts\local-env.ps1"
if (Test-Path $LocalEnv) { . $LocalEnv }

$PidFileDir = Join-Path ([IO.Path]::GetTempPath()) "xh-202621-pidfiles"
$RuntimeLogDir = Join-Path $ProjectRoot "logs\runtime"
$null = New-Item -ItemType Directory -Force -Path $PidFileDir
$null = New-Item -ItemType Directory -Force -Path $RuntimeLogDir
$script:StartedProcesses = @()

# ═══════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════
function Test-Port {
  param([int]$P)
  $client = New-Object Net.Sockets.TcpClient
  try {
    $pending = $client.BeginConnect("127.0.0.1", $P, $null, $null)
    if (-not $pending.AsyncWaitHandle.WaitOne(300)) { return $false }
    $client.EndConnect($pending)
    return $true
  } catch {
    return $false
  } finally {
    $client.Close()
  }
}

function Get-PortPids {
  param([int]$P)
  $pids = foreach ($line in (netstat -ano)) {
    if ($line -match "^\s*TCP\s+\S+:$P\s+\S+\s+LISTENING\s+(\d+)\s*$") {
      [int]$Matches[1]
    }
  }
  return @($pids | Where-Object { $_ -gt 0 } | Select-Object -Unique)
}

function Get-ServiceManifestPath {
  param([string]$Service)
  return Join-Path $PidFileDir ($Service + ".json")
}

function Read-ServiceManifest {
  param([string]$Service)
  $path = Get-ServiceManifestPath -Service $Service
  if (-not (Test-Path -LiteralPath $path)) { return $null }
  try { return Get-Content -Raw -Encoding UTF8 -LiteralPath $path | ConvertFrom-Json }
  catch { return $null }
}

function Write-ServiceManifest {
  param([string]$Service, [int]$ProcessId, [int]$Port, [string]$ProcessStartedAt)
  $manifest = @{
    service = $Service
    pid = $ProcessId
    port = $Port
    root = $ProjectRoot
    processStartedAt = $ProcessStartedAt
    recordedAt = (Get-Date).ToString("o")
  }
  $manifest | ConvertTo-Json -Compress |
    Set-Content -Encoding UTF8 -LiteralPath (Get-ServiceManifestPath -Service $Service)
}

function Remove-ServiceManifest {
  param([string]$Service)
  $path = Get-ServiceManifestPath -Service $Service
  if (Test-Path -LiteralPath $path) {
    Remove-Item -Force -LiteralPath $path -ErrorAction SilentlyContinue
  }
}

function Get-ProcessCommandLine {
  param([int]$ProcessId)
  try {
    return (Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction Stop).CommandLine
  } catch {
    return ""
  }
}

function Test-ProcessTreeContainsProjectRoot {
  param([int]$ProcessId)
  $currentId = $ProcessId
  for ($depth = 0; $depth -lt 8 -and $currentId -gt 0; $depth++) {
    try {
      $process = Get-CimInstance Win32_Process -Filter "ProcessId=$currentId" -ErrorAction Stop
    } catch {
      return $false
    }
    if ($process.CommandLine -and $process.CommandLine.Contains($ProjectRoot)) {
      return $true
    }
    $currentId = [int]$process.ParentProcessId
  }
  return $false
}

function Test-KnownProjectEndpoint {
  param([int]$Port)
  try {
    if ($Port -eq 3000) {
      $health = Invoke-RestMethod "http://127.0.0.1:3000/api/health" -TimeoutSec 3
      return $health.service -eq "xh-202621-frontend-gateway" -and
        $health.sourceFingerprint -eq $FeFp
    }
    if ($Port -eq 8080) {
      $health = Invoke-RestMethod "http://127.0.0.1:8080/api/health" -TimeoutSec 3
      return $health.service -eq "xh-202621-storage-api" -and
        $health.sourceFingerprint -eq $PyFp
    }
    if ($Port -eq 8081) {
      $health = Invoke-RestMethod "http://127.0.0.1:8081/api/health" -TimeoutSec 3
      $fingerprint = Invoke-RestMethod "http://127.0.0.1:8081/api/fingerprint" -TimeoutSec 3
      return $health.service -eq "xh-202621-backend" -and
        [IO.Path]::IsPathRooted([string]$fingerprint.classpath) -and
        ([string]$fingerprint.classpath -like "*xh-202621-java*")
    }
  } catch {
    return $false
  }
  return $false
}

function Test-ProjectOwnedProcess {
  param([int]$ProcessId, [int]$Port, [string]$Service)
  $manifest = Read-ServiceManifest -Service $Service
  if ($manifest -and
      [int]$manifest.pid -eq $ProcessId -and
      [int]$manifest.port -eq $Port -and
      [string]$manifest.root -eq $ProjectRoot) {
    try {
      $actualStartedAt = (Get-Process -Id $ProcessId -ErrorAction Stop).StartTime.ToUniversalTime().ToString("o")
      if ($actualStartedAt -eq [string]$manifest.processStartedAt) {
        return $true
      }
    } catch { }
  }

  if (Test-ProcessTreeContainsProjectRoot -ProcessId $ProcessId) {
    return $true
  }

  # Compatibility path for services created by an older launcher that did
  # not write PID manifests. The endpoint identity and workspace fingerprint
  # must match before that process is considered ours.
  return Test-KnownProjectEndpoint -Port $Port
}

function Stop-ProjectPort {
  param([int]$Port, [string]$Service)
  $pids = @(Get-PortPids -P $Port)
  foreach ($processId in $pids) {
    if (-not (Test-ProjectOwnedProcess -ProcessId $processId -Port $Port -Service $Service)) {
      $commandLine = Get-ProcessCommandLine -ProcessId $processId
      throw "Port $Port is occupied by a non-project process (PID $processId, command='$commandLine')."
    }
  }
  foreach ($processId in $pids) {
    Stop-Process -Id $processId -Force -ErrorAction Stop
  }
  for ($attempt = 0; $attempt -lt 30; $attempt++) {
    if (-not (Test-Port -P $Port)) {
      Remove-ServiceManifest -Service $Service
      return
    }
    Start-Sleep -Milliseconds 200
  }
  throw "Port $Port is still occupied after stopping project PID(s): $($pids -join ', ')."
}

function Reset-RuntimeLog {
  param([string]$Path)
  if (Test-Path -LiteralPath $Path) {
    Remove-Item -Force -LiteralPath $Path -ErrorAction SilentlyContinue
  }
}

function Write-RuntimeLogTail {
  param([string]$Service, [int]$Lines = 80)
  foreach ($kind in @("stderr", "stdout")) {
    $path = Join-Path $RuntimeLogDir ($Service + "." + $kind + ".log")
    Write-Host ("---- " + $Service + " " + $kind + " (" + $path + ") ----") -ForegroundColor Yellow
    if (Test-Path -LiteralPath $path) {
      Get-Content -LiteralPath $path -Tail $Lines -ErrorAction SilentlyContinue |
        ForEach-Object { Write-Host $_ }
    } else {
      Write-Host "(log file missing)" -ForegroundColor DarkGray
    }
  }
}

function Start-TrackedProcess {
  param(
    [string]$Service,
    [int]$Port,
    [string]$FilePath,
    [string[]]$ArgumentList,
    [string]$WorkingDirectory
  )
  $stdout = Join-Path $RuntimeLogDir ($Service + ".stdout.log")
  $stderr = Join-Path $RuntimeLogDir ($Service + ".stderr.log")
  # PowerShell 5 Start-Process cannot redirect onto an existing file.
  Reset-RuntimeLog -Path $stdout
  Reset-RuntimeLog -Path $stderr
  $process = Start-Process -FilePath $FilePath -ArgumentList $ArgumentList `
    -WorkingDirectory $WorkingDirectory -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput $stdout -RedirectStandardError $stderr
  $processStartedAt = $process.StartTime.ToUniversalTime().ToString("o")
  Write-ServiceManifest -Service $Service -ProcessId $process.Id -Port $Port `
    -ProcessStartedAt $processStartedAt
  $script:StartedProcesses += [pscustomobject]@{
    Service = $Service
    ProcessId = $process.Id
    Port = $Port
  }
  return $process
}

function Confirm-ServiceListener {
  param([string]$Service, [int]$Port)
  $listenerPids = @(Get-PortPids -P $Port)
  if ($listenerPids.Count -ne 1) {
    throw "Expected exactly one listener on port $Port, found: $($listenerPids -join ', ')."
  }
  $listenerPid = [int]$listenerPids[0]
  $listener = Get-Process -Id $listenerPid -ErrorAction Stop
  Write-ServiceManifest -Service $Service -ProcessId $listenerPid -Port $Port `
    -ProcessStartedAt $listener.StartTime.ToUniversalTime().ToString("o")
  $alreadyTracked = @(
    $script:StartedProcesses | Where-Object { $_.ProcessId -eq $listenerPid }
  ).Count -gt 0
  if (-not $alreadyTracked) {
    $script:StartedProcesses += [pscustomobject]@{
      Service = $Service
      ProcessId = $listenerPid
      Port = $Port
    }
  }
  return $listenerPid
}

function Stop-StartedProcesses {
  foreach ($started in @($script:StartedProcesses)) {
    try {
      Stop-Process -Id $started.ProcessId -Force -ErrorAction Stop
    } catch { }
    Remove-ServiceManifest -Service $started.Service
  }
}

function Test-HealthyDockerContainer {
  param([string]$Name)
  $state = docker inspect `
    --format '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' `
    $Name 2>$null
  if ($LASTEXITCODE -ne 0 -or -not $state) { return $false }
  $parts = ([string]$state).Trim().Split("|")
  return $parts.Count -eq 2 -and
    $parts[0] -eq "running" -and
    $parts[1] -in @("healthy", "none")
}

function Get-Fingerprint {
  param([array]$Files,[string]$Base)
  if($Files.Count -eq 0){return "EMPTY"}
  $bLen=$Base.Length; if(!$Base.EndsWith("\")){$bLen++}
  $s=$Files|Sort FullName
  $t=""
  foreach($f in $s){
    $r=$f.FullName.Substring($bLen).Replace("\","/")
    $c=[IO.File]::ReadAllBytes($f.FullName)
    $t+="F:"+$r+":"+$c.Length+":"+[Convert]::ToBase64String((New-Object Security.Cryptography.SHA256Managed).ComputeHash($c))+"`n"
  }
  $h=[Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($t))
  return [BitConverter]::ToString($h).Replace("-","").Substring(0,16)
}

# Python fp
$pyFiles=@(gci (Join-Path $ProjectRoot "app") -Recurse -File -EA 0|?{$_.Extension -eq ".py"})
$PyFp=Get-Fingerprint -Files $pyFiles -Base $ProjectRoot

# Frontend fp
$feSrc=@(gci (Join-Path $ProjectRoot "talentmatch-frontend\src") -Recurse -File -EA 0|?{$_.Extension -match "\.(ts|tsx)$"})
$feMeta=@()
foreach($n in @("server.ts","package.json","vite.config.ts")){$p=Join-Path $ProjectRoot "talentmatch-frontend\$n";if(Test-Path $p){$feMeta+=gi $p}}
if(Test-Path (Join-Path $ProjectRoot "talentmatch-frontend\package-lock.json")){$feMeta+=gi (Join-Path $ProjectRoot "talentmatch-frontend\package-lock.json")}
$feAll=@($feSrc)+@($feMeta)
$FeFp=Get-Fingerprint -Files $feAll -Base $ProjectRoot

$javaSrc=@(gci (Join-Path $ProjectRoot "backend\src") -Recurse -File -EA 0|?{$_.Extension -eq ".java"})
$JavaSrcFp=Get-Fingerprint -Files $javaSrc -Base $ProjectRoot

Write-Host ("  Python fp   : "+$PyFp+" ("+$pyFiles.Count+" files)") -ForegroundColor DarkGray
Write-Host ("  Frontend fp : "+$FeFp+" ("+$feSrc.Count+" tsx + "+$feMeta.Count+" meta)") -ForegroundColor DarkGray
Write-Host ("  Java src fp : "+$JavaSrcFp+" ("+$javaSrc.Count+" files)") -ForegroundColor DarkGray

try {

# ═══════════════════════════════════════════════════════════════
# 1. Storage containers
# ═══════════════════════════════════════════════════════════════
if($env:SKIP_STORAGE_INIT -ne "true"){
  $storageContainers = @(
    $(if($env:MYSQL_CONTAINER_NAME){$env:MYSQL_CONTAINER_NAME}else{"xh-job-mysql"}),
    $(if($env:NEO4J_CONTAINER_NAME){$env:NEO4J_CONTAINER_NAME}else{"xh-job-neo4j"}),
    $(if($env:ES_CONTAINER_NAME){$env:ES_CONTAINER_NAME}else{"xh-job-elasticsearch"}),
    $(if($env:MILVUS_ETCD_CONTAINER_NAME){$env:MILVUS_ETCD_CONTAINER_NAME}else{"xh-milvus-etcd"}),
    $(if($env:MILVUS_MINIO_CONTAINER_NAME){$env:MILVUS_MINIO_CONTAINER_NAME}else{"xh-milvus-minio"}),
    $(if($env:MILVUS_CONTAINER_NAME){$env:MILVUS_CONTAINER_NAME}else{"xh-milvus"})
  )
  $allStorageHealthy = $true
  foreach($container in $storageContainers){
    if(-not (Test-HealthyDockerContainer -Name $container)){$allStorageHealthy=$false}
  }
  & (Join-Path $ProjectRoot "scripts\init-storage.ps1") -SkipComposeUp:$allStorageHealthy
  if(-not $?){throw "Storage init failed"}
}

# ═══════════════════════════════════════════════════════════════
# 2. Stop old services (DEFAULT = RESTART)
# ═══════════════════════════════════════════════════════════════
$ReuseMode=($env:REUSE_RUNNING_APP_SERVICES -eq "true")
Write-Host ""
Write-Host ("==> Mode: "+$(if($ReuseMode){"REUSE (verify running code)"}else{"RESTART (stop old, start current code)"})) -ForegroundColor Cyan

if(-not $ReuseMode){
  Write-Host "    Stopping old app processes..." -ForegroundColor DarkGray
  foreach($target in @(
    @{Port=3000;Service="frontend"},
    @{Port=8080;Service="python"},
    @{Port=8081;Service="java"}
  )){
    if(Test-Port -P $target.Port){
      Write-Host ("    Stopping project service on port "+$target.Port+"...") -ForegroundColor DarkGray
      Stop-ProjectPort -Port $target.Port -Service $target.Service
    }
  }
}

$PythonExe=(Get-Command python -EA Stop).Source
$BuildRoot=Join-Path $env:TEMP "xh-202621-java"
$RuntimeOut=Join-Path $BuildRoot ("rt-"+[guid]::NewGuid().ToString("N").Substring(0,8))

# ═══════════════════════════════════════════════════════════════
# 3. Java compile + start
# ═══════════════════════════════════════════════════════════════
Write-Host ""; Write-Host "==> Compiling Java..." -ForegroundColor Cyan
ni -ItemType Directory -Force $BuildRoot|Out-Null; ni -ItemType Directory -Force $RuntimeOut|Out-Null
$javacOut=& javac -encoding UTF-8 -d $RuntimeOut backend\src\com\xh202621\*.java 2>&1
if($LASTEXITCODE -ne 0){throw ("Java compile failed. "+($javacOut -join "`n"))}
$cFiles=@(gci $RuntimeOut -Recurse -Filter "*.class" -EA 0|Sort FullName)
$JavaFp=Get-Fingerprint -Files $cFiles -Base $RuntimeOut
Write-Host ("    Build fp: "+$JavaFp) -ForegroundColor DarkGray

if(-not ($ReuseMode -and (Test-Port -P 8081))){
  Write-Host "==> Starting Java (http://localhost:8081)..." -ForegroundColor Cyan
  $env:JAVA_BUILD_FINGERPRINT=$JavaFp
  $env:JAVA_SOURCE_FINGERPRINT=$JavaSrcFp
  $jProc=Start-TrackedProcess -Service "java" -Port 8081 -FilePath "java" `
    -ArgumentList @("-cp",$RuntimeOut,"com.xh202621.App") -WorkingDirectory $ProjectRoot
  for($i=0;$i -lt 20;$i++){if(Test-Port -P 8081){break};Start-Sleep -Milliseconds 500}
  if(-not (Test-Port -P 8081)){throw "Java did not start"}
  $javaListenerPid=Confirm-ServiceListener -Service "java" -Port 8081
  Write-Host ("    Java PID: "+$javaListenerPid) -ForegroundColor DarkGray
}else{ Write-Host "==> Reusing Java on 8081" -ForegroundColor Green }

# ═══════════════════════════════════════════════════════════════
# 4. Python start
# ═══════════════════════════════════════════════════════════════
if(-not ($ReuseMode -and (Test-Port -P 8080))){
  Write-Host "==> Starting Python (http://localhost:8080)..." -ForegroundColor Cyan
  if(-not $env:APP_ENV){$env:APP_ENV="development"}
  $env:ENABLE_DEV_SEED="1"
  $env:SOURCE_FINGERPRINT=$PyFp
  $pProc=Start-TrackedProcess -Service "python" -Port 8080 -FilePath $PythonExe `
    -ArgumentList @("-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8080") `
    -WorkingDirectory $ProjectRoot
  for($i=0;$i -lt 25;$i++){if(Test-Port -P 8080){break};Start-Sleep -Seconds 1}
  if(-not (Test-Port -P 8080)){throw "Python did not start"}
  $pythonListenerPid=Confirm-ServiceListener -Service "python" -Port 8080
  Write-Host ("    Python PID: "+$pythonListenerPid) -ForegroundColor DarkGray
}else{ Write-Host "==> Reusing Python on 8080" -ForegroundColor Green }

# ═══════════════════════════════════════════════════════════════
# 5. Readiness check
# ═══════════════════════════════════════════════════════════════
Write-Host ""; Write-Host "--- services started, verification pending ---" -ForegroundColor Yellow
Write-Host "    Checking /api/ready..." -ForegroundColor DarkGray
$rdy=$null
for($r=0;$r -lt 25;$r++){
  try{$rdy=Invoke-RestMethod "http://127.0.0.1:8080/api/ready" -TimeoutSec 5;break}catch{Start-Sleep -Seconds 1}
}
if(-not $rdy){throw "/api/ready unreachable"}
if($rdy.status -ne "ready"){throw ("Readiness failed. status="+$rdy.status)}
$d=$rdy.data
Write-Host ("    MySQL="+$d.mysqlJobPostings+" ES="+$d.elasticsearchJobDocs+" Neo4j="+$d.neo4jNodes+"n/"+$d.neo4jEdges+"e Demo="+$d.demoJobs) -ForegroundColor Green
if($d.mysqlJobPostings -eq 0){throw "MySQL empty"}
if($d.mysqlJobPostings -ne $d.elasticsearchJobDocs){throw "MySQL!=ES"}
if($d.neo4jNodes -eq 0){throw "Neo4j empty"}

# Check Python fingerprint matches workspace
$runningFp=$rdy.sourceFingerprint
if(-not $runningFp){throw "Python source fingerprint is empty"}
if($runningFp -ne $PyFp){throw ("Python fp mismatch: running="+$runningFp+" workspace="+$PyFp)}

# ═══════════════════════════════════════════════════════════════
# 6. Frontend start
# ═══════════════════════════════════════════════════════════════
$FeDir=Join-Path $ProjectRoot "talentmatch-frontend"
if(-not (Test-Path (Join-Path $FeDir "package.json"))){throw "Frontend not found"}
if(-not (Test-Path (Join-Path $FeDir "node_modules"))){Write-Host "==> Installing frontend deps..." -ForegroundColor Cyan;Push-Location $FeDir;try{& npm.cmd ci;if($LASTEXITCODE -ne 0){throw "npm ci failed"}}finally{Pop-Location}}
if(-not ($ReuseMode -and (Test-Port -P 3000))){
  Write-Host "==> Starting Frontend (http://localhost:3000)..." -ForegroundColor Cyan
  $env:PORT="3000"
  $env:SOURCE_FINGERPRINT=$FeFp
  # Keep the Express gateway aligned with the services started above. This
  # intentionally overrides a stale talentmatch-frontend/.env.local value.
  $env:STORAGE_API_URL="http://127.0.0.1:8080"
  $env:JAVA_API_URL="http://127.0.0.1:8081"
  $NodeExe=(Get-Command node -EA Stop).Source
  $TsxCli=Join-Path $FeDir "node_modules\tsx\dist\cli.mjs"
  if(-not (Test-Path -LiteralPath $TsxCli)){throw "tsx CLI not found: $TsxCli"}
  $feProc=Start-TrackedProcess -Service "frontend" -Port 3000 -FilePath $NodeExe `
    -ArgumentList @("`"$TsxCli`"","server.ts") -WorkingDirectory $FeDir
  for($i=0;$i -lt 30;$i++){if(Test-Port -P 3000){break};Start-Sleep -Seconds 1}
  if(-not (Test-Port -P 3000)){
    Write-RuntimeLogTail -Service "frontend"
    throw "Frontend did not start. See logs/runtime/frontend.stderr.log"
  }
  $frontendListenerPid=Confirm-ServiceListener -Service "frontend" -Port 3000
  Write-Host ("    Frontend PID: "+$frontendListenerPid) -ForegroundColor DarkGray
}else{ Write-Host "==> Reusing frontend on 3000" -ForegroundColor Green }

# Quick frontend health with ASSERTION
$feOk=$false
for($i=0;$i -lt 20;$i++){
  try{$null=Invoke-RestMethod "http://127.0.0.1:3000/api/health" -TimeoutSec 3;$feOk=$true;break}catch{Start-Sleep -Milliseconds 500}
}
if(-not $feOk){throw "Frontend health check failed after 20 attempts"}

# Check frontend fingerprint via health endpoint
$feHealth=$null
try{$feHealth=Invoke-RestMethod "http://127.0.0.1:3000/api/health" -TimeoutSec 3}catch{}
$runningFeFp=if($feHealth){$feHealth.sourceFingerprint}else{""}
if(-not $runningFeFp){throw "Frontend source fingerprint is empty"}
if($runningFeFp -ne $FeFp){throw ("Frontend fp mismatch: running="+$runningFeFp+" workspace="+$FeFp)}

# Check Java fingerprint
$jResp=$null
try{$jResp=Invoke-RestMethod "http://127.0.0.1:8081/api/fingerprint" -TimeoutSec 3}catch{}
if(-not $jResp){throw "Java fingerprint endpoint is unreachable"}
if(-not $jResp.buildFingerprint){throw "Java build fingerprint is empty"}
if(-not $jResp.sourceFingerprint){throw "Java source fingerprint is empty"}
if($jResp.buildFingerprint -ne $JavaFp){throw ("Java build fp mismatch: running="+$jResp.buildFingerprint+" build="+$JavaFp)}
if($jResp.sourceFingerprint -ne $JavaSrcFp){throw ("Java source fp mismatch: running="+$jResp.sourceFingerprint+" workspace="+$JavaSrcFp)}
if(-not [IO.Path]::IsPathRooted([string]$jResp.classpath)){throw ("Java classpath is not absolute: "+$jResp.classpath)}

# ═══════════════════════════════════════════════════════════════
# 7. Smoke tests
# ═══════════════════════════════════════════════════════════════
$SkipSmoke=($env:XH_SKIP_SMOKE_TEST -eq "true")
$smokeErrors=@()
$smokePassed=$false

if($SkipSmoke){
  Write-Host ""; Write-Host "!!! SMOKE SKIPPED (XH_SKIP_SMOKE_TEST=true) !!!" -ForegroundColor Yellow
}else{
  Write-Host ""; Write-Host "==> Smoke tests..." -ForegroundColor Cyan

  # Wait a moment for frontend proxy to fully initialize
  Start-Sleep -Seconds 3

  # Public
  try{$r=Invoke-WebRequest "http://127.0.0.1:3000/" -UseBasicParsing -TimeoutSec 10;if($r.StatusCode -ne 200){$smokeErrors+="Homepage HTTP "+$r.StatusCode}}catch{$smokeErrors+="Homepage: "+$_}
  try{$demo=Invoke-RestMethod "http://127.0.0.1:8080/api/home/demo-jobs" -TimeoutSec 5;$dc=if($demo -is [array]){$demo.Count}elseif($demo.jobs){$demo.jobs.Count}elseif($demo.items){$demo.items.Count}else{0};if($dc -eq 0){$smokeErrors+="Demo=0"};Write-Host ("    demo-jobs: "+$dc) -ForegroundColor Green}catch{$smokeErrors+="Demo: "+$_}

  # Auth gate: unauthenticated proxy request → 401
  # Use the platform proxy POST endpoint with no auth token
  try{
    $r=Invoke-WebRequest "http://127.0.0.1:3000/api/platform/storage" -Method POST -UseBasicParsing -Headers @{"Content-Type"="application/json"} -Body '{"url":"/api/search/jobs","method":"GET","body":{"page":1,"page_size":1}}' -TimeoutSec 5
    if($r.StatusCode -ne 401){$smokeErrors+=("Unauth proxy: expected 401 got "+$r.StatusCode)}
    Write-Host "    Unauth proxy→401 OK" -ForegroundColor Green
  }catch{
    $statusCode=0
    try{$statusCode=$_.Exception.Response.StatusCode.value__}catch{}
    if($statusCode -ne 401){$smokeErrors+=("Unauth proxy: expected 401 got "+$statusCode)}
    else{Write-Host "    Unauth proxy→401 OK" -ForegroundColor Green}
  }

  # ── Pre-check: auth endpoint reachable ─────────────────────────────
  $authEndpointOk=$false
  for($authRetry=0;$authRetry -lt 5;$authRetry++){
    try{
      $preCheck=Invoke-WebRequest "http://127.0.0.1:3000/api/auth/login" -Method POST -UseBasicParsing -Headers @{"Content-Type"="application/json"} -Body '{"email":"x@x","password":"x"}' -TimeoutSec 5
      # Any non-404 response means the route exists — 401/422 are fine, 404 means route missing
      if($preCheck.StatusCode -eq 404){Write-Host ("    Auth route pre-check: 404, retry "+($authRetry+1)+"/5") -ForegroundColor Yellow;Start-Sleep -Seconds 2}
      else{$authEndpointOk=$true;break}
    }catch{
      $sc=0;try{$sc=$_.Exception.Response.StatusCode.value__}catch{}
      if($sc -eq 404){Write-Host ("    Auth route pre-check: 404, retry "+($authRetry+1)+"/5") -ForegroundColor Yellow;Start-Sleep -Seconds 2}
      else{$authEndpointOk=$true;break}
    }
  }
  if(-not $authEndpointOk){$smokeErrors+="Auth endpoint not ready after 5 retries (404)"}

  # Smoke account login
  $smokeEmail="smoke_runner@talentmatch.local"; $smokePass="smoke_test_2026"
  Write-Host ("    Smoke E2E ("+$smokeEmail+")...") -ForegroundColor DarkGray
  $smokeToken=$null
  $loginOk=$false

  # ── Step 1: Login ──────────────────────────────────────────────────
  try{
    $lb=@{email=$smokeEmail;password=$smokePass}|ConvertTo-Json
    $lr=Invoke-RestMethod "http://127.0.0.1:3000/api/auth/login" -Method POST -H @{"Content-Type"="application/json"} -Body $lb -TimeoutSec 10
    $smokeToken=$lr.token;if(-not $smokeToken){throw "No token in response"}
    Write-Host ("      Login OK, role="+$lr.user.role) -ForegroundColor Green
    $loginOk=$true
  }catch{$smokeErrors+=("Auth E2E / login: "+$_.Exception.Message)}

  # ── Step 2: Search via Express platform proxy ────────────────────
  if($loginOk){
    try{
      $ah=@{"Authorization"="Bearer $smokeToken";"Content-Type"="application/json"}
      $jobs=Invoke-RestMethod "http://127.0.0.1:3000/api/platform/storage" -Method POST -Headers $ah -Body (@{url="/api/search/jobs";method="GET";body=@{page=1;page_size=3}}|ConvertTo-Json) -TimeoutSec 10
      $jc=if($jobs.items){$jobs.items.Count}else{0}
      if($jobs.total -le 0){$smokeErrors+=("Jobs total="+$jobs.total)}
      if($jc -ne 3){$smokeErrors+=("Jobs items: exp 3 got "+$jc)}
      Write-Host ("      search: total="+$jobs.total+" items="+$jc) -ForegroundColor Green
    }catch{$smokeErrors+=("Auth E2E / search: "+$_.Exception.Message)}
  }

  # ── Step 3: Skills via Express platform proxy ────────────────────
  if($loginOk){
    try{
      $ah=@{"Authorization"="Bearer $smokeToken";"Content-Type"="application/json"}
      $sk=Invoke-RestMethod "http://127.0.0.1:3000/api/platform/storage" -Method POST -Headers $ah -Body (@{url="/api/analysis/skills";method="GET"}|ConvertTo-Json) -TimeoutSec 10
      $hotSkills=$sk.hot_skills
      $skc=if($hotSkills){$hotSkills.Count}else{0}
      if($skc -eq 0){$smokeErrors+="Skills empty"}
      Write-Host ("      skills: "+$skc) -ForegroundColor Green
    }catch{$smokeErrors+=("Auth E2E / skills: "+$_.Exception.Message)}
  }

  # ── Step 4: User→admin gate check (expect 403) ────────────────────
  if($loginOk){
    try{
      $ah=@{"Authorization"="Bearer $smokeToken";"Content-Type"="application/json"}
      Invoke-RestMethod "http://127.0.0.1:3000/api/platform/storage" -Method POST -Headers $ah -Body (@{url="/api/admin/settings";method="GET"}|ConvertTo-Json) -TimeoutSec 5
      $smokeErrors+="User on admin: expected 403"
    }catch{
      $errMsg=$_.Exception.Message
      if($errMsg -match "(403|Forbidden)"){Write-Host "      user→admin: 403 OK" -ForegroundColor Green}
      else{$smokeErrors+=("User on admin: "+$errMsg)}
    }
  }

  # ── Cleanup: logout ────────────────────────────────────────────────
  if($smokeToken){
    try{
      $lo=@{"Authorization"="Bearer $smokeToken"}
      Invoke-RestMethod "http://127.0.0.1:3000/api/auth/logout" -Method POST -Headers $lo -TimeoutSec 5|Out-Null
      Write-Host "      Smoke logout" -ForegroundColor DarkGray
    }catch{Write-Host "      Smoke logout: (nc)" -ForegroundColor DarkGray}
  }

  if($smokeErrors.Count -eq 0){$smokePassed=$true}
}

# ═══════════════════════════════════════════════════════════════
# 8. Final status
# ═══════════════════════════════════════════════════════════════
if($SkipSmoke){
  Write-Host ""; Write-Host "===================================" -ForegroundColor Yellow
  Write-Host "  Started WITHOUT verification" -ForegroundColor Yellow
  Write-Host "  (XH_SKIP_SMOKE_TEST=true)" -ForegroundColor Yellow
  Write-Host "===================================" -ForegroundColor Yellow
}elseif($smokePassed){
  Write-Host ""; Write-Host "===================================" -ForegroundColor Green
  Write-Host "  System is ready" -ForegroundColor Green
  Write-Host "===================================" -ForegroundColor Green
  Write-Host ""; Write-Host "  Frontend: http://localhost:3000" -ForegroundColor Magenta
  Write-Host "  API:      http://localhost:8080" -ForegroundColor Magenta
  Write-Host "  Java:     http://localhost:8081" -ForegroundColor DarkGray
  Write-Host ("  Python fp:   "+$PyFp) -ForegroundColor DarkGray
  Write-Host ("  Frontend fp: "+$FeFp) -ForegroundColor DarkGray
  Write-Host ("  Java fp:     "+$JavaFp) -ForegroundColor DarkGray
  Write-Host "===================================" -ForegroundColor Green
}else{
  Write-Host ""
  foreach($e in $smokeErrors){Write-Host ("  FAIL: "+$e) -ForegroundColor Red}
  throw "Smoke test failed. Set XH_SKIP_SMOKE_TEST=true to bypass."
}

} catch {
  Write-Host ""
  Write-Host ("START FAILED: " + $_) -ForegroundColor Red
  foreach ($svc in @("frontend", "python", "java")) {
    Write-RuntimeLogTail -Service $svc -Lines 40
  }
  Stop-StartedProcesses
  try {
    if ([Environment]::UserInteractive) {
      Write-Host ""
      Write-Host "Press Enter to close." -ForegroundColor Yellow
      [void](Read-Host)
    }
  } catch {}
  throw
}

Write-Host "Press Ctrl+C to stop monitoring; services continue in the background." -ForegroundColor Green
while($true){Start-Sleep -Seconds 2}
