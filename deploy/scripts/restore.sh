#!/bin/sh
# 027 T116 (stage BE-1): one backup set back into a stack (FR-PLT-018, AS-PLT-05).
#
#   restore.sh BACKUP_DIR
#
# A restore lands on a stack that already has its roles, its schema and its buckets, made by its
# own scripts (the migration job, the logins, the bucket init). So the set carries no globals:
# the roles are the stack's, with the stack's own passwords, and every restored table keeps the
# owner the dump recorded. Two phases, because the Temporal server must not run over its own
# database while it is replaced:
#
#   1. docker compose ... up -d pki postgres migrate postgres-init rustfs rustfs-init
#   2. restore.sh <a set of backup.sh>
#   3. docker compose ... up -d          (the rest: Temporal's jobs, Hindsight, the workers, the edge)
#
# The script verifies every checksum before it touches anything, restores the five databases as
# the superuser over TLS, mirrors the six buckets back, opens the sealed environment file beside
# the stack's (never over it: KROKER_RESTORED_ENV must not exist) and reports the NAMES of the
# variables that differ, runs the migration job (an older backup comes forward; a same-version
# one is unchanged), and compares every table count and every bucket count with the manifest.
#
# Environment: KROKER_ENV_FILE (.env.prod), KROKER_COMPOSE_FILE (docker-compose.prod.yml),
# KROKER_COMPOSE_PROJECT (the file's own name when unset), KROKER_BACKUP_RECIPIENT_KEY
# (required: the private key of the certificate the set was sealed to), KROKER_RESTORED_ENV
# (default: the environment file's name with .restored; written, never overwritten).
#
# What the opened file changes is the operator's decision. The passwords of a fresh stack are its
# own (its roles were made with them, and no DSN carries a password); what only the backup has
# is the model keys and, when the secrets store lands, the install's key.
#
# Exit: 0 restored and every count equal; 1 a step failed or a count differs; 2 usage, or a
# precondition not met. Nothing here prints the value of a variable of either environment file.
set -eu

usage() {
  printf 'usage: restore.sh BACKUP_DIR\n'
  printf '  BACKUP_DIR  a complete set of backup.sh (one that holds BACKUP_COMPLETE)\n'
  printf 'The stack is in the first phase of a restore: the stores and their one-shots up, no\n'
  printf 'writer (temporal, hindsight, worker-core, worker-harness) running.\n'
}

die() {
  printf 'restore.sh: %s\n' "$1" >&2
  exit "${2:-1}"
}

[ "$#" -eq 1 ] || {
  usage >&2
  die "BACKUP_DIR is required, and it is the only argument" 2
}
case $1 in
  --help)
    usage
    exit 0
    ;;
  -*) usage >&2; die "unknown argument: $1" 2 ;;
esac
BACKUP_DIR=$1

ENV_FILE=${KROKER_ENV_FILE:-.env.prod}
COMPOSE_FILE=${KROKER_COMPOSE_FILE:-docker-compose.prod.yml}
RECIPIENT_KEY=${KROKER_BACKUP_RECIPIENT_KEY:-}
RESTORED_ENV=${KROKER_RESTORED_ENV:-$ENV_FILE.restored}
WRITERS="temporal hindsight worker-core worker-harness"
BUCKETS="artifacts payloads sessions brain-bodies lab-cases lab-hidden"

# --- preconditions: each a refusal, and all before anything needs Docker --------------------

[ -r "$ENV_FILE" ] || die "KROKER_ENV_FILE is not readable: $ENV_FILE" 2
[ -r "$COMPOSE_FILE" ] || die "KROKER_COMPOSE_FILE is not readable: $COMPOSE_FILE" 2
[ -d "$BACKUP_DIR" ] || die "BACKUP_DIR is not a directory: $BACKUP_DIR" 2
[ -f "$BACKUP_DIR/BACKUP_COMPLETE" ] || die "BACKUP_DIR is not a complete set: BACKUP_COMPLETE is missing" 2
[ -f "$BACKUP_DIR/manifest" ] || die "BACKUP_DIR is not a complete set: manifest is missing" 2
FORMAT=$(grep -E '^FORMAT=' "$BACKUP_DIR/manifest" | tail -1 | cut -d= -f2- || true)
[ "$FORMAT" = "kroker-backup-1" ] ||
  die "FORMAT=$FORMAT is not a format this restore reads: kroker-backup-1 only" 2
[ -n "$RECIPIENT_KEY" ] ||
  die "KROKER_BACKUP_RECIPIENT_KEY is required: the private key of the certificate the set was sealed to" 2
[ -r "$RECIPIENT_KEY" ] || die "KROKER_BACKUP_RECIPIENT_KEY is not readable: $RECIPIENT_KEY" 2
[ ! -e "$RESTORED_ENV" ] ||
  die "KROKER_RESTORED_ENV already exists and a restore never overwrites a file: $RESTORED_ENV" 2
command -v docker >/dev/null 2>&1 || die "Docker is required: docker is not on PATH" 2
docker info >/dev/null 2>&1 || die "Docker is required: its daemon does not answer" 2

# --- how everything here talks to the stack (backup.sh's own) ------------------------------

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
dsn() { # DB: the superuser's, the migrate service's own shape (a certificate, no password)
  printf 'postgresql://%s@postgres:5432/%s?sslmode=verify-full&sslrootcert=/pki/ca.crt&sslcert=/pki/admin/admin.crt&sslkey=/pki/admin/admin.key' "$PG_USER" "$1"
}

healthy() { # SERVICE: its container is running and reports healthy
  cid=$(compose ps -q "$1" 2>/dev/null || true)
  [ -n "$cid" ] || return 1
  [ "$(docker inspect -f '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cid" 2>/dev/null)" = "running healthy" ]
}

one_line() { # NAMES...: on one line, separated by spaces
  printf '%s\n' "$@" | tr '\n' ' ' | sed 's/ *$//'
}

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
rc_step() { # DIR COMMAND: in the rustfs-init service, with DIR mounted read-only at /backup. As
  # root in the one-off container: the set is private to the invoking user, and nothing is
  # written to it here.
  compose run --rm --no-deps -T --user root -v "$1:/backup:ro" rustfs-init "$RC_INNER
$2"
}

COUNTS_SQL="SELECT table_schema || '.' || table_name || ' ' || (xpath('/row/cnt/text()', query_to_xml(format('select count(*) as cnt from %I.%I', table_schema, table_name), false, true, '')))[1]::text FROM information_schema.tables WHERE table_type = 'BASE TABLE' AND table_schema NOT IN ('pg_catalog', 'information_schema') ORDER BY 1"

names_of() { grep -E '^[A-Za-z_][A-Za-z0-9_]*=' "$1" | cut -d= -f1 | LC_ALL=C sort -u; }
value_of() { grep -E "^$2=" "$1" | tail -1 | cut -d= -f2- || true; }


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

healthy postgres || die "the stack's postgres is not running and healthy: bring the stores up first" 2
healthy rustfs || die "the stack's rustfs is not running and healthy: bring the stores up first" 2
RUNNING=$(compose ps --services --status running $WRITERS 2>/dev/null || true)
[ -z "$RUNNING" ] ||
  die "a writer is running and must be stopped first: $(one_line $RUNNING)" 2

BACKUP_ABS=$(cd "$BACKUP_DIR" && pwd)
KEY_ABS=$(cd "$(dirname "$RECIPIENT_KEY")" && pwd)/$(basename "$RECIPIENT_KEY")
OUT_DIR=$(cd "$(dirname "$RESTORED_ENV")" && pwd)
OUT_NAME=$(basename "$RESTORED_ENV")

# --- 1. every checksum, before anything is touched ------------------------------------------

printf 'restore: verifying the checksums\n'
if ! compose run --rm --no-deps -T -v "$BACKUP_ABS:/backup:ro" --entrypoint sh postgres \
  -c 'cd /backup && sha256sum -c --quiet SHA256SUMS'; then
  die "a file of the backup set fails its checksum (the lines above name them); nothing was restored"
fi

# --- 2. the databases: every one is confirmed to exist before any is restored ---------------

present=0
MISSING=""
for dump in "$BACKUP_ABS"/databases/*.dump; do # a glob: a path with spaces is one word
  [ -f "$dump" ] || continue
  present=1
  db=$(basename "$dump" .dump)
  [ -n "$(compose run --rm --no-deps -T --entrypoint psql postgres "$(dsn postgres)" -X -At -c "SELECT datname FROM pg_database WHERE datname = '$db'")" ] ||
    MISSING="$MISSING $db"
done
[ "$present" -eq 1 ] || die "the set holds no database dump"
[ -z "$MISSING" ] ||
  die "no database on this stack for the dumps of:$MISSING: the migration job makes them (the first phase)" 2
for dump in "$BACKUP_ABS"/databases/*.dump; do
  [ -f "$dump" ] || continue
  db=$(basename "$dump" .dump)
  printf 'restore: restoring the database %s\n' "$db"
  compose run --rm --no-deps -T -v "$BACKUP_ABS:/backup:ro" --entrypoint pg_restore postgres \
    --dbname="$(dsn "$db")" --clean --if-exists --exit-on-error "/backup/databases/$db.dump" ||
    die "pg_restore failed for $db"
done

# --- 3. the objects -------------------------------------------------------------------------

for dir in "$BACKUP_ABS"/objects/*/; do
  bucket=$(basename "$dir")
  printf 'restore: mirroring back the bucket %s\n' "$bucket"
  summary=$(rc_step "$BACKUP_ABS/objects" "rc mirror \"/backup/$bucket\" \"kroker/$bucket\" --overwrite --summary") ||
    die "the mirror back of the bucket $bucket failed"
  case $summary in
    *', 0 errors,'*) ;;
    *) die "the mirror back of the bucket $bucket reported errors" ;;
  esac
done

# --- 4. the secrets: opened beside the stack's environment file, never over it -------------

printf 'restore: opening the sealed environment file\n'
compose run --rm --no-deps -T -v "$BACKUP_ABS/secrets:/backup:ro" -v "$KEY_ABS:/work/recipient.key:ro" \
  -v "$OUT_DIR:/out" -e "TARGET_UID=$(id -u)" -e "TARGET_GID=$(id -g)" -e "OUT_NAME=$OUT_NAME" \
  --entrypoint sh postgres -c '
    set -eu
    openssl cms -decrypt -binary -in /backup/env.sealed -inkey /work/recipient.key -out "/out/$OUT_NAME"
    chown "$TARGET_UID:$TARGET_GID" "/out/$OUT_NAME"
    chmod 600 "/out/$OUT_NAME"
  ' || die "the sealed environment file could not be opened: is this the recipient's key?"
printf 'restore: the opened environment file is %s\n' "$RESTORED_ENV"

# --- 5. the migration job: an older backup comes forward -----------------------------------

printf 'restore: running the migration job\n'
compose run --rm --no-deps -T migrate || die "the migration job failed on the restored schema"

# --- 6. every count against the manifest ----------------------------------------------------

DIFFS=0
for db in $(grep -E '^TABLE ' "$BACKUP_ABS/manifest" | awk '{print $2}' | LC_ALL=C sort -u); do
  want=$(grep -E "^TABLE $db " "$BACKUP_ABS/manifest" | LC_ALL=C sort)
  raw=$(table_lines "$db") || die "the tables of $db cannot be counted after the restore"
  got=$(printf '%s\n' "$raw" | LC_ALL=C sort)
  if [ "$want" = "$got" ]; then
    printf 'restore: %s: %s tables, every count as backed up\n' "$db" "$(printf '%s\n' "$want" | grep -c . || true)"
  else
    DIFFS=$((DIFFS + 1))
    printf 'restore: %s: counts differ from the manifest:\n' "$db" >&2
    printf '%s\n' "$want" | sed 's/^/    backed up: /' >&2
    printf '%s\n' "$got" | sed 's/^/    restored:  /' >&2
  fi
done
grep -E '^OBJECTS ' "$BACKUP_ABS/manifest" | while read -r _ bucket count; do
  listed=$(compose run --rm --no-deps -T rustfs-init "$RC_INNER
rc object list \"kroker/$bucket\" --recursive --json") || die "the bucket $bucket cannot be listed"
  case $listed in
    *'"truncated": true'*) die "the listing of the bucket $bucket is truncated" ;;
  esac
  got=$(printf '%s\n' "$listed" | grep -c '"is_dir": false' || true)
  if [ "$got" = "$count" ]; then
    printf 'restore: the bucket %s: %s objects, as backed up\n' "$bucket" "$count"
  else
    printf 'restore: the bucket %s: %s objects, the manifest says %s\n' "$bucket" "$got" "$count" >&2
    exit 1
  fi
done || DIFFS=$((DIFFS + 1))

# --- the names, never the values -----------------------------------------------------------

if [ -r "$RESTORED_ENV" ]; then
  ONLY_BACKUP=""
  CHANGED=""
  for name in $(names_of "$RESTORED_ENV"); do
    if grep -q -E "^$name=" "$ENV_FILE"; then
      [ "$(value_of "$RESTORED_ENV" "$name")" = "$(value_of "$ENV_FILE" "$name")" ] || CHANGED="$CHANGED $name"
    else
      ONLY_BACKUP="$ONLY_BACKUP $name"
    fi
  done
  ONLY_STACK=""
  for name in $(names_of "$ENV_FILE"); do
    grep -q -E "^$name=" "$RESTORED_ENV" || ONLY_STACK="$ONLY_STACK $name"
  done
  printf 'restore: variables only the backup has:%s\n' "${ONLY_BACKUP:- none}"
  printf 'restore: variables whose value differs:%s\n' "${CHANGED:- none}"
  printf 'restore: variables only this stack has:%s\n' "${ONLY_STACK:- none}"
  printf 'restore: merge what the stack needs from %s by hand; no value was printed\n' "$RESTORED_ENV"
fi

[ "$DIFFS" -eq 0 ] || die "$DIFFS difference(s) between the restored stack and the manifest"
printf 'restore: OK\n'
