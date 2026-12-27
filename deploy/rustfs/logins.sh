#!/bin/sh
# 027 T113 (stage BE-1): the object-store logins of the prod stack, one per service.
#
# One step, safe to repeat, that docker-compose.prod.yml runs right after deploy/rustfs/init.sh,
# in the rustfs image (rc, curl and jq are there): the six buckets and the seven policies of T108
# must exist. For each service it creates a login and attaches the policies of its zone:
#   kroker_worker_core, kroker_worker_harness   kroker-artifacts-rw, kroker-sessions-rw,
#                                                kroker-payloads-rw
#   kroker_gateway (optional)                   kroker-artifacts-ro, kroker-brain-bodies-rw,
#                                                kroker-payloads-rw
#   the two evaluator names of init.sh          kroker-lab-cases-rw, kroker-lab-hidden-rw
# An existing login is left alone, password included, and only gains a missing policy.
#
#   logins.sh
#
# required: RUSTFS_ENDPOINT, RUSTFS_ACCESS_KEY, RUSTFS_SECRET_KEY (the root login init.sh used)
# required, one per login: KROKER_S3_PASSWORD_WORKER_CORE, KROKER_S3_PASSWORD_WORKER_HARNESS,
#   KROKER_S3_PASSWORD_EVAL, KROKER_S3_PASSWORD_HIDDEN
# optional: KROKER_S3_PASSWORD_GATEWAY (the login is created only when it is set),
#   KROKER_S3_EVAL_USER (kroker_eval), KROKER_S3_HIDDEN_USER (kroker_hidden), the two names the
#   bucket policies of init.sh cite, RUSTFS_INIT_TIMEOUT (60, 1..3600), RC_BIN (/usr/bin/rc or rc
#   on PATH)
#
# The script prints no secret, and what rc printed on failure is repeated with every password
# struck out. Its one limit, stated here: rc takes a new login's password as an argument, so it
# is on the command line of that one rc call inside the one-shot container for the moment it runs.

set -eu

die() {
  printf 'logins.sh: %s\n' "$1" >&2
  exit 1
}

newline='
'

[ "$#" -eq 0 ] || die "usage: logins.sh"

WORK_DIR=$(mktemp -d "${TMPDIR:-/tmp}/kroker-rustfs-logins.XXXXXX") || die "no scratch directory"
trap 'rm -rf "$WORK_DIR"' EXIT HUP INT TERM

# --- checks, each before anything is called ---

# one_line NAME VALUE: not empty, not all whitespace, no control character. The value is never
# repeated in a message.
one_line() {
  [ -n "${2:-}" ] || die "$1 is required"
  [ -n "$(printf '%s' "$2" | tr -d '[:space:]')" ] || die "$1 is required"
  case "$2" in *"$newline"*) die "$1 must be one line" ;; esac
  if printf '%s' "$2" | LC_ALL=C grep -q '[[:cntrl:]]'; then die "$1 must be one line"; fi
  return 0
}

RUSTFS_ENDPOINT=${RUSTFS_ENDPOINT-}
one_line RUSTFS_ENDPOINT "$RUSTFS_ENDPOINT"
case "$RUSTFS_ENDPOINT" in
  http://* | https://*) ;;
  *) die "RUSTFS_ENDPOINT must start with http:// or https://" ;;
esac
RUSTFS_ACCESS_KEY=${RUSTFS_ACCESS_KEY-}
one_line RUSTFS_ACCESS_KEY "$RUSTFS_ACCESS_KEY"
RUSTFS_SECRET_KEY=${RUSTFS_SECRET_KEY-}
one_line RUSTFS_SECRET_KEY "$RUSTFS_SECRET_KEY"

KROKER_S3_EVAL_USER=${KROKER_S3_EVAL_USER:-kroker_eval}
KROKER_S3_HIDDEN_USER=${KROKER_S3_HIDDEN_USER:-kroker_hidden}
name() {
  one_line "$1" "$2"
  printf '%s' "$2" | LC_ALL=C grep -Eq '^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$' || die "$1 is not a login name"
}
name KROKER_S3_EVAL_USER "$KROKER_S3_EVAL_USER"
name KROKER_S3_HIDDEN_USER "$KROKER_S3_HIDDEN_USER"
[ "$KROKER_S3_EVAL_USER" != "$KROKER_S3_HIDDEN_USER" ] || die "KROKER_S3_EVAL_USER and KROKER_S3_HIDDEN_USER must differ"

if [ -z "${RUSTFS_INIT_TIMEOUT+x}" ]; then
  INIT_TIMEOUT=60
else
  INIT_TIMEOUT=$RUSTFS_INIT_TIMEOUT
fi
one_line RUSTFS_INIT_TIMEOUT "$INIT_TIMEOUT"
printf '%s' "$INIT_TIMEOUT" | LC_ALL=C grep -Eq '^[0-9]+$' || die "RUSTFS_INIT_TIMEOUT must be an integer"
[ "$INIT_TIMEOUT" -ge 1 ] && [ "$INIT_TIMEOUT" -le 3600 ] || die "RUSTFS_INIT_TIMEOUT must be between 1 and 3600"

if [ -n "${RC_BIN:-}" ]; then
  [ -n "$RC_BIN" ] && [ -f "$RC_BIN" ] && [ -x "$RC_BIN" ] || die "RC_BIN is not an executable file"
  RC=$RC_BIN
elif [ -x /usr/bin/rc ]; then
  RC=/usr/bin/rc
else
  RC=$(command -v rc 2>/dev/null || true)
  [ -n "$RC" ] && [ -x "$RC" ] || die "RC_BIN not set and rc not found on PATH"
fi

# --- the logins, each with its password variable's suffix and its policies ---

TABLE="
kroker_worker_core WORKER_CORE kroker-artifacts-rw,kroker-sessions-rw,kroker-payloads-rw 1
kroker_worker_harness WORKER_HARNESS kroker-artifacts-rw,kroker-sessions-rw,kroker-payloads-rw 1
kroker_gateway GATEWAY kroker-artifacts-ro,kroker-brain-bodies-rw,kroker-payloads-rw 0
$KROKER_S3_EVAL_USER EVAL kroker-lab-cases-rw 1
$KROKER_S3_HIDDEN_USER HIDDEN kroker-lab-hidden-rw 1
"

# password SUFFIX: the value of KROKER_S3_PASSWORD_<SUFFIX> is checked and left in
# password_value. The value itself never appears in a message. A leading dash would be read by rc
# as an option.
password() {
  eval "password_value=\${KROKER_S3_PASSWORD_$1-}"
  one_line "KROKER_S3_PASSWORD_$1" "$password_value"
  case "$password_value" in
    -*) die "KROKER_S3_PASSWORD_$1 must not start with a dash" ;;
  esac
  # the server's own rule (measured on rustfs/rustfs:1.0.7): "Secret key must be at least 8
  # characters long". Refused here first, by name.
  [ "${#password_value}" -ge 8 ] || die "KROKER_S3_PASSWORD_$1 must be at least 8 characters long"
}

# optional_password SUFFIX: true with the value checked when it is set, false when it is not
optional_password() {
  eval "password_value=\${KROKER_S3_PASSWORD_$1-}"
  [ -n "$password_value" ] || return 1
  password "$1"
}

# every required password is checked before anything is called
printf '%s\n' "$TABLE" | while IFS=' ' read -r login suffix policies required rest; do
  [ -n "$login" ] || continue
  [ "$required" = 1 ] && password "$suffix"
done

# --- wait for readiness ---

elapsed=0
ready=0
while [ "$elapsed" -lt "$INIT_TIMEOUT" ]; do
  if curl -fsS --max-time 2 "${RUSTFS_ENDPOINT}/health/ready" >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 1
  elapsed=$((elapsed + 1))
done
[ "$ready" -eq 1 ] || die "RUSTFS_ENDPOINT did not become ready within RUSTFS_INIT_TIMEOUT (${INIT_TIMEOUT}s)"

# --- credentials reach rc through the environment only ---

RC_CONFIG_DIR="$WORK_DIR/rc"
mkdir -p "$RC_CONFIG_DIR"
export RC_CONFIG_DIR
ENDPOINT_SCHEME="${RUSTFS_ENDPOINT%%://*}"
ENDPOINT_AUTHORITY="${RUSTFS_ENDPOINT#*://}"
ENCODED_ACCESS=$(printf '%s' "$RUSTFS_ACCESS_KEY" | jq -Rsr '@uri')
ENCODED_SECRET=$(printf '%s' "$RUSTFS_SECRET_KEY" | jq -Rsr '@uri')
export RC_HOST_kroker="${ENDPOINT_SCHEME}://${ENCODED_ACCESS}:${ENCODED_SECRET}@${ENDPOINT_AUTHORITY}"

# redact: standard input to standard output with every secret struck out
redact() {
  awk -v names="RUSTFS_SECRET_KEY KROKER_S3_PASSWORD_WORKER_CORE KROKER_S3_PASSWORD_WORKER_HARNESS KROKER_S3_PASSWORD_GATEWAY KROKER_S3_PASSWORD_EVAL KROKER_S3_PASSWORD_HIDDEN" '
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

# fail MESSAGE: the message, then what rc reported, with every secret struck out
fail() {
  printf 'logins.sh: %s\n' "$1" >&2
  if [ -f "$WORK_DIR/out" ]; then
    tail -n 5 "$WORK_DIR/out" | redact >&2
  fi
  exit 1
}

: >"$WORK_DIR/done"
printf '%s\n' "$TABLE" | while IFS=' ' read -r login suffix policies required rest; do
  [ -n "$login" ] || continue
  if [ "$required" = 1 ]; then
    password "$suffix"
  elif ! optional_password "$suffix"; then
    printf 'skipped %s: KROKER_S3_PASSWORD_%s is not set\n' "$login" "$suffix"
    continue
  fi
  if "$RC" admin user info kroker "$login" >"$WORK_DIR/out" 2>&1; then
    state=kept
  else
    "$RC" admin user add kroker "$login" "$password_value" >"$WORK_DIR/out" 2>&1 ||
      fail "cannot create the login $login"
    state=created
  fi
  # an attach replaces the login's set of policies with the whole list: safe to repeat
  "$RC" admin policy attach kroker "$policies" --user "$login" >"$WORK_DIR/out" 2>&1 ||
    fail "cannot attach the policies of $login"
  # the loop runs in a subshell: what is in place is counted through a file, not a variable
  printf '%s\n' "$login" >>"$WORK_DIR/done"
  printf '%s %s\n' "$state" "$login"
done

# the logins made or kept, a skipped optional one not among them
printf "logins: %s object-store logins are in place\n" "$(wc -l <"$WORK_DIR/done" | tr -d ' ')"
