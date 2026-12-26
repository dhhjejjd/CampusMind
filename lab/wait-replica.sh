#!/bin/sh
# Wait until the replica can read a transaction set already committed on the primary.
set -eu
cd "$(dirname "$0")/.."
PROJECT="${COMPOSE_PROJECT_NAME:-zhixing_campus}"
dc() { docker compose --env-file .private/compose.env -p "$PROJECT" "$@"; }
query() { node=$1; shift; dc exec -T "$node" sh -c 'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; exec mysql --batch --raw --user=root "$@"' sh "$@"; }
attempt=0
while [ "$attempt" -lt 24 ]; do
  attempt=$((attempt+1))
  gtid=$(query primary -N -e 'SELECT @@GLOBAL.gtid_executed' 2>/dev/null) || { sleep 3; continue; }
  gtid=$(printf '%s' "$gtid" | tr -d '[:space:]')
  case "$gtid" in ''|*[!0-9a-fA-F:,-]*) sleep 3; continue;; esac
  status=$(query replica -e 'SHOW REPLICA STATUS\G' 2>/dev/null) || { sleep 3; continue; }
  if printf '%s\n' "$status" | grep -Eq 'Replica_IO_Running: Yes$' && printf '%s\n' "$status" | grep -Eq 'Replica_SQL_Running: Yes$'; then
    caught=$(query replica -N -e "SELECT WAIT_FOR_EXECUTED_GTID_SET('$gtid',3)" 2>/dev/null) || caught=1
    if [ "$caught" = 0 ]; then echo "Replica applied primary checkpoint"; exit 0; fi
  fi
  sleep 3
done
echo 'Replica readiness deadline exceeded' >&2
exit 1
