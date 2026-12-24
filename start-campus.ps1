<#
 .SYNOPSIS
   One-click Windows launcher for the Docker-free CampusMind demo.

 .DESCRIPTION
   Builds the local UI/WAR when missing or stale, prepares the verified portable
   Tomcat and H2 runtime, starts a detached service, and waits until both the
   web application and its public board API identify as healthy.
#>
param(
  [ValidateRange(1, 65535)][int]$Port = 18088,
  [string]$BindHost = '',
  [string]$RmiHost = '',
  [string]$DataDirectory = '',
  [ValidateRange(10, 900)][int]$TimeoutSeconds = 240,
  [switch]$SkipBuild,
  [switch]$CheckOnly,
  [switch]$NoBrowser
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
$runtimeDirectory = Join-Path $root '.runtime'
$stdoutLog = Join-Path $runtimeDirectory "startup-$Port.out.log"
$stderrLog = Join-Path $runtimeDirectory "startup-$Port.err.log"
$markerPath = Join-Path $runtimeDirectory "instance-$Port.json"
$launcherScript = Join-Path $runtimeDirectory "launcher-$Port.ps1"

function Test-CampusWeb {
  param([int]$TargetPort, [string]$TargetHost = $publicHost)
  try {
    $page = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 -Uri "http://$TargetHost`:$TargetPort/"
    if ($page.StatusCode -ne 200 -or $page.Content -notmatch '/ui-dist/assets/index-') { return $false }
    $board = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 -Uri "http://$TargetHost`:$TargetPort/api/board"
    if ($board.StatusCode -ne 200) { return $false }
    $payload = $board.Content | ConvertFrom-Json
    return ($null -ne $payload.events -and $payload.events -is [array])
  } catch {
    return $false
  }
}

function Test-PortListening {
  param([int]$TargetPort)
  return $null -ne (Get-NetTCPConnection -LocalPort $TargetPort -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1)
}

function Get-CommandTokens {
  param([string]$CommandLine)
  if (-not $CommandLine) { return @() }
  $tokens = @()
  foreach ($match in [regex]::Matches($CommandLine, '(?:"([^"]*)"|''([^'']*)''|(\S+))')) {
    if ($match.Groups[1].Success) { $tokens += $match.Groups[1].Value }
    elseif ($match.Groups[2].Success) { $tokens += $match.Groups[2].Value }
    else { $tokens += $match.Groups[3].Value }
  }
  return $tokens
}

function Test-CommandOptionPath {
  param([string[]]$Tokens, [string]$Option, [string]$Path)
  if (-not $Path) { return $false }
  $expected = $Path.Replace('/', '\').TrimEnd('\')
  for ($index = 0; $index -lt ($Tokens.Count - 1); $index++) {
    if ([string]::Equals($Tokens[$index], $Option, [StringComparison]::OrdinalIgnoreCase)) {
      if ([string]::Equals($Tokens[$index + 1].Replace('/', '\').TrimEnd('\'), $expected,
          [StringComparison]::OrdinalIgnoreCase)) {
        return $true
      }
    }
  }
  return $false
}

function Invoke-Checked {
  param([string]$File, [string[]]$Arguments)
  & $File @Arguments
  if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $File $($Arguments -join ' ')" }
}

function Find-FreePort {
  param([int]$Start)
  for ($candidate = $Start; $candidate -lt ($Start + 100); $candidate++) {
    if (-not (Test-PortListening $candidate)) { return $candidate }
  }
  throw "No free local port found near $Start."
}

function ConvertTo-PowerShellLiteral {
  param([string]$Value)
  return "'" + $Value.Replace("'", "''") + "'"
}

function Test-WarNeedsBuild {
  param([string]$War)
  if (-not (Test-Path -LiteralPath $War)) { return $true }
  $stamp = (Get-Item -LiteralPath $War).LastWriteTimeUtc
  foreach ($name in @('pom.xml', 'package.json', 'package-lock.json', 'build-ui.cjs',
                       'ui/index.html', 'ui/release.properties', 'ui/tsconfig.json', 'ui/vite.config.ts')) {
    $candidatePath = Join-Path $root $name
    if ((Test-Path -LiteralPath $candidatePath) -and (Get-Item -LiteralPath $candidatePath).LastWriteTimeUtc -gt $stamp) { return $true }
  }
  foreach ($name in @('.mvn', 'src', 'ui/src', 'ui/twin')) {
    $directory = Join-Path $root $name
    if (-not (Test-Path -LiteralPath $directory)) { continue }
    $newer = Get-ChildItem -LiteralPath $directory -Recurse -File | Where-Object {
      $_.FullName -notmatch '\\(node_modules|dist|ui-dist)\\' -and $_.LastWriteTimeUtc -gt $stamp
    } | Select-Object -First 1
    if ($newer) { return $true }
  }
  return $false
}

function Show-StartupFailure {
  param([string]$Message)
  $outTail = if (Test-Path $stdoutLog) { (Get-Content $stdoutLog -Tail 12) -join [Environment]::NewLine } else { 'no stdout log' }
  $errTail = if (Test-Path $stderrLog) { (Get-Content $stderrLog -Tail 12) -join [Environment]::NewLine } else { 'no stderr log' }
  throw "$Message Logs: $stdoutLog and $stderrLog`n$outTail`n$errTail"
}

function Open-CampusBrowser {
  if ($NoBrowser) { return }
  try {
    Start-Process $url
  } catch {
    Write-Warning "CampusMind is running, but Windows could not open the browser. Open $url manually."
  }
}

function Find-ActiveInstanceUsingData {
  if (-not (Test-Path -LiteralPath $runtimeDirectory)) { return $null }
  foreach ($file in Get-ChildItem -LiteralPath $runtimeDirectory -Filter 'instance-*.json' -File -ErrorAction SilentlyContinue) {
    try {
      $other = Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json
      $otherPort = [int]$other.port
      if ([string]::IsNullOrWhiteSpace([string]$other.dataDirectory)) { continue }
      if (-not [string]::Equals([IO.Path]::GetFullPath([string]$other.dataDirectory), $DataDirectory, [StringComparison]::OrdinalIgnoreCase)) { continue }
      if ([bool]$other.starting) { return $otherPort }
      $otherLauncher = Join-Path $runtimeDirectory "launcher-$otherPort.ps1"
      $record = Get-CimInstance Win32_Process -Filter "ProcessId=$([int]$other.wrapperPid)" -ErrorAction SilentlyContinue
      if ($record -and (Test-CommandOptionPath @(Get-CommandTokens ([string]$record.CommandLine)) '-File' $otherLauncher)) {
        return $otherPort
      }
      if (Test-PortListening $otherPort -and (Test-CampusWeb $otherPort ([string]$other.publicHost))) { return $otherPort }
    } catch {
    }
  }
  return $null
}

function Test-LauncherExited {
  param($LauncherProcess)
  try { return $LauncherProcess.HasExited } catch { return $false }
}

function Get-LauncherExitCode {
  param($LauncherProcess)
  try { return [string]$LauncherProcess.ExitCode } catch { return 'unknown' }
}

if (Test-CampusWeb $Port) {
  Write-Host "CampusMind is already running: $url"
  if (-not $CheckOnly) { Open-CampusBrowser }
  exit 0
}
if ($CheckOnly) {
  throw "CampusMind is not healthy at $url"
}
$activeDataPort = Find-ActiveInstanceUsingData
if ($null -ne $activeDataPort) {
  throw "DataDirectory is already used by active CampusMind on port $activeDataPort. No process was stopped."
}
if (Test-PortListening $Port) {
  throw "Port $Port is already used by a service that did not identify as healthy CampusMind. No process was stopped."
}

# A previous launcher can be closed while its child H2 process is still alive.
# Remove only H2 helpers whose command line names this exact data directory.
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object {
    $_.Name -eq 'java.exe' -and $_.CommandLine -match 'org\.h2\.tools\.Server' -and
    (Test-CommandOptionPath @(Get-CommandTokens ([string]$_.CommandLine)) '-baseDir' $DataDirectory)
  } |
  ForEach-Object {
    Write-Host "Cleaning an orphaned local database helper (PID $($_.ProcessId))..."
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
  }

# A previous launcher can be closed while its child H2 process is still alive.
# That orphan keeps local-data/campus.mv.db locked and makes the next double-click
# look like a silent hang.  Only remove H2 processes owned by this project and
# only after the web health check above confirmed that no demo is serving.
$dataPattern = [regex]::Escape($DataDirectory)
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object { $_.Name -eq 'java.exe' -and $_.CommandLine -match 'org\.h2\.tools\.Server' -and $_.CommandLine -match $dataPattern } |
  ForEach-Object {
    Write-Host "Cleaning an orphaned local database helper (PID $($_.ProcessId))..."
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
  }

if (-not (Get-Command java -ErrorAction SilentlyContinue)) {
  throw 'Java was not found. Install JDK 17 or add java.exe to PATH.'
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  throw 'Python 3 was not found. Install Python 3 or add python.exe to PATH.'
}

$war = Join-Path $root 'target/ROOT.war'
$needsBuild = Test-WarNeedsBuild $war
if (-not $SkipBuild -and $needsBuild) {
  if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    throw 'Node.js was not found. Install Node.js 22 or provide target/ROOT.war.'
  }
  if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    throw 'npm was not found. Install Node.js 22 with npm or provide target/ROOT.war.'
  }
  if (-not (Test-Path (Join-Path $root 'node_modules'))) {
    Write-Host 'Installing locked frontend dependencies...'
    Invoke-Checked 'npm.cmd' @('ci', '--no-audit', '--no-fund')
  }
  Write-Host 'Building frontend...'
  Invoke-Checked 'npm.cmd' @('run', 'build')
  Write-Host 'Building WAR with the project-local Maven wrapper...'
  Invoke-Checked (Join-Path $root 'mvnw.cmd') @('-q', '-DskipTests', 'package')
}
if (-not (Test-Path -LiteralPath $war)) {
  throw "Missing $war. Run npm ci, npm run build and .\mvnw.cmd package, or omit -SkipBuild."
}

$tomcat = Join-Path $root '.runtime/apache-tomcat-10.1.34'
$h2 = Join-Path $root '.runtime/h2.jar'
$startDemo = Join-Path $root 'start-demo.ps1'
$runtimeReady = (Test-Path (Join-Path $tomcat 'bin/bootstrap.jar')) -and (Test-Path $h2)

New-Item -ItemType Directory -Force $runtimeDirectory | Out-Null
$rmi = Find-FreePort 12199
$rmiService = Find-FreePort ($rmi + 1)
$invoke = "& $(ConvertTo-PowerShellLiteral $startDemo) -Java 'java' -Port $Port -RmiPort $rmi -RmiServicePort $rmiService " +
  "-BindHost $(ConvertTo-PowerShellLiteral $effectiveBindHost) -RmiHost $(ConvertTo-PowerShellLiteral $effectiveRmiHost) " +
  "-DataDirectory $(ConvertTo-PowerShellLiteral $DataDirectory)"
if ($runtimeReady) {
  $invoke += " -TomcatHome $(ConvertTo-PowerShellLiteral $tomcat) -H2Jar $(ConvertTo-PowerShellLiteral $h2)"
} else {
  Write-Host 'Preparing verified portable Tomcat and H2. Docker is not used.'
}
$launcherBody = @"
`$ErrorActionPreference = 'Stop'
$invoke 1> $(ConvertTo-PowerShellLiteral $stdoutLog) 2> $(ConvertTo-PowerShellLiteral $stderrLog)
"@
Set-Content -LiteralPath $launcherScript -Value $launcherBody -Encoding UTF8

# ShellExecute starts a separate process without inheriting the caller's output
# handles. Direct Start-Process redirection can keep CI and script callers alive
# until the long-running service exits, even after the launcher has returned.
$processInfo = New-Object System.Diagnostics.ProcessStartInfo
$processInfo.FileName = 'powershell.exe'
$processInfo.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$launcherScript`""
$processInfo.WorkingDirectory = $root
$processInfo.UseShellExecute = $true
$processInfo.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Minimized
$marker = [ordered]@{
  schema = 1
  root = $root
  port = $Port
  publicHost = $publicHost
  dataDirectory = $DataDirectory
  rmiPort = $rmi
  rmiServicePort = $rmiService
  wrapperPid = 0
  starting = $true
  startedAt = (Get-Date).ToUniversalTime().ToString('o')
}
$marker | ConvertTo-Json | Set-Content -LiteralPath $markerPath -Encoding UTF8
try {
  $process = [System.Diagnostics.Process]::Start($processInfo)
} catch {
  Remove-Item -LiteralPath $markerPath -Force -ErrorAction SilentlyContinue
  throw
}
if (-not $process) {
  Remove-Item -LiteralPath $markerPath -Force -ErrorAction SilentlyContinue
  throw 'Windows did not start the CampusMind launcher process.'
}
$marker['wrapperPid'] = $process.Id
$marker['starting'] = $false
$marker | ConvertTo-Json | Set-Content -LiteralPath $markerPath -Encoding UTF8

$stopScript = Join-Path $root 'stop-campus.ps1'
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
do {
  Start-Sleep -Milliseconds 750
  if (Test-LauncherExited $process) {
    $cleanup = Start-Process powershell.exe -WindowStyle Hidden -PassThru -Wait -ArgumentList (
      "-NoProfile -ExecutionPolicy Bypass -File `"$stopScript`" -Port $Port -Quiet"
    )
    Show-StartupFailure "CampusMind exited before becoming ready (exit code $(Get-LauncherExitCode $process), cleanup exit $(Get-LauncherExitCode $cleanup))."
  }
  if (Test-CampusWeb $Port) {
    Write-Host "CampusMind is ready without Docker: $url"
    Open-CampusBrowser
    exit 0
  }
} while ((Get-Date) -lt $deadline)

$cleanup = Start-Process powershell.exe -WindowStyle Hidden -PassThru -Wait -ArgumentList (
  "-NoProfile -ExecutionPolicy Bypass -File `"$stopScript`" -Port $Port -Quiet"
)
Show-StartupFailure "CampusMind did not become ready within $TimeoutSeconds seconds (cleanup exit $(Get-LauncherExitCode $cleanup))."
