param([string]$Java = "java", [string]$TomcatHome, [string]$H2Jar, [int]$Port = 18088, [string]$DataDirectory, [string]$BindHost = '', [string]$RmiHost = '')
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
$faceRoot = Join-Path $runtime 'face-models'
$padPath = Join-Path $faceRoot 'anti-spoof-mn3.onnx'
if ($env:CAMPUS_ENABLE_FACE -eq '1') {
    New-Item -ItemType Directory -Force $faceRoot | Out-Null
    $faceVault = Join-Path $runtime 'face-vault'
    $faceKeyFile = Join-Path $runtime 'face-aes.key'
    New-Item -ItemType Directory -Force $faceVault | Out-Null
    $env:FACE_VAULT = $faceVault
    if (!(Test-Path $padPath)) {
        & python (Join-Path $PSScriptRoot 'ops/fetch-pad.py') $faceRoot | Tee-Object -Variable padOutput
        if ($LASTEXITCODE) { throw '防翻拍模型下载失败，未启动人脸服务' }
        $padSha = ($padOutput | Select-String 'PAD_SHA256=' | Select-Object -Last 1).ToString().Split('=')[1].Trim()
    } else { $padSha = (Get-FileHash $padPath -Algorithm SHA256).Hash.ToLowerInvariant() }
    $env:FACE_MODELS = $faceRoot
    $env:PAD_MODEL = $padPath
    $env:PAD_SHA256 = $padSha
    $env:FACE_ALLOW_MODEL_DOWNLOAD = '1'
    if (!$env:FACE_AES_KEY) {
        if (Test-Path -LiteralPath $faceKeyFile) {
            $env:FACE_AES_KEY = (Get-Content -LiteralPath $faceKeyFile -Raw -Encoding ASCII).Trim()
            try {
                if ([Convert]::FromBase64String($env:FACE_AES_KEY).Length -ne 32) { throw 'invalid length' }
            } catch {
                Remove-Item -LiteralPath $faceKeyFile -Force
                $env:FACE_AES_KEY = $null
            }
        }
        if (!$env:FACE_AES_KEY) {
            $bytes = [byte[]]::new(32)
            [Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
            $env:FACE_AES_KEY = [Convert]::ToBase64String($bytes)
            Set-Content -LiteralPath $faceKeyFile -Value $env:FACE_AES_KEY -Encoding ASCII -NoNewline
            try { & icacls $faceKeyFile /inheritance:r /grant:r "$env:USERNAME:(R,W)" | Out-Null } catch { }
        }
    }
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
    $requirements = if ($env:CAMPUS_ENABLE_FACE -eq '1') { 'requirements.txt' } else { 'portable-requirements.txt' }
    & $libraryPython -m pip install --disable-pip-version-check -r (Join-Path $PSScriptRoot ('ai-service/' + $requirements))
    if ($LASTEXITCODE) { throw 'Document service installation failed' }
    $env:CAMPUS_LIBRARY_PYTHON = $libraryPython
}
$effectiveBindHost = if ($BindHost) { $BindHost } elseif ($env:CAMPUS_BIND_HOST) { $env:CAMPUS_BIND_HOST } else { '127.0.0.1' }
$effectiveRmiHost = if ($RmiHost) { $RmiHost } elseif ($env:CAMPUS_RMI_HOST) { $env:CAMPUS_RMI_HOST } elseif ($effectiveBindHost -eq '0.0.0.0') { '127.0.0.1' } else { $effectiveBindHost }
& python (Join-Path $PSScriptRoot 'local_run.py') --tomcat $TomcatHome --h2 $H2Jar --java $Java --port $Port --bind-host $effectiveBindHost --rmi-host $effectiveRmiHost --data $DataDirectory --rmi-port 12199 --rmi-service-port 12200
exit $LASTEXITCODE
