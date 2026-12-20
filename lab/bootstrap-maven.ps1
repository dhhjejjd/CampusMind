<##
Download the project-local Apache Maven distribution when it is missing.
The archive is verified before extraction and is kept under .runtime, which
is intentionally ignored by Git.
##>
param([switch]$VerifyOnly)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$version = '3.10.3'
$name = "apache-maven-$version-bin.zip"
$url = "https://dlcdn.apache.org/maven/maven-3/$version/binaries/$name"
$checksumUrl = "$url.sha512"
$runtime = Join-Path $root '.runtime'
$mavenHome = Join-Path $runtime "apache-maven-$version"
$archiveDir = Join-Path $runtime 'maven-download'
$archive = Join-Path $archiveDir $name
$checksumFile = Join-Path $archiveDir "$name.sha512"

if ((Test-Path (Join-Path $mavenHome 'bin/mvn.cmd')) -and -not $VerifyOnly) {
  Write-Host "Apache Maven $version is ready at $mavenHome"
  exit 0
}

New-Item -ItemType Directory -Force $archiveDir | Out-Null
if (-not (Test-Path $archive)) { Invoke-WebRequest $url -OutFile $archive }
if (-not (Test-Path $checksumFile)) { Invoke-WebRequest $checksumUrl -OutFile $checksumFile }
$actual = (Get-FileHash $archive -Algorithm SHA512).Hash.ToLowerInvariant()
$expected = ((Get-Content $checksumFile -Raw) -split '\s+')[0].ToLowerInvariant()
if ($actual -ne $expected) { throw "Maven archive SHA-512 mismatch" }
if ($VerifyOnly) {
  Write-Host "Apache Maven $version archive verified"
  exit 0
}
Expand-Archive -LiteralPath $archive -DestinationPath $runtime -Force
if (-not (Test-Path (Join-Path $mavenHome 'bin/mvn.cmd'))) { throw "Maven extraction did not create bin/mvn.cmd" }
Write-Host "Apache Maven $version is ready at $mavenHome"
