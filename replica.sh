set -euo pipefail
db() { mysql -hreplica -uroot  "$@"; }
status=$(db -e 'SHOW REPLICA STATUS\G')
if [[ -z "$status" ]]; then
  existing=$(db -N -e "SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='campus'")
  if [[ "$existing" != 0 ]]; then
    echo "Replica already contains campus without a replication channel. Preserve the volume and inspect its GTID and backup before recovery." >&2
    exit 1
  fi
  mysqldump -hprimary -uroot  --single-transaction --set-gtid-purged=ON --databases campus | db
  db -e "CREATE USER IF NOT EXISTS 'app'@'%' IDENTIFIED BY '$CAMPUS_DB_PASSWORD'; GRANT SELECT ON campus.* TO 'app'@'%';"
  db -e "CHANGE REPLICATION SOURCE TO SOURCE_HOST='primary', SOURCE_USER='replicator', SOURCE_PASSWORD='$CAMPUS_REPL_PASSWORD', SOURCE_AUTO_POSITION=1, GET_SOURCE_PUBLIC_KEY=1; START REPLICA;"
else
  if ! grep -Eq '^[[:space:]]*Source_Host: primary$' <<< "$status"; then
    echo "Unexpected replication source. Inspect the existing channel before retrying." >&2
    exit 1
  fi
  if grep -Eq 'Replica_(IO|SQL)_Running: No$' <<< "$status" &&
     ! grep -Eq 'Last_(IO|SQL)_Errno: [1-9]' <<< "$status"; then
    db -e 'START REPLICA'
  fi
fi
for i in $(seq 1 90); do
  status="$(db -e 'SHOW REPLICA STATUS\G')"
  if grep -q 'Replica_IO_Running: Yes' <<< "$status" && grep -q 'Replica_SQL_Running: Yes' <<< "$status" && db -e 'SELECT id FROM campus.events LIMIT 1'; then exit 0; fi
  sleep 2
done
grep -E 'Replica_(IO|SQL)_Running:|Last_(IO|SQL)_Errno:' <<< "$status" >&2 || true
exit 1
