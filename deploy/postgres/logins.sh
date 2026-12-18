#!/bin/sh
# 027 T104 (stage BE-1): the six login roles of Kroker, each a member of exactly one database role.
#
# One step, safe to repeat, that the install runs after kroker_migrate: the six roles of
# docs/data-model/roles.sql must exist. For each it creates the login <role>_login with LOGIN and
# IN ROLE <role>, and nothing else. An existing login is left alone, password included. AS-PLT-08
# then holds for a real connection: the agent's login is refused on a system table.
#
#   logins.sh
#
# required: SQL_HOST SQL_USER SQL_PASSWORD
# optional: SQL_PORT (5432), KROKER_CONTROL_DB (kroker_control: the database psql connects to,
#   roles are cluster-wide), PSQL_BIN (psql on PATH)
# required, one per role: KROKER_LOGIN_PASSWORD_CONTROL, KROKER_LOGIN_PASSWORD_AGENT,
#   KROKER_LOGIN_PASSWORD_GATEWAY, KROKER_LOGIN_PASSWORD_SYSTEM,
#   KROKER_LOGIN_PASSWORD_SECRETS, KROKER_LOGIN_PASSWORD_HARNESS
# optional (027 T113): KROKER_LOGIN_PASSWORD_TEMPORAL, KROKER_LOGIN_PASSWORD_HINDSIGHT. With the
#   first set the script also creates temporal_login, a member of no role, and makes it the owner
#   of TEMPORAL_DB and TEMPORAL_VISIBILITY_DB; with the second, hindsight_login and the owner of
#   HINDSIGHT_DB. Those databases must exist (the migration job creates them). Without the two
#   the script does exactly what it did before.
#
# The script holds no credential and prints none. SQL_PASSWORD reaches psql through the
# environment only, the six passwords through psql's standard input, and nothing secret is ever
# an argument. What psql reported on failure is repeated with every secret struck out.
#
# The passwords travel inside DO blocks, behind a log_statement guard the transaction sets first.
# Measured on postgres:16.16 (2026-12-14): with log_statement at none, ddl or all, no password
# reaches the server log, while a top-level CREATE ROLE with a password is logged verbatim under
# ddl. A password may hold no single quote, no backslash and no dollar sign: a DO block quotes it
# as it is, between dollar signs.
set -eu

die() {
  printf 'logins.sh: %s\n' "$1" >&2
  exit 1
}

newline='
'

[ "$#" -eq 0 ] || die "usage: logins.sh"

WORK_DIR=$(mktemp -d "${TMPDIR:-/tmp}/kroker-logins.XXXXXX") || die "no scratch directory"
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

SQL_HOST=${SQL_HOST-}
matches SQL_HOST "$SQL_HOST" '[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?'
SQL_PORT=${SQL_PORT:-5432}
port SQL_PORT "$SQL_PORT"
SQL_USER=${SQL_USER-}
matches SQL_USER "$SQL_USER" '[A-Za-z0-9_][A-Za-z0-9._-]*'
SQL_PASSWORD=${SQL_PASSWORD-}
one_line SQL_PASSWORD "$SQL_PASSWORD"
export SQL_PASSWORD
if [ -n "${PSQL_BIN:-}" ]; then
  [ -f "$PSQL_BIN" ] && [ -x "$PSQL_BIN" ] || die "PSQL_BIN is not an executable file"
  PSQL=$PSQL_BIN
else
  PSQL=$(command -v psql 2>/dev/null) || die "PSQL_BIN is not set and psql is not on PATH"
fi
KROKER_CONTROL_DB=${KROKER_CONTROL_DB:-kroker_control}
matches KROKER_CONTROL_DB "$KROKER_CONTROL_DB" '[A-Za-z_][A-Za-z0-9_]{0,62}'
TEMPORAL_DB=${TEMPORAL_DB:-temporal}
matches TEMPORAL_DB "$TEMPORAL_DB" '[A-Za-z_][A-Za-z0-9_]{0,62}'
TEMPORAL_VISIBILITY_DB=${TEMPORAL_VISIBILITY_DB:-temporal_visibility}
matches TEMPORAL_VISIBILITY_DB "$TEMPORAL_VISIBILITY_DB" '[A-Za-z_][A-Za-z0-9_]{0,62}'
HINDSIGHT_DB=${HINDSIGHT_DB:-hindsight}
matches HINDSIGHT_DB "$HINDSIGHT_DB" '[A-Za-z_][A-Za-z0-9_]{0,62}'

# the six roles and, after each, the suffix of its password variable, in the order of roles.sql
PAIRS="kroker_control CONTROL kroker_agent AGENT kroker_gateway GATEWAY kroker_system SYSTEM kroker_secrets SECRETS kroker_harness HARNESS"

# password SUFFIX: the value of KROKER_LOGIN_PASSWORD_<SUFFIX> is checked and left in
# password_value. The value itself never appears in a message.
password() {
  eval "password_value=\${KROKER_LOGIN_PASSWORD_$1-}"
  one_line "KROKER_LOGIN_PASSWORD_$1" "$password_value"
  case "$password_value" in
    *\'* | *\\* | *\$*) die "KROKER_LOGIN_PASSWORD_$1 must not contain a single quote, a backslash or a dollar sign" ;;
  esac
}

# every password is checked before anything is called
set -- $PAIRS
while [ "$#" -ge 2 ]; do
  password "$2"
  shift 2
done

# --- the logins ---

# redact: standard input to standard output with every one of the seven secrets struck out
redact() {
  awk -v names="SQL_PASSWORD KROKER_LOGIN_PASSWORD_CONTROL KROKER_LOGIN_PASSWORD_AGENT KROKER_LOGIN_PASSWORD_GATEWAY KROKER_LOGIN_PASSWORD_SYSTEM KROKER_LOGIN_PASSWORD_SECRETS KROKER_LOGIN_PASSWORD_HARNESS KROKER_LOGIN_PASSWORD_TEMPORAL KROKER_LOGIN_PASSWORD_HINDSIGHT" '
    BEGIN { count = split(names, list, " ") }
    {
      line = $0
      for (i = 1; i <= count; i++) {
        secret = ENVIRON[list[i]]
        if (secret == "") continue
        kept = ""
        rest = line
        while ((at = index(rest, secret)) > 0) {
          kept = kept substr(rest, 1, at - 1) "***"
          rest = substr(rest, at + length(secret))
        }
        line = kept rest
      }
      print line
    }'
}

# fail MESSAGE: the message, then what psql reported, with every secret struck out
fail() {
  printf 'logins.sh: %s\n' "$1" >&2
  if [ -f "$WORK_DIR/out" ]; then
    grep -E 'ERROR|FATAL|Error' "$WORK_DIR/out" | tail -n 5 | redact >&2
  fi
  exit 1
}

# The transaction, one statement a line on psql's standard input: the roles must exist; the guard
# keeps the passwords out of the server log (a login without the right to set it passes); then one
# DO block per login, which does nothing for a login that exists.
BODY="BEGIN;
DO \$do\$ BEGIN IF (SELECT count(*) FROM pg_roles WHERE rolname IN ('kroker_control', 'kroker_agent', 'kroker_gateway', 'kroker_system', 'kroker_secrets', 'kroker_harness')) <> 6 THEN RAISE EXCEPTION 'the six kroker_* roles must exist first: run kroker_migrate'; END IF; END \$do\$;
DO \$do\$ BEGIN PERFORM set_config('log_statement', 'none', true); PERFORM set_config('log_min_duration_statement', '-1', true); EXCEPTION WHEN insufficient_privilege THEN NULL; END \$do\$;"

# then, after the commit, one row per login: <login>|t when it can log in and is a member of
# exactly one role, the intended one. The verdict is spelled out: a server prints a boolean its
# own way (Postgres 16 says true, 15 said t).
VALUES=""
order=0
set -- $PAIRS
while [ "$#" -ge 2 ]; do
  role=$1
  password "$2"
  order=$((order + 1))
  BODY="$BODY
DO \$do\$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${role}_login') THEN CREATE ROLE ${role}_login LOGIN PASSWORD '$password_value' IN ROLE $role; END IF; END \$do\$;"
  VALUES="$VALUES($order, '${role}_login', '$role'), "
  shift 2
done
BODY="$BODY
COMMIT;
SELECT v.login || '|' || CASE WHEN r.rolcanlogin
  AND (SELECT count(*) FROM pg_auth_members m WHERE m.member = r.oid) = 1
  AND EXISTS (SELECT 1 FROM pg_auth_members m JOIN pg_roles g ON g.oid = m.roleid
              WHERE m.member = r.oid AND g.rolname = v.role)
  THEN 't' ELSE 'f' END
FROM (VALUES ${VALUES%, }) AS v(ord, login, role)
LEFT JOIN pg_roles r ON r.rolname = v.login
ORDER BY v.ord;"

# the password is not an argument; psql's output is kept for fail()
printf '%s\n' "$BODY" |
  PGPASSWORD="$SQL_PASSWORD" PGCLIENTENCODING=UTF8 "$PSQL" -X -q -At -v ON_ERROR_STOP=1 \
    -h "$SQL_HOST" -p "$SQL_PORT" -U "$SQL_USER" -d "$KROKER_CONTROL_DB" >"$WORK_DIR/out" 2>&1 ||
  fail "psql failed: the logins are not in place"

good=$(grep -c '|t$' "$WORK_DIR/out") || true
lines=$(wc -l <"$WORK_DIR/out" | tr -d ' ')
if [ "$lines" -ne 6 ] || [ "$good" -ne 6 ]; then
  printf 'logins.sh: a login cannot log in or is not a member of exactly one role:\n' >&2
  grep -v '|t$' "$WORK_DIR/out" | redact >&2
  exit 1
fi
printf 'logins: 6 logins are in place, each a member of exactly one role\n'

# --- the two logins that are no role's member (027 T113), each only when its password is set ---

# service_password SUFFIX: true with the value of KROKER_LOGIN_PASSWORD_<SUFFIX> when it is set,
# checked like a role's password and left in login_password_value; false when it is not set, so nothing
# is done for that login.
service_password() {
  eval "login_password_value=\${KROKER_LOGIN_PASSWORD_$1-}"
  [ -n "$login_password_value" ] || return 1
  one_line "KROKER_LOGIN_PASSWORD_$1" "$login_password_value"
  case "$login_password_value" in
    *\'* | *\\* | *\$*) die "KROKER_LOGIN_PASSWORD_$1 must not contain a single quote, a backslash or a dollar sign" ;;
  esac
  return 0
}

# create LOGIN: one DO block, which does nothing for a login that exists. The password is quoted
# inside the block, as the role logins' are, and is never an argument.
create() {
  printf 'DO %s BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = %s) THEN CREATE ROLE %s LOGIN PASSWORD %s; END IF; END %s;' \
    "$do" "'$1'" "$1" "'$login_password_value'" "$do"
}

# own DATABASE LOGIN: the database belongs to the login, when the database exists
own() {
  printf 'DO %s BEGIN IF EXISTS (SELECT 1 FROM pg_database WHERE datname = %s) THEN ALTER DATABASE %s OWNER TO %s; END IF; END %s;' \
    "$do" "'$1'" "$1" "$2" "$do"
}

do='$do$'
# what was asked for: each login only when its password is set, and each checked on its own
WANT_TEMPORAL=0
WANT_HINDSIGHT=0
SERVICE_BODY=""
if service_password TEMPORAL; then
  WANT_TEMPORAL=1
  SERVICE_BODY="$SERVICE_BODY
$(create temporal_login)
$(own "$TEMPORAL_DB" temporal_login)
$(own "$TEMPORAL_VISIBILITY_DB" temporal_login)"
fi
if service_password HINDSIGHT; then
  WANT_HINDSIGHT=1
  SERVICE_BODY="$SERVICE_BODY
$(create hindsight_login)
$(own "$HINDSIGHT_DB" hindsight_login)"
fi
[ -n "$SERVICE_BODY" ] || exit 0

# One transaction, behind the same guard as the role logins: no password reaches the server log.
GUARD="DO \$do\$ BEGIN PERFORM set_config('log_statement', 'none', true); PERFORM set_config('log_min_duration_statement', '-1', true); EXCEPTION WHEN insufficient_privilege THEN NULL; END \$do\$;"
printf '%s\n' "$GUARD" "$SERVICE_BODY" |
  { printf 'BEGIN;\n'; cat; printf 'COMMIT;\n'; } |
  PGPASSWORD="$SQL_PASSWORD" PGCLIENTENCODING=UTF8 "$PSQL" -X -q -At -v ON_ERROR_STOP=1 \
    -h "$SQL_HOST" -p "$SQL_PORT" -U "$SQL_USER" -d "$KROKER_CONTROL_DB" >"$WORK_DIR/out" 2>&1 ||
  fail "psql failed: the service logins are not in place"

# then the verdict, one row per service login: <login>|<the databases it owns>. A login that
# owns none cannot create a schema in it (Temporal) or the tables it needs (Hindsight). Only a
# login that was asked for is required: each is optional on its own (027 T113, reviewer gate).
SERVICE="$WORK_DIR/service.sql"
printf '%s\n' \
  "SELECT r.rolname || '|' || (SELECT count(*) FROM pg_database d WHERE d.datdba = r.oid)" \
  "FROM pg_roles r WHERE r.rolname IN ('temporal_login', 'hindsight_login') ORDER BY 1;" >"$SERVICE"
PGPASSWORD="$SQL_PASSWORD" PGCLIENTENCODING=UTF8 "$PSQL" -X -q -At -v ON_ERROR_STOP=1 \
  -h "$SQL_HOST" -p "$SQL_PORT" -U "$SQL_USER" -d "$KROKER_CONTROL_DB" -f "$SERVICE" \
  >"$WORK_DIR/out" 2>&1 || fail "psql failed: the service logins cannot be read back"
MISSING=""
if [ "$WANT_TEMPORAL" -eq 1 ] && ! grep -q '^temporal_login|[1-9][0-9]*$' "$WORK_DIR/out"; then
  MISSING="$MISSING temporal_login"
fi
if [ "$WANT_HINDSIGHT" -eq 1 ] && ! grep -q '^hindsight_login|[1-9][0-9]*$' "$WORK_DIR/out"; then
  MISSING="$MISSING hindsight_login"
fi
if [ -n "$MISSING" ]; then
  printf 'logins.sh: a service login is missing or owns no database:%s\n' "$MISSING" >&2
  cat "$WORK_DIR/out" >&2
  exit 1
fi
printf 'logins: %s\n' "$(tr '\n' ' ' <"$WORK_DIR/out" | sed 's/ *$//')"
if [ "$WANT_TEMPORAL" -eq 1 ] && [ "$WANT_HINDSIGHT" -eq 1 ]; then
  printf 'logins: temporal_login and hindsight_login are in place, each the owner of its database(s)\n'
elif [ "$WANT_TEMPORAL" -eq 1 ]; then
  printf 'logins: temporal_login is in place, the owner of its database(s)\n'
else
  printf 'logins: hindsight_login is in place, the owner of its database(s)\n'
fi
