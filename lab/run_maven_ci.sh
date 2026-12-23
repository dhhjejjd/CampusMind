#!/usr/bin/env bash
set -euo pipefail

mode="${1:?usage: run_maven_ci.sh package|verify}"
log="$RUNNER_TEMP/campus-${mode}.log"

case "$mode" in
  package)
    primary=(mvn -U -B package)
    fallback=(mvn -U -B -C -s lab/central205.xml package)
    ;;
  verify)
    primary=(mvn -B -Pstack-it verify)
    fallback=(mvn -B -C -s lab/central205.xml -Pstack-it verify)
    ;;
  *)
    echo "unknown Maven CI mode: $mode" >&2
    exit 2
    ;;
esac

for delay in 0 15 45; do
  sleep "$delay"
  if "${primary[@]}" 2>&1 | tee "$log"; then
    exit 0
  fi
  grep -Eq 'HTTP Status: (429|5[0-9][0-9])|status code: (429|5[0-9][0-9])' "$log" || exit 1
done

"${fallback[@]}"
