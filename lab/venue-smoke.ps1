param(
    [string]$CampusUrl = $env:CAMPUS_URL,
    [string]$Credentials = $env:CAMPUS_TEST_CREDENTIALS,
    [string]$Output = "venue-smoke-$(Get-Date -Format yyyyMMdd-HHmmss)"
)

$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($CampusUrl)) { $CampusUrl = 'http://127.0.0.1:18088' }
if ([string]::IsNullOrWhiteSpace($Credentials)) { $Credentials = Join-Path $PSScriptRoot '..\demo-data\private-accounts.json' }
# PowerShell users sometimes paste an escaped-looking URL. Normalize it here.
$CampusUrl = $CampusUrl -replace '\\://', '://'
if (-not [IO.Path]::IsPathRooted($Credentials)) {
    $Credentials = Join-Path $PSScriptRoot (Join-Path '..' $Credentials)
}
$Credentials = [IO.Path]::GetFullPath($Credentials)
$Output = [IO.Path]::GetFullPath($Output)

if (-not (Test-Path -LiteralPath $Credentials)) {
    throw "Private test account file not found: $Credentials. Complete deployment or pass -Credentials."
}
$uri = [Uri]$CampusUrl
$portOpen = Test-NetConnection -ComputerName $uri.Host -Port $uri.Port -InformationLevel Quiet
if (-not $portOpen) {
    throw "Cannot connect to $CampusUrl. Start the CampusMind service and retry."
}

$env:CAMPUS_URL = $CampusUrl
$env:CAMPUS_TEST_CREDENTIALS = $Credentials
Write-Host "Starting venue-change smoke test: $CampusUrl"
Write-Host "Evidence directory: $Output"
node (Join-Path $PSScriptRoot 'journey_review.cjs') $Output
if ($LASTEXITCODE -ne 0) { throw "Venue-change smoke test failed. See the console output." }
Write-Host "Smoke test completed. Screenshots and results are in: $Output"
