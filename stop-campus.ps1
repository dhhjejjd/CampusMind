<#
 .SYNOPSIS
   Stop CampusMind backend, H2, RMI, local_run.py, and auxiliary uvicorn processes tied to this workspace.
#>
param(
  [int]$Port = 18088,
  [string]$DataDirectory = ''
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path $PSScriptRoot).Path
if (-not $DataDirectory) {
  $DataDirectory = if ($Port -eq 18088) { Join-Path $root 'local-data' } else { Join-Path $root ".runtime/local-data-$Port" }
}
$DataDirectory = [IO.Path]::GetFullPath($DataDirectory)
$dataPattern = [regex]::Escape($DataDirectory)
$rootPattern = [regex]::Escape($root)

$allProcs = @()
try {
  $allProcs = @(Get-CimInstance Win32_Process -ErrorAction Stop)
} catch {
  $allProcs = @()
}
$procById = @{}
foreach ($proc in $allProcs) {
  $procById[[int]$proc.ProcessId] = $proc
}

$targets = [ordered]@{}

# 1. Check listener on $Port (guard against killing unrelated services)
$listeners = @()
try {
  $listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop)
} catch {
  $listeners = @()
}
foreach ($conn in $listeners) {
  $pidVal = [int]$conn.OwningProcess
  $proc = $procById[$pidVal]
  if ($proc) {
    $cmd = [string]$proc.CommandLine
    if ($cmd -and $cmd -notmatch 'campus|local_run|tomcat') {
      Write-Error "Port $Port belongs to another process (PID $pidVal, $($proc.Name)); refusing to stop it."
      exit 1
    }
    $targets[[string]$pidVal] = "Tomcat/Web (port $Port)"
  } else {
    $fallbackProc = Get-Process -Id $pidVal -ErrorAction SilentlyContinue
    if ($fallbackProc -and $fallbackProc.ProcessName -match 'java|python') {
      $targets[[string]$pidVal] = "Tomcat/Web (port $Port)"
    }
  }
}

# 2. Match lingering local_run.py, H2, RMI Eligibility, Tomcat, and workspace uvicorn processes
$launcherPids = New-Object System.Collections.Generic.HashSet[int]
foreach ($proc in $allProcs) {
  $pidVal = [int]$proc.ProcessId
  $pidKey = [string]$pidVal
  $name = [string]$proc.Name
  $cmd = [string]$proc.CommandLine
  if (-not $cmd) { continue }

  if ($name -match '^python' -and $cmd -match 'local_run\.py' -and ($cmd -match $dataPattern -or $cmd -match $rootPattern)) {
    [void]$launcherPids.Add($pidVal)
    if (-not $targets.Contains($pidKey)) { $targets[$pidKey] = 'local_run.py' }
  } elseif ($name -eq 'java.exe' -and $cmd -match 'org\.h2\.tools\.Server' -and $cmd -match $dataPattern) {
    if (-not $targets.Contains($pidKey)) { $targets[$pidKey] = 'H2 Server' }
  } elseif ($name -eq 'java.exe' -and $cmd -match 'campus\.(?:infra\.)?Eligibility' -and $cmd -match $dataPattern) {
    if (-not $targets.Contains($pidKey)) { $targets[$pidKey] = 'RMI Eligibility' }
  } elseif ($name -eq 'java.exe' -and $cmd -match 'org\.apache\.catalina\.startup\.Bootstrap' -and $cmd -match $dataPattern) {
    if (-not $targets.Contains($pidKey)) { $targets[$pidKey] = 'Tomcat' }
  } elseif ($cmd -match 'uvicorn' -and $cmd -match 'app:app' -and ($cmd -match $dataPattern -or $cmd -match $rootPattern)) {
    if (-not $targets.Contains($pidKey)) { $targets[$pidKey] = 'AI uvicorn' }
  }
}

# 3. Include direct child uvicorn/java processes spawned by matched local_run.py instances
if ($launcherPids.Count -gt 0) {
  foreach ($proc in $allProcs) {
    $pidVal = [int]$proc.ProcessId
    $pidKey = [string]$pidVal
    $parentId = [int]$proc.ParentProcessId
    if ($launcherPids.Contains($parentId) -and -not $targets.Contains($pidKey)) {
      $cmd = [string]$proc.CommandLine
      if ($cmd -match 'uvicorn|org\.h2\.tools\.Server|campus\.(?:infra\.)?Eligibility|org\.apache\.catalina\.startup\.Bootstrap') {
        $targets[$pidKey] = "Child ($($proc.Name))"
      }
    }
  }
}

if ($targets.Count -eq 0) {
  Write-Host 'CampusMind is not running'
  exit 0
}

foreach ($entry in $targets.GetEnumerator()) {
  Stop-Process -Id ([int]$entry.Key) -Force -ErrorAction SilentlyContinue
  Write-Host "Stopped $($entry.Value) (PID $($entry.Key))"
}
Write-Host 'CampusMind stopped'
