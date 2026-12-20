<##
Portable project diagnostic for Windows development and classroom demos.
It reports prerequisites and the loopback web health without reading or
printing credentials. Exit code is non-zero when a required check fails.
##>
param(
  [int]$Port = 18088,
  [switch]$Json
)

$ErrorActionPreference = 'SilentlyContinue'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$checks = [ordered]@{}

function Add-Check([string]$Name, [bool]$Ok, [string]$Detail) {
  $checks[$Name] = [ordered]@{ ok = $Ok; detail = $Detail }
}

$javaPath = Get-Command java -ErrorAction SilentlyContinue
$javaDetail = if ($javaPath) { $javaPath.Source } else { 'java is not on PATH' }
Add-Check 'java' ([bool]$javaPath) ([string]$javaDetail)

$mavenPath = Join-Path $root 'mvnw.cmd'
$mavenReady = (Test-Path $mavenPath) -and (Test-Path (Join-Path $root '.runtime/apache-maven-3.10.3/bin/mvn.cmd'))
$mavenDetail = if ($mavenReady) { 'project-local Maven wrapper is ready' } else { 'run mvnw.cmd to bootstrap Maven' }
Add-Check 'maven' $mavenReady $mavenDetail

$nodePath = Get-Command node -ErrorAction SilentlyContinue
$nodeDetail = if ($nodePath) { (& node --version 2>&1 | Select-Object -First 1) } else { 'node is not on PATH' }
Add-Check 'node' ([bool]$nodePath) ([string]$nodeDetail)

$war = Join-Path $root 'target/ROOT.war'
Add-Check 'war' (Test-Path $war) ([string]$war)

$url = "http://127.0.0.1:$Port/"
try {
  $response = Invoke-WebRequest -UseBasicParsing -TimeoutSec 4 -Uri $url
  $valid = $response.StatusCode -eq 200 -and $response.Content -match '/ui-dist/assets/index-'
  Add-Check 'web' $valid ("HTTP $($response.StatusCode) $url")
} catch {
  Add-Check 'web' $false $_.Exception.Message
}

$required = @('java','maven','node','war','web')
$ok = @($required | Where-Object { -not $checks[$_].ok }).Count -eq 0
$result = [ordered]@{ ok = $ok; root = $root; checks = $checks }
if ($Json) {
  $result | ConvertTo-Json -Depth 5
} else {
  foreach ($name in $checks.Keys) {
    $mark = if ($checks[$name].ok) { 'PASS' } else { 'FAIL' }
    Write-Host ("[{0}] {1}: {2}" -f $mark, $name, $checks[$name].detail)
  }
  Write-Host ("Overall: " + $(if ($ok) { 'PASS' } else { 'FAIL' }))
}
if (-not $ok) { exit 1 }
