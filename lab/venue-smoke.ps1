param(
    [string]$CampusUrl = $env:CAMPUS_URL,
    [string]$Credentials = $env:CAMPUS_TEST_CREDENTIALS,
    [string]$Output = "venue-smoke-$(Get-Date -Format yyyyMMdd-HHmmss)"
)

$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($CampusUrl)) { $CampusUrl = 'http://127.0.0.1:18088' }
if ([string]::IsNullOrWhiteSpace($Credentials)) { $Credentials = Join-Path $PSScriptRoot '..\demo-data\private-accounts.json' }
$Credentials = [IO.Path]::GetFullPath($Credentials)
$Output = [IO.Path]::GetFullPath($Output)

if (-not (Test-Path -LiteralPath $Credentials)) {
    throw "找不到私有测试账号文件：$Credentials。请先完成本地部署，或用 -Credentials 指定文件。"
}
$uri = [Uri]$CampusUrl
$portOpen = Test-NetConnection -ComputerName $uri.Host -Port $uri.Port -InformationLevel Quiet
if (-not $portOpen) {
    throw "无法连接 $CampusUrl。请先启动知行校园服务，再重新运行本脚本。"
}

$env:CAMPUS_URL = $CampusUrl
$env:CAMPUS_TEST_CREDENTIALS = $Credentials
Write-Host "开始一键换场验收：$CampusUrl"
Write-Host "证据目录：$Output"
node (Join-Path $PSScriptRoot 'journey_review.cjs') $Output
if ($LASTEXITCODE -ne 0) { throw "换场验收失败，详见控制台输出。" }
Write-Host "验收完成，截图和结果保存在：$Output"
