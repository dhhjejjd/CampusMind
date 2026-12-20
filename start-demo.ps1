param([string]$Java = "java", [string]$TomcatHome, [string]$H2Jar, [int]$Port = 18088, [string]$DataDirectory)
$ErrorActionPreference = 'Stop'
$runtime = Join-Path $PSScriptRoot '.runtime'
New-Item -ItemType Directory -Force $runtime | Out-Null
function Get-VerifiedFile($Url, $Destination, $Expected) {
    $tmp = "$Destination.download"
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        if (Test-Path -LiteralPath $Destination) {
            if ((Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash -eq $Expected) { return }
            [IO.File]::Delete($Destination)
        }
        if (Test-Path -LiteralPath $tmp) { [IO.File]::Delete($tmp) }
        try {
            Invoke-WebRequest $Url -OutFile $tmp -UseBasicParsing
            if ((Get-FileHash -LiteralPath $tmp -Algorithm SHA256).Hash -eq $Expected) {
                Move-Item -LiteralPath $tmp -Destination $Destination -Force
                return
            }
        } catch {
            if ($attempt -eq 3) { throw }
        }
        if (Test-Path -LiteralPath $tmp) { [IO.File]::Delete($tmp) }
        if ($attempt -lt 3) { Start-Sleep -Seconds ($attempt * 2) }
    }
    throw "Checksum mismatch after 3 downloads: $Destination"
}
if (!$TomcatHome) {
    $archive = Join-Path $runtime 'tomcat.zip'
    Get-VerifiedFile 'https://repo.maven.apache.org/maven2/org/apache/tomcat/tomcat/10.1.34/tomcat-10.1.34.zip' $archive '35027460556940E182EBCDA21AEAE58A1711029383C5499DCB08EFDEAEFE51CE'
    $TomcatHome = Join-Path $runtime 'apache-tomcat-10.1.34'
    if (!(Test-Path (Join-Path $TomcatHome 'bin/bootstrap.jar'))) { Expand-Archive -LiteralPath $archive -DestinationPath $runtime -Force }
}
if (!$H2Jar) {
    $H2Jar = Join-Path $runtime 'h2.jar'
    Get-VerifiedFile 'https://repo.maven.apache.org/maven2/com/h2database/h2/2.3.232/h2-2.3.232.jar' $H2Jar '8DAE62D22DB8982C3DCB3826EDB9C727C5D302063A67EEF7D63D82DE401F07D3'
}
if (!$DataDirectory) { $DataDirectory = Join-Path $PSScriptRoot 'local-data' }
if (!$env:CAMPUS_LIBRARY_PYTHON -and !$env:CAMPUS_AI_URL) {
    $libraryPython = Join-Path $runtime 'library-env/Scripts/python.exe'
    if (!(Test-Path -LiteralPath $libraryPython)) {
        & python -m venv (Join-Path $runtime 'library-env')
        if ($LASTEXITCODE) { throw 'Library venv creation failed' }
    }
    if (!(Test-Path -LiteralPath (Join-Path (Split-Path $libraryPython) 'pip.exe'))) {
        & $libraryPython -m ensurepip --upgrade
        if ($LASTEXITCODE) { throw 'Library pip bootstrap failed' }
    }
    & $libraryPython -m pip install --disable-pip-version-check -r (Join-Path $PSScriptRoot 'ai-service/portable-requirements.txt')
    if ($LASTEXITCODE) { throw 'Document service installation failed' }
    $env:CAMPUS_LIBRARY_PYTHON = $libraryPython
}
& python (Join-Path $PSScriptRoot 'local_run.py') --tomcat $TomcatHome --h2 $H2Jar --java $Java --port $Port --data $DataDirectory --rmi-port 12199 --rmi-service-port 12200
exit $LASTEXITCODE
