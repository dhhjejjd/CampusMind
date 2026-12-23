$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Set-Location -LiteralPath $root
$d='../campus-ui-preview/demo16'
$env:CAMPUS_LIBRARY_PYTHON=(Resolve-Path ../campus-ai-check/Scripts/python.exe).Path
$listener=Get-NetTCPConnection -LocalPort 18088 -State Listen -ErrorAction SilentlyContinue
if ($listener) {
 $owner=Get-CimInstance Win32_Process -Filter "ProcessId=$($listener[0].OwningProcess)"
 if ($owner.CommandLine -notmatch 'campus.node=tomcat-18088\s') {throw '18088 occupied by another process. No changes made.'}
 Write-Host 'Campus is running. Verifying release and database...'
 exit 0
}
foreach ($file in @('target/ROOT.war','../tomcat/apache-tomcat-10.1.34/bin/bootstrap.jar','../h2.jar','../../../1-vmware-2-hadoop-hdfs-java-4/work/student-demo/campus.mv.db','../../../1-vmware-2-hadoop-hdfs-java-4/work/student-demo/private-accounts.json')) {
 if (!(Test-Path -LiteralPath $file -PathType Leaf)){throw "Missing $file. Stopped to protect existing data."}
}
if (!(Get-Command java -ErrorAction SilentlyContinue)){throw 'Java runtime not found'}
foreach ($port in 12199,12200) {
 if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue){throw "RMI port $port occupied"}
}
New-Item -ItemType Directory -Force $d | Out-Null
Write-Host 'Starting campus services...'
$p=Start-Process -WindowStyle Hidden -FilePath $env:CAMPUS_LIBRARY_PYTHON -ArgumentList 'local_run.py --tomcat ../tomcat/apache-tomcat-10.1.34 --h2 ../h2.jar --port 18088 --data ../../../1-vmware-2-hadoop-hdfs-java-4/work/student-demo --rmi-port 12199 --rmi-service-port 12200' -RedirectStandardOutput "$d/18088-restart.out" -RedirectStandardError "$d/18088-restart.err" -PassThru
$p.Id |Set-Content "$d/18088.pid" -Encoding ascii
