param([string]$Java = "java", [string]$TomcatHome, [string]$H2Jar, [int]$Port = 18088, [int]$RmiPort = 12199, [int]$RmiServicePort = 12200, [string]$DataDirectory, [string]$BindHost = '', [string]$RmiHost = '')
$ErrorActionPreference = 'Stop'
$runtime = Join-Path $PSScriptRoot '.runtime'
New-Item -ItemType Directory -Force $runtime | Out-Null
function Initialize-PrivateKey([string]$Path, [string]$Name) {
    $fromEnvironment = [Environment]::GetEnvironmentVariable($Name)
    if ($fromEnvironment) {
        try {
            if ([Convert]::FromBase64String($fromEnvironment).Length -eq 32) { return }
        } catch { }
        throw "Environment variable $Name is not a valid 256-bit key"
    }
    if (Test-Path -LiteralPath $Path) {
        try {
            $candidate = (Get-Content -LiteralPath $Path -Raw -Encoding ASCII).Trim()
            if ([Convert]::FromBase64String($candidate).Length -eq 32) {
                [Environment]::SetEnvironmentVariable($Name, $candidate)
                return
            }
        } catch { }
        Remove-Item -LiteralPath $Path -Force
    }
    $bytes = [byte[]]::new(32)
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
    $generated = [Convert]::ToBase64String($bytes)
    Set-Content -LiteralPath $Path -Value $generated -Encoding ASCII -NoNewline
    $grant = $env:USERNAME + [char]58 + '(R,W)'
    try { & icacls $Path /inheritance:r /grant:r $grant | Out-Null } catch { }
    [Environment]::SetEnvironmentVariable($Name, $generated)
}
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
$faceRoot = Join-Path $runtime 'face-models'
$fullAiSetup = $env:CAMPUS_FULL_AI -eq '1'
$padPath = Join-Path $faceRoot 'anti-spoof-mn3.onnx'
$padExpected = 'c4c99af04603b62d7e44f6f4daeb33e0daeccc696008c0b1d62f6f5cebbb3262'
if ($env:CAMPUS_ENABLE_FACE -eq '1' -and $fullAiSetup) {
    New-Item -ItemType Directory -Force $faceRoot | Out-Null
    $faceVault = if ($env:CAMPUS_FACE_VAULT_DIR) { [IO.Path]::GetFullPath($env:CAMPUS_FACE_VAULT_DIR) } else { Join-Path $runtime 'face-vault' }
    $faceKeyFile = Join-Path $runtime 'face-aes.key'
    $ticketKeyFile = Join-Path $runtime 'face-ticket.key'
    New-Item -ItemType Directory -Force $faceVault | Out-Null
    $env:FACE_VAULT = $faceVault
    if (!(Test-Path $padPath)) {
        & python (Join-Path $PSScriptRoot 'ops/fetch-pad.py') $faceRoot | Tee-Object -Variable padOutput
        if ($LASTEXITCODE) { throw 'Anti-spoof model download failed; face service was not started' }
    }
    $padSha = (Get-FileHash -LiteralPath $padPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($padSha -ne $padExpected) { throw 'Anti-spoof model verification failed; face service was not started' }
    & python (Join-Path $PSScriptRoot 'ops/fetch-face.py') $runtime
    if ($LASTEXITCODE) { throw 'Face model preparation or verification failed; face service was not started' }
    $env:FACE_MODELS = $runtime
    $env:PAD_MODEL = $padPath
    $env:PAD_SHA256 = $padSha
    Initialize-PrivateKey $faceKeyFile 'FACE_AES_KEY'
    Initialize-PrivateKey $ticketKeyFile 'CAMPUS_FACE_TICKET_KEY'
}
elseif ($env:CAMPUS_ENABLE_FACE -eq '1') {
    Write-Warning 'Face models are not prepared in the fast launcher path. The web application will start now. Set CAMPUS_FULL_AI=1 for the optional face/vision provisioning pass.'
}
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
    $requirements = if ($fullAiSetup) { 'requirements.txt' } else { 'portable-requirements.txt' }
    $hasFastApi = $false
    try { & $libraryPython -c "import fastapi,uvicorn" 2>$null; $hasFastApi = ($LASTEXITCODE -eq 0) } catch { $hasFastApi = $false }
    if (-not $hasFastApi -or $fullAiSetup) {
        Write-Host "Preparing optional AI document service ($requirements)..."
        & $libraryPython -m pip install --disable-pip-version-check --prefer-binary -r (Join-Path $PSScriptRoot ('ai-service/' + $requirements))
        if ($LASTEXITCODE) { throw 'Document service installation failed' }
    } else {
        Write-Host 'Using the already prepared portable AI document service.'
    }
    $env:CAMPUS_LIBRARY_PYTHON = $libraryPython
}
$effectiveBindHost = if ($BindHost) { $BindHost } elseif ($env:CAMPUS_BIND_HOST) { $env:CAMPUS_BIND_HOST } else { '127.0.0.1' }
$effectiveRmiHost = if ($RmiHost) { $RmiHost } elseif ($env:CAMPUS_RMI_HOST) { $env:CAMPUS_RMI_HOST } elseif ($effectiveBindHost -eq '0.0.0.0') { '127.0.0.1' } else { $effectiveBindHost }
& python (Join-Path $PSScriptRoot 'local_run.py') --tomcat $TomcatHome --h2 $H2Jar --java $Java --port $Port --bind-host $effectiveBindHost --rmi-host $effectiveRmiHost --data $DataDirectory --rmi-port $RmiPort --rmi-service-port $RmiServicePort
exit $LASTEXITCODE
