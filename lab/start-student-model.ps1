param([string]$Directory=(Join-Path $PSScriptRoot "..\.runtime\models"))
$ErrorActionPreference='Stop'
$Directory=[IO.Path]::GetFullPath($Directory)
New-Item -ItemType Directory -Force -Path $Directory | Out-Null
function Get-VerifiedFile($Uri,$Path,$Digest) {
    if (Test-Path -LiteralPath $Path) {
        if ((Get-FileHash -LiteralPath $Path).Hash -eq $Digest) {return}
        throw "Unexpected checksum for $Path"
    }
    $part="$Path.$([guid]::NewGuid()).part"
    try {
        curl.exe --fail --location --retry 3 --output $part $Uri
        if ($LASTEXITCODE -ne 0 -or (Get-FileHash -LiteralPath $part).Hash -ne $Digest) {throw 'Download or checksum failed'}
        Move-Item -LiteralPath $part -Destination $Path
    } finally {if (Test-Path -LiteralPath $part){Remove-Item -LiteralPath $part}}
}
$binary=Join-Path $Directory 'cpu.zip'
$weight=Join-Path $Directory 'qwen2.5-1.5b.gguf'
Get-VerifiedFile 'https://github.com/ggml-org/llama.cpp/releases/download/b13029/llama-b13029-bin-win-cpu-x64.zip' $binary '00621EA2CAE203CC70867D001D800AE1DADBBF047FB46A857732514BBAB58501'
Get-VerifiedFile 'https://registry.ollama.ai/v2/library/qwen2.5/blobs/sha256:183715c435899236895da3869489cc30ac241476b4971a20285b1a462818a5b4' $weight '183715c435899236895da3869489cc30ac241476b4971a20285b1a462818a5b4'
$bin=Join-Path $Directory 'bin'
$server=Join-Path $bin 'llama-server.exe'
if (!(Test-Path -LiteralPath $server)){Expand-Archive -LiteralPath $binary -DestinationPath $bin}
& $server -m $weight --alias qwen2.5-1.5b --host 127.0.0.1 --port 11435 -c 8192 -np 1 -t 6 --log-disable
