#!/bin/sh
# 027 T117 (stage BE-1): one upgrade command, for the prod profile (FR-PLT-017, NFR-P7-10).
#
#   upgrade.sh [--build | --no-pull] [--backup-dir DIR] [--no-smoke]
#
# The order is the requirement's: back up, then migrate as a one-shot job, then restart.
#
#   1. the writers that are running now are remembered, by container
#   2. the image they run is tagged <its repository>:rollback-<UTC stamp>. Under this daemon's
#      image store an image whose last tag moves leaves no record, so the tag is made BEFORE
#      anything moves it (measured both ways, 2026-12-16)
#   3. the images: pulled by default, built from this checkout with --build, or already here
#      with --no-pull. The egress proxy image (deploy/sandbox/egress/Dockerfile,
#      027 T208) is this checkout's own and no registry has it: built in the first two modes,
#      and kept like the kroker image before the build takes its name. Then, before anything
#      is stopped: the workers are told of the network the engine gives (KROKER_SANDBOX_
#      EGRESS_NETWORK), for a worker told another name refuses every sandbox
#   4. backup.sh <the backup directory> --leave-stopped: the writers are stopped for the dump and
#      stay down. A dump taken while the writers write is not a backup (T116)
#   5. the migration job, with the new image. If it fails, THE PREVIOUS VERSION IS LEFT RUNNING:
#      the remembered containers are started again, each one that is not running, through
#      `docker start` of its container id. Never through the compose `start` command: that one
#      re-runs the migrate one-shot for depends_on, with the new image, and when it fails again
#      nothing starts (measured)
#   6. the restart: up -d --wait, no service named. An ordered restart with health gates: the
#      four services on the kroker image are recreated, and the egress proxy when its own image
#      changed; the other ten keep their containers (measured). It is NOT rolled back when it fails: the schema is already migrated and the
#      job has no down path (ruling R7)
#   7. the token-free demo, once
#
# From step 4 on, any exit before step 6 begins (a failure, Ctrl-C, a signal) starts again the
# remembered writers. The writers are down from the backup to the restart: measured about 35
# seconds for the backup, one to two for a migration, about thirty for the restart.
#
# The rollback by retag (the two lines this script prints at the end) runs the previous image on
# the migrated schema. It is safe only when every migration of this upgrade keeps the previous
# version's code working; the repository states no such rule today, so the runbook says so.
#
# One upgrade at a time: a lock directory under the backup directory holds this process's pid.
#
# Environment: KROKER_ENV_FILE (.env.prod, and it must be named .env.prod),
# KROKER_COMPOSE_FILE (docker-compose.prod.yml), KROKER_COMPOSE_PROJECT (the file's own name when
# unset), KROKER_BACKUP_DIR (required), KROKER_BACKUP_RECIPIENT_CERT (required: the backup seals
# the environment file to it), KROKER_WAIT_TIMEOUT (600).
#
# Exit: 0 upgraded; 1 a step failed; 2 usage, or a precondition not met.
# Nothing here prints the value of a variable of the environment file.
set -eu

usage() {
  printf 'usage: upgrade.sh [--build | --no-pull] [--backup-dir DIR] [--no-smoke]\n'
  printf 'Backs up, migrates as a one-shot job, restarts. A failed migration leaves the previous\n'
  printf 'version running. The writers are down from the backup to the restart.\n'
  printf '  --build          build the kroker image and the egress proxy image from this checkout\n'
  printf '  --no-pull        use the images on this host (ones loaded by hand, the proxy one built);\n'
  printf '                   nothing is pulled and nothing is built\n'
  printf '  --backup-dir D   where backup.sh writes the set (KROKER_BACKUP_DIR); required\n'
  printf '  --no-smoke       do not run the token-free demo at the end\n'
  printf 'Environment: KROKER_ENV_FILE (.env.prod), KROKER_COMPOSE_FILE (docker-compose.prod.yml),\n'
  printf 'KROKER_COMPOSE_PROJECT, KROKER_BACKUP_DIR, KROKER_BACKUP_RECIPIENT_CERT, KROKER_WAIT_TIMEOUT (600).\n'
}

die() {
  printf 'upgrade.sh: %s\n' "$1" >&2
  exit "${2:-1}"
}

say() {
  printf 'upgrade: %s\n' "$1"
}

# --- arguments -----------------------------------------------------------------------------

MODE=pull
SMOKE=1
BACKUP_DIR_ARG=""
saw_build=0
saw_no_pull=0
while [ "$#" -gt 0 ]; do
  case $1 in
    --help)
      usage
      exit 0
      ;;
    --build)
      saw_build=1
      shift
      ;;
    --no-pull)
      saw_no_pull=1
      shift
      ;;
    --no-smoke)
      SMOKE=0
      shift
      ;;
    --backup-dir)
      [ "$#" -ge 2 ] || { usage >&2; die "--backup-dir needs a value: a directory" 2; }
      BACKUP_DIR_ARG=$2
      shift 2
      ;;
    *)
      usage >&2
      die "unknown argument: $1" 2
      ;;
  esac
done
[ "$saw_build$saw_no_pull" = 11 ] && { usage >&2; die "--build and --no-pull say opposite things: give one of them" 2; }
[ "$saw_build" = 1 ] && MODE=build
[ "$saw_no_pull" = 1 ] && MODE=none

# --- preconditions: each a refusal, and all before anything needs Docker --------------------

ENV_FILE=${KROKER_ENV_FILE:-.env.prod}
COMPOSE_FILE=${KROKER_COMPOSE_FILE:-docker-compose.prod.yml}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
BACKUP_DIR=${BACKUP_DIR_ARG:-${KROKER_BACKUP_DIR:-}}
CERT=${KROKER_BACKUP_RECIPIENT_CERT:-}

[ -r "$ENV_FILE" ] ||
  die "KROKER_ENV_FILE is not readable: $ENV_FILE (copy .env.prod.example to .env.prod and fill it in)" 2
[ "$(basename "$ENV_FILE")" = .env.prod ] ||
  die "the environment file must be named .env.prod, not $(basename "$ENV_FILE"): the compose file hands .env.prod to Hindsight and to the two workers by that name (env_file), so a file under another name reaches variable substitution alone" 2
[ -r "$COMPOSE_FILE" ] || die "KROKER_COMPOSE_FILE is not readable: $COMPOSE_FILE" 2
# absolute from here (a relative path is read against the working directory, once)
ENV_ABS=$(cd "$(dirname "$ENV_FILE")" && pwd -P)/$(basename "$ENV_FILE")
COMPOSE_ABS=$(cd "$(dirname "$COMPOSE_FILE")" && pwd -P)/$(basename "$COMPOSE_FILE")
# the install directory: where the compose file's env_file and ./deploy bind mounts resolve
INSTALL_DIR=$(dirname "$ENV_ABS")

envvar() { # NAME DEFAULT: the environment file's value, else the default. No tool beyond grep and
  # tail.
  line=$(grep -E "^$1=" "$ENV_ABS" | tail -1 || true)
  value=${line#"$1="}
  printf '%s\n' "${value:-$2}"
}
[ -n "$BACKUP_DIR" ] ||
  die "a backup directory is required: --backup-dir DIR or KROKER_BACKUP_DIR" 2
mkdir -p "$BACKUP_DIR" 2>/dev/null || die "the backup directory cannot be made: $BACKUP_DIR" 2
[ -w "$BACKUP_DIR" ] || die "the backup directory is not writable: $BACKUP_DIR" 2
BACKUP_ABS=$(cd "$BACKUP_DIR" && pwd -P)
[ -n "$CERT" ] ||
  die "KROKER_BACKUP_RECIPIENT_CERT is required: the backup seals the environment file to that certificate" 2
[ -r "$CERT" ] || die "KROKER_BACKUP_RECIPIENT_CERT is not readable: $CERT" 2
CERT_ABS=$(cd "$(dirname "$CERT")" && pwd -P)/$(basename "$CERT")
command -v docker >/dev/null 2>&1 || die "Docker is required: docker is not on PATH" 2
docker info >/dev/null 2>&1 || die "Docker is required: its daemon does not answer" 2
docker compose version >/dev/null 2>&1 ||
  die "the docker compose plugin is required: docker compose version fails" 2
WAIT=${KROKER_WAIT_TIMEOUT:-600}
case $WAIT in
  '' | *[!0-9]* | 0)
    die "KROKER_WAIT_TIMEOUT must be a whole number of seconds greater than zero: $WAIT" 2
    ;;
esac
[ -r "$ROOT/deploy/scripts/backup.sh" ] ||
  die "deploy/scripts/backup.sh is missing beside this script: $ROOT/deploy/scripts/backup.sh" 2

# --- how everything here talks to the stack ------------------------------------------------

compose() {
  if [ -n "${KROKER_COMPOSE_PROJECT:-}" ]; then
    docker compose -p "$KROKER_COMPOSE_PROJECT" --project-directory "$INSTALL_DIR" \
      --env-file "$ENV_ABS" -f "$COMPOSE_ABS" "$@"
  else
    docker compose --project-directory "$INSTALL_DIR" --env-file "$ENV_ABS" -f "$COMPOSE_ABS" "$@"
  fi
}

# one line per container of the project: <service> <state> <exit code> <health or ->
# No `.Id` in this template. A template that names it is executed over the decoded JSON, where
# a one-shot container's absent State.Health is an error and its line is lost; without it the
# template runs over the typed object, where an absent health is simply none (measured on
# Docker 29.10.1: eight lines of fifteen). A failure here is not hidden: it ends the script.
states() {
  ids=$(compose ps -a -q) || return 1
  [ -n "$ids" ] || return 0
  # shellcheck disable=SC2086
  docker inspect -f '{{index .Config.Labels "com.docker.compose.service"}} {{.State.Status}} {{.State.ExitCode}} {{if .State.Health}}{{.State.Health.Status}}{{else}}-{{end}}' $ids
}

WRITERS="temporal hindsight worker-core worker-harness"

# --- 0. the stack is installed, and one upgrade at a time ----------------------------------

STATES=$(states) || die "the state of the project's containers cannot be read"
for service in postgres rustfs; do
  printf '%s\n' "$STATES" | grep -q -x -E "$service running [0-9-]+ healthy" ||
    die "not installed, or the stores are not healthy: run install.sh first ($service is not running and healthy)" 2
done
LOCK_DIR=$BACKUP_ABS/.upgrade.lock
if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  pid=$(cat "$LOCK_DIR/pid" 2>/dev/null || true)
  # ps, not kill -0: a process of another user exists too, and kill -0 cannot tell that from none
  if [ -n "$pid" ] && ps -p "$pid" >/dev/null 2>&1; then
    die "another upgrade of this stack is running (pid $pid): $LOCK_DIR" 2
  fi
  rm -rf "$LOCK_DIR"
  mkdir "$LOCK_DIR" 2>/dev/null || die "the lock directory cannot be made: $LOCK_DIR" 2
fi
printf '%s\n' "$$" >"$LOCK_DIR/pid"

LOG=$(mktemp "${TMPDIR:-/tmp}/kroker-upgrade.XXXXXX") || die "no scratch file for the logs"
RUNNING_IDS=""
RUNNING=""
RESTART=0

restart_previous() { # the writers step 1 remembered, each one that is not running
  [ "$RESTART" = 1 ] || return 0
  for cid in $RUNNING_IDS; do
    [ "$(docker inspect -f '{{.State.Running}}' "$cid" 2>/dev/null)" = true ] && continue
    docker start "$cid" >/dev/null 2>&1 ||
      printf 'upgrade.sh: could not start again the container %s\n' "$cid" >&2
  done
}

finish() { # at every exit from here on: the previous version running if the restart never began,
  # the lock removed, the scratch file removed
  rc=$?
  restart_previous
  rm -rf "$LOCK_DIR" 2>/dev/null || true
  rm -f "$LOG" 2>/dev/null || true
  exit "$rc"
}
trap finish EXIT
trap 'exit 1' HUP INT TERM

show_log() { # the lines of a failed command that say something: the last fifteen that are not empty
  grep -v -E '^[[:space:]]*(Container|Network|Volume) ' "$LOG" 2>/dev/null | grep -v '^[[:space:]]*$' |
    tail -15 | sed 's/^/    /' >&2
}

job_lines() { # what a one-off job said, without the progress lines of compose
  grep -v -E '^[[:space:]]*(Container|Network|Volume) ' "$LOG" 2>/dev/null | grep -v '^[[:space:]]*$' || true
}

show_status() {
  STATES=$(states) || die "the state of the project's containers cannot be read"
  printf '%s\n' "$STATES" | LC_ALL=C sort |
    while read -r service state code health; do
      case $state in
        exited) say "$service: exited $code" ;;
        *) say "$service: $state $health" ;;
      esac
    done
}

# --- 1. the writers that are running now ---------------------------------------------------

for service in $WRITERS; do
  cid=$(compose ps -q "$service" 2>/dev/null || true)
  [ -n "$cid" ] || continue
  [ "$(docker inspect -f '{{.State.Running}}' "$cid" 2>/dev/null)" = true ] || continue
  RUNNING_IDS="$RUNNING_IDS $cid"
  RUNNING="$RUNNING $service"
done
RESTART=1
[ -z "$RUNNING" ] || say "the writers that are running, and will be stopped for the backup:$RUNNING"

# --- 2. the previous image, tagged before anything moves its name ---------------------------

# the kroker image as the compose names it: the migrate service's
KROKER_IMAGE=$(compose config 2>/dev/null |
  awk '/^  migrate:/{f=1;next} f && /^  [^ ]/{exit} f && /^    image:/{print $2; exit}')
[ -n "$KROKER_IMAGE" ] || die "the kroker image cannot be read from the compose file (the migrate service's image)"
# The Temporal server with its authorizer (027 T216) is this checkout's own too.
TEMPORAL_IMAGE=$(compose config 2>/dev/null |
  awk '/^  temporal:/{f=1;next} f && /^  [^ ]/{exit} f && /^    image:/{print $2; exit}')
[ -n "$TEMPORAL_IMAGE" ] ||
  die "the Temporal server's image cannot be read from the compose file (the temporal service's image)"
GATEWAY_IMAGE=$(compose config 2>/dev/null |
  awk '/^  kroker-gateway:/{f=1;next} f && /^  [^ ]/{exit} f && /^    image:/{print $2; exit}')
[ -n "$GATEWAY_IMAGE" ] ||
  die "the gateway's image cannot be read from the compose file (the kroker-gateway service's image)"
API_IMAGE=$(compose config 2>/dev/null |
  awk '/^  kroker-server:/{f=1;next} f && /^  [^ ]/{exit} f && /^    image:/{print $2; exit}')
[ -n "$API_IMAGE" ] ||
  die "the API server's image cannot be read from the compose file (the kroker-server service's image)"
# The egress proxy's image as the compose names it: the sandbox-egress service's. It is this
# checkout's own (deploy/sandbox/egress/Dockerfile) and no registry has it, so it is built
# wherever anything is fetched (027 T208); with --no-pull it must be on the host.
EGRESS_IMAGE=$(compose config 2>/dev/null |
  awk '/^  sandbox-egress:/{f=1;next} f && /^  [^ ]/{exit} f && /^    image:/{print $2; exit}')
[ -n "$EGRESS_IMAGE" ] ||
  die "the egress proxy's image cannot be read from the compose file (the sandbox-egress service's image)"

# what the stack RUNS is the previous version, not what the tag names: the tag may have moved
OLD_ID=""
for service in worker-core worker-harness temporal-setup migrate; do
  cid=$(compose ps -a -q "$service" 2>/dev/null || true)
  [ -n "$cid" ] || continue
  OLD_ID=$(docker inspect -f '{{.Image}}' "$cid" 2>/dev/null || true)
  [ -n "$OLD_ID" ] && break
done
[ -n "$OLD_ID" ] || OLD_ID=$(docker image inspect --format '{{.Id}}' "$KROKER_IMAGE" 2>/dev/null || true)
ROLLBACK=""
TAGGED=0
if [ -n "$OLD_ID" ]; then
  case $KROKER_IMAGE in
    *@*) repo=${KROKER_IMAGE%@*} ;;
    *) repo=${KROKER_IMAGE%:*} ;;
  esac
  STAMP=$(date -u +%Y%m%dT%H%M%SZ)
  while docker image inspect "$repo:rollback-$STAMP" >/dev/null 2>&1; do # two upgrades in one second
    sleep 1
    STAMP=$(date -u +%Y%m%dT%H%M%SZ)
  done
  ROLLBACK=$repo:rollback-$STAMP
  if docker tag "$OLD_ID" "$ROLLBACK" >/dev/null 2>&1; then
    TAGGED=1
    say "the previous image is kept as $ROLLBACK"
  else
    ROLLBACK=""
    say "the previous image ($OLD_ID) is no longer on this host, so there is nothing to roll back to: tag an image before a new one takes its name"
  fi
fi

# The egress proxy's image, the same way (027 T208): the build below takes its name. What the
# stack runs is kept, whatever the tag names.
EGRESS_ROLLBACK=""
cid=$(compose ps -a -q sandbox-egress 2>/dev/null || true)
if [ -n "$cid" ]; then
  PROXY_ID=$(docker inspect -f '{{.Image}}' "$cid" 2>/dev/null || true)
  if [ -n "$PROXY_ID" ]; then
    case $EGRESS_IMAGE in *@*) repo=${EGRESS_IMAGE%@*} ;; *) repo=${EGRESS_IMAGE%:*} ;; esac
    EGRESS_ROLLBACK=$repo:rollback-$(date -u +%Y%m%dT%H%M%SZ)
    if docker tag "$PROXY_ID" "$EGRESS_ROLLBACK" >/dev/null 2>&1; then
      say "the egress proxy image is kept as $EGRESS_ROLLBACK"
    else
      EGRESS_ROLLBACK=""
    fi
  fi
fi
forget_egress_rollback() { # on every exit before the restart, as for the other tag
  [ -z "$EGRESS_ROLLBACK" ] || docker image rm "$EGRESS_ROLLBACK" >/dev/null 2>&1 || true
}
say_kept() { # what an operator can go back to: the kroker image, and the egress proxy's
  [ -z "$ROLLBACK" ] || say "the previous image is kept as $ROLLBACK"
  [ -z "$EGRESS_ROLLBACK" ] || say "the egress proxy image is kept as $EGRESS_ROLLBACK"
}



# --- 3. the images ----------------------------------------------------------------------------

case $MODE in
  pull)
    if ! compose pull --quiet --ignore-buildable >"$LOG" 2>&1; then
      show_log
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      die "the pinned images could not be pulled; nothing was changed: the stack runs as before"
    fi
    if ! docker pull --quiet "$KROKER_IMAGE" >"$LOG" 2>&1; then
      show_log
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      die "the kroker image could not be pulled: $KROKER_IMAGE; nothing was changed: the stack runs as before (a private registry needs docker login; an image built from this checkout needs --build)"
    fi
    # first, and apart (027 T216, T401): if it fails, no other image has taken its name yet
    if ! compose build --quiet temporal kroker-server kroker-gateway >"$LOG" 2>&1; then
      show_log
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      forget_egress_rollback
      die "the Temporal server, API server or gateway image could not be built from this checkout; nothing was changed: the stack runs as before"
    fi
    # the proxy image is nobody's to pull: built here, after everything that was pulled
    if ! compose build --quiet sandbox-egress >"$LOG" 2>&1; then
      show_log
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      forget_egress_rollback
      die "the egress proxy image could not be built from this checkout; nothing was changed: the stack runs as before"
    fi
    say "the images are pulled, and the egress proxy image built"
    ;;
  build)
    if ! compose pull --quiet --ignore-buildable >"$LOG" 2>&1; then
      show_log
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      die "the pinned images could not be pulled; nothing was changed: the stack runs as before"
    fi
    # first, and apart (027 T216, T401): if it fails, no other image has taken its name yet
    if ! compose build --quiet temporal kroker-server kroker-gateway >"$LOG" 2>&1; then
      show_log
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      forget_egress_rollback
      die "the Temporal server, API server or gateway image could not be built from this checkout; nothing was changed: the stack runs as before"
    fi
    if ! compose build --quiet migrate sandbox-egress >"$LOG" 2>&1; then
      show_log
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      forget_egress_rollback
      die "the kroker image, or the egress proxy image, could not be built from this checkout; nothing was changed: the stack runs as before"
    fi
    say "the kroker image and the egress proxy image are built from this checkout"
    ;;
  none)
    if ! docker image inspect "$KROKER_IMAGE" >/dev/null 2>&1; then
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      forget_egress_rollback
      die "the kroker image is not on this host: $KROKER_IMAGE (pull it, or build it with --build); nothing was changed: the stack runs as before"
    fi
    if ! docker image inspect "$TEMPORAL_IMAGE" >/dev/null 2>&1; then
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      forget_egress_rollback
      die "the Temporal server image is not on this host: $TEMPORAL_IMAGE (it is built from this checkout: docker compose --env-file .env.prod -f docker-compose.prod.yml build temporal); nothing was changed: the stack runs as before"
    fi
    if ! docker image inspect "$API_IMAGE" >/dev/null 2>&1; then
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      forget_egress_rollback
      die "the API server image is not on this host: $API_IMAGE (it is built from this checkout: docker compose --env-file .env.prod -f docker-compose.prod.yml build kroker-server); nothing was changed: the stack runs as before"
    fi
    if ! docker image inspect "$GATEWAY_IMAGE" >/dev/null 2>&1; then
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      forget_egress_rollback
      die "the gateway image is not on this host: $GATEWAY_IMAGE (it is built from this checkout: docker compose --env-file .env.prod -f docker-compose.prod.yml build kroker-gateway); nothing was changed: the stack runs as before"
    fi
    if ! docker image inspect "$EGRESS_IMAGE" >/dev/null 2>&1; then
      [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
      forget_egress_rollback
      die "the egress proxy image is not on this host: $EGRESS_IMAGE (it is built from this checkout: docker compose --env-file .env.prod -f docker-compose.prod.yml build sandbox-egress); nothing was changed: the stack runs as before"
    fi
    say "the images on this host are used; nothing is pulled"
    ;;
esac
say "the kroker image of this upgrade: $KROKER_IMAGE"

# --- the workers are told of the network the engine gives (027 T208)
# The engine names a network after the compose project (<project>_kroker-sandbox); a worker
# takes the name from KROKER_SANDBOX_EGRESS_NETWORK, and its default lives in the image. Told
# another name, a worker refuses every sandbox while the proxy is up and healthy (the review's
# round 2). Both names are read here, before anything is started.
TOLD_FROM=$ENV_FILE
WORKER_NETWORK=$(envvar KROKER_SANDBOX_EGRESS_NETWORK "")
if [ -z "$WORKER_NETWORK" ]; then
  WORKER_NETWORK=$(docker run --rm --network none --entrypoint python \
    "$KROKER_IMAGE" -c 'from sdlc.sandbox.policy import EGRESS_NETWORK; print(EGRESS_NETWORK)' 2>/dev/null)
  TOLD_FROM="the image's default"
fi
ENGINE_NETWORK=$(compose config 2>/dev/null |
  awk '/^networks:/{f=1;next} f && /^  kroker-sandbox:/{g=1;next} f && g && /^    name:/{print $2; exit}')
if [ -z "$WORKER_NETWORK" ] || [ -z "$ENGINE_NETWORK" ] || [ "$WORKER_NETWORK" != "$ENGINE_NETWORK" ]; then
  [ "$TAGGED" != 1 ] || docker image rm "$ROLLBACK" >/dev/null 2>&1 || true
  forget_egress_rollback
  die "the workers are told the sandboxes' network is '${WORKER_NETWORK:-unknown}' (from ${TOLD_FROM}), and the engine names it '${ENGINE_NETWORK:-unknown}' under this project: every sandbox would be refused by name. Set KROKER_SANDBOX_EGRESS_NETWORK in $ENV_FILE to the engine's name; nothing was changed: the stack runs as before"
fi

# --- 4. the backup ----------------------------------------------------------------------------

say "the backup (backup.sh; the writers stay down until the restart)"
if ! out=$(KROKER_ENV_FILE="$ENV_ABS" KROKER_COMPOSE_FILE="$COMPOSE_ABS" \
  KROKER_COMPOSE_PROJECT="${KROKER_COMPOSE_PROJECT:-}" KROKER_BACKUP_RECIPIENT_CERT="$CERT_ABS" \
  sh "$ROOT/deploy/scripts/backup.sh" "$BACKUP_ABS" --leave-stopped 2>&1); then
  printf '%s\n' "$out" | grep -v '^[[:space:]]*$' | tail -15 | sed 's/^/    /' >&2
  die "the backup failed; the writers that were running are started again"
fi
printf '%s\n' "$out" | grep -v '^[[:space:]]*$'
last=$(printf '%s\n' "$out" | tail -1)
SET=${last#backup: }
[ -f "$SET/BACKUP_COMPLETE" ] || die "backup.sh did not name a complete set: $last"
say "the backup set is $SET"

# --- 5. the migration job, with the new image -------------------------------------------------

if ! compose run --rm --no-deps -T migrate >"$LOG" 2>&1; then
  job_lines | sed 's/^/upgrade: the job said: /'
  # the previous version: the same containers, started again; nothing is resolved or recreated
  restart_previous
  RESTART=0
  [ -z "$RUNNING" ] || say "the writers that were running are started again:$RUNNING"
  say_kept
  die "the migration job failed, so the previous version runs on (the backup set is $SET)"
fi
job_lines | sed 's/^/upgrade: job: /'

# --- 6. the restart ---------------------------------------------------------------------------
# From here nothing is started by hand: a container may have been replaced.
RESTART=0
say "the restart onto the new image (up to ${WAIT}s)"
if ! compose up -d --no-build --pull never --wait --wait-timeout "$WAIT" >"$LOG" 2>&1; then
  show_log
  show_status
  say_kept
  die "the new version did not come up healthy; it is NOT rolled back: the schema is already migrated and the job has no down path"
fi

# --- 7. the smoke run -------------------------------------------------------------------------

if [ "$SMOKE" = 1 ]; then
  if ! out=$(compose run --rm --no-deps -T worker-core python -m sdlc.demo --timeout 150 2>&1); then
    printf '%s\n' "$out" | grep -v '^[[:space:]]*$' | tail -15 | sed 's/^/    /' >&2
    say_kept
    die "the smoke run failed; the new version is up"
  fi
  say "the smoke run: $(printf '%s\n' "$out" | grep -E '^outcome:' | tail -1)"
fi

# --- 8. what was done, and the way back ---------------------------------------------------------

say "the backup set is $SET"
say_kept
if [ -n "$ROLLBACK" ] || [ -n "$EGRESS_ROLLBACK" ]; then
  say "to go back to it -- only when the migrations of this upgrade keep the previous version's code working, because the job has no down path:"
  # the egress proxy image went the same way, when it was rebuilt under its name
  [ -z "$ROLLBACK" ] || printf '  docker tag %s %s\n' "$ROLLBACK" "$KROKER_IMAGE"
  [ -z "$EGRESS_ROLLBACK" ] || printf '  docker tag %s %s\n' "$EGRESS_ROLLBACK" "$EGRESS_IMAGE"
  printf '  docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --no-build --pull never --wait\n'
fi
say "OK"
