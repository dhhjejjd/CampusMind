param(
 [Parameter(Mandatory=$true)][ValidateSet('database','graph','cache','queue','web1','web2','gateway')][string]$Service,
 [Parameter(Mandatory=$true)][string]$RuntimeRoot,
 [string]$Java='java', [string]$GraphJava='java',
 [string]$MySqlBin, [string]$Neo4jHome,
 [string]$LabData=(Join-Path $PSScriptRoot '../native-data')
)
$ErrorActionPreference='Stop'
$project=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$runtime=(Resolve-Path $RuntimeRoot).Path
$data=(New-Item -ItemType Directory -Force $LabData).FullName
switch($Service){
 'database' { if(!$MySqlBin){throw 'Specify -MySqlBin'}; python "$project/mysql_lab.py" --bin $MySqlBin --data "$data/mysql" }
 'graph' {
   if(!$Neo4jHome){throw 'Specify -Neo4jHome'}
   $graphDir=(New-Item -Force -ItemType Directory "$data/graph").FullName
   @('server.default_listen_address=127.0.0.1','server.bolt.enabled=true','server.bolt.listen_address=127.0.0.1:17687','server.http.enabled=false','dbms.security.auth_enabled=false','server.memory.pagecache.size=64m') | Set-Content "$graphDir/neo4j.conf" -Encoding ascii
   & $GraphJava -Xmx384m '--add-opens=java.base/java.nio=ALL-UNNAMED' -cp "$Neo4jHome/lib/*" "$PSScriptRoot/GraphLab.java" $graphDir "$graphDir/neo4j.conf"
 }
 'cache' { & "$runtime/memcached/memcached.exe" -l 127.0.0.1 -p 11221 -U 0 -m 16 }
 'queue' {
   $env:ERLANG_HOME="$runtime/otp";$env:RABBITMQ_BASE=(New-Item -Force -ItemType Directory "$data/mq").FullName
   $env:RABBITMQ_NODENAME='campuslab@localhost';$env:RABBITMQ_CONFIG_FILE="$env:RABBITMQ_BASE/rabbitmq"
   $env:ERL_EPMD_ADDRESS='127.0.0.1';$env:ERL_EPMD_PORT='14369'
   $env:RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS="-setcookie $env:CAMPUS_ERLANG_COOKIE -kernel inet_dist_use_interface {127,0,0,1}"
   @('listeners.tcp.1 = 127.0.0.1:15673','distribution.listener.interface = 127.0.0.1','distribution.listener.port_range.min = 25683','distribution.listener.port_range.max = 25683','default_user = campus',"default_pass = $env:CAMPUS_MQ_PASSWORD") | Set-Content "$env:RABBITMQ_BASE/rabbitmq.conf" -Encoding ascii
   & "$runtime/rabbit/rabbitmq_server-4.1.1/sbin/rabbitmq-server.bat"
 }
 'web1' { python "$project/local_run.py" --native --tomcat "$runtime/tomcat/apache-tomcat-10.1.34" --java $Java --port 18081 --data "$data/web1" }
 'web2' { python "$project/local_run.py" --native --second --tomcat "$runtime/tomcat/apache-tomcat-10.1.34" --java $Java --port 18082 --data "$data/web2" }
 'gateway' { python "$PSScriptRoot/gateway.py" "$runtime/nginx/nginx-1.28.0/nginx.exe" "$data/gateway" }
}
exit $LASTEXITCODE
