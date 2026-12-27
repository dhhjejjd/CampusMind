#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
PROJECT="${COMPOSE_PROJECT_NAME:-zhixing_campus}"
dc() { docker compose --env-file .private/compose.env -p "$PROJECT" "$@"; }
case "${1:-up}" in
 up)
   mkdir -p .private
   if [ ! -f .private/compose.env ]; then
     volumes=$(docker volume ls -q --filter label=com.docker.compose.project="$PROJECT")
     if [ -n "$volumes" ]; then
       echo "Existing project volumes found. Restore the matching .private/compose.env before starting." >&2
       exit 1
     fi
     python3 lab/create_env.py .private/compose.env
   fi
   python3 - <<'PY'
import os,secrets
from pathlib import Path
env=Path(".private/compose.env")
with env.open("a+",encoding="ascii") as f:
    import fcntl
    fcntl.flock(f,fcntl.LOCK_EX);f.seek(0)
    if not any(line.startswith("CAMPUS_JWT_KEY=") for line in f):
        f.write("\nCAMPUS_JWT_KEY="+secrets.token_hex(32)+"\n");f.flush();os.fsync(f.fileno())
PY
   chmod 755 lab/create_db_users.sh lab/compose-mysql.sh
   dc config --format json | python3 lab/deploy_check.py config
   dc up -d --build
   sh lab/wait-replica.sh
   address=$(dc port gateway 80)
   lab/compose-mysql.sh campus < lab/spring-phase2.sql
   lab/compose-mysql.sh campus < src/main/resources/rounds.sql
   lab/compose-mysql.sh campus < lab/student-chat.sql
   lab/compose-mysql.sh campus < lab/devices.sql
   lab/compose-mysql.sh campus < lab/assistant-preference.sql
   lab/compose-mysql.sh campus < lab/assistant-todo.sql
   lab/compose-mysql.sh campus < lab/assistant-alerts.sql
   lab/compose-mysql.sh campus < lab/account-picture183.sql
   lab/compose-mysql.sh campus < lab/study-help.sql
   lab/compose-mysql.sh campus < lab/attendance.sql
   python3 lab/seed_campus.py --mysql "$PWD/lab/compose-mysql.sh" --port 3306 --dataset viva --profile demo --private .private/accounts.json --report .private/seed.json
   lab/compose-mysql.sh campus < lab/preparation.sql
   lab/compose-mysql.sh campus < lab/wishes.sql
   lab/compose-mysql.sh campus < lab/wish-links.sql
   lab/compose-mysql.sh campus < lab/buddies.sql
   lab/compose-mysql.sh campus < lab/room.sql
   lab/compose-mysql.sh campus < lab/minutes.sql
   lab/compose-mysql.sh campus < lab/canvas.sql
   lab/compose-mysql.sh campus < lab/forum.sql
   lab/compose-mysql.sh campus < lab/venue-migration.sql
   lab/compose-mysql.sh campus < lab/shifts.sql
   lab/compose-mysql.sh campus < lab/review.sql
   lab/compose-mysql.sh campus < lab/help.sql
   lab/compose-mysql.sh campus < lab/ai-plan.sql
   dc exec -T graph sh -c 'export NEO4J_USERNAME=neo4j NEO4J_PASSWORD="${NEO4J_AUTH#*/}"; exec cypher-shell --fail-fast' < lab/graph-indexes.cypher
   lab/compose-mysql.sh campus < lab/align-venue-titles.sql
   lab/compose-mysql.sh campus < lab/venue-showcase.sql
   sh lab/wait-replica.sh
   python3 lab/deploy_check.py ready "$address"
   python3 lab/seed_posters.py "$PWD/lab/compose-mysql.sh"
   CAMPUS_TEST_CREDENTIALS="$PWD/.private/accounts.json" python3 verify.py --base "http://$address" --report acceptance.json ;;
 up-existing)
   # Retry path for CI after dependency-rate-limit failures. Images and the
   # seeded volumes already exist; never rebuild or wipe the stack here.
   dc config --format json | python3 lab/deploy_check.py config
   dc up -d --no-build
   sh lab/wait-replica.sh
   address=$(dc port gateway 80)
   python3 lab/deploy_check.py ready "$address" ;;
 stop) dc stop ;;
 status) dc ps ;;
 logs) dc logs --tail 80 ;;
 *) echo "Usage: sh lab/deploy.sh {up|stop|status|logs}" >&2; exit 2 ;;
esac
