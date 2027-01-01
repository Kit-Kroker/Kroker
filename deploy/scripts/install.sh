#!/bin/sh
# 027 T117 (stage BE-1): one install command, for the prod profile (FR-PLT-017).
#
#   install.sh [--profile prod|dev|idp] [--build | --no-pull] [--no-smoke]
#   install.sh units DIR [--backup-dir DIR]
#
# Brings the stack of docker-compose.prod.yml up from nothing and waits until every service is
# running and healthy: the seven one-shots at exit 0 and the eight long-running services healthy
# (measured 2026-12-16: about 70 seconds from nothing, the images on the host). Before anything is
# started it asks the image itself whether the stack's keys are in place: the doctor's own row
# (sdlc.doctor.checks.check_provider_keys) derives their names from the agent registry, so this
# script carries no list that could go stale. At the end the token-free demo runs once through the
# worker-core service: it proves Temporal, the board on Postgres and the object store, and it
# spends no token.
#
# The environment file must be named .env.prod and sit in the install directory, beside the
# compose file and deploy/: the compose hands that file to Hindsight and to the two workers by
# that name (env_file), so a file under another name would reach variable substitution alone.
#
# Images: by default they are pulled (the pinned ones, then the kroker image from its registry: a
# private one needs `docker login` first). --build builds the kroker image from this checkout
# instead. --no-pull uses what the host holds (an image loaded by hand) and pulls nothing.
# The egress proxy's image (deploy/sandbox/egress/Dockerfile, 027 T208) is this checkout's
# own and no registry has it: it is built in the first two modes, and with --no-pull it must
# already be on the host. And before anything is started, the workers must be told of the network
# the engine gives under this project (`<project>_kroker-sandbox`), by KROKER_SANDBOX_EGRESS_NETWORK:
# told another name, they refuse every sandbox while the proxy is up and healthy.
#
# `units DIR` renders the two systemd units of T116 with this install's paths, writes a backup.env
# beside them and prints the three commands that schedule the daily backup. No script here runs
# sudo. On a host without systemd the cron line is in deploy/scripts/backup.sh.
#
# Environment: KROKER_ENV_FILE (.env.prod), KROKER_COMPOSE_FILE (docker-compose.prod.yml),
# KROKER_COMPOSE_PROJECT (the file's own name when unset), KROKER_WAIT_TIMEOUT (600),
# KROKER_BACKUP_DIR and KROKER_BACKUP_RECIPIENT_CERT (for `units`).
#
# Exit: 0 the stack is healthy, or the units are written; 1 a step failed; 2 usage, or a
# precondition not met. Nothing here prints the value of a variable of the environment file.
set -eu

usage() {
  printf 'usage: install.sh [--profile prod|dev|idp] [--build | --no-pull] [--no-smoke]\n'
  printf '       install.sh units DIR [--backup-dir DIR]\n'
  printf '  --profile P      prod (the default). dev and idp are refused by name: installed here they are not\n'
  printf '  --build          build the kroker image and the egress proxy image from this checkout\n'
  printf '  --no-pull        use the images on this host (ones loaded by hand, the proxy one built);\n'
  printf '                   nothing is pulled and nothing is built\n'
  printf '  --no-smoke       do not run the token-free demo at the end\n'
  printf '  units DIR        write the two systemd units with the paths of this install, and backup.env, into DIR\n'
  printf '  --backup-dir D   where the daily backup writes (KROKER_BACKUP_DIR); required by `units`\n'
  printf 'Environment: KROKER_ENV_FILE (.env.prod, and it must be named .env.prod), KROKER_COMPOSE_FILE\n'
  printf '(docker-compose.prod.yml), KROKER_COMPOSE_PROJECT, KROKER_WAIT_TIMEOUT (600),\n'
  printf 'KROKER_BACKUP_DIR, KROKER_BACKUP_RECIPIENT_CERT (written into backup.env by `units` when set).\n'
}

die() {
  printf 'install.sh: %s\n' "$1" >&2
  exit "${2:-1}"
}

say() {
  printf 'install: %s\n' "$1"
}

# --- arguments -----------------------------------------------------------------------------

COMMAND=install
UNITS_DIR=""
BACKUP_DIR_ARG=""
MODE=pull
SMOKE=1
PROFILE=prod
saw_build=0
saw_no_pull=0
while [ "$#" -gt 0 ]; do
  case $1 in
    --help)
      usage
      exit 0
      ;;
    units)
      [ "$COMMAND" = install ] && [ -z "$UNITS_DIR" ] || { usage >&2; die "units is a command of its own: $1" 2; }
      COMMAND=units
      shift
      [ "$#" -ge 1 ] || { usage >&2; die "units needs DIR" 2; }
      case $1 in
        --help)
          usage
          exit 0
          ;;
        -*) usage >&2; die "units needs DIR: an option is not a directory ($1)" 2 ;;
      esac
      UNITS_DIR=$1
      shift
      ;;
    --profile)
      [ "$#" -ge 2 ] || { usage >&2; die "--profile needs a value: prod, dev or idp" 2; }
      PROFILE=$2
      shift 2
      ;;
    --build)
      [ "$COMMAND" = units ] && { usage >&2; die "unknown argument for units: $1" 2; }
      saw_build=1
      shift
      ;;
    --no-pull)
      [ "$COMMAND" = units ] && { usage >&2; die "unknown argument for units: $1" 2; }
      saw_no_pull=1
      shift
      ;;
    --no-smoke)
      [ "$COMMAND" = units ] && { usage >&2; die "unknown argument for units: $1" 2; }
      SMOKE=0
      shift
      ;;
    --backup-dir)
      [ "$COMMAND" = units ] || { usage >&2; die "unknown argument: --backup-dir (it belongs to \`units DIR\`)" 2; }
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
case $PROFILE in
  prod) ;;
  dev)
    die "the dev profile is the workstation stack, not installed here: copy .env.example to .env and run docker compose up -d (the README)" 2
    ;;
  idp) die "the idp profile has no service until Keycloak lands (T407)" 2 ;;
  *) die "unknown profile: $PROFILE (prod, dev or idp)" 2 ;;
esac

# --- preconditions: each a refusal, and all before anything needs Docker --------------------

ENV_FILE=${KROKER_ENV_FILE:-.env.prod}
COMPOSE_FILE=${KROKER_COMPOSE_FILE:-docker-compose.prod.yml}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
EXAMPLE=$ROOT/.env.prod.example

[ -r "$ENV_FILE" ] ||
  die "KROKER_ENV_FILE is not readable: $ENV_FILE (copy .env.prod.example to .env.prod and fill it in)" 2
[ "$(basename "$ENV_FILE")" = .env.prod ] ||
  die "the environment file must be named .env.prod, not $(basename "$ENV_FILE"): the compose file hands .env.prod to Hindsight and to the two workers by that name (env_file), so a file under another name reaches variable substitution alone" 2
[ -r "$COMPOSE_FILE" ] || die "KROKER_COMPOSE_FILE is not readable: $COMPOSE_FILE" 2
[ -r "$EXAMPLE" ] || die ".env.prod.example is missing beside this script: $EXAMPLE" 2
# absolute from here (a relative path is read against the working directory, once)
ENV_ABS=$(cd "$(dirname "$ENV_FILE")" && pwd -P)/$(basename "$ENV_FILE")
COMPOSE_ABS=$(cd "$(dirname "$COMPOSE_FILE")" && pwd -P)/$(basename "$COMPOSE_FILE")
# the install directory: where the compose file's env_file and ./deploy bind mounts resolve
INSTALL_DIR=$(dirname "$ENV_ABS")

envvar() { # NAME DEFAULT: the environment file's value, else the default. No tool beyond grep and
  # tail: the refusals before Docker run with the basic tools alone.
  line=$(grep -E "^$1=" "$ENV_ABS" | tail -1 || true)
  value=${line#"$1="}
  printf '%s\n' "${value:-$2}"
}

# --- units: two files rendered, one written; no Docker --------------------------------------
# It leaves the order of the preconditions after the example's: it needs no variable of the stack.

if [ "$COMMAND" = units ]; then
  BACKUP_DIR=${BACKUP_DIR_ARG:-${KROKER_BACKUP_DIR:-}}
  [ -n "$BACKUP_DIR" ] ||
    die "a backup directory is required for the units: --backup-dir DIR or KROKER_BACKUP_DIR" 2
  mkdir -p "$UNITS_DIR" 2>/dev/null || die "DIR cannot be made: $UNITS_DIR" 2
  [ -w "$UNITS_DIR" ] || die "DIR is not writable: $UNITS_DIR" 2
  mkdir -p "$BACKUP_DIR" 2>/dev/null || die "the backup directory cannot be made: $BACKUP_DIR" 2
  [ -w "$BACKUP_DIR" ] || die "the backup directory is not writable: $BACKUP_DIR" 2
  UNITS_ABS=$(cd "$UNITS_DIR" && pwd -P)
  BACKUP_ABS=$(cd "$BACKUP_DIR" && pwd -P)
  case "$UNITS_ABS$INSTALL_DIR$BACKUP_ABS" in
    *" "* | *"	"*)
      die "a path with whitespace in it cannot go into a systemd unit, nor into the commands printed for it: $UNITS_ABS, $INSTALL_DIR or $BACKUP_ABS" 2
      ;;
  esac
  [ -r "$INSTALL_DIR/deploy/scripts/backup.sh" ] ||
    die "deploy/scripts/backup.sh is not under the install directory: $INSTALL_DIR" 2
  # the service unit with two lines changed and every other line as the repository has it
  line=""
  while IFS= read -r line; do
    case $line in
      WorkingDirectory=*) printf 'WorkingDirectory=%s\n' "$INSTALL_DIR" ;;
      ExecStart=*)
        printf 'ExecStart=%s/deploy/scripts/backup.sh %s\n' "$INSTALL_DIR" "$BACKUP_ABS"
        ;;
      *) printf '%s\n' "$line" ;;
    esac
  done <"$ROOT/deploy/systemd/kroker-backup.service" >"$UNITS_ABS/kroker-backup.service"
  [ -z "$line" ] || printf '%s\n' "$line" >>"$UNITS_ABS/kroker-backup.service"
  cat "$ROOT/deploy/systemd/kroker-backup.timer" >"$UNITS_ABS/kroker-backup.timer"
  (
    umask 077
    {
      printf '# What the daily backup needs beside the stack (written by install.sh units).\n'
      if [ -n "${KROKER_BACKUP_RECIPIENT_CERT:-}" ]; then
        printf 'KROKER_BACKUP_RECIPIENT_CERT=%s\n' "$KROKER_BACKUP_RECIPIENT_CERT"
      else
        printf '# KROKER_BACKUP_RECIPIENT_CERT=\n'
      fi
    } >"$UNITS_ABS/backup.env"
  )
  say "units written to $UNITS_ABS"
  printf 'sudo install -m 644 %s/kroker-backup.service %s/kroker-backup.timer /etc/systemd/system/\n' "$UNITS_ABS" "$UNITS_ABS"
  printf 'sudo mkdir -p /etc/kroker && sudo install -m 600 %s/backup.env /etc/kroker/backup.env\n' "$UNITS_ABS"
  printf 'sudo systemctl daemon-reload && sudo systemctl enable --now kroker-backup.timer\n'
  exit 0
fi

# every variable the example lists with an empty value must be set, except the keys that only
# the workers read through env_file: which of those a stack needs is the doctor's row's to say
# (step 3), because it reads the names out of the agent registry. The gateway's object-store
# password is required like the workers' ones (card 2026-12-31-gateway-object-store-credential,
# option A: the gateway's prod login is read-only and install makes sure it exists). A key the
# compose file itself references (HINDSIGHT_API_LLM_API_KEY) is required
# here like any other variable: that row judges the registry alone (the reviewer's round 1).
# The tools here are the basic ones alone: the "Docker missing" rows run with nothing more.
REFERENCED=$(grep -o -E '\$\{[A-Za-z_][A-Za-z0-9_]*' "$COMPOSE_ABS" | tr -d '${')
REQUIRED=""
for name in $(grep -E '^[A-Z][A-Z0-9_]*=$' "$EXAMPLE" | sed 's/=$//'); do
  # listed for the compose file's sake, and unset by design (027 BE-4)
  case $name in KROKER_PUBLIC_URL | KROKER_SECRETS_KEY_PREVIOUS) continue ;; esac
  case $name in
    *_API_KEY) printf '%s\n' "$REFERENCED" | grep -q -x -e "$name" || continue ;;
  esac
  REQUIRED="$REQUIRED $name"
done
EMPTY=""
for name in $REQUIRED; do
  [ -n "$(envvar "$name" "")" ] || EMPTY="$EMPTY $name"
done
[ -z "$EMPTY" ] ||
  die "empty in $ENV_ABS, and the stack needs them set (names only, never the values):$EMPTY" 2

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

# --- how everything here talks to the stack ------------------------------------------------
# The project directory is the install directory: there the compose's env_file (.env.prod, which
# carries the keys to Hindsight and to the workers) and its ./deploy bind mounts resolve, while
# the compose file itself may be the repository's.

compose() {
  if [ -n "${KROKER_COMPOSE_PROJECT:-}" ]; then
    docker compose -p "$KROKER_COMPOSE_PROJECT" --project-directory "$INSTALL_DIR" \
      --env-file "$ENV_ABS" -f "$COMPOSE_ABS" "$@"
  else
    docker compose --project-directory "$INSTALL_DIR" --env-file "$ENV_ABS" -f "$COMPOSE_ABS" "$@"
  fi
}

LOG=$(mktemp "${TMPDIR:-/tmp}/kroker-install.XXXXXX") || die "no scratch file for the logs"
finish() {
  rc=$?
  rm -f "$LOG" 2>/dev/null || true
  exit "$rc"
}
trap finish EXIT
trap 'exit 1' HUP INT TERM

# the lines of a failed command that say something: the last fifteen that are not empty
show_log() {
  grep -v -E '^[[:space:]]*(Container|Network|Volume) ' "$LOG" 2>/dev/null | grep -v '^[[:space:]]*$' |
    tail -15 | sed 's/^/    /' >&2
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

LONG="postgres temporal rustfs hindsight worker-core worker-harness kroker-server kroker-gateway edge sandbox-egress"

show_status() { # the states, one line each: a long-running service with its health, a one-shot with its code
  printf '%s\n' "$STATES" | LC_ALL=C sort |
    while read -r service state code health; do
      case $state in
        exited) say "$service: exited $code" ;;
        *) say "$service: $state $health" ;;
      esac
    done
}

all_healthy() { # every long-running service: a container that is running and healthy
  for service in $LONG; do
    printf '%s\n' "$STATES" | grep -q -x -E "$service running [0-9-]+ healthy" || return 1
  done
}

# --- 1. already installed? -------------------------------------------------------------------
# Before anything is fetched. A run that has nothing to do must move no tag: under this
# daemon's image store an image whose last tag moves leaves no record, so a pull on a healthy
# stack pinned to `latest` would cost the stack the very image an upgrade rolls back to (the
# reviewer's round 1).

STATES=$(states) || die "the state of the project's containers cannot be read"
if [ -n "$STATES" ] && all_healthy; then
  show_status
  say "already installed and healthy; nothing to start and nothing to fetch"
else
  [ -z "$STATES" ] || say "resuming an unfinished install"

  # --- 2. the images ---------------------------------------------------------------------------

  # the kroker image as the compose names it: the migrate service's (its YAML has two spaces for
  # a service and four for its keys); empty is a failure
  KROKER_IMAGE=$(compose config 2>/dev/null |
    awk '/^  migrate:/{f=1;next} f && /^  [^ ]/{exit} f && /^    image:/{print $2; exit}')
  [ -n "$KROKER_IMAGE" ] ||
    die "the kroker image cannot be read from the compose file (the migrate service's image)"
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

  case $MODE in
    pull)
      if ! compose pull --quiet --ignore-buildable >"$LOG" 2>&1; then
        show_log
        die "the pinned images could not be pulled; nothing was changed"
      fi
      if ! docker pull --quiet "$KROKER_IMAGE" >"$LOG" 2>&1; then
        show_log
        die "the kroker image could not be pulled: $KROKER_IMAGE; nothing was changed (a private registry needs docker login; an image built from this checkout needs --build)"
      fi
      # first, and apart (027 T216, T401): a long build from source, and its own message
      if ! compose build --quiet temporal kroker-server kroker-gateway >"$LOG" 2>&1; then
        show_log
        die "the Temporal server, API server or gateway image could not be built from this checkout; nothing was changed"
      fi
      # the proxy's image is nobody's to pull: built here, after everything that was pulled
      if ! compose build --quiet sandbox-egress >"$LOG" 2>&1; then
        show_log
        die "the egress proxy's image could not be built from this checkout; nothing was changed"
      fi
      ;;
    build)
      if ! compose pull --quiet --ignore-buildable >"$LOG" 2>&1; then
        show_log
        die "the pinned images could not be pulled; nothing was changed"
      fi
      # first, and apart (027 T216, T401): a long build from source, and its own message
      if ! compose build --quiet temporal kroker-server kroker-gateway >"$LOG" 2>&1; then
        show_log
        die "the Temporal server, API server or gateway image could not be built from this checkout; nothing was changed"
      fi
      if ! compose build --quiet migrate sandbox-egress >"$LOG" 2>&1; then
        show_log
        die "the kroker image, or the egress proxy image, could not be built from this checkout; nothing was changed"
      fi
      ;;
    none)
      docker image inspect "$KROKER_IMAGE" >/dev/null 2>&1 ||
        die "the kroker image is not on this host: $KROKER_IMAGE (pull it, or build it with --build); nothing was changed"
      docker image inspect "$TEMPORAL_IMAGE" >/dev/null 2>&1 ||
        die "the Temporal server image is not on this host: $TEMPORAL_IMAGE (it is built from this checkout: docker compose --env-file .env.prod -f docker-compose.prod.yml build temporal); nothing was changed"
      docker image inspect "$API_IMAGE" >/dev/null 2>&1 ||
        die "the API server image is not on this host: $API_IMAGE (it is built from this checkout: docker compose --env-file .env.prod -f docker-compose.prod.yml build kroker-server); nothing was changed"
      docker image inspect "$GATEWAY_IMAGE" >/dev/null 2>&1 ||
        die "the gateway image is not on this host: $GATEWAY_IMAGE (it is built from this checkout: docker compose --env-file .env.prod -f docker-compose.prod.yml build kroker-gateway); nothing was changed"
      docker image inspect "$EGRESS_IMAGE" >/dev/null 2>&1 ||
        die "the egress proxy image is not on this host: $EGRESS_IMAGE (it is built from this checkout: docker compose --env-file .env.prod -f docker-compose.prod.yml build sandbox-egress); nothing was changed"
      ;;
  esac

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
    die "the workers are told the sandboxes' network is '${WORKER_NETWORK:-unknown}' (from ${TOLD_FROM}), and the engine names it '${ENGINE_NETWORK:-unknown}' under this project: every sandbox would be refused by name. Set KROKER_SANDBOX_EGRESS_NETWORK in $ENV_FILE to the engine's name; nothing was started"
  fi

  # --- 3. the keys: the doctor's own row, in the image, with this environment -----------------
  # It derives the key names from the agent registry and judges each one. A plain docker run, so
  # that a refusal creates nothing: no volume, no container.

  KEYS_ROW='from sdlc.doctor.checks import check_provider_keys
import sys
r = check_provider_keys()
print("doctor:", r.status, "|", r.detail)
sys.exit(0 if r.status == "PASS" else 1)'
  if ! out=$(docker run --rm --network none --env-file "$ENV_ABS" --entrypoint python \
    "$KROKER_IMAGE" -c "$KEYS_ROW" 2>&1); then
    printf '%s\n' "$out" | grep -v '^[[:space:]]*$' | tail -5 | sed 's/^/    /' >&2
    die "the keys are not in place for this image (the line above names each one); nothing was started"
  fi
  printf '%s\n' "$out" | grep -E '^doctor:' | tail -1

  # --- 4. the whole stack, in one command, waiting for health (no service named: M14) ------
  if ! compose up -d --no-build --pull never --wait --wait-timeout "$WAIT" >"$LOG" 2>&1; then
    show_log
    STATES=$(states) || die "the state of the project's containers cannot be read"
    show_status
    die "the stack did not come up healthy within ${WAIT}s; the containers are left as they are (docker compose ... ps -a, and ... logs <service>); a later run resumes"
  fi
  STATES=$(states) || die "the state of the project's containers cannot be read"
  show_status

  # --- 5. the smoke run: the token-free demo, on a task queue of its own -------------------
  if [ "$SMOKE" = 1 ]; then
    if ! out=$(compose run --rm --no-deps -T worker-core python -m sdlc.demo --timeout 150 2>&1); then
      printf '%s\n' "$out" | grep -v '^[[:space:]]*$' | tail -15 | sed 's/^/    /' >&2
      die "the smoke run failed; the stack is up (the lines above say why)"
    fi
    say "the smoke run: $(printf '%s\n' "$out" | grep -E '^outcome:' | tail -1)"
  fi

fi

# --- the one-time Owner link (027 T407): shown here, written to no file. A re-run on a stack that
# nobody owns yet makes a new one. -------------------------------------------------------------
if link=$(compose exec -T kroker-server python -m kroker_server.bootstrap_link); then
  if [ -n "$link" ]; then
    say "open the bootstrap link below once and sign in: you become the company Owner"
    printf '%s\n' "$link"
  fi
else
  say "warning: the Owner link could not be made; later: docker compose ... exec kroker-server python -m kroker_server.bootstrap_link"
fi

# --- 6. what was installed, and what is left to the operator ----------------------------------

say "the edge answers at https://$(envvar KROKER_EDGE_SITE localhost):$(envvar KROKER_HTTPS_PORT 443) (the certificate is the edge's own until KROKER_EDGE_TLS names another, so a browser warns)"
say "the daily backup is not scheduled by this script: deploy/scripts/install.sh units DIR --backup-dir DIR prints the three commands"
say "OK"
