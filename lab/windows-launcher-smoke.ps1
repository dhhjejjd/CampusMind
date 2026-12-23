<#
.SYNOPSIS
  Exercise the supported Windows one-click launcher on an isolated port.

.DESCRIPTION
  Verifies foreign-port refusal, first start through the .cmd entry point,
  health identity, idempotent repeat invocation, safe stop, clean process exit,
  and restart from the retained data directory. CI runs this from a clean
  checkout so the first invocation also performs the locked frontend and WAR
  build and downloads the checksum-verified portable runtime.
#>
param([switch]$ReuseBuild)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$brandedEntries = @(Get-ChildItem -LiteralPath $root -Filter 'CampusMind-*.cmd' -File)
$startEntry = ($brandedEntries | Where-Object { (Get-Content -LiteralPath $_.FullName -Raw) -match 'start-campus\.ps1' } |
  Select-Object -First 1).FullName
$stopEntry = ($brandedEntries | Where-Object { (Get-Content -LiteralPath $_.FullName -Raw) -match 'stop-campus\.ps1' } |
  Select-Object -First 1).FullName
if (-not $startEntry -or -not $stopEntry) { throw 'Could not locate the branded Windows entry points.' }
$startScript = Join-Path $root 'start-campus.ps1'
$stopScript = Join-Path $root 'stop-campus.ps1'
$env:CAMPUS_NO_PAUSE = '1'
$tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\')
$data = Join-Path $tempRoot ("campusmind-launcher-" + [Guid]::NewGuid().ToString('N'))

function Get-FreePort {
  param([int]$Start)
  for ($candidate = $Start; $candidate -lt ($Start + 200); $candidate++) {
    if (-not (Get-NetTCPConnection -LocalPort $candidate -State Listen -ErrorAction SilentlyContinue)) {
      return $candidate
    }
  }
  throw "No free test port found from $Start."
}

function Test-LocalPort {
  param([int]$Port)
  $client = New-Object System.Net.Sockets.TcpClient
  try {
    $async = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
    if (-not $async.AsyncWaitHandle.WaitOne(250)) { return $false }
    $client.EndConnect($async)
    return $true
  } catch {
    return $false
  } finally {
    $client.Close()
  }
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

function Normalize-CommandPath {
  param([string]$Value)
  if (-not $Value) { return '' }
  return $Value.Replace('/', '\').TrimEnd('\')
}

function Test-CommandOptionPath {
  param([string[]]$Tokens, [string]$Option, [string]$Path)
  $expected = Normalize-CommandPath $Path
  if (-not $expected) { return $false }
  for ($index = 0; $index -lt ($Tokens.Count - 1); $index++) {
    if ([string]::Equals($Tokens[$index], $Option, [StringComparison]::OrdinalIgnoreCase) -and
        [string]::Equals((Normalize-CommandPath $Tokens[$index + 1]), $expected,
          [StringComparison]::OrdinalIgnoreCase)) {
      return $true
    }
  }
  return $false
}

function Test-CommandJavaIntegerProperty {
  param([string[]]$Tokens, [string]$Prefix, [int]$Expected)
  $matched = $false
  $value = 0
  foreach ($token in $Tokens) {
    if ($token.StartsWith($Prefix, [StringComparison]::OrdinalIgnoreCase)) {
      $matched = [int]::TryParse($token.Substring($Prefix.Length), [ref]$value)
    }
  }
  return $matched -and $value -eq $Expected
}

function Test-DirectTomcatChild {
  param([string]$Candidate, [string]$DataDirectory)
  try {
    $candidatePath = [IO.Path]::GetFullPath($Candidate)
    $dataPath = [IO.Path]::GetFullPath($DataDirectory).TrimEnd('\')
    $parent = [IO.Path]::GetDirectoryName($candidatePath).TrimEnd('\')
    $leaf = [IO.Path]::GetFileName($candidatePath)
    return [string]::Equals($parent, $dataPath, [StringComparison]::OrdinalIgnoreCase) -and
      $leaf.StartsWith('tomcat-', [StringComparison]::OrdinalIgnoreCase)
  } catch {
    return $false
  }
}

function Test-JavaTomcatBase {
  param([string[]]$Tokens, [string]$DataDirectory)
  $matched = $false
  $candidate = ''
  foreach ($token in $Tokens) {
    if ($token.StartsWith('-Dcatalina.base=', [StringComparison]::OrdinalIgnoreCase)) {
      $matched = $true
      $candidate = $token.Substring('-Dcatalina.base='.Length)
    }
  }
  return $matched -and (Test-DirectTomcatChild $candidate $DataDirectory)
}

function Test-TomcatClasspath {
  param([string]$CommandLine, [string]$DataDirectory)
  $command = $CommandLine.Replace('/', '\')
  $prefix = (Normalize-CommandPath $DataDirectory) + '\tomcat-'
  $offset = 0
  while ($offset -lt $command.Length) {
    $index = $command.IndexOf($prefix, $offset, [StringComparison]::OrdinalIgnoreCase)
    if ($index -lt 0) { return $false }
    $before = if ($index -eq 0) { ' ' } else { $command[$index - 1] }
    $leafStart = $index + $prefix.Length
    if ($leafStart -lt $command.Length -and
        ($before -eq '=' -or $before -eq ';' -or $before -eq '"' -or $before -eq "'" -or
         [char]::IsWhiteSpace($before)) -and
        $command[$leafStart] -ne '\' -and $command[$leafStart] -ne '"' -and
        $command[$leafStart] -ne "'" -and $command[$leafStart] -ne ';' -and
        -not [char]::IsWhiteSpace($command[$leafStart])) {
      $leafEnd = $leafStart
      while ($leafEnd -lt $command.Length -and $command[$leafEnd] -ne '\' -and
          $command[$leafEnd] -ne '"' -and $command[$leafEnd] -ne "'" -and
          $command[$leafEnd] -ne ';' -and -not [char]::IsWhiteSpace($command[$leafEnd])) {
        $leafEnd++
      }
      $workspace = $command.Substring($index, $leafEnd - $index)
      $expectedClasspath = '\webapps\ROOT\WEB-INF\'
      if ($leafEnd + $expectedClasspath.Length -le $command.Length -and
          [string]::Equals($command.Substring($leafEnd, $expectedClasspath.Length),
            $expectedClasspath, [StringComparison]::OrdinalIgnoreCase) -and
          (Test-DirectTomcatChild $workspace $DataDirectory)) {
        return $true
      }
    }
    $offset = $index + 1
  }
  return $false
}

function Test-RecordedRole {
  param([string]$CommandLine, [string[]]$Tokens, [string]$Directory,
        [int]$RmiPort, [int]$RmiServicePort)
  if ($CommandLine -match 'org\.h2\.tools\.Server') {
    return Test-CommandOptionPath $Tokens '-baseDir' $Directory
  }
  if ($CommandLine -match 'local_run\.py') {
    return Test-CommandOptionPath $Tokens '--data' $Directory
  }
  if ($CommandLine -match 'org\.apache\.catalina\.startup\.Bootstrap') {
    return Test-JavaTomcatBase $Tokens $Directory
  }
  if ($CommandLine -match 'campus\.model\.Eligibility') {
    return $RmiPort -gt 0 -and $RmiServicePort -gt 0 -and
      (Test-CommandJavaIntegerProperty $Tokens '-Dcampus.rmiPort=' $RmiPort) -and
      (Test-CommandJavaIntegerProperty $Tokens '-Dcampus.rmiServicePort=' $RmiServicePort) -and
      (Test-TomcatClasspath $CommandLine $Directory)
  }
  return $false
}

function Invoke-CmdEntry {
  param([string]$Entry, [string]$Arguments)
  $previous = $ErrorActionPreference
  try {
    # Windows PowerShell converts native stderr (including npm warnings) into
    # error records. Keep them as captured output instead of aborting the test.
    $ErrorActionPreference = 'Continue'
    $output = & cmd.exe /d /c "chcp 65001>nul & `"$Entry`" $Arguments" 2>&1
    $code = $LASTEXITCODE
  } finally {
    $ErrorActionPreference = $previous
  }
  return [pscustomobject]@{ ExitCode = $code; Output = ($output -join [Environment]::NewLine) }
}

function Assert-Exit {
  param($Result, [int]$Expected, [string]$Label)
  if ($Result.ExitCode -ne $Expected) {
    throw "$Label returned $($Result.ExitCode), expected $Expected.`n$($Result.Output)"
  }
  Write-Host "PASS $Label (exit $Expected)"
}

function Assert-Healthy {
  param([int]$Port)
  $page = Invoke-WebRequest -UseBasicParsing -TimeoutSec 10 -Uri "http://127.0.0.1:$Port/"
  if ($page.StatusCode -ne 200 -or $page.Content -notmatch '/ui-dist/assets/index-') {
    throw 'The web entry did not return the built CampusMind UI.'
  }
  $board = Invoke-WebRequest -UseBasicParsing -TimeoutSec 10 -Uri "http://127.0.0.1:$Port/api/board"
  $payload = $board.Content | ConvertFrom-Json
  if ($board.StatusCode -ne 200 -or $null -eq $payload.events -or $payload.events -isnot [array]) {
    throw 'The public board API did not return an events array.'
  }
  Write-Host "PASS UI and public board identity on port $Port"
}

function Invoke-ExpectedFailure {
  param([string]$File, [string[]]$Arguments)
  $previous = $ErrorActionPreference
  try {
    # Capture native stderr as data while retaining its exit code. Windows
    # PowerShell suppresses redirected stderr under SilentlyContinue.
    $ErrorActionPreference = 'Continue'
    $output = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $File @Arguments 2>&1
    return [pscustomobject]@{ ExitCode = $LASTEXITCODE; Output = ($output -join [Environment]::NewLine) }
  } finally {
    $ErrorActionPreference = $previous
  }
}

function Assert-NoDataProcesses {
  param([string]$Directory, [int]$Port)
  $launcher = Join-Path $root ".runtime/launcher-$Port.ps1"
  $rmiPort = 0
  $rmiServicePort = 0
  if (Test-Path -LiteralPath $launcher) {
    $launcherText = Get-Content -LiteralPath $launcher -Raw
    if ($launcherText -match '-RmiPort\s+(\d+)\s+-RmiServicePort\s+(\d+)') {
      $rmiPort = [int]$Matches[1]
      $rmiServicePort = [int]$Matches[2]
    }
  }
  $left = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $commandLine = [string]$_.CommandLine
    $tokens = @(Get-CommandTokens $commandLine)
    if ($_.Name -in @('powershell.exe', 'pwsh.exe')) {
      return (Test-CommandOptionPath $tokens '-File' $launcher)
    }
    return ($_.Name -in @('java.exe', 'javaw.exe', 'python.exe', 'pythonw.exe') -and
      (Test-RecordedRole $commandLine $tokens $Directory $rmiPort $rmiServicePort))
  })
  if ($left.Count -ne 0) {
    throw "CampusMind left $($left.Count) process(es) tied to its disposable data directory."
  }
  Write-Host 'PASS stop leaves no CampusMind launcher, Java or Python process behind'
}

function Assert-PortClosed {
  param([int]$TargetPort, [string]$Label)
  if ($null -ne (Get-NetTCPConnection -LocalPort $TargetPort -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1)) {
    throw "$Label left port $TargetPort listening."
  }
}

$port = Get-FreePort 18220
$foreignPort = Get-FreePort ($port + 100)
$secondPort = Get-FreePort ($port + 20)
$transitionPort = Get-FreePort ($port + 40)
$foreign = $null
$unrelatedWorker = $null
$unrelatedTomcat = $null
$unrelatedRmi = $null
$transitionLauncher = $null
$transitionStarted = $false
$started = $false

try {
  New-Item -ItemType Directory -Force $data | Out-Null

  # A listener on the chosen port must be rejected without being killed.
  $foreignOut = Join-Path $tempRoot ("campusmind-foreign-" + [Guid]::NewGuid().ToString('N') + '.out')
  $foreignErr = "$foreignOut.err"
  $foreign = Start-Process python -ArgumentList @('-m', 'http.server', [string]$foreignPort, '--bind', '127.0.0.1') `
    -WindowStyle Hidden -PassThru -RedirectStandardOutput $foreignOut -RedirectStandardError $foreignErr
  $foreignDeadline = (Get-Date).AddSeconds(15)
  do {
    Start-Sleep -Milliseconds 200
    if (Test-LocalPort $foreignPort) { break }
  } while ((Get-Date) -lt $foreignDeadline)
  if (-not (Test-LocalPort $foreignPort)) { throw 'Could not start the disposable foreign listener.' }

  $refusedStop = Invoke-ExpectedFailure $stopScript @('-Port', [string]$foreignPort, '-Quiet')
  if ($refusedStop.ExitCode -eq 0 -or $foreign.HasExited) {
    throw "The stop entry did not protect a foreign listener.`n$($refusedStop.Output)"
  }
  Write-Host 'PASS stop refuses a listener not owned by this checkout'

  $refusedStart = Invoke-ExpectedFailure $startScript @(
    '-Port', [string]$foreignPort, '-DataDirectory', (Join-Path $data 'foreign'), '-SkipBuild', '-NoBrowser'
  )
  if ($refusedStart.ExitCode -eq 0 -or $foreign.HasExited) {
    throw "The start entry did not refuse a foreign listener.`n$($refusedStart.Output)"
  }
  Write-Host 'PASS start refuses a foreign listener without stopping it'
  Stop-Process -Id $foreign.Id -Force -ErrorAction SilentlyContinue
  $foreign = $null

  $firstArgs = "-Port $port -DataDirectory `"$data`" -NoBrowser -TimeoutSeconds 300"
  if ($ReuseBuild) { $firstArgs += ' -SkipBuild' }
  $first = Invoke-CmdEntry $startEntry $firstArgs
  Assert-Exit $first 0 'first one-click start'
  $started = $true
  $marker = Get-Content -LiteralPath (Join-Path $root ".runtime/instance-$port.json") -Raw | ConvertFrom-Json
  $wrapperPid = [int]$marker.wrapperPid
  $rmiPort = [int]$marker.rmiPort
  $rmiServicePort = [int]$marker.rmiServicePort
  if (-not (Get-Process -Id $wrapperPid -ErrorAction SilentlyContinue)) { throw 'The instance marker does not name a live wrapper.' }
  Assert-Healthy $port

  # One data directory must have one owner even when the second invocation
  # selects another web port. Refusal must leave the original instance intact.
  $sameData = Invoke-ExpectedFailure $startScript @(
    '-Port', [string]$secondPort, '-DataDirectory', $data, '-SkipBuild', '-NoBrowser'
  )
  if ($sameData.ExitCode -eq 0 -or $sameData.Output -notmatch 'DataDirectory is already used by active CampusMind') {
    throw "A second port did not refuse the active data directory.`n$($sameData.Output)"
  }
  if (-not (Get-Process -Id $wrapperPid -ErrorAction SilentlyContinue)) {
    throw 'The same-data refusal stopped the original launcher.'
  }
  Assert-Healthy $port
  Write-Host 'PASS a second port refuses an active data directory without disturbing its owner'

  $again = Invoke-CmdEntry $startEntry "-Port $port -DataDirectory `"$data`" -SkipBuild -NoBrowser"
  Assert-Exit $again 0 'repeat one-click start'
  $sameMarker = Get-Content -LiteralPath (Join-Path $root ".runtime/instance-$port.json") -Raw | ConvertFrom-Json
  if ([int]$sameMarker.wrapperPid -ne $wrapperPid) { throw 'A repeat invocation started a second instance.' }
  Write-Host 'PASS repeat invocation reuses the same live instance'

  # A path with the instance directory as a string prefix is still a different
  # data directory. Stopping the real instance must not terminate its worker.
  $unrelatedData = Join-Path $data 'other'
  $unrelatedOut = Join-Path $tempRoot ("campusmind-unrelated-" + [Guid]::NewGuid().ToString('N') + '.out')
  $unrelatedErr = "$unrelatedOut.err"
  $unrelatedWorker = Start-Process python -ArgumentList (
    "-c `"import time; time.sleep(300)`" local_run.py --data `"$unrelatedData`""
  ) -WindowStyle Hidden -PassThru -RedirectStandardOutput $unrelatedOut -RedirectStandardError $unrelatedErr
  Start-Sleep -Milliseconds 400
  if ($unrelatedWorker.HasExited) { throw 'Could not start the disposable unrelated worker.' }
  $nestedTomcatBase = Join-Path $data 'tomcat-other\child'
  $unrelatedTomcat = Start-Process python -ArgumentList (
    "-c `"import time; time.sleep(300)`" -Dcatalina.base=`"$nestedTomcatBase`" " +
    "org.apache.catalina.startup.Bootstrap start"
  ) -WindowStyle Hidden -PassThru
  Start-Sleep -Milliseconds 400
  if ($unrelatedTomcat.HasExited) { throw 'Could not start the disposable nested Tomcat process.' }
  $unrelatedRmiPort = Get-FreePort ($port + 150)
  $unrelatedRmiServicePort = Get-FreePort ($unrelatedRmiPort + 1)
  $rmiClasspath = @(
    (Join-Path $nestedTomcatBase 'webapps\ROOT\WEB-INF\classes'),
    (Join-Path $nestedTomcatBase 'webapps\ROOT\WEB-INF\lib\*'),
    (Join-Path $root 'target\classes'),
    (Join-Path $root 'target\ROOT\WEB-INF\lib\*')
  ) -join ';'
  $unrelatedRmiArguments = "-Dcampus.rmi=127.0.0.1 " +
    "-Dcampus.rmiPort=$unrelatedRmiPort -Dcampus.rmiServicePort=$unrelatedRmiServicePort " +
    "-Dcampus.identityJdbc=jdbc:h2:mem:unrelated;DB_CLOSE_DELAY=-1 -Dcampus.identityUser=sa " +
    "-cp `"$rmiClasspath`" campus.model.Eligibility"
  $unrelatedRmi = Start-Process java -ArgumentList $unrelatedRmiArguments -WindowStyle Hidden -PassThru
  $rmiDeadline = (Get-Date).AddSeconds(20)
  do {
    Start-Sleep -Milliseconds 200
    if ($unrelatedRmi.HasExited) { throw 'The disposable unrelated RMI process exited early.' }
  } while ((-not (Test-LocalPort $unrelatedRmiPort) -or
      -not (Test-LocalPort $unrelatedRmiServicePort)) -and (Get-Date) -lt $rmiDeadline)
  if (-not (Test-LocalPort $unrelatedRmiPort) -or -not (Test-LocalPort $unrelatedRmiServicePort)) {
    throw 'Could not start the disposable unrelated RMI process.'
  }

  $stopped = Invoke-CmdEntry $stopEntry "-Port $port"
  Assert-Exit $stopped 0 'one-click stop'
  $started = $false
  if ($unrelatedWorker.HasExited -or $unrelatedTomcat.HasExited -or $unrelatedRmi.HasExited -or
      -not (Test-LocalPort $unrelatedRmiPort) -or -not (Test-LocalPort $unrelatedRmiServicePort)) {
    throw 'Stopping the recorded instance terminated an unrelated process using a similar path.'
  }
  Write-Host 'PASS stop keeps a similar-path worker, nested Tomcat and unrelated RMI alive'
  Stop-Process -Id $unrelatedWorker.Id -Force -ErrorAction SilentlyContinue
  $unrelatedWorker = $null
  Stop-Process -Id $unrelatedTomcat.Id -Force -ErrorAction SilentlyContinue
  $unrelatedTomcat = $null
  Stop-Process -Id $unrelatedRmi.Id -Force -ErrorAction SilentlyContinue
  $unrelatedRmi = $null
  if (Test-LocalPort $port) { throw 'The web port is still accepting connections after stop.' }
  Assert-PortClosed $rmiPort 'The stop entry'
  Assert-PortClosed $rmiServicePort 'The stop entry'
  if (Test-Path -LiteralPath (Join-Path $root ".runtime/instance-$port.json")) { throw 'The instance marker was not removed.' }
  Assert-NoDataProcesses $data $port

  # The timeout path must clean its own children and still return non-zero to
  # the .cmd caller; invoking a script with exit inside the same host would
  # otherwise terminate the launcher as success before reporting the failure.
  $timeoutData = Join-Path $data 'timeout'
  $timedOut = Invoke-CmdEntry $startEntry "-Port $port -DataDirectory `"$timeoutData`" -SkipBuild -NoBrowser -TimeoutSeconds 10"
  if ($timedOut.ExitCode -eq 0 -or $timedOut.Output -notmatch 'did not become ready within 10 seconds') {
    throw "The timeout path did not report a non-zero launcher failure.`n$($timedOut.Output)"
  }
  if (Test-LocalPort $port) { throw 'The timeout path left the web port listening.' }
  $launcherText = Get-Content -LiteralPath (Join-Path $root ".runtime/launcher-$port.ps1") -Raw
  if ($launcherText -notmatch '-RmiPort\s+(\d+)\s+-RmiServicePort\s+(\d+)') {
    throw 'The timeout launcher did not record its isolated RMI ports.'
  }
  Assert-PortClosed ([int]$Matches[1]) 'The timeout path'
  Assert-PortClosed ([int]$Matches[2]) 'The timeout path'
  Assert-NoDataProcesses $timeoutData $port
  Write-Host 'PASS startup timeout reports failure and cleans its children'

  # A marker exists before Tomcat is healthy. A concurrent invocation on the
  # same port and data directory must honor that marker instead of overwriting
  # it or treating the starting instance's H2 process as an orphan.
  $transitionData = Join-Path $data 'transition'
  $transitionOut = Join-Path $tempRoot ("campusmind-transition-" + [Guid]::NewGuid().ToString('N') + '.out')
  $transitionErr = "$transitionOut.err"
  $transitionArguments = "-NoProfile -ExecutionPolicy Bypass -File `"$startScript`" " +
    "-Port $transitionPort -DataDirectory `"$transitionData`" -SkipBuild -NoBrowser -TimeoutSeconds 180"
  $transitionLauncher = Start-Process powershell.exe -ArgumentList $transitionArguments `
    -WindowStyle Hidden -PassThru -RedirectStandardOutput $transitionOut -RedirectStandardError $transitionErr
  $transitionMarkerPath = Join-Path $root ".runtime/instance-$transitionPort.json"
  $transitionDeadline = (Get-Date).AddSeconds(30)
  $transitionMarker = $null
  do {
    Start-Sleep -Milliseconds 200
    if (Test-Path -LiteralPath $transitionMarkerPath) {
      try {
        $candidateMarker = Get-Content -LiteralPath $transitionMarkerPath -Raw | ConvertFrom-Json
        if (-not [bool]$candidateMarker.starting -and [int]$candidateMarker.wrapperPid -gt 0) {
          $transitionMarker = $candidateMarker
        }
      } catch {
      }
    }
  } while ($null -eq $transitionMarker -and (Get-Date) -lt $transitionDeadline)
  if ($null -eq $transitionMarker) { throw 'The transitional launcher did not publish its marker.' }
  $transitionStarted = $true
  $transitionPid = [int]$transitionMarker.wrapperPid
  if (-not (Get-Process -Id $transitionPid -ErrorAction SilentlyContinue)) {
    throw 'The transitional marker does not name a live wrapper.'
  }
  $concurrent = Invoke-ExpectedFailure $startScript @(
    '-Port', [string]$transitionPort, '-DataDirectory', $transitionData, '-SkipBuild', '-NoBrowser'
  )
  if ($concurrent.ExitCode -eq 0 -or
      $concurrent.Output -notmatch 'DataDirectory is already used by active CampusMind') {
    throw "A concurrent same-port invocation did not honor the starting marker.`n$($concurrent.Output)"
  }
  $unchangedMarker = Get-Content -LiteralPath $transitionMarkerPath -Raw | ConvertFrom-Json
  if ([int]$unchangedMarker.wrapperPid -ne $transitionPid -or
      -not (Get-Process -Id $transitionPid -ErrorAction SilentlyContinue)) {
    throw 'The concurrent invocation overwrote or stopped the transitional instance.'
  }
  $transitionStop = Invoke-CmdEntry $stopEntry "-Port $transitionPort"
  Assert-Exit $transitionStop 0 'transitional instance stop'
  $transitionStarted = $false
  if (-not $transitionLauncher.WaitForExit(30000)) {
    throw 'The transitional launcher did not finish after its wrapper stopped.'
  }
  $transitionLauncher = $null
  Assert-NoDataProcesses $transitionData $transitionPort
  Write-Host 'PASS a concurrent same-port start honors the live starting marker'

  $restart = Invoke-CmdEntry $startEntry "-Port $port -DataDirectory `"$data`" -SkipBuild -NoBrowser -TimeoutSeconds 180"
  Assert-Exit $restart 0 'restart after stop'
  $started = $true
  Assert-Healthy $port
  Write-Host 'PASS retained data directory restarts after a clean stop'
} finally {
  if ($started) {
    $cleanup = Invoke-CmdEntry $stopEntry "-Port $port"
    if ($cleanup.ExitCode -ne 0) { Write-Warning "Final stop failed: $($cleanup.Output)" }
  }
  if ($transitionStarted) {
    $cleanup = Invoke-CmdEntry $stopEntry "-Port $transitionPort"
    if ($cleanup.ExitCode -ne 0) { Write-Warning "Transitional cleanup failed: $($cleanup.Output)" }
  }
  if ($transitionLauncher -and -not $transitionLauncher.HasExited) {
    Stop-Process -Id $transitionLauncher.Id -Force -ErrorAction SilentlyContinue
  }
  if ($foreign -and -not $foreign.HasExited) {
    Stop-Process -Id $foreign.Id -Force -ErrorAction SilentlyContinue
  }
  if ($unrelatedWorker -and -not $unrelatedWorker.HasExited) {
    Stop-Process -Id $unrelatedWorker.Id -Force -ErrorAction SilentlyContinue
  }
  if ($unrelatedTomcat -and -not $unrelatedTomcat.HasExited) {
    Stop-Process -Id $unrelatedTomcat.Id -Force -ErrorAction SilentlyContinue
  }
  if ($unrelatedRmi -and -not $unrelatedRmi.HasExited) {
    Stop-Process -Id $unrelatedRmi.Id -Force -ErrorAction SilentlyContinue
  }
  if (Test-Path -LiteralPath $data) {
    $resolvedData = [IO.Path]::GetFullPath($data)
    if ($resolvedData.StartsWith($tempRoot + '\', [StringComparison]::OrdinalIgnoreCase) -and
        (Split-Path $resolvedData -Leaf).StartsWith('campusmind-launcher-')) {
      Remove-Item -LiteralPath $resolvedData -Recurse -Force -ErrorAction SilentlyContinue
    }
  }
}

Write-Host 'PASS Windows one-click launcher lifecycle acceptance'
