param([string]$Jdk=$env:JAVA_HOME,[string]$Base='http://127.0.0.1:18080',[string]$Capture)
$ErrorActionPreference='Stop'
$dir=(New-Item -ItemType Directory -Force "$PSScriptRoot/.runtime").FullName
$fx=(New-Item -ItemType Directory -Force "$dir/fx").FullName
foreach($module in 'base','graphics','controls'){
    $jar="javafx-$module-17.0.12-win.jar"
    if(!(Test-Path "$fx/$jar")){Invoke-WebRequest "https://repo.maven.apache.org/maven2/org/openjfx/javafx-$module/17.0.12/$jar" -OutFile "$fx/$jar" -UseBasicParsing}
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$war=[IO.Compression.ZipFile]::OpenRead((Resolve-Path "$PSScriptRoot/../target/ROOT.war"))
try{foreach($entry in $war.Entries|Where-Object {$_.FullName -like 'WEB-INF/lib/jackson-*.jar'}){[IO.Compression.ZipFileExtensions]::ExtractToFile($entry,(Join-Path $dir $entry.Name),$true)}}finally{$war.Dispose()}
& "$Jdk/bin/javac.exe" -encoding UTF-8 --module-path $fx --add-modules javafx.controls -cp "$dir/*" -d $dir "$PSScriptRoot/CampusBoard.java"
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
$opts=@("-Dcampus.url=$Base");if($Capture){$opts+="-Dcampus.capture=$Capture"}
& "$Jdk/bin/java.exe" @opts --module-path $fx --add-modules javafx.controls -cp "$dir;$dir/*" CampusBoard
exit $LASTEXITCODE
