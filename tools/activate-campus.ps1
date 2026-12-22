# CampusMind local environment bootstrap for Windows PowerShell.
# Optional overrides: $env:CAMPUS_ROOT, $env:CAMPUS_MYSQL, $env:CAMPUS_JAVA_HOME, $env:CAMPUS_BROWSER.
$ErrorActionPreference = 'Stop'
$root = if ($env:CAMPUS_ROOT) { (Resolve-Path $env:CAMPUS_ROOT).Path } else { (Resolve-Path (Join-Path $PSScriptRoot '..')).Path }
$mysql = if ($env:CAMPUS_MYSQL) { (Resolve-Path $env:CAMPUS_MYSQL).Path } elseif (Test-Path 'D:/CampusMindChecks/install207/mysql-8.4.11-winx64') { (Resolve-Path 'D:/CampusMindChecks/install207/mysql-8.4.11-winx64').Path } else { $null }
$tomcat = if (Test-Path (Join-Path $root '.runtime/apache-tomcat-10.1.34')) { (Resolve-Path (Join-Path $root '.runtime/apache-tomcat-10.1.34')).Path } else { $null }
$h2 = if (Test-Path (Join-Path $root '.runtime/h2.jar')) { (Resolve-Path (Join-Path $root '.runtime/h2.jar')).Path } else { $null }
$java = if ($env:CAMPUS_JAVA_HOME) { (Resolve-Path $env:CAMPUS_JAVA_HOME).Path } else { $null }
if ($java) { $env:JAVA_HOME=$java }
if ($mysql) { $env:CAMPUS_MYSQL=$mysql; $env:PATH=(Join-Path $mysql 'bin')+';'+$env:PATH }
if ($tomcat) { $env:CM_TOMCAT=$tomcat }
if ($h2) { $env:CM_H2=$h2 }
if (!$env:CAMPUS_BROWSER -and (Test-Path 'C:/Program Files/Google/Chrome/Application/chrome.exe')) { $env:CAMPUS_BROWSER='C:/Program Files/Google/Chrome/Application/chrome.exe' }
$env:CAMPUS_ROOT=$root
Write-Host "CampusMind root: $env:CAMPUS_ROOT"
Write-Host "MySQL: $env:CAMPUS_MYSQL"
Write-Host "Tomcat: $env:CM_TOMCAT"
Write-Host "H2: $env:CM_H2"
Write-Host "Browser: $env:CAMPUS_BROWSER"
$javaVersion = & java -version 2>&1 | Select-Object -First 1
Write-Host "Java: $javaVersion"
if ($javaVersion -notmatch '17|21') { Write-Warning 'JDK 17/21 not detected. Install JDK 17 for the production target.' }
