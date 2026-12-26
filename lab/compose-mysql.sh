#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
PROJECT="${COMPOSE_PROJECT_NAME:-zhixing_campus}"
exec docker compose --env-file .private/compose.env -p "$PROJECT" exec -T primary sh -c '
  export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"
  # The seeder may supply --no-defaults, which must remain the first argument.
  if [ "${1:-}" = "--no-defaults" ]; then
    shift
    exec mysql --no-defaults --default-character-set=utf8mb4 "$@"
  fi
  exec mysql --default-character-set=utf8mb4 "$@"
' sh "$@"
