param([int]$Port = 18088)
$ErrorActionPreference = 'Stop'
try {
  $connections = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop
  foreach ($connection in $connections) {
    $process = Get-Process -Id $connection.OwningProcess -ErrorAction SilentlyContinue
    if ($process) {
      $process | Stop-Process -Force
      Write-Host "Stopped CampusMind process $($process.Id) on port $Port"
    }
  }
} catch {
  Write-Host "No CampusMind listener found on port $Port"
}
