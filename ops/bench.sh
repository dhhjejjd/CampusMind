#!/bin/sh
# Run against a disposable Compose project with both web nodes healthy.
set -eu
: "${COMPOSE_PROJECT_NAME:?Set the isolated benchmark project name}"
: "${CAMPUS_ENV:?Set private Compose env-file path}"
dir=$(mktemp -d)
out=${BENCH_OUT:-bench-results}
mkdir -p "$out"
dc() { docker compose --env-file "$CAMPUS_ENV" -p "$COMPOSE_PROJECT_NAME" "$@"; }
restore(){ dc up -d --no-deps --force-recreate gateway >/dev/null; }
trap restore EXIT
chmod 755 "$dir"
for policy in round-robin least-connections ip-hash; do
  python3 lab/balancer.py "$policy" --out "$dir/$policy.conf"
  chmod 644 "$dir/$policy.conf"
  CAMPUS_NGINX_CONFIG="$dir/$policy.conf" dc up -d --no-deps --force-recreate gateway
  endpoint="http://$(dc port gateway 80)"
  curl --retry 12 --retry-connrefused --fail -s "$endpoint/api/accounts" >/dev/null
  BASE="$endpoint" POLICY="$policy" REPORT="$out/$policy.json" k6 run lab/k6/gateway.js
done
