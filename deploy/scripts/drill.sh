#!/bin/sh
# 027 T116 (stage BE-1): the restore drill (FR-PLT-018, AS-PLT-05, SC-008).
#
#   drill.sh
#
# Given the last backup, when it is restored into a fresh stack, then a smoke run passes. Here,
# end to end, on two throwaway stacks (projects of their own: their networks, their volumes, and
# nothing published, since the edge is not started):
#
#   1. the images this checkout builds (the kroker one and the Temporal server), and the
#      pinned ones
#   2. a source stack; the token-free demo runs once (real workflow state, real objects)
#   3. sentinels: a row in each of the four databases other than Temporal's, an object in each
#      of the six buckets, a variable in the environment file
#   4. backup.sh (it stops Temporal for the dump and starts it again)
#   5. the source stack is removed with its volumes
#   6. a destination stack with a NEW environment file (new passwords: the restore cannot lean
#      on the old ones), in the first phase of a restore
#   7. restore.sh; the second phase
#   8. every sentinel back byte for byte, and the demo again
#
# Not started, by ruling: Hindsight and the edge. Hindsight's database is restored and its
# counts checked by restore.sh. The demo is judged by its exit code: its teardown logs a
# NotFoundError for an activity its worker never registered (on file since T113).
#
# scripts/check_restore.py runs this as the gate: without Docker it skips on a workstation and
# fails in CI. Needs Docker, the pinned images, and minutes.
#
# Exit: 0 the drill passed; 1 it failed, at the step named; 2 usage.
set -eu

usage() {
  printf 'usage: drill.sh\n'
  printf 'The restore drill of deploy/scripts/backup.sh and restore.sh, on two throwaway stacks.\n'
  printf 'It needs Docker and takes minutes. scripts/check_restore.py is the gate that runs it.\n'
}

die() {
  printf 'drill.sh: %s\n' "$1" >&2
  exit "${2:-1}"
}

for arg in "$@"; do
  case $arg in
    --help)
      usage
      exit 0
      ;;
    *) usage >&2; die "unknown argument: $arg (drill.sh takes none)" 2 ;;
  esac
done

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT" || die "cannot enter the repository"
COMPOSE_FILE=$ROOT/docker-compose.prod.yml
EXAMPLE=$ROOT/.env.prod.example
PG_IMAGE=pgvector/pgvector:1.0.0-pg16 # the compose's own pin: it carries openssl
BUCKETS="artifacts payloads sessions brain-bodies lab-cases lab-hidden"
[ -f "$ROOT/deploy/scripts/backup.sh" ] || die "deploy/scripts/backup.sh is missing"
[ -f "$ROOT/deploy/scripts/restore.sh" ] || die "deploy/scripts/restore.sh is missing"
[ -r "$EXAMPLE" ] || die ".env.prod.example is missing"
command -v docker >/dev/null 2>&1 || die "Docker is required: docker is not on PATH" 2
docker info >/dev/null 2>&1 || die "Docker is required: its daemon does not answer" 2

START=$(date +%s)
SRC=kroker-drill-src-$$
DST=kroker-drill-dst-$$
WORK=$(mktemp -d "${TMPDIR:-/tmp}/kroker-restore-drill.XXXXXX") || die "no scratch directory"
SRC_ENV=$WORK/src.env
DST_ENV=$WORK/dst.env

step() { printf '\n=== %s ===\n' "$1"; }
note() { printf 'drill: %s\n' "$1"; }
token() { od -An -N8 -tx1 /dev/urandom | tr -d ' \n'; }

compose_of() { # PROJECT ENV_FILE [docker compose arguments...]
  project=$1
  env=$2
  shift 2
  docker compose -p "$project" --env-file "$env" -f "$COMPOSE_FILE" "$@"
}

healthy() { # PROJECT ENV_FILE SERVICE: its container is running and reports healthy
  cid=$(compose_of "$1" "$2" ps -q "$3" 2>/dev/null || true)
  [ -n "$cid" ] || return 1
  [ "$(docker inspect -f '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cid" 2>/dev/null)" = "running healthy" ]
}

wait_exited() { # PROJECT SERVICE...: each one-shot exited 0, within four minutes each
  project=$1
  shift
  for service in "$@"; do
    end=$(( $(date +%s) + 240 ))
    while :; do
      state=$(docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' "$project-$service-1" 2>/dev/null || true)
      case $state in
        'exited 0') break ;;
        exited*) die "the one-shot $service of $project ended with: $state" ;;
      esac
      [ "$(date +%s)" -lt "$end" ] || die "the one-shot $service of $project did not finish in four minutes"
      sleep 2
    done
  done
}

make_env() { # OUT: the example with every empty password set to a generated value. Each value is
  # named before it is used: no line of this script reads as a password with a literal value.
  t=$(token)
  pg_pw=drill-pg-$t
  temporal_pw=drill-temporal-$t
  rustfs_pw=drill-rustfs-$t
  s3_pw=drill-s3-$t
  sed -E \
    -e "s|^POSTGRES_PASSWORD=$|POSTGRES_PASSWORD=$pg_pw|" \
    -e "s|^KROKER_LOGIN_PASSWORD_([A-Z_]+)=$|KROKER_LOGIN_PASSWORD_\\1=$s3_pw|" \
    -e "s|^TEMPORAL_POSTGRES_PASSWORD=$|TEMPORAL_POSTGRES_PASSWORD=$temporal_pw|" \
    -e 's|^RUSTFS_ACCESS_KEY=$|RUSTFS_ACCESS_KEY=kroker-drill-root|' \
    -e "s|^RUSTFS_SECRET_KEY=$|RUSTFS_SECRET_KEY=$rustfs_pw|" \
    -e "s|^KROKER_S3_PASSWORD_([A-Z_]+)=$|KROKER_S3_PASSWORD_\\1=$s3_pw|" \
    "$EXAMPLE" >"$1"
  [ -z "$(grep -E '^(POSTGRES_PASSWORD|KROKER_LOGIN_PASSWORD_[A-Z_]+|TEMPORAL_POSTGRES_PASSWORD|RUSTFS_SECRET_KEY|KROKER_S3_PASSWORD_[A-Z_]+)=$' "$1")" ] ||
    die "an empty password is left in the drill's environment file"
}

envvar() { grep -E "^$2=" "$1" | tail -1 | cut -d= -f2-; } # ENV_FILE NAME
admin_dsn() { # DB: the superuser's, the migrate service's own shape (a certificate, no password)
  printf 'postgresql://postgres@postgres:5432/%s?sslmode=verify-full&sslrootcert=/pki/ca.crt&sslcert=/pki/admin/admin.crt&sslkey=/pki/admin/admin.key' "$1"
}

# in the rustfs-init service, the alias of T108's init.sh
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

cleanup() {
  rc=$?
  if [ -f "$SRC_ENV" ]; then compose_of "$SRC" "$SRC_ENV" down -v --remove-orphans >/dev/null 2>&1 || true; fi
  if [ -f "$DST_ENV" ]; then compose_of "$DST" "$DST_ENV" down -v --remove-orphans >/dev/null 2>&1 || true; fi
  rm -rf "$WORK" 2>/dev/null || true
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

# === 1. the images ==========================================================================

step "1. the images: the ones this checkout builds, and the pinned ones"
make_env "$SRC_ENV"
# migrate tags the shared kroker-worker image (temporal-setup and worker-core use its name);
# temporal is built from deploy/temporal/authorizer and is not on GHCR (install.sh's rule:
# the Temporal server image is built from this checkout). The pinned externals are pulled.
docker compose -p "$SRC" --env-file "$SRC_ENV" -f "$COMPOSE_FILE" build migrate temporal >/dev/null ||
  die "the kroker and Temporal images could not be built from this tree"
docker compose -p "$SRC" --env-file "$SRC_ENV" -f "$COMPOSE_FILE" pull -q postgres temporal-schema temporal-namespace rustfs rustfs-init >/dev/null 2>&1 ||
  die "the pinned images could not be pulled"
docker run --rm -v "$WORK:/work" -e "TARGET_UID=$(id -u)" -e "TARGET_GID=$(id -g)" --entrypoint sh "$PG_IMAGE" -c '
  set -eu
  mkdir -p /work/keys
  cd /work/keys
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout recipient.key -out recipient.crt -subj "/CN=kroker-restore-drill" -days 2 >/dev/null 2>&1
  chown "$TARGET_UID:$TARGET_GID" /work/keys recipient.key recipient.crt
  chmod 700 /work/keys
  chmod 600 recipient.key
' || die "a recipient pair could not be made"

# === 2. the source stack, and the demo once ================================================

step "2. the source stack"
compose_of "$SRC" "$SRC_ENV" up -d --no-build --pull never pki postgres migrate postgres-init rustfs rustfs-init >/dev/null ||
  die "the stores of the source stack did not come up"
wait_exited "$SRC" pki migrate postgres-init rustfs-init
compose_of "$SRC" "$SRC_ENV" up -d --no-build --pull never temporal-schema temporal temporal-namespace temporal-setup >/dev/null ||
  die "Temporal's jobs of the source stack did not start"
wait_exited "$SRC" temporal-schema temporal-namespace temporal-setup
healthy "$SRC" "$SRC_ENV" postgres || die "postgres of the source stack never became healthy"
healthy "$SRC" "$SRC_ENV" rustfs || die "rustfs of the source stack never became healthy"
note "the token-free demo, through the worker-core service's own environment"
compose_of "$SRC" "$SRC_ENV" run --rm --no-deps -T worker-core python -m sdlc.demo --timeout 150 >"$WORK/demo-1.log" 2>&1 || {
  tail -20 "$WORK/demo-1.log" >&2
  die "the first demo run failed on the source stack"
}
note "the first demo run: exit 0"

# === 3. the sentinels ========================================================================

step "3. the sentinels"
TOKEN=$(token)
for name in KROKER_CONTROL_DB KROKER_DATA_DB TEMPORAL_VISIBILITY_DB HINDSIGHT_DB; do
  db=$(envvar "$SRC_ENV" "$name")
  compose_of "$SRC" "$SRC_ENV" exec -T postgres psql "$(admin_dsn "$db")" -X -v ON_ERROR_STOP=1 -q \
    -c 'CREATE TABLE public.backup_probe (id integer PRIMARY KEY, note text NOT NULL)' \
    -c "INSERT INTO public.backup_probe VALUES (1, '$TOKEN')" >/dev/null ||
    die "the sentinel row could not be written to $db"
done
compose_of "$SRC" "$SRC_ENV" run --rm --no-deps -T -e "DRILL_TOKEN=$TOKEN" rustfs-init "$RC_INNER
for bucket in $BUCKETS; do
  printf '%s' \"\$DRILL_TOKEN\" | rc pipe \"kroker/\$bucket/backup-probe.txt\"
done" >/dev/null || die "the sentinel objects could not be written"
printf 'KROKER_BACKUP_PROBE=%s\n' "$TOKEN" >>"$SRC_ENV"
note "a row in four databases, an object in six buckets, a variable in the environment file"

# === 4. the backup =========================================================================

step "4. backup.sh"
LAST=$(KROKER_ENV_FILE="$SRC_ENV" KROKER_COMPOSE_PROJECT="$SRC" KROKER_BACKUP_RECIPIENT_CERT="$WORK/keys/recipient.crt" \
  sh "$ROOT/deploy/scripts/backup.sh" "$WORK/backups" 2>&1) || {
  printf '%s\n' "$LAST" >&2
  die "backup.sh failed on the source stack"
}
printf '%s\n' "$LAST" | tail -3
SET=$(printf '%s\n' "$LAST" | tail -1 | sed 's/^backup: //')
[ -d "$SET" ] && [ -f "$SET/BACKUP_COMPLETE" ] || die "backup.sh did not name a complete set"

# === 5. the source stack is gone ============================================================

step "5. the source stack is removed with its volumes"
compose_of "$SRC" "$SRC_ENV" down -v --remove-orphans >/dev/null || die "the source stack could not be removed"

# === 6. the destination stack ===============================================================

step "6. a fresh stack, with new passwords, in the first phase of a restore"
make_env "$DST_ENV"
compose_of "$DST" "$DST_ENV" up -d --no-build --pull never pki postgres migrate postgres-init rustfs rustfs-init >/dev/null ||
  die "the stores of the destination stack did not come up"
wait_exited "$DST" pki migrate postgres-init rustfs-init
healthy "$DST" "$DST_ENV" postgres || die "postgres of the destination stack never became healthy"
healthy "$DST" "$DST_ENV" rustfs || die "rustfs of the destination stack never became healthy"

# === 7. the restore =========================================================================

step "7. restore.sh"
LAST=$(KROKER_ENV_FILE="$DST_ENV" KROKER_COMPOSE_PROJECT="$DST" KROKER_BACKUP_RECIPIENT_KEY="$WORK/keys/recipient.key" \
  KROKER_RESTORED_ENV="$WORK/env.restored" sh "$ROOT/deploy/scripts/restore.sh" "$SET" 2>&1) || {
  printf '%s\n' "$LAST" >&2
  die "restore.sh failed on the destination stack"
}
printf '%s\n' "$LAST" | tail -4
compose_of "$DST" "$DST_ENV" up -d --no-build --pull never temporal-schema temporal temporal-namespace temporal-setup >/dev/null ||
  die "Temporal's jobs of the destination stack did not start"
wait_exited "$DST" temporal-schema temporal-namespace temporal-setup

# === 8. every sentinel, and the demo again ==================================================

step "8. the checks"
for name in KROKER_CONTROL_DB KROKER_DATA_DB TEMPORAL_VISIBILITY_DB HINDSIGHT_DB; do
  db=$(envvar "$DST_ENV" "$name")
  got=$(compose_of "$DST" "$DST_ENV" exec -T postgres psql "$(admin_dsn "$db")" -X -v ON_ERROR_STOP=1 -At \
    -c 'SELECT note FROM public.backup_probe') || die "the sentinel row of $db is not back"
  [ "$got" = "$TOKEN" ] || die "the sentinel row of $db came back changed"
done
note "the four sentinel rows: back byte for byte"
raw=$(compose_of "$DST" "$DST_ENV" run --rm --no-deps -T rustfs-init "$RC_INNER
for bucket in $BUCKETS; do rc object show \"kroker/\$bucket/backup-probe.txt\"; done") ||
  die "the sentinel objects could not be read back"
got=$(printf '%s' "$raw" | tr -d '\n')
want=$(for bucket in $BUCKETS; do printf '%s' "$TOKEN"; done)
[ "$got" = "$want" ] || die "a sentinel object came back changed"
note "the six sentinel objects: back byte for byte"
grep -q -x "KROKER_BACKUP_PROBE=$TOKEN" "$WORK/env.restored" ||
  die "the sentinel variable is not in the opened environment file"
note "the sentinel variable: back from the sealed environment file"
note "the token-free demo again, on the restored stack"
compose_of "$DST" "$DST_ENV" run --rm --no-deps -T worker-core python -m sdlc.demo --timeout 150 >"$WORK/demo-2.log" 2>&1 || {
  tail -20 "$WORK/demo-2.log" >&2
  die "the second demo run failed on the restored stack"
}
note "the second demo run: exit 0"

printf '\nrestore drill: PASSED in %ss\n' "$(( $(date +%s) - START ))"
