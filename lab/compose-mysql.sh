#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
exec docker compose --env-file .private/compose.env -p zhixing_campus exec -T primary sh -c 'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; exec mysql "$@"' sh "$@"
