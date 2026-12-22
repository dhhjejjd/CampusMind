# CampusMind local environment bootstrap for Windows PowerShell.
# Optional overrides: $env:CAMPUS_ROOT, $env:CAMPUS_MYSQL, $env:CAMPUS_JAVA_HOME, $env:CAMPUS_BROWSER.
$ErrorActionPreference = 'Stop'
$root = if ($env:CAMPUS_ROOT) { (Resolve-Path $env:CAMPUS_ROOT).Path } else { (Resolve-Path (Join-Path $PSScriptRoot '..')).Path }
$mysql = if ($env:CAMPUS_MYSQL) { (Resolve-Path $env:CAMPUS_MYSQL).Path } elseif (Test-Path 'D:/CampusMindChecks/install207/mysql-8.4.11-winx64') { (Resolve-Path 'D:/CampusMindChecks/install207/mysql-8.4.11-winx64').Path } else { $null }
$tomcat = if (Test-Path (Join-Path $root '.runtime/apache-tomcat-10.1.34')) { (Resolve-Path (Join-Path $root '.runtime/apache-tomcat-10.1.34')).Path } else { $null }
$h2 = if (Test-Path (Join-Path $root '.runtime/h2.jar')) { (Resolve-Path (Join-Path $root '.runtime/h2.jar')).Path } else { $null }
# Prefer the requested JDK, then a bundled JDK 17, before the host default.
$candidates = @((Join-Path $root '.runtime/jdk17'))
if ($env:JAVA_HOME) { $candidates += @((Join-Path $env:JAVA_HOME 'jdk17'),$env:JAVA_HOME) }
if ($env:CAMPUS_JAVA_HOME) { $candidates = @($env:CAMPUS_JAVA_HOME) }
$java = $null
foreach ($candidate in $candidates) {
    if ((Test-Path -LiteralPath (Join-Path $candidate 'bin/javac.exe')) -and
        (Test-Path -LiteralPath (Join-Path $candidate 'bin/java.exe'))) {
        $java = (Resolve-Path -LiteralPath $candidate).Path
        break
    }
}
if ($env:CAMPUS_JAVA_HOME -and !$java) { throw 'CAMPUS_JAVA_HOME must point to a JDK with java and javac.' }
if ($java) {
    $env:JAVA_HOME=$java
    $env:Path=(Join-Path $java 'bin')+';'+$env:Path
}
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
$javaVersion = & java --version 2>&1 | Out-String
Write-Host ("Java: " + ($javaVersion -split "\r?\n")[0])
if ($javaVersion -notmatch '^(java|openjdk) (17|21)[. ]') { Write-Warning 'Set CAMPUS_JAVA_HOME to JDK 17 for the production target.' }
