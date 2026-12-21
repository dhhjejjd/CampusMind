<##
 .SYNOPSIS
   Start the portable CampusMind web demo and open its login page.

 .DESCRIPTION
   This is the supported Windows entry point for the no-Docker demo. It reuses
   local-data, does not create a second server when the web port is healthy,
   and launches the foreground runner in a detached PowerShell window so the
   service is not tied to the calling terminal.
##>
param(
  [int]$Port = 18088,
  [int]$RmiPort = 12199,
  [int]$RmiServicePort = 12200,
  [string]$BindHost = '',
  [string]$RmiHost = '',
  [string]$DataDirectory = '',
  [switch]$CheckOnly,
  [switch]$Foreground
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$effectiveBindHost = if ($BindHost) { $BindHost } elseif ($env:CAMPUS_BIND_HOST) { $env:CAMPUS_BIND_HOST } else { '127.0.0.1' }
$effectiveRmiHost = if ($RmiHost) { $RmiHost } elseif ($env:CAMPUS_RMI_HOST) { $env:CAMPUS_RMI_HOST } elseif ($effectiveBindHost -eq '0.0.0.0') { '127.0.0.1' } else { $effectiveBindHost }
$publicHost = if ($env:CAMPUS_PUBLIC_HOST) { $env:CAMPUS_PUBLIC_HOST } elseif ($effectiveBindHost -eq '0.0.0.0') { '127.0.0.1' } else { $effectiveBindHost }
$url = "http://$publicHost`:$Port/#/login"
if (-not $DataDirectory) { $DataDirectory = Join-Path $root 'local-data' }
$DataDirectory = [IO.Path]::GetFullPath($DataDirectory)

function Test-CampusWeb {
  param([int]$TargetPort)
  try {
    $response = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 -Uri "http://$publicHost`:$TargetPort/"
    return ($response.StatusCode -eq 200 -and $response.Content -match '/ui-dist/assets/index-')
  } catch {
    return $false
  }
}

if (Test-CampusWeb $Port) {
  Write-Host "CampusMind is already running: $url"
  if (-not $CheckOnly) { Start-Process $url }
  exit 0
}

if ($CheckOnly) {
  Write-Error "CampusMind is not running at $url. Run this script without -CheckOnly."
  exit 1
}

$tomcat = Join-Path $root '.runtime/apache-tomcat-10.1.34'
$h2 = Join-Path $root '.runtime/h2.jar'
$war = Join-Path $root 'target/ROOT.war'
foreach ($required in @($tomcat, $h2, $war)) {
  if (-not (Test-Path $required)) { throw "Missing local runtime file: $required. Build the WAR and prepare the runtime first." }
}

if (-not $Foreground) {
  $arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $PSCommandPath,
                 '-Port', [string]$Port, '-BindHost', $effectiveBindHost,
                 '-RmiHost', $effectiveRmiHost, '-Foreground')
  Start-Process powershell.exe -ArgumentList $arguments -WindowStyle Minimized | Out-Null
  $deadline = (Get-Date).AddSeconds(60)
  do {
    Start-Sleep -Milliseconds 500
    if (Test-CampusWeb $Port) {
      Write-Host "CampusMind is ready: $url"
      Start-Process $url
      exit 0
    }
  } while ((Get-Date) -lt $deadline)
  throw "CampusMind did not become ready within 60 seconds. Check .runtime/local-web.log and the port owner."
}

Set-Location $root
$libraryPython = Join-Path $root '.runtime/library-env/Scripts/python.exe'
if (Test-Path $libraryPython) { $env:CAMPUS_LIBRARY_PYTHON = $libraryPython }
& python local_run.py --tomcat $tomcat --h2 $h2 --java java --port $Port --bind-host $effectiveBindHost --rmi-host $effectiveRmiHost --data $DataDirectory --rmi-port $RmiPort --rmi-service-port $RmiServicePort *>> (Join-Path $root ".runtime/local-web-$Port.log")
exit $LASTEXITCODE
