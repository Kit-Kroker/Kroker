#!/bin/sh
# 027 T108 (stage BE-1): idempotent bootstrap for RustFS 1.0.7 (rustfs/rustfs:1.0.7).
#
# Creates the six buckets of docs/data-model/zones.md, applies a full Public Access Block
# and a per-bucket S3 bucket policy to each, and installs the seven least-privilege IAM
# policies. Creates no logins and holds no default credentials; per-service logins belong
# to T113.
#
# Required env: RUSTFS_ENDPOINT, RUSTFS_ACCESS_KEY, RUSTFS_SECRET_KEY.
# Optional env: KROKER_S3_EVAL_USER (kroker_eval), KROKER_S3_HIDDEN_USER (kroker_hidden),
#               RUSTFS_INIT_TIMEOUT (60, 1..3600), RC_BIN (/usr/bin/rc or rc on PATH).
set -eu

die() {
  printf 'init.sh: %s\n' "$1" >&2
  exit 1
}

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

need_cmd jq
need_cmd curl
need_cmd mktemp

# --- 1. Validate every input before any network call or rc invocation ---

[ -n "${RUSTFS_ENDPOINT+x}" ] || die "RUSTFS_ENDPOINT is required"
[ -n "${RUSTFS_ACCESS_KEY+x}" ] || die "RUSTFS_ACCESS_KEY is required"
[ -n "${RUSTFS_SECRET_KEY+x}" ] || die "RUSTFS_SECRET_KEY is required"

# Validate and normalize RUSTFS_ENDPOINT without echoing its value on failure.
ENDPOINT=$(
  printf '%s' "$RUSTFS_ENDPOINT" | jq -Rs -r '
    if (length == 0) then error("blank")
    elif (explode | any(. <= 32 or . == 127)) then error("ws")
    elif (contains("@") or contains("?") or contains("#")) then error("parts")
    elif (startswith("http://") or startswith("https://") | not) then error("scheme")
    else
      (if endswith("/") then .[:-1] else . end) as $clean
      | ($clean | split("://")) as $p
      | if ($p | length) != 2 then error("split")
        else
          $p[0] as $scheme
          | $p[1] as $auth
          | if ($auth | length == 0) or ($auth | contains("/")) then error("auth")
            elif ($auth | startswith("[")) then
              if ($auth | test("^\\[[^\\]]+\\](:[0-9]+)?$")) then
                if ($auth | test("]:[0-9]+$")) then
                  ($auth | split("]:")[1] | tonumber) as $port
                  | if ($port >= 1 and $port <= 65535) then "\($scheme)://\($auth)" else error("port") end
                else "\($scheme)://\($auth)" end
              else error("ipv6") end
            elif ($auth | contains(":")) then
              ($auth | split(":")) as $hp
              | if ($hp | length) == 2 and ($hp[0] | length) > 0 and ($hp[1] | test("^[0-9]+$")) then
                  ($hp[1] | tonumber) as $port
                  | if ($port >= 1 and $port <= 65535) then "\($scheme)://\($auth)" else error("port") end
                else error("hostport") end
            else "\($scheme)://\($auth)" end
        end
    end
  ' 2>/dev/null
) || die "RUSTFS_ENDPOINT is not a usable http:// or https:// origin"

printf '%s' "$RUSTFS_ACCESS_KEY" | jq -Rs -e '
  length > 0 and ((explode | any(. <= 32 or . == 127)) | not)
' >/dev/null 2>&1 || die "RUSTFS_ACCESS_KEY is required and must hold no whitespace or control characters"

printf '%s' "$RUSTFS_SECRET_KEY" | jq -Rs -e '
  test("\\S") and ((explode | any(. < 32 or . == 127)) | not)
' >/dev/null 2>&1 || die "RUSTFS_SECRET_KEY is required and must hold no control characters"

if [ -z "${KROKER_S3_EVAL_USER+x}" ]; then
  EVAL_USER="kroker_eval"
else
  EVAL_USER="$KROKER_S3_EVAL_USER"
fi

if [ -z "${KROKER_S3_HIDDEN_USER+x}" ]; then
  HIDDEN_USER="kroker_hidden"
else
  HIDDEN_USER="$KROKER_S3_HIDDEN_USER"
fi

printf '%s' "$EVAL_USER" | jq -Rs -e '
  test("^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
' >/dev/null 2>&1 || die "KROKER_S3_EVAL_USER must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"

printf '%s' "$HIDDEN_USER" | jq -Rs -e '
  test("^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
' >/dev/null 2>&1 || die "KROKER_S3_HIDDEN_USER must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"

[ "$EVAL_USER" != "$HIDDEN_USER" ] || die "KROKER_S3_EVAL_USER and KROKER_S3_HIDDEN_USER must differ"
[ "$EVAL_USER" != "$RUSTFS_ACCESS_KEY" ] || die "KROKER_S3_EVAL_USER must not equal RUSTFS_ACCESS_KEY"
[ "$HIDDEN_USER" != "$RUSTFS_ACCESS_KEY" ] || die "KROKER_S3_HIDDEN_USER must not equal RUSTFS_ACCESS_KEY"

if [ -z "${RUSTFS_INIT_TIMEOUT+x}" ]; then
  INIT_TIMEOUT="60"
else
  INIT_TIMEOUT="$RUSTFS_INIT_TIMEOUT"
fi

printf '%s' "$INIT_TIMEOUT" | jq -Rs -e '
  test("^[0-9]+$") and (tonumber >= 1) and (tonumber <= 3600)
' >/dev/null 2>&1 || die "RUSTFS_INIT_TIMEOUT must be an integer between 1 and 3600"

if [ -n "${RC_BIN+x}" ]; then
  [ -n "$RC_BIN" ] && [ -f "$RC_BIN" ] && [ -x "$RC_BIN" ] || die "RC_BIN is not an executable file"
  RC="$RC_BIN"
elif [ -x /usr/bin/rc ]; then
  RC=/usr/bin/rc
else
  RC=$(command -v rc 2>/dev/null || true)
  [ -n "$RC" ] && [ -x "$RC" ] || die "RC_BIN not set and rc not found on PATH"
fi

# --- 2. Wait for RustFS readiness ---

elapsed=0
ready=0
while [ "$elapsed" -lt "$INIT_TIMEOUT" ]; do
  if curl -fsS --max-time 2 "${ENDPOINT}/health/ready" >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 1
  elapsed=$((elapsed + 1))
done
if [ "$ready" -ne 1 ]; then
  if ! curl -fsS --max-time 2 "${ENDPOINT}/health/ready" >/dev/null 2>&1; then
    die "RUSTFS_ENDPOINT did not become ready within RUSTFS_INIT_TIMEOUT (${INIT_TIMEOUT}s)"
  fi
fi

# --- 3. Ephemeral scratch + environment-only credentials for rc ---

WORK_DIR=$(mktemp -d "${TMPDIR:-/tmp}/kroker-rustfs-init.XXXXXX")
RC_CONFIG_DIR="$WORK_DIR/rc"
POLICY_DIR="$WORK_DIR/policies"
mkdir -p "$RC_CONFIG_DIR" "$POLICY_DIR"
export RC_CONFIG_DIR
trap 'rm -rf "$WORK_DIR"' EXIT HUP INT TERM

ENDPOINT_SCHEME="${ENDPOINT%%://*}"
ENDPOINT_AUTHORITY="${ENDPOINT#*://}"
ENCODED_ACCESS=$(printf '%s' "$RUSTFS_ACCESS_KEY" | jq -Rsr '@uri')
ENCODED_SECRET=$(printf '%s' "$RUSTFS_SECRET_KEY" | jq -Rsr '@uri')
RC_HOST_kroker="${ENDPOINT_SCHEME}://${ENCODED_ACCESS}:${ENCODED_SECRET}@${ENDPOINT_AUTHORITY}"
export RC_HOST_kroker

# --- 4. Provision the six buckets, Public Access Blocks, bucket policies, and IAM policies ---

jq -n '{
  block_public_acls: true,
  block_public_policy: true,
  ignore_public_acls: true,
  restrict_public_buckets: true
}' > "$POLICY_DIR/pab.json"

write_bucket_policy() {
  bucket="$1"
  out="$2"
  jq -n \
    --arg bucket "$bucket" \
    --arg root "$RUSTFS_ACCESS_KEY" \
    --arg eval_user "$EVAL_USER" \
    --arg hidden_user "$HIDDEN_USER" '
    def arns: ["arn:aws:s3:::\($bucket)", "arn:aws:s3:::\($bucket)/*"];
    def deny($sid; $actions; $users): {
      Sid: $sid,
      Effect: "Deny",
      Principal: {AWS: ["*"]},
      Action: $actions,
      Resource: arns,
      Condition: {StringNotEquals: {"aws:username": $users}}
    };
    {
      Version: "2012-10-17",
      Statement: (
        [deny(
          "DenyBucketAdminExceptRoot";
          [
            "s3:DeleteBucket",
            "s3:PutBucketPolicy",
            "s3:DeleteBucketPolicy",
            "s3:PutBucketPublicAccessBlock",
            "s3:DeleteBucketPublicAccessBlock"
          ];
          [$root]
        )]
        + (if $bucket == "lab-cases" then
            [deny("DenyNonEvaluator"; ["s3:*"]; [$eval_user, $root])]
          else [] end)
        + (if $bucket == "lab-hidden" then
            [deny("DenyNonHiddenEvaluator"; ["s3:*"]; [$hidden_user, $root])]
          else [] end)
      )
    }
  ' > "$out"
}

write_iam_policy() {
  bucket="$1"
  mode="$2"
  out="$3"
  jq -n --arg bucket "$bucket" --arg mode "$mode" '{
    Version: "2012-10-17",
    Statement: [
      {
        Effect: "Allow",
        Action: ["s3:GetBucketLocation", "s3:ListBucket"],
        Resource: ["arn:aws:s3:::\($bucket)"]
      },
      {
        Effect: "Allow",
        Action: (
          if $mode == "ro" then ["s3:GetObject"]
          else ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
          end
        ),
        Resource: ["arn:aws:s3:::\($bucket)/*"]
      }
    ]
  }' > "$out"
}

BUCKETS="artifacts payloads sessions brain-bodies lab-cases lab-hidden"

for bucket in $BUCKETS; do
  "$RC" bucket create --ignore-existing "kroker/$bucket" >/dev/null
  "$RC" bucket public-access-block set "kroker/$bucket" "$POLICY_DIR/pab.json" >/dev/null
  write_bucket_policy "$bucket" "$POLICY_DIR/bp-$bucket.json"
  "$RC" bucket anonymous set-json "$POLICY_DIR/bp-$bucket.json" "kroker/$bucket" >/dev/null
  write_iam_policy "$bucket" "rw" "$POLICY_DIR/iam-$bucket-rw.json"
  "$RC" admin policy create kroker "kroker-$bucket-rw" "$POLICY_DIR/iam-$bucket-rw.json" >/dev/null
done

write_iam_policy "artifacts" "ro" "$POLICY_DIR/iam-artifacts-ro.json"
"$RC" admin policy create kroker "kroker-artifacts-ro" "$POLICY_DIR/iam-artifacts-ro.json" >/dev/null
