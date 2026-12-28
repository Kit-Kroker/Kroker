#!/bin/sh
# 027 T111 (stage BE-1): one-shot setup for Temporal 1.32.3 on Postgres.
#
# Two steps, each safe to repeat, that docker-compose.prod.yml runs in this order:
#   schema     the schema of the pinned server, in two databases of a Postgres that exists
#   namespace  the namespace, with its retention
# The search attributes are registered afterwards by register_search_attributes.py, which needs
# the kroker image: this script runs in temporalio/admin-tools:1.32.3 (busybox sh, nc, grep, sed,
# tr, awk; temporal-sql-tool, temporal) and in nothing else.
#
#   setup.sh schema | namespace | all
#
# schema, required: SQL_HOST SQL_USER SQL_PASSWORD
# schema, optional: SQL_PORT (5432), SQL_PLUGIN (postgres12_pgx), TEMPORAL_DB (temporal),
#   TEMPORAL_VISIBILITY_DB (temporal_visibility), TEMPORAL_SKIP_CREATE_DB (0),
#   TEMPORAL_SETUP_TIMEOUT (60), TEMPORAL_SCHEMA_DIR (/etc/temporal/schema/postgresql/v12),
#   SQL_TOOL_BIN (temporal-sql-tool of the image). SQL_TLS* go to temporal-sql-tool as they are.
# namespace, required: TEMPORAL_ADDRESS
# namespace, optional: TEMPORAL_NAMESPACE (default), TEMPORAL_RETENTION (90d),
#   TEMPORAL_SETUP_TIMEOUT (60: also how long a frontend that is not healthy yet, or refuses
#   the connection, is waited for, 027 T228), TEMPORAL_CLI_BIN (temporal of the image).
#   TEMPORAL_TLS* go to the temporal CLI as they are.
#
# The script holds no credential and prints none. SQL_PASSWORD reaches temporal-sql-tool through
# the environment only; what a tool printed on failure is repeated with the password struck out.
#
# TEMPORAL_SKIP_CREATE_DB=1 is for a login that may not create databases (T104 creates them):
# the two are then expected to exist, and a missing one is an error.
set -eu

die() {
  printf 'setup.sh: %s\n' "$1" >&2
  exit 1
}

newline='
'

[ "$#" -eq 1 ] || die "usage: setup.sh schema | namespace | all"
MODE=$1
case "$MODE" in
  schema | namespace | all) ;;
  *) die "unknown mode: expected schema, namespace or all" ;;
esac

WORK_DIR=$(mktemp -d "${TMPDIR:-/tmp}/kroker-temporal-setup.XXXXXX") || die "no scratch directory"
trap 'rm -rf "$WORK_DIR"' EXIT HUP INT TERM

# --- checks, each before anything is called ---

# one_line NAME VALUE: not empty, not all whitespace, no control character. The value is never
# repeated in a message.
one_line() {
  [ -n "${2:-}" ] || die "$1 is required"
  [ -n "$(printf '%s' "$2" | tr -d '[:space:]')" ] || die "$1 is required"
  # grep reads lines, so it never sees a newline: that one is looked for here, the rest there
  case "$2" in *"$newline"*) die "$1 must be one line" ;; esac
  if printf '%s' "$2" | LC_ALL=C grep -q '[[:cntrl:]]'; then die "$1 must be one line"; fi
  return 0
}

# matches NAME VALUE REGEX: one line, and the whole of it is the extended regular expression
matches() {
  one_line "$1" "$2"
  printf '%s' "$2" | LC_ALL=C grep -Eq "^($3)\$" || die "$1 is not valid"
  return 0
}

# port NAME VALUE: a decimal port from 1 to 65535
port() {
  matches "$1" "$2" '[0-9]{1,5}'
  port_value=$(printf '%s' "$2" | sed 's/^0*//')
  [ -n "$port_value" ] && [ "$port_value" -le 65535 ] || die "$1 must be between 1 and 65535"
}

# address NAME VALUE: host and port, or an IPv6 address in brackets and a port
address() {
  one_line "$1" "$2"
  case "$2" in
    \[*\]:*)
      address_host=${2%%]:*}
      address_host=${address_host#[}
      address_port=${2#*]:}
      matches "$1" "$address_host" '[0-9A-Fa-f:.]+'
      ;;
    *:*)
      address_host=${2%:*}
      address_port=${2##*:}
      case "$address_host" in *:*) die "$1 must be host:port, an IPv6 address in brackets" ;; esac
      matches "$1" "$address_host" '[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?'
      ;;
    *) die "$1 must be host:port" ;;
  esac
  port "$1" "$address_port"
}

# binary NAME SET FALLBACK COMMAND: an executable regular file when NAME is set, else FALLBACK,
# else COMMAND on PATH; the result is in BIN
binary() {
  if [ -n "${2:-}" ]; then
    [ -f "$2" ] && [ -x "$2" ] || die "$1 is not an executable file"
    BIN=$2
  elif [ -x "$3" ]; then
    BIN=$3
  else
    BIN=$(command -v "$4" 2>/dev/null) || die "$1 is not set and $4 is not on PATH"
  fi
}

# timeout_value: TEMPORAL_SETUP_TIMEOUT, a number of seconds from 1 to 3600
timeout_value() {
  TIMEOUT=${TEMPORAL_SETUP_TIMEOUT:-60}
  matches TEMPORAL_SETUP_TIMEOUT "$TIMEOUT" '[1-9][0-9]{0,3}'
  [ "$TIMEOUT" -le 3600 ] || die "TEMPORAL_SETUP_TIMEOUT must be at most 3600"
}

check_schema() {
  timeout_value
  SQL_HOST=${SQL_HOST:-}
  matches SQL_HOST "$SQL_HOST" '[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?'
  SQL_PORT=${SQL_PORT:-5432}
  port SQL_PORT "$SQL_PORT"
  SQL_USER=${SQL_USER-}
  matches SQL_USER "$SQL_USER" '[A-Za-z0-9_][A-Za-z0-9._-]*'
  SQL_PASSWORD=${SQL_PASSWORD-}
  one_line SQL_PASSWORD "$SQL_PASSWORD"
  export SQL_PASSWORD
  SQL_PLUGIN=${SQL_PLUGIN:-postgres12_pgx}
  matches SQL_PLUGIN "$SQL_PLUGIN" '(postgres12|postgres12_pgx)'
  TEMPORAL_DB=${TEMPORAL_DB:-temporal}
  TEMPORAL_VISIBILITY_DB=${TEMPORAL_VISIBILITY_DB:-temporal_visibility}
  matches TEMPORAL_DB "$TEMPORAL_DB" '[A-Za-z_][A-Za-z0-9_]{0,62}'
  matches TEMPORAL_VISIBILITY_DB "$TEMPORAL_VISIBILITY_DB" '[A-Za-z_][A-Za-z0-9_]{0,62}'
  [ "$TEMPORAL_DB" != "$TEMPORAL_VISIBILITY_DB" ] || die "TEMPORAL_DB and TEMPORAL_VISIBILITY_DB must differ"
  SKIP_CREATE_DB=${TEMPORAL_SKIP_CREATE_DB:-0}
  matches TEMPORAL_SKIP_CREATE_DB "$SKIP_CREATE_DB" '[01]'
  TEMPORAL_SCHEMA_DIR=${TEMPORAL_SCHEMA_DIR:-/etc/temporal/schema/postgresql/v12}
  [ -d "$TEMPORAL_SCHEMA_DIR/temporal/versioned" ] && [ -d "$TEMPORAL_SCHEMA_DIR/visibility/versioned" ] ||
    die "TEMPORAL_SCHEMA_DIR must hold temporal/versioned and visibility/versioned"
  binary SQL_TOOL_BIN "${SQL_TOOL_BIN:-}" /usr/local/bin/temporal-sql-tool temporal-sql-tool
  SQL_TOOL=$BIN
}

check_namespace() {
  timeout_value
  TEMPORAL_ADDRESS=${TEMPORAL_ADDRESS:-}
  address TEMPORAL_ADDRESS "$TEMPORAL_ADDRESS"
  TEMPORAL_NAMESPACE=${TEMPORAL_NAMESPACE:-default}
  matches TEMPORAL_NAMESPACE "$TEMPORAL_NAMESPACE" '[A-Za-z0-9][A-Za-z0-9._-]{0,254}'
  TEMPORAL_RETENTION=${TEMPORAL_RETENTION:-90d}
  matches TEMPORAL_RETENTION "$TEMPORAL_RETENTION" '[1-9][0-9]*[smhd]'
  binary TEMPORAL_CLI_BIN "${TEMPORAL_CLI_BIN:-}" /usr/local/bin/temporal temporal
  TEMPORAL_CLI=$BIN
}

# --- what the two steps share ---

# redact: standard input to standard output with every occurrence of the password struck out
redact() {
  awk '{
    secret = ENVIRON["SQL_PASSWORD"]
    if (secret != "") {
      rest = $0; kept = ""
      while ((at = index(rest, secret)) > 0) {
        kept = kept substr(rest, 1, at - 1) "***"
        rest = substr(rest, at + length(secret))
      }
      $0 = kept rest
    }
    print
  }'
}

# fail MESSAGE: the message, then what the last tool reported, with the password struck out
fail() {
  printf 'setup.sh: %s\n' "$1" >&2
  if [ -f "$WORK_DIR/out" ]; then
    grep -E 'ERROR|FATAL|Error' "$WORK_DIR/out" | tail -n 5 | redact >&2
  fi
  exit 1
}

# wait_for WHAT COMMAND...: until COMMAND succeeds, for at most TIMEOUT seconds
wait_for() {
  waited=0
  wait_message=$1
  shift
  until "$@" >"$WORK_DIR/out" 2>&1; do
    [ "$waited" -lt "$TIMEOUT" ] || fail "$wait_message"
    sleep 1
    waited=$((waited + 1))
  done
}

# first_call MESSAGE COMMAND...: the namespace job's first calls (027 T228, O5). The compose
# healthcheck of temporal is a port check on purpose, so the job can reach the server before
# its frontend answers: a call that is refused the connection, or answered "not healthy yet",
# is made again once a second for at most TIMEOUT seconds; any other failure is final. The
# status is the call's own, and on the timeout fail() prints the last answer.
first_call() {
  waited=0
  first_message=$1
  shift
  "$@" >"$WORK_DIR/out" 2>&1 && first_rc=0 || first_rc=$?
  while grep -Eqi 'not ?healthy|connection refused' "$WORK_DIR/out"; do
    [ "$waited" -lt "$TIMEOUT" ] || fail "$first_message"
    sleep 1
    waited=$((waited + 1))
    "$@" >"$WORK_DIR/out" 2>&1 && first_rc=0 || first_rc=$?
  done
  return "$first_rc"
}

# --- schema ---

# sql_tool DATABASE ACTION...: temporal-sql-tool on the database; the password is not an argument
sql_tool() {
  sql_db=$1
  shift
  "$SQL_TOOL" --endpoint "$SQL_HOST" --port "$SQL_PORT" --user "$SQL_USER" --plugin "$SQL_PLUGIN" \
    --db "$sql_db" "$@"
}

# schema_of DATABASE DIR: the version tables, then every version the image ships
schema_of() {
  waited=0
  until sql_tool "$1" setup-schema -v 0.0 >"$WORK_DIR/out" 2>&1; do
    if grep -q 3D000 "$WORK_DIR/out"; then
      # 3D000: the database does not exist
      [ "$SKIP_CREATE_DB" = 0 ] || fail "database $1 does not exist and TEMPORAL_SKIP_CREATE_DB is 1"
      sql_tool "$1" create-database >"$WORK_DIR/out" 2>&1 || fail "cannot create database $1"
      sql_tool "$1" setup-schema -v 0.0 >"$WORK_DIR/out" 2>&1 || fail "cannot set up database $1"
      break
    fi
    # 57P03: Postgres is starting up and asks to try again; anything else is final
    if ! grep -q 57P03 "$WORK_DIR/out" || [ "$waited" -ge "$TIMEOUT" ]; then
      fail "cannot set up database $1"
    fi
    sleep 1
    waited=$((waited + 1))
  done
  sql_tool "$1" update-schema -d "$2/versioned" >"$WORK_DIR/out" 2>&1 || fail "cannot update database $1"
}

run_schema() {
  wait_for "Postgres at $SQL_HOST:$SQL_PORT is not reachable after ${TIMEOUT}s" \
    nc -z -w 2 "$SQL_HOST" "$SQL_PORT"
  schema_of "$TEMPORAL_DB" "$TEMPORAL_SCHEMA_DIR/temporal"
  schema_of "$TEMPORAL_VISIBILITY_DB" "$TEMPORAL_SCHEMA_DIR/visibility"
  printf 'schema of %s and %s is current\n' "$TEMPORAL_DB" "$TEMPORAL_VISIBILITY_DB"
}

# --- namespace ---

run_namespace() {
  wait_for "Temporal at $TEMPORAL_ADDRESS is not serving after ${TIMEOUT}s" \
    "$TEMPORAL_CLI" operator cluster health --address "$TEMPORAL_ADDRESS"
  # Registered is the frontend's answer to give, not the port's to accept (O5): both calls
  # wait out a frontend that is not healthy yet.
  if first_call "Temporal at $TEMPORAL_ADDRESS is not healthy after ${TIMEOUT}s" \
    "$TEMPORAL_CLI" operator namespace describe --address "$TEMPORAL_ADDRESS" \
    --namespace "$TEMPORAL_NAMESPACE"; then
    : # registered by an earlier run
  elif grep -Eqi 'not ?found' "$WORK_DIR/out"; then
    # a second setup may have won the race; then it is registered all the same
    first_call "cannot create namespace $TEMPORAL_NAMESPACE" \
      "$TEMPORAL_CLI" operator namespace create --address "$TEMPORAL_ADDRESS" \
      --namespace "$TEMPORAL_NAMESPACE" --retention "$TEMPORAL_RETENTION" ||
      grep -Eqi 'already ?exists' "$WORK_DIR/out" ||
      fail "cannot create namespace $TEMPORAL_NAMESPACE"
  else
    fail "cannot describe namespace $TEMPORAL_NAMESPACE"
  fi
  # Registered is not yet usable: each frontend of the cluster learns of the namespace in time.
  wait_for "namespace $TEMPORAL_NAMESPACE does not answer a search-attribute list after ${TIMEOUT}s" \
    "$TEMPORAL_CLI" operator search-attribute list --address "$TEMPORAL_ADDRESS" \
    --namespace "$TEMPORAL_NAMESPACE"
  printf 'namespace %s is registered\n' "$TEMPORAL_NAMESPACE"
}

# --- the mode ---

case "$MODE" in
  schema) check_schema ;;
  namespace) check_namespace ;;
  all) check_schema; check_namespace ;;
esac

if [ "$MODE" != namespace ]; then run_schema; fi
if [ "$MODE" != schema ]; then run_namespace; fi
