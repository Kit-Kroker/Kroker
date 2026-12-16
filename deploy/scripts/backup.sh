#!/bin/sh
# 027 T116 (stage BE-1): one backup set of the prod stack (FR-PLT-018).
#
#   backup.sh DEST_DIR [--leave-stopped]
#
# Covers the five databases (pg_dump, custom format), the six buckets of the object store (rc
# mirror) and the secrets: the stack's environment file, sealed to a recipient certificate with
# openssl cms (AES-256-GCM). The envelopes of secrets.secret travel inside the dump of the data
# database; the install's key that opens them is in the environment file and in no database, so
# only the sealed copy of that file keeps it. Each tool runs in the image the stack already has,
# through `docker compose run`: no new image.
#
# A dump taken while the writers write is not a backup. The services that write (temporal,
# hindsight, worker-core, worker-harness) are stopped for the duration and started again after,
# also after a failure; --leave-stopped keeps them down (before an in-place restore). Postgres
# and RustFS stay up: their own tools take the consistent view.
#
# Environment: KROKER_ENV_FILE (.env.prod), KROKER_COMPOSE_FILE (docker-compose.prod.yml),
# KROKER_COMPOSE_PROJECT (the file's own name when unset), KROKER_BACKUP_RECIPIENT_CERT
# (required: the certificate the secrets are sealed to; its private key never comes near the
# stack, and restore.sh needs it).
#
# Not backed up, by design: the pki volume (a fresh stack issues its own authority, and a backup
# must not duplicate private keys), the edge's two volumes, and the three worker volumes.
#
# The daily schedule is deploy/systemd/kroker-backup.timer. On a host without systemd, cron:
#   0 3 * * * cd <the install> && KROKER_BACKUP_RECIPIENT_CERT=<certificate> deploy/scripts/backup.sh <a directory on storage you encrypt>
#
# The set is as sensitive as the stack: run data, workflow history, artifacts and payloads in
# the clear; only the environment file is sealed. The script makes the set private to one user.
#
# Exit: 0 the set is complete; 1 a step failed; 2 usage, or a precondition not met.
# Nothing here prints the value of a variable of the environment file.
set -eu

usage() {
  printf 'usage: backup.sh DEST_DIR [--leave-stopped]\n'
  printf '  DEST_DIR         where the set is written, under a directory named by its UTC time\n'
  printf '  --leave-stopped  do not start again the writers that were stopped\n'
}

die() {
  printf 'backup.sh: %s\n' "$1" >&2
  exit "${2:-1}"
}

[ "$#" -ge 1 ] || {
  usage >&2
  die "DEST_DIR is required" 2
}
case $1 in
  --help)
    usage
    exit 0
    ;;
  -*)
    usage >&2
    die "DEST_DIR is required: an option is not a destination" 2
    ;;
esac
DEST=$1
shift
LEAVE_STOPPED=0
for arg in "$@"; do
  case $arg in
    --leave-stopped) LEAVE_STOPPED=1 ;;
    --help)
      usage
      exit 0
      ;;
    *)
      usage >&2
      die "unknown argument: $arg" 2
      ;;
  esac
done

ENV_FILE=${KROKER_ENV_FILE:-.env.prod}
COMPOSE_FILE=${KROKER_COMPOSE_FILE:-docker-compose.prod.yml}
RECIPIENT_CERT=${KROKER_BACKUP_RECIPIENT_CERT:-}
WRITERS="temporal hindsight worker-core worker-harness"
BUCKETS="artifacts payloads sessions brain-bodies lab-cases lab-hidden"

# --- preconditions: each a refusal, and all before anything needs Docker --------------------

[ -r "$ENV_FILE" ] || die "KROKER_ENV_FILE is not readable: $ENV_FILE" 2
[ -n "$RECIPIENT_CERT" ] ||
  die "KROKER_BACKUP_RECIPIENT_CERT is required: the certificate the secrets are sealed to" 2
[ -r "$RECIPIENT_CERT" ] || die "KROKER_BACKUP_RECIPIENT_CERT is not readable: $RECIPIENT_CERT" 2
[ -r "$COMPOSE_FILE" ] || die "KROKER_COMPOSE_FILE is not readable: $COMPOSE_FILE" 2
if [ -e "$DEST" ] && [ ! -d "$DEST" ]; then die "DEST_DIR exists and is not a directory: $DEST" 2; fi
command -v docker >/dev/null 2>&1 || die "Docker is required: docker is not on PATH" 2
docker info >/dev/null 2>&1 || die "Docker is required: its daemon does not answer" 2
mkdir -p "$DEST" 2>/dev/null || die "DEST_DIR cannot be made: $DEST" 2
[ -w "$DEST" ] || die "DEST_DIR is not writable: $DEST" 2
# absolute from here: a bind mount named by a relative path is a named volume to Docker
DEST=$(cd "$DEST" && pwd) || die "DEST_DIR cannot be entered: $DEST" 2

# --- how everything here talks to the stack ------------------------------------------------

envvar() { # NAME DEFAULT: the environment file's value, else the default
  value=$(grep -E "^$1=" "$ENV_FILE" | tail -1 | cut -d= -f2- || true)
  printf '%s\n' "${value:-$2}"
}

compose() {
  if [ -n "${KROKER_COMPOSE_PROJECT:-}" ]; then
    docker compose -p "$KROKER_COMPOSE_PROJECT" --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@"
  else
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@"
  fi
}

PG_USER=$(envvar POSTGRES_USER postgres)
CONTROL_DB=$(envvar KROKER_CONTROL_DB kroker_control)
DATA_DB=$(envvar KROKER_DATA_DB kroker_data)
TEMPORAL_DB=$(envvar TEMPORAL_DB temporal)
VISIBILITY_DB=$(envvar TEMPORAL_VISIBILITY_DB temporal_visibility)
HINDSIGHT_DB=$(envvar HINDSIGHT_DB hindsight)
DATABASES="$CONTROL_DB $DATA_DB $TEMPORAL_DB $VISIBILITY_DB $HINDSIGHT_DB"

dsn() { # DB: the superuser's, the migrate service's own shape (a certificate, no password)
  printf 'postgresql://%s@postgres:5432/%s?sslmode=verify-full&sslrootcert=/pki/ca.crt&sslcert=/pki/admin/admin.crt&sslkey=/pki/admin/admin.key' "$PG_USER" "$1"
}

# a step in the postgres image, as root without the image's entry point (root reads the admin key)
pg_step() { # DIR UNDER_BACKUP ENTRYPOINT [ARGS...]
  dir=$1
  under=$2
  entry=$3
  shift 3
  compose run --rm --no-deps -T -v "$dir:$under" --entrypoint "$entry" postgres "$@"
}

sql() { # DB SQL: the superuser's rows, one per line, nothing else
  compose run --rm --no-deps -T --entrypoint psql postgres "$(dsn "$1")" -X -v ON_ERROR_STOP=1 -At -c "$2"
}

healthy() { # SERVICE: its container is running and reports healthy
  cid=$(compose ps -q "$1" 2>/dev/null || true)
  [ -n "$cid" ] || return 1
  [ "$(docker inspect -f '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cid" 2>/dev/null)" = "running healthy" ]
}

one_line() { # NAMES...: on one line, separated by spaces
  printf '%s\n' "$@" | tr '\n' ' ' | sed 's/ *$//'
}

# a step in the rustfs-init service: its environment holds the endpoint, the root credentials
# and the CA; the alias is built as T108's init.sh builds it. The service's entry point is
# /bin/sh -c, so the script is its one argument.
RC_INNER=$(cat <<'INNER'
set -eu
encoded_access=$(printf '%s' "$RUSTFS_ACCESS_KEY" | jq -Rsr '@uri')
encoded_secret=$(printf '%s' "$RUSTFS_SECRET_KEY" | jq -Rsr '@uri')
scheme=${RUSTFS_ENDPOINT%%://*}
authority=${RUSTFS_ENDPOINT#*://}
export RC_HOST_kroker="$scheme://$encoded_access:$encoded_secret@$authority"
export RC_CONFIG_DIR=/tmp/rc
mkdir -p "$RC_CONFIG_DIR"
INNER
)
rc_step() { # DIR COMMAND: in the rustfs-init service, with DIR mounted at /backup. As root in
  # the one-off container: rc writes a temporary file beside each object it mirrors, and the
  # set is made the invoking user's by the last step of this script.
  compose run --rm --no-deps -T --user root -v "$1:/backup" rustfs-init "$RC_INNER
$2"
}

# the exact row count of every base table of every schema but the catalogues (never an estimate)
COUNTS_SQL="SELECT table_schema || '.' || table_name || ' ' || (xpath('/row/cnt/text()', query_to_xml(format('select count(*) as cnt from %I.%I', table_schema, table_name), false, true, '')))[1]::text FROM information_schema.tables WHERE table_type = 'BASE TABLE' AND table_schema NOT IN ('pg_catalog', 'information_schema') ORDER BY 1"


table_lines() { # DB: one "TABLE <db> <schema.table> <count>" line per base table. The rows are
  # captured and the command's status checked before anything is done with them: POSIX sh takes
  # the status of a pipeline from its last command, so a count that failed inside a pipe into a
  # loop was silent (the reviewer's round 1).
  rows=$(compose run --rm --no-deps -T --entrypoint psql postgres "$(dsn "$1")" -X -v ON_ERROR_STOP=1 \
    -At -c "$COUNTS_SQL") || return 1
  [ -n "$rows" ] || return 0
  while IFS=' ' read -r table count; do
    printf 'TABLE %s %s %s\n' "$1" "$table" "$count"
  done <<EOF
$rows
EOF
}

# --- the stack itself ----------------------------------------------------------------------

healthy postgres || die "the stack's postgres is not running and healthy: start the stores first" 2
healthy rustfs || die "the stack's rustfs is not running and healthy: start the stores first" 2
PROJECT=${KROKER_COMPOSE_PROJECT:-$(compose config 2>/dev/null | awk '/^name:/{print $2; exit}')}
[ -n "$PROJECT" ] || PROJECT=unknown
CERT_ABS=$(cd "$(dirname "$RECIPIENT_CERT")" && pwd)/$(basename "$RECIPIENT_CERT")
ENV_ABS=$(cd "$(dirname "$ENV_FILE")" && pwd)/$(basename "$ENV_FILE")

# --- from here a failure must leave neither a partial set nor a stopped stack ----------------

STOPPED=""
WORK=""
finish() {
  rc=$?
  if [ -n "$WORK" ] && [ -d "$WORK" ]; then
    # files a container wrote as root or as the server's uid: a root step gives them back first
    pg_step "$WORK" /backup sh -c 'chmod -R u+rwX /backup 2>/dev/null; true' >/dev/null 2>&1 || true
    pg_step "$WORK" /backup sh -c 'chown -R '"$(id -u):$(id -g)"' /backup 2>/dev/null; true' >/dev/null 2>&1 || true
    rm -rf "$WORK" 2>/dev/null || true
  fi
  if [ -n "$STOPPED" ] && [ "$LEAVE_STOPPED" -eq 0 ]; then
    # shellcheck disable=SC2086
    compose start $STOPPED >/dev/null 2>&1 ||
      printf 'backup.sh: could not start again: %s\n' "$(one_line $STOPPED)" >&2
  fi
  exit "$rc"
}
trap finish EXIT
trap 'exit 1' HUP INT TERM

# --- the writers are stopped ----------------------------------------------------------------

STOPPED=$(compose ps --services --status running $WRITERS 2>/dev/null || true)
if [ -n "$STOPPED" ]; then
  printf 'backup: stopping the writers for the dump: %s\n' "$(one_line $STOPPED)"
  # shellcheck disable=SC2086
  compose stop $STOPPED >/dev/null
fi

# --- the set, under a partial name until it is complete --------------------------------------

STAMP=$(date -u +%Y%m%dT%H%M%SZ)
while [ -e "$DEST/$STAMP" ] || [ -e "$DEST/.partial-$STAMP" ]; do # two runs in one second
  sleep 1
  STAMP=$(date -u +%Y%m%dT%H%M%SZ)
done
CREATED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
WORK="$DEST/.partial-$STAMP"
mkdir -p "$WORK/databases" "$WORK/secrets" || die "cannot write under DEST_DIR: $DEST"
for bucket in $BUCKETS; do mkdir -p "$WORK/objects/$bucket"; done

# --- databases ------------------------------------------------------------------------------

for db in $DATABASES; do
  printf 'backup: dumping %s\n' "$db"
  pg_step "$WORK" /backup pg_dump --format=custom --file="/backup/databases/$db.dump" "$(dsn "$db")" ||
    die "pg_dump failed for $db"
done

# --- counts, and the migration ledger -------------------------------------------------------

: >"$WORK/.tables"
for db in $DATABASES; do
  table_lines "$db" >>"$WORK/.tables" || die "the tables of $db cannot be counted"
done
MIGRATION_VERSION=$(sql "$CONTROL_DB" "SELECT max(version) FROM kroker_migration.ledger" 2>/dev/null || true)
[ -n "$MIGRATION_VERSION" ] || MIGRATION_VERSION=unknown

# --- objects: the mirror, then the server's own count against what was mirrored -------------

: >"$WORK/.objects"
for bucket in $BUCKETS; do
  printf 'backup: mirroring the bucket %s\n' "$bucket"
  summary=$(rc_step "$WORK/objects" "rc mirror \"kroker/$bucket\" \"/backup/$bucket\" --overwrite --summary") ||
    die "the mirror of the bucket $bucket failed"
  case $summary in
    *', 0 errors,'*) ;;
    *) die "the mirror of the bucket $bucket reported errors" ;;
  esac
  listed=$(compose run --rm --no-deps -T rustfs-init "$RC_INNER
rc object list \"kroker/$bucket\" --recursive --json") || die "the bucket $bucket cannot be listed"
  case $listed in
    *'"truncated": true'*)
      die "the listing of the bucket $bucket is truncated: more objects than one listing holds"
      ;;
  esac
  on_server=$(printf '%s\n' "$listed" | grep -c '"is_dir": false' || true)
  mirrored=$(find "$WORK/objects/$bucket" -type f | wc -l | tr -d ' ')
  [ "$on_server" = "$mirrored" ] ||
    die "the bucket $bucket holds $on_server objects and $mirrored were mirrored"
  printf 'OBJECTS %s %s\n' "$bucket" "$mirrored" >>"$WORK/.objects"
done

# --- the secrets ----------------------------------------------------------------------------

printf 'backup: sealing the environment file\n'
compose run --rm --no-deps -T -v "$WORK/secrets:/backup" -v "$ENV_ABS:/work/env:ro" \
  -v "$CERT_ABS:/work/recipient.crt:ro" --entrypoint openssl postgres \
  cms -encrypt -binary -aes-256-gcm -in /work/env -out /backup/env.sealed \
  /work/recipient.crt || die "the environment file could not be sealed"

# --- the manifest ---------------------------------------------------------------------------

: >"$WORK/.images"
images=$(compose config --images) || die "the images of the compose file cannot be listed"
for ref in $(printf '%s\n' "$images" | LC_ALL=C sort -u); do
  id=$(docker image inspect --format '{{.Id}}' "$ref" 2>/dev/null || true)
  printf 'IMAGE %s %s\n' "$ref" "${id:-absent}" >>"$WORK/.images"
done
{
  printf 'FORMAT=kroker-backup-1\n'
  printf 'CREATED=%s\n' "$CREATED"
  printf 'PROJECT=%s\n' "$PROJECT"
  printf 'COMPOSE_FILE=%s\n' "$COMPOSE_FILE"
  printf 'MIGRATION_VERSION=%s\n' "$MIGRATION_VERSION"
  printf 'WRITERS_STOPPED=%s\n' "$(one_line $STOPPED)"
  cat "$WORK/.images" "$WORK/.tables" "$WORK/.objects"
} >"$WORK/manifest"
rm -f "$WORK/.images" "$WORK/.tables" "$WORK/.objects"

# --- complete: the marker, the checksums, and the set made private to the invoking user -----

printf 'backup: writing the checksums\n'
compose run --rm --no-deps -T -v "$WORK:/backup" -e "TARGET_UID=$(id -u)" -e "TARGET_GID=$(id -g)" \
  --entrypoint sh postgres -c '
    set -eu
    cd /backup
    : > BACKUP_COMPLETE
    # one line per file of the set, named from the root of the set (the format of sha256sum)
    find . -type f ! -name SHA256SUMS -exec sha256sum {} + | sed "s|^\([0-9a-f]\{64\}\)  \./|\1  |" | LC_ALL=C sort -k 2 > SHA256SUMS
    chown -R "$TARGET_UID:$TARGET_GID" .
    find . -type d -exec chmod 700 {} +
    find . -type f -exec chmod 600 {} +
  ' || die "the set could not be completed"

mv "$WORK" "$DEST/$STAMP" || die "the set could not be moved into place"
WORK=""

# --- the writers come back ------------------------------------------------------------------

if [ -n "$STOPPED" ] && [ "$LEAVE_STOPPED" -eq 0 ]; then
  printf 'backup: starting again: %s\n' "$(one_line $STOPPED)"
  # shellcheck disable=SC2086
  compose start $STOPPED >/dev/null || die "the writers could not be started again: $STOPPED"
  STOPPED=""
fi

printf 'backup: %s\n' "$DEST/$STAMP"
