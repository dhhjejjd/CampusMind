<#
 .SYNOPSIS
   One-click Windows launcher for CampusMind (Docker-free).
#>
param(
  [int]$Port = 18088,
  [string]$BindHost = '',
  [string]$RmiHost = '',
  [string]$DataDirectory = '',
  [switch]$SkipBuild,
  [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path $PSScriptRoot).Path
if (-not $env:CAMPUS_ENABLE_FACE) {
  $hasRuntimeFace = (Test-Path (Join-Path $root '.runtime/face-models/anti-spoof-mn3.onnx')) -and (Test-Path (Join-Path $root '.runtime/models/buffalo_l/w600k_r50.onnx'))
  $hasPrivateFace = (Test-Path (Join-Path $root '.private/models/anti-spoof-mn3.onnx')) -and (Test-Path (Join-Path $root '.private/models/insightface/models/buffalo_l/w600k_r50.onnx'))
  $env:CAMPUS_ENABLE_FACE = if ($env:CAMPUS_FULL_AI -eq '1' -or $hasRuntimeFace -or $hasPrivateFace) { '1' } else { '0' }
}
if (-not $DataDirectory) {
  $DataDirectory = if ($Port -eq 18088) { Join-Path $root 'local-data' } else { Join-Path $root ".runtime/local-data-$Port" }
}
$DataDirectory = [IO.Path]::GetFullPath($DataDirectory)
$effectiveBindHost = if ($BindHost) { $BindHost } elseif ($env:CAMPUS_BIND_HOST) { $env:CAMPUS_BIND_HOST } else { '127.0.0.1' }
$effectiveRmiHost = if ($RmiHost) { $RmiHost } elseif ($env:CAMPUS_RMI_HOST) { $env:CAMPUS_RMI_HOST } elseif ($effectiveBindHost -eq '0.0.0.0') { '127.0.0.1' } else { $effectiveBindHost }
$publicHost = if ($env:CAMPUS_PUBLIC_HOST) { $env:CAMPUS_PUBLIC_HOST } elseif ($effectiveBindHost -eq '0.0.0.0') { '127.0.0.1' } else { $effectiveBindHost }
$url = "http://$publicHost`:$Port/#/login"
$stdoutLog = Join-Path $root ".runtime/startup-$Port.out.log"
$stderrLog = Join-Path $root ".runtime/startup-$Port.err.log"

function Test-CampusWeb {
  param([int]$TargetPort)
  try {
    $response = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 -Uri "http://$publicHost`:$TargetPort/"
    return ($response.StatusCode -eq 200 -and $response.Content -match '/ui-dist/assets/index-')
  } catch { return $false }
}

function Invoke-Checked {
  param([string]$File, [string[]]$Arguments)
  & $File @Arguments
  if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $File $($Arguments -join ' ')" }
}

function Find-FreePort {
  param([int]$Start)
  for ($candidate = $Start; $candidate -lt ($Start + 100); $candidate++) {
    if (-not (Get-NetTCPConnection -LocalPort $candidate -ErrorAction SilentlyContinue)) { return $candidate }
  }
  throw "No free local port found near $Start."
}

function Test-NeedsUiBuild {
  $distIdx = Join-Path $root 'src\main\webapp\ui-dist\index.html'
  if (-not (Test-Path $distIdx)) { return $true }
  $distTime = (Get-Item $distIdx).LastWriteTimeUtc
  $watchPaths = @(
    (Join-Path $root 'ui\src\GeoScene.ts'),
    (Join-Path $root 'ui\src\CampusMap.vue'),
    (Join-Path $root 'ui\src\style.css')
  )
  foreach ($wp in $watchPaths) {
    if ((Test-Path $wp) -and ((Get-Item $wp).LastWriteTimeUtc -gt $distTime)) {
      return $true
    }
  }
  return $false
}

function Test-NeedsSync {
  $warPath = Join-Path $root 'target\ROOT.war'
  $warStamp = Join-Path $DataDirectory '.war.stamp'
  if ((Test-Path $warPath) -and ((-not (Test-Path $warStamp)) -or ((Get-Item $warPath).LastWriteTimeUtc -gt (Get-Item $warStamp).LastWriteTimeUtc))) {
    return $true
  }
  $cacheIdx = Join-Path $DataDirectory 'webapp-cache\ui-dist\index.html'
  $distIdx = Join-Path $root 'src\main\webapp\ui-dist\index.html'
  if ((Test-Path $distIdx) -and (Test-Path $cacheIdx)) {
    if ((Get-Item $distIdx).LastWriteTimeUtc -gt (Get-Item $cacheIdx).LastWriteTimeUtc) { return $true }
  }
  $glbSrc = Join-Path $root 'src\main\webapp\assets\campus-world-v3.glb'
  $glbDst = Join-Path $DataDirectory 'webapp-cache\assets\campus-world-v3.glb'
  if ((Test-Path $glbSrc) -and ((-not (Test-Path $glbDst)) -or ((Get-Item $glbSrc).LastWriteTimeUtc -gt (Get-Item $glbDst).LastWriteTimeUtc))) {
    return $true
  }
  return $false
}

$war = Join-Path $root 'target/ROOT.war'
$needsWar = (-not $SkipBuild) -and (-not (Test-Path $war))
$needsUi = (-not $SkipBuild) -and ($needsWar -or (Test-NeedsUiBuild))
$needsRestart = $needsWar -or $needsUi -or (Test-NeedsSync)

if ((Test-CampusWeb $Port) -and (-not $needsRestart)) {
  Write-Host "CampusMind is already running: $url"
  if (-not $CheckOnly) { Start-Process $url }
  exit 0
}
if ($CheckOnly) {
  if (Test-CampusWeb $Port) { exit 0 }
  Write-Error "CampusMind is not running at $url"
  exit 1
}

if ($needsRestart -and (Test-CampusWeb $Port)) {
  Write-Host "Detected updated UI / 3D campus files. Stopping old server..."
  $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
  if ($listener) {
    Stop-Process -Id $listener[0].OwningProcess -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 800
  }
}

$dataPattern = [regex]::Escape($DataDirectory)
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object {
    ($_.Name -eq 'java.exe' -and $_.CommandLine -match 'org\.h2\.tools\.Server|campus\.(?:infra\.)?Eligibility|org\.apache\.catalina\.startup\.Bootstrap' -and $_.CommandLine -match $dataPattern) -or
    ($_.Name -eq 'python.exe' -and $_.CommandLine -match 'local_run\.py' -and $_.CommandLine -match $dataPattern)
  } |
  ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
  }

if (-not (Get-Command java -ErrorAction SilentlyContinue)) {
  throw 'Java was not found. Install JDK 17 or add java.exe to PATH.'
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  throw 'Python 3 was not found. Install Python 3 or add python.exe to PATH.'
}

if ($needsUi) {
  if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    throw 'Node.js was not found. Install Node.js 22 or provide target/ROOT.war.'
  }
  if (-not (Test-Path (Join-Path $root 'node_modules'))) {
    Write-Host 'Installing locked frontend dependencies...'
    Invoke-Checked 'npm.cmd' @('ci','--no-audit','--no-fund')
  }
  Write-Host 'Building frontend (fast Vite build)...'
  Invoke-Checked 'npm.cmd' @('run','build')
}
if ($needsWar) {
  Write-Host 'Building WAR with the project-local Maven wrapper...'
  Invoke-Checked (Join-Path $root 'mvnw.cmd') @('-q','-DskipTests','package')
}
if (-not (Test-Path $war)) {
  throw "Missing $war. Run npm run build and .\mvnw.cmd package first."
}

$tomcat = Join-Path $root '.runtime/apache-tomcat-10.1.34'
$h2 = Join-Path $root '.runtime/h2.jar'
$startDemo = Join-Path $root 'start-demo.ps1'
$runtimeReady = (Test-Path (Join-Path $tomcat 'bin/bootstrap.jar')) -and (Test-Path $h2)

New-Item -ItemType Directory -Force (Split-Path $stdoutLog) | Out-Null
$rmi = Find-FreePort 12199
$rmiService = Find-FreePort ($rmi + 1)
$args = @('-NoProfile','-ExecutionPolicy','Bypass','-File',$startDemo,
          '-Java','java','-Port',[string]$Port,'-RmiPort',[string]$rmi,
          '-RmiServicePort',[string]$rmiService,'-BindHost',$effectiveBindHost,
          '-RmiHost',$effectiveRmiHost,'-DataDirectory',$DataDirectory)
if ($runtimeReady) {
  $args += @('-TomcatHome',$tomcat,'-H2Jar',$h2)
} else {
  Write-Host 'Preparing verified portable Tomcat and H2. Docker is not used.'
}
Write-Host 'Starting CampusMind backend...'
if (Test-Path $stdoutLog) { Remove-Item -Force $stdoutLog -ErrorAction SilentlyContinue }
if (Test-Path $stderrLog) { Remove-Item -Force $stderrLog -ErrorAction SilentlyContinue }
$launcherProc = Start-Process powershell.exe -ArgumentList $args -WindowStyle Minimized -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog -PassThru

$startedAt = Get-Date
$deadline = $startedAt.AddSeconds(150)
$nextTick = $startedAt.AddSeconds(5)
do {
  Start-Sleep -Milliseconds 600
  if (Test-CampusWeb $Port) {
    $elapsed = [int]((Get-Date) - $startedAt).TotalSeconds
    Write-Host "CampusMind is ready in ${elapsed}s: $url"
    Start-Process $url
    exit 0
  }
  if ($launcherProc.HasExited -or ((Test-Path $stderrLog) -and (Select-String -Path $stderrLog -Pattern 'Context\[\]\u542f\u52a8\u5931\u8d25|Context \[\] startup failed' -Quiet -ErrorAction SilentlyContinue))) {
    & (Join-Path $root 'stop-campus.ps1') -Port $Port -DataDirectory $DataDirectory | Out-Null
    break
  }
  if ((Get-Date) -ge $nextTick) {
    $elapsed = [int]((Get-Date) - $startedAt).TotalSeconds
    Write-Host "Waiting for CampusMind... (${elapsed}s)"
    $nextTick = (Get-Date).AddSeconds(5)
  }
} while ((Get-Date) -lt $deadline)

$outTail = if (Test-Path $stdoutLog) { (Get-Content $stdoutLog -Tail 12) -join [Environment]::NewLine } else { 'no stdout log' }
$errTail = if (Test-Path $stderrLog) { (Get-Content $stderrLog -Tail 12) -join [Environment]::NewLine } else { 'no stderr log' }
throw "CampusMind did not become ready within 150 seconds. Logs: $stdoutLog and $stderrLog`n$outTail`n$errTail"
