#!/bin/sh
# 027 T113 (stage BE-1): the certificate authority of the prod stack, and one pair per service.
#
# One step, safe to repeat, that docker-compose.prod.yml runs first, as its one-shot `pki` service:
# on the Postgres image (it carries openssl), as root, into the named volume mounted at
# KROKER_PKI_DIR. Nothing is written on the host, and the script holds no key and no credential:
# it makes them.
#
#   issue.sh
#
# required: KROKER_PKI_DIR (the volume's mount point, a directory that exists)
# optional: KROKER_PKI_DAYS (825, a pair's lifetime), KROKER_PKI_CA_DAYS (3650, the authority's),
#   OPENSSL_BIN (openssl on PATH)
#
# Layout under KROKER_PKI_DIR: ca.crt and ca.key; one directory per service with <name>.crt and
# <name>.key (the object store's pair under the two names its server requires, rustfs_cert.pem
# and rustfs_key.pem); postgres/pg_hba.conf and postgres/pg_ident.conf. Every pair is ECDSA P-256
# and may both serve and sign as a client: a service's certificate is its one identity on
# Temporal and on Postgres, where pg_ident.conf maps its common name to the service's login. Each
# key is owned by the uid the service runs as, because a server refuses a key that others can
# read and cannot enter a directory that is not traversable (measured on postgres:16.16,
# temporalio/server:1.32.3 and rustfs/rustfs:1.0.7). The uid is each image's own user: 999 for
# postgres, 10002 for the data-plane gateway (027 T403), 10003 for the API server, 1000 for the Temporal server and for the Temporal CLI of admin-tools (both run as
# temporal), 1000 for Hindsight, 10001 for RustFS, and root for the kroker image's one-shots.
#
# server/signing.key is the API server's key for gateway tokens (ADR-30): ECDSA P-256, PEM, the
# server's alone to read. It is no certificate's key: rotating it is naming a new key first in
# KROKER_SIGNING_KEY_FILES.
#
# Safe to repeat: an authority that exists is kept, an existing pair or signing key is never
# rewritten, and a pair with a file missing is issued again. A signing key that does not read as a
# private key stops the run. It prints one line per pair and never key material.

set -eu

die() {
  printf 'issue.sh: %s\n' "$1" >&2
  exit 1
}

newline='
'

[ "$#" -eq 0 ] || die "usage: issue.sh"

WORK_DIR=$(mktemp -d "${TMPDIR:-/tmp}/kroker-pki.XXXXXX") || die "no scratch directory"
trap 'rm -rf "$WORK_DIR"' EXIT HUP INT TERM

# --- checks, each before anything is made ---

one_line() {
  [ -n "${2:-}" ] || die "$1 is required"
  case "$2" in *"$newline"*) die "$1 must be one line" ;; esac
  if printf '%s' "$2" | LC_ALL=C grep -q '[[:cntrl:]]'; then die "$1 must be one line"; fi
  return 0
}

KROKER_PKI_DIR=${KROKER_PKI_DIR-}
one_line KROKER_PKI_DIR "$KROKER_PKI_DIR"
[ -d "$KROKER_PKI_DIR" ] || die "KROKER_PKI_DIR is not a directory"
[ -w "$KROKER_PKI_DIR" ] || die "KROKER_PKI_DIR is not writable"

KROKER_PKI_DAYS=${KROKER_PKI_DAYS:-825}
KROKER_PKI_CA_DAYS=${KROKER_PKI_CA_DAYS:-3650}
days() {
  one_line "$1" "$2"
  printf '%s' "$2" | LC_ALL=C grep -Eq '^[1-9][0-9]{0,4}$' || die "$1 must be a whole number of days"
}
days KROKER_PKI_DAYS "$KROKER_PKI_DAYS"
days KROKER_PKI_CA_DAYS "$KROKER_PKI_CA_DAYS"

if [ -n "${OPENSSL_BIN:-}" ]; then
  [ -f "$OPENSSL_BIN" ] && [ -x "$OPENSSL_BIN" ] || die "OPENSSL_BIN is not an executable file"
  OPENSSL=$OPENSSL_BIN
else
  OPENSSL=$(command -v openssl 2>/dev/null) || die "OPENSSL_BIN is not set and openssl is not on PATH"
fi

# --- the table: name, common name, alternative names, the uid that reads the key, file names ---

PAIRS="
admin|admin|-|0|admin.crt|admin.key
postgres|postgres|postgres,localhost,127.0.0.1|999|postgres.crt|postgres.key
temporal|temporal|temporal,localhost,127.0.0.1|1000|temporal.crt|temporal.key
temporal-namespace|temporal-namespace|-|1000|temporal-namespace.crt|temporal-namespace.key
temporal-setup|temporal-setup|-|0|temporal-setup.crt|temporal-setup.key
hindsight|hindsight|-|1000|hindsight.crt|hindsight.key
worker-core|worker-core|-|0|worker-core.crt|worker-core.key
worker-harness|worker-harness|-|0|worker-harness.crt|worker-harness.key
rustfs|rustfs|rustfs,localhost,127.0.0.1|10001|rustfs_cert.pem|rustfs_key.pem
gateway|gateway|-|10002|gateway.crt|gateway.key
server|server|-|10003|server.crt|server.key
"

# --- the authority ---

# key_of FILE OWNER: a private key that only its owner may read
key_of() {
  chmod 0600 "$1"
  chown "$2" "$1" || die "cannot give $1 to uid $2: run as root"
}

if [ ! -e "$KROKER_PKI_DIR/ca.key" ] && [ ! -e "$KROKER_PKI_DIR/ca.crt" ]; then
  "$OPENSSL" ecparam -name prime256v1 -genkey -noout -out "$KROKER_PKI_DIR/ca.key" 2>/dev/null
  key_of "$KROKER_PKI_DIR/ca.key" 0
  # Signed with the same x509 command as every pair: OpenSSL 3.5 refuses `req -x509 -sha256`
  # together with `-extfile` (measured on the image), and the authority needs its extensions.
  printf 'basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n' >"$WORK_DIR/ca.ext"
  "$OPENSSL" req -new -key "$KROKER_PKI_DIR/ca.key" -subj "/CN=kroker" -out "$WORK_DIR/ca.csr" 2>/dev/null
  "$OPENSSL" x509 -req -in "$WORK_DIR/ca.csr" -signkey "$KROKER_PKI_DIR/ca.key" -days "$KROKER_PKI_CA_DAYS" \
    -sha256 -extfile "$WORK_DIR/ca.ext" -out "$KROKER_PKI_DIR/ca.crt" 2>/dev/null
  chmod 0644 "$KROKER_PKI_DIR/ca.crt"
  printf 'issued ca (CN=kroker, %s days, owner root)\n' "$KROKER_PKI_CA_DAYS"
elif [ -e "$KROKER_PKI_DIR/ca.key" ] && [ -e "$KROKER_PKI_DIR/ca.crt" ]; then
  printf 'kept ca\n'
else
  die "the authority is half there: ca.crt and ca.key go together"
fi

# --- one pair per service ---

san_of() {
  # DNS:postgres,DNS:localhost,IP:127.0.0.1 from postgres,localhost,127.0.0.1
  out=""
  rest=$1
  while [ -n "$rest" ]; do
    part=${rest%%,*}
    [ "$part" = "$rest" ] && rest="" || rest=${rest#*,}
    case "$part" in
      127.0.0.1) out="$out,IP:127.0.0.1" ;;
      *) out="$out,DNS:$part" ;;
    esac
  done
  printf 'subjectAltName=%s\n' "${out#,}"
}

# issue DIRECTORY NAME CN ALTERNATIVES CERT KEY: the pair, written over
issue() {
  mkdir -p "$1"
  chmod 0755 "$1"
  "$OPENSSL" ecparam -name prime256v1 -genkey -noout -out "$WORK_DIR/key" 2>/dev/null
  printf 'basicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth,clientAuth\n' >"$WORK_DIR/pair.ext"
  [ "$4" = "-" ] || san_of "$4" >>"$WORK_DIR/pair.ext"
  "$OPENSSL" req -new -key "$WORK_DIR/key" -subj "/CN=$3" -out "$WORK_DIR/pair.csr" 2>/dev/null
  # A random serial with its top byte fixed (positive), so a repeat leaves no serial file
  # behind and changes no byte it does not issue.
  serial="0x$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n' | sed 's/^../10/')"
  "$OPENSSL" x509 -req -in "$WORK_DIR/pair.csr" -CA "$KROKER_PKI_DIR/ca.crt" \
    -CAkey "$KROKER_PKI_DIR/ca.key" -set_serial "$serial" -days "$KROKER_PKI_DAYS" -sha256 \
    -extfile "$WORK_DIR/pair.ext" -out "$WORK_DIR/pair.crt" 2>/dev/null
  rm -f "$WORK_DIR/pair.csr"
  mv "$WORK_DIR/pair.crt" "$1/$5"
  mv "$WORK_DIR/key" "$1/$6"
  chmod 0644 "$1/$5"
  key_of "$1/$6" "$7"
}

owner_name() {
  if [ "$1" = 0 ]; then printf 'root'; else printf 'uid %s' "$1"; fi
}

# each line of PAIRS: name|CN|alternatives|uid|cert file|key file
printf '%s\n' "$PAIRS" | while IFS='|' read -r name cn alternatives uid cert key; do
  [ -n "$name" ] || continue
  directory=$KROKER_PKI_DIR/$name
  if [ -e "$directory/$cert" ] && [ -e "$directory/$key" ]; then
    printf 'kept %s\n' "$name"
    continue
  fi
  issue "$directory" "$name" "$cn" "$alternatives" "$cert" "$key" "$uid"
  printf 'issued %s (CN=%s, owner %s)\n' "$name" "$cn" "$(owner_name "$uid")"
done

# --- the key that signs gateway tokens ---

signing=$KROKER_PKI_DIR/server/signing.key
if [ -e "$signing" ]; then
  # An empty passphrase and no terminal: an encrypted key is refused, never prompted for.
  "$OPENSSL" pkey -in "$signing" -passin pass: -noout </dev/null >/dev/null 2>&1 ||
    die "server/signing.key is not a private key: move it away and run again"
  key_of "$signing" 10003
  printf 'kept server/signing.key\n'
else
  # Made beside its name and renamed, so a run that stops part way leaves no half key.
  rm -f "$signing.new"
  # Never readable by others, not even before key_of: the server directory is open to all.
  (umask 077 && "$OPENSSL" ecparam -name prime256v1 -genkey -noout -out "$signing.new" 2>/dev/null)
  key_of "$signing.new" 10003
  mv "$signing.new" "$signing"
  key_of "$signing" 10003
  printf 'issued server/signing.key (owner uid 10003)\n'
fi

# --- what Postgres reads: who may connect, and which database user a certificate is ---

mkdir -p "$KROKER_PKI_DIR/postgres"
chmod 0755 "$KROKER_PKI_DIR/postgres"
cat >"$KROKER_PKI_DIR/postgres/pg_hba.conf" <<'EOF'
# Written by deploy/pki/issue.sh (027 T113). Over TCP a connection is TLS and a client
# certificate: the certificate is the credential, and PostgreSQL 16 takes one method per line.
# The unix socket is the image's own start-up, inside the container.
local all all trust
hostssl all all all cert map=kroker
host all all all reject
EOF
cat >"$KROKER_PKI_DIR/postgres/pg_ident.conf" <<'EOF'
# Written by deploy/pki/issue.sh (027 T113). The map kroker: a certificate's common name is the
# database user of the service it belongs to.
kroker admin postgres
kroker temporal temporal_login
kroker hindsight hindsight_login
kroker worker-core kroker_system_login
kroker worker-harness kroker_harness_login
kroker gateway kroker_gateway_login
kroker gateway kroker_secrets_login
kroker server kroker_control_login
EOF
chmod 0644 "$KROKER_PKI_DIR/postgres/pg_hba.conf" "$KROKER_PKI_DIR/postgres/pg_ident.conf"
printf 'wrote postgres/pg_hba.conf and postgres/pg_ident.conf\n'
