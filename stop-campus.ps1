param(
  [ValidateRange(1, 65535)][int]$Port = 18088,
  [switch]$Quiet
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path $PSScriptRoot).Path
$markerPath = Join-Path $root ".runtime/instance-$Port.json"
$launcherScript = (Join-Path $root ".runtime/launcher-$Port.ps1").Replace('/', '\').ToLowerInvariant()
$startDemo = (Join-Path $root 'start-demo.ps1').Replace('/', '\').ToLowerInvariant()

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
    if ([string]::Equals($Tokens[$index], $Option, [StringComparison]::OrdinalIgnoreCase)) {
      if ([string]::Equals((Normalize-CommandPath $Tokens[$index + 1]), $expected,
          [StringComparison]::OrdinalIgnoreCase)) {
        return $true
      }
    }
  }
  return $false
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

function Test-CommandJavaTomcatBase {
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

function Test-CommandTomcatClasspath {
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

function Test-RecordedRolePath {
  param([string]$CommandLine, [string[]]$Tokens, [string]$DataDirectory, $Marker)
  if ($CommandLine -match 'org\.h2\.tools\.Server') {
    return Test-CommandOptionPath $Tokens '-baseDir' $DataDirectory
  }
  if ($CommandLine -match 'local_run\.py') {
    return Test-CommandOptionPath $Tokens '--data' $DataDirectory
  }
  if ($CommandLine -match 'org\.apache\.catalina\.startup\.Bootstrap') {
    return Test-CommandJavaTomcatBase $Tokens $DataDirectory
  }
  if ($CommandLine -match 'campus\.model\.Eligibility') {
    $rmiPort = [int]$Marker.rmiPort
    $rmiServicePort = [int]$Marker.rmiServicePort
    return $rmiPort -gt 0 -and $rmiServicePort -gt 0 -and
      (Test-CommandJavaIntegerProperty $Tokens '-Dcampus.rmiPort=' $rmiPort) -and
      (Test-CommandJavaIntegerProperty $Tokens '-Dcampus.rmiServicePort=' $rmiServicePort) -and
      (Test-CommandTomcatClasspath $CommandLine $DataDirectory)
  }
  return $false
}

function Stop-ProcessId {
  param([int]$ProcessId)
  Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
  for ($attempt = 0; $attempt -lt 30; $attempt++) {
    if (-not (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)) { return $true }
    Start-Sleep -Milliseconds 100
  }
  return $false
}

function Get-RecordedTargets {
  param($Marker, [bool]$SafeDataDirectory, [string]$DataDirectory)
  $targets = @{}
  $processes = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
  foreach ($candidate in $processes) {
    $commandLine = [string]$candidate.CommandLine
    $tokens = @(Get-CommandTokens $commandLine)
    if ($candidate.Name -in @('powershell.exe', 'pwsh.exe') -and
        (Test-CommandOptionPath $tokens '-File' $launcherScript)) {
      $targets[[int]$candidate.ProcessId] = $true
      continue
    }
    if ($SafeDataDirectory -and
        $candidate.Name -in @('java.exe', 'javaw.exe', 'python.exe', 'pythonw.exe') -and
        (Test-RecordedRolePath $commandLine $tokens $DataDirectory $Marker)) {
      $targets[[int]$candidate.ProcessId] = $true
    }
  }
  if ([int]$Marker.wrapperPid -gt 0) {
    $record = $processes | Where-Object { [int]$_.ProcessId -eq [int]$Marker.wrapperPid } | Select-Object -First 1
    if ($record -and (
        (Test-CommandOptionPath @(Get-CommandTokens ([string]$record.CommandLine)) '-File' $launcherScript) -or
        (Test-CommandOptionPath @(Get-CommandTokens ([string]$record.CommandLine)) '-File' $startDemo))) {
      $targets[[int]$Marker.wrapperPid] = $true
    }
  }
  return @($targets.Keys)
}

function Test-PortClosed {
  return $null -eq (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1)
}

try {
  $marker = $null
  if (Test-Path -LiteralPath $markerPath) {
    try {
      $candidate = Get-Content -LiteralPath $markerPath -Raw | ConvertFrom-Json
      if ([int]$candidate.schema -eq 1 -and [int]$candidate.port -eq $Port -and
          [string]::Equals([IO.Path]::GetFullPath([string]$candidate.root), $root, [StringComparison]::OrdinalIgnoreCase)) {
        $marker = $candidate
      }
    } catch {
      $marker = $null
    }
  }

  if ($marker) {
    $dataDirectory = [string]$marker.dataDirectory
    $safeDataDirectory = $false
    if ($dataDirectory) {
      try {
        $dataDirectory = [IO.Path]::GetFullPath($dataDirectory)
        $dataRoot = [IO.Path]::GetPathRoot($dataDirectory)
        $safeDataDirectory = $dataDirectory.Length -gt $dataRoot.Length
      } catch {
        $safeDataDirectory = $false
      }
    }

    $markerStarting = [bool]$marker.starting
    $deadline = (Get-Date).AddSeconds(15)
    $quietSince = $null
    $announced = $false
    do {
      # The launcher writes a provisional marker before Process.Start and then
      # replaces it with the real PID. Refresh while that handoff is in flight.
      if ($markerStarting) {
        if (-not (Test-Path -LiteralPath $markerPath)) {
          $markerStarting = $false
        } else {
          try {
            $currentMarker = Get-Content -LiteralPath $markerPath -Raw | ConvertFrom-Json
            if (-not [bool]$currentMarker.starting) {
              $marker = $currentMarker
              $markerStarting = $false
            }
          } catch {
          }
        }
      }

      $targets = @(Get-RecordedTargets $marker $safeDataDirectory $dataDirectory)
      if ($targets.Count -gt 0) {
        $markerStarting = $false
        if (-not $Quiet -and -not $announced) {
          Write-Host "Stopping CampusMind process(es) recorded for port $Port"
          $announced = $true
        }
        $failed = @()
        foreach ($target in $targets) {
          if (-not (Stop-ProcessId ([int]$target))) { $failed += [int]$target }
        }
        if ($failed.Count -gt 0) {
          throw "Unable to stop CampusMind process(es): $($failed -join ', ')."
        }
        $quietSince = $null
      } elseif ($markerStarting) {
        $quietSince = $null
      } elseif (Test-PortClosed) {
        if (-not $quietSince) { $quietSince = Get-Date }
        if (((Get-Date) - $quietSince).TotalMilliseconds -ge 1000) { break }
      } else {
        $quietSince = $null
      }
      Start-Sleep -Milliseconds 250
    } while ((Get-Date) -lt $deadline)

    $remaining = @(Get-RecordedTargets $marker $safeDataDirectory $dataDirectory)
    if (-not (Test-PortClosed) -or $remaining.Count -gt 0) {
      throw "Port $Port or a recorded CampusMind process was still active after the stop deadline."
    }
    Remove-Item -LiteralPath $markerPath -Force -ErrorAction SilentlyContinue
    if (-not $Quiet) { Write-Host "CampusMind stopped on port $Port" }
    exit 0
  }

  $connections = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
  if ($connections.Count -eq 0) {
    if (-not $Quiet) { Write-Host "CampusMind is not running on port $Port" }
    exit 0
  }
  throw "Port $Port has no valid CampusMind instance marker. No process was stopped. Close an older launcher once, then restart with the current entry point."
} catch {
  [Console]::Error.WriteLine($_.Exception.Message)
  exit 1
}
