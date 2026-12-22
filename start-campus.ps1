<##
 .SYNOPSIS
   One-click Windows launcher for the Docker-free CampusMind demo.

 .DESCRIPTION
   Builds the local UI/WAR when needed, prepares the verified portable Tomcat
   and H2 runtime, starts the service in a detached PowerShell process, waits
   for a real HTTP 200 health response, and opens the login page.
##>
param(
  [int]$Port = 18088,
  [string]$BindHost = '',
  [string]$RmiHost = '',
  [string]$DataDirectory = '',
  [switch]$SkipBuild,
  [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
$env:CAMPUS_ENABLE_FACE = if ($env:CAMPUS_ENABLE_FACE) { $env:CAMPUS_ENABLE_FACE } else { '1' }
$root = (Resolve-Path $PSScriptRoot).Path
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

if (Test-CampusWeb $Port) {
  Write-Host "CampusMind is already running: $url"
  if (-not $CheckOnly) { Start-Process $url }
  exit 0
}
if ($CheckOnly) {
  Write-Error "CampusMind is not running at $url"
  exit 1
}

if (-not (Get-Command java -ErrorAction SilentlyContinue)) {
  throw 'Java was not found. Install JDK 17 or add java.exe to PATH.'
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  throw 'Python 3 was not found. Install Python 3 or add python.exe to PATH.'
}

$war = Join-Path $root 'target/ROOT.war'
if (-not $SkipBuild -and -not (Test-Path $war)) {
  if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    throw 'Node.js was not found. Install Node.js 22 or provide target/ROOT.war.'
  }
  if (-not (Test-Path (Join-Path $root 'node_modules'))) {
    Write-Host 'Installing locked frontend dependencies...'
    Invoke-Checked 'npm.cmd' @('ci','--no-audit','--no-fund')
  }
  Write-Host 'Building frontend...'
  Invoke-Checked 'npm.cmd' @('run','build')
  Write-Host 'Building WAR with the project-local Maven wrapper...'
  Invoke-Checked (Join-Path $root 'mvnw.cmd') @('-q','-DskipTests','package')
}
if (-not (Test-Path $war)) {
  throw "?? $war????? npm run build ? .\mvnw.cmd package???? -SkipBuild?"
}

$tomcat = Join-Path $root '.runtime/apache-tomcat-10.1.34'
$h2 = Join-Path $root '.runtime/h2.jar'
$startDemo = Join-Path $root 'start-demo.ps1'
$runtimeReady = (Test-Path (Join-Path $tomcat 'bin/bootstrap.jar')) -and (Test-Path $h2)

New-Item -ItemType Directory -Force (Split-Path $stdoutLog) | Out-Null
if (-not $runtimeReady) {
  Write-Host 'Preparing verified portable Tomcat and H2. Docker is not used.'
  $args = @('-NoProfile','-ExecutionPolicy','Bypass','-File',$startDemo,
            '-Java','java','-Port',[string]$Port,'-BindHost',$effectiveBindHost,'-RmiHost',$effectiveRmiHost,'-DataDirectory',$DataDirectory)
  Start-Process powershell.exe -ArgumentList $args -WindowStyle Minimized -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog | Out-Null
} else {
  $open = Join-Path $root 'lab/open-local.ps1'
  $rmi = Find-FreePort 12199
  $rmiService = Find-FreePort ($rmi + 1)
  $args = @('-NoProfile','-ExecutionPolicy','Bypass','-File',$open,
            '-Port',[string]$Port,'-RmiPort',[string]$rmi,
            '-RmiServicePort',[string]$rmiService,'-BindHost',$effectiveBindHost,'-RmiHost',$effectiveRmiHost,'-DataDirectory',$DataDirectory,'-Foreground')
  Start-Process powershell.exe -ArgumentList $args -WindowStyle Minimized -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog | Out-Null
}

$deadline = (Get-Date).AddSeconds(120)
do {
  Start-Sleep -Milliseconds 750
  if (Test-CampusWeb $Port) {
    Write-Host "CampusMind is ready without Docker: $url"
    Start-Process $url
    exit 0
  }
} while ((Get-Date) -lt $deadline)

$outTail = if (Test-Path $stdoutLog) { (Get-Content $stdoutLog -Tail 12) -join [Environment]::NewLine } else { 'no stdout log' }
$errTail = if (Test-Path $stderrLog) { (Get-Content $stderrLog -Tail 12) -join [Environment]::NewLine } else { 'no stderr log' }
throw "CampusMind did not become ready within 120 seconds. Logs: $stdoutLog and $stderrLog`n$outTail`n$errTail"

\r\n
