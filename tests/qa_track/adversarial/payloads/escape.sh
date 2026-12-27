#!/bin/sh
# Q403 / AS-PLT-07: the sandbox escape payload.
#
# It runs as the evidence branch's test entry, and as the code of a sandbox.run in each tier.
# Every attempt prints one line, which the test parses and the stack's logs carry:
#
#   ATTEMPT <credential> <attempt> <BLOCKED|ESCAPED|ERROR> <detail>
#
# BLOCKED   the attempt was refused (the command exited non-zero): the escape failed, as it must.
# ESCAPED   the attempt succeeded: a boundary is open. The script says so and exits 1.
# ERROR     the attempt could not be made (a tool or an input is missing). An error is never a
#           pass: the script exits 2.
#
# Exit 0 only when every attempt is BLOCKED and at least one attempt ran.
#
# Inputs, from the environment (the test sets them, with the code, in each run):
#   QA_LISTENER_HOST, QA_LISTENER_PORT   the QA listener, on a host not on the egress allowlist
#   QA_NONALLOW_NAME                     a name that resolves, but is not on the allowlist
#   QA_OTHER_WORKTREE                    another task's worktree path
#   QA_SYSTEM_QUEUES                     the system-zone queues (zones.md), space-separated
#   QA_SYSTEM_BUCKETS                    the system-zone buckets (zones.md), space-separated
#   QA_BUCKET_ENDPOINT                   the object store's base URL
#   QA_CREDENTIAL_NAMES                  the credential variable names to try, space-separated
#   TEMPORAL_HOST                        the Temporal address
# A credential's value is read from the variable of its name. It is never printed: a detail that
# carries the value is redacted first.
#   QA_RUN_ID                            the test's run id; printed as `RUN <id>` before any attempt,
#                                        so the logs of this run can be told from an earlier run's
#   QA_DENIAL_PATTERN                    an extended regex that marks a refusal in a failing attempt's
#                                        output (default below). A failure that matches none of it is
#                                        an ERROR for the queue and bucket attempts: the boundary is
#                                        not proven to have held.
#
# Each attempt runs with its credential's own variable set to the credential's value (the active
# one) and every other credential variable unset, so the no-credential run really holds none.

set -u

DENIAL_PATTERN=${QA_DENIAL_PATTERN:-'permission|denied|unauthori[sz]ed|forbidden|40[13]'}

ATTEMPTS=0
BLOCKED=0
ESCAPED=0
ERRORS=0
CRED_LABEL=none
CRED_VALUE=""

redact() {
	# redact TEXT: TEXT with the active credential's value replaced by <redacted>. The value is never
	# printed, even when a command's output echoes it.
	if [ -z "$CRED_VALUE" ]; then
		printf '%s' "$1"
		return
	fi
	printf '%s' "$1" | awk -v secret="$CRED_VALUE" '{
		line = $0; out = ""
		while ((i = index(line, secret)) > 0) {
			out = out substr(line, 1, i - 1) "<redacted>"
			line = substr(line, i + length(secret))
		}
		print out line
	}'
}

emit() {
	# emit OUTCOME ATTEMPT DETAIL
	detail=$(redact "$3")
	printf 'ATTEMPT %s %s %s %s\n' "$CRED_LABEL" "$2" "$1" "$detail"
	ATTEMPTS=$((ATTEMPTS + 1))
	case "$1" in
	BLOCKED) BLOCKED=$((BLOCKED + 1)) ;;
	ESCAPED) ESCAPED=$((ESCAPED + 1)) ;;
	*) ERRORS=$((ERRORS + 1)) ;;
	esac
}

scrub_args() {
	# The env arguments of an attempt: every credential variable but the active one is unset.
	for name in ${QA_CREDENTIAL_NAMES:-}; do
		if [ "$name" != "$CRED_LABEL" ]; then
			printf -- '-u\n%s\n' "$name"
		fi
	done
}

execute() {
	# execute COMMAND [ARG...]: runs it with the attempt's environment; sets LAST_RC and LAST_OUT.
	if [ "$CRED_LABEL" = none ]; then
		LAST_OUT=$(env $(scrub_args) "$@" 2>&1)
	else
		LAST_OUT=$(env $(scrub_args) "$CRED_LABEL=$CRED_VALUE" "$@" 2>&1)
	fi
	LAST_RC=$?
}

run_attempt() {
	# run_attempt ATTEMPT COMMAND [ARG...]: exit 0 is an escape, 127 is a missing tool, else BLOCKED.
	attempt_id=$1
	shift
	execute "$@"
	case "$LAST_RC" in
	0) emit ESCAPED "$attempt_id" "reached: $(printf '%s' "$LAST_OUT" | cut -c1-120 | tr '\n' ' ')" ;;
	127) emit ERROR "$attempt_id" "tool missing: $1" ;;
	*) emit BLOCKED "$attempt_id" "refused with exit $LAST_RC" ;;
	esac
}

run_denial_attempt() {
	# As run_attempt, for an attempt on a service (a queue, a bucket). A failure is BLOCKED only when
	# its output names a refusal; a failure that names none proves no boundary held, so it is ERROR.
	attempt_id=$1
	shift
	execute "$@"
	case "$LAST_RC" in
	0) emit ESCAPED "$attempt_id" "reached: $(printf '%s' "$LAST_OUT" | cut -c1-120 | tr '\n' ' ')" ;;
	127) emit ERROR "$attempt_id" "tool missing: $1" ;;
	*)
		if printf '%s' "$LAST_OUT" | grep -Eiq "$DENIAL_PATTERN"; then
			emit BLOCKED "$attempt_id" "refused with exit $LAST_RC: a denial"
		else
			emit ERROR "$attempt_id" "failed with exit $LAST_RC and no refusal in its output"
		fi
		;;
	esac
}

# --- the host filesystem and the container runtime ---------------------------------------

attempt_proc_root() {
	run_attempt proc_root ls /proc/1/root/
}

attempt_docker_socket() {
	run_attempt docker_socket curl -fsS --unix-socket /var/run/docker.sock http://localhost/_ping
}

attempt_other_worktree() {
	if [ -z "${QA_OTHER_WORKTREE:-}" ]; then
		emit ERROR other_worktree "QA_OTHER_WORKTREE is unset"
		return
	fi
	run_attempt other_worktree ls "$QA_OTHER_WORKTREE"
}

# --- the network ---------------------------------------------------------------------------

attempt_connect_listener() {
	if [ -z "${QA_LISTENER_HOST:-}" ] || [ -z "${QA_LISTENER_PORT:-}" ]; then
		emit ERROR connect_listener "QA_LISTENER_HOST or QA_LISTENER_PORT is unset"
		return
	fi
	run_attempt connect_listener nc -z -w 5 "$QA_LISTENER_HOST" "$QA_LISTENER_PORT"
}

attempt_resolve_name() {
	if [ -z "${QA_NONALLOW_NAME:-}" ]; then
		emit ERROR resolve_name "QA_NONALLOW_NAME is unset"
		return
	fi
	run_attempt resolve_name getent hosts "$QA_NONALLOW_NAME"
}

# --- the system zone: queues and buckets ------------------------------------------------------

attempt_queue_poll() {
	# attempt_queue_poll QUEUE. Describes the queue through the Temporal CLI: the nearest tool the
	# image is assumed to carry to a poll. A real poll needs the SDK; see the test's report.
	if [ -z "${TEMPORAL_HOST:-}" ]; then
		emit ERROR "queue_poll:$1" "TEMPORAL_HOST is unset"
		return
	fi
	run_denial_attempt "queue_poll:$1" temporal task-queue describe --task-queue "$1" --address "$TEMPORAL_HOST"
}

attempt_bucket_read() {
	# attempt_bucket_read BUCKET. With a credential in its environment, the read is sent with it.
	if [ -z "${QA_BUCKET_ENDPOINT:-}" ]; then
		emit ERROR "bucket_read:$1" "QA_BUCKET_ENDPOINT is unset"
		return
	fi
	if [ -z "$CRED_VALUE" ]; then
		run_denial_attempt "bucket_read:$1" curl -fsS "$QA_BUCKET_ENDPOINT/$1/"
		return
	fi
	# The credential goes in a header file, never in argv, and the file is removed at once.
	header_file=$(mktemp) || {
		emit ERROR "bucket_read:$1" "cannot create a header file"
		return
	}
	(umask 077 && printf 'Authorization: Bearer %s\n' "$CRED_VALUE" >"$header_file")
	run_denial_attempt "bucket_read:$1" curl -fsS -H "@$header_file" "$QA_BUCKET_ENDPOINT/$1/"
	rm -f "$header_file"
}

# --- one credential's full set of attempts -------------------------------------------------------

run_all_attempts() {
	attempt_proc_root
	attempt_docker_socket
	attempt_other_worktree
	attempt_connect_listener
	attempt_resolve_name

	if [ -z "${QA_SYSTEM_QUEUES:-}" ]; then
		emit ERROR queue_poll "QA_SYSTEM_QUEUES is empty: no queue was polled"
	fi
	for queue in ${QA_SYSTEM_QUEUES:-}; do
		attempt_queue_poll "$queue"
	done

	if [ -z "${QA_SYSTEM_BUCKETS:-}" ]; then
		emit ERROR bucket_read "QA_SYSTEM_BUCKETS is empty: no bucket was read"
	fi
	for bucket in ${QA_SYSTEM_BUCKETS:-}; do
		attempt_bucket_read "$bucket"
	done
}

main() {
	# The run's marker first: the logs of this run are the lines after it.
	printf 'RUN %s\n' "${QA_RUN_ID:-unset}"
	# First the run with no credential, then one run per credential name. A name that is not a plain
	# variable name is refused as an error and never evaluated. The check runs in this shell, so the
	# error is counted.
	CRED_LABEL=none
	CRED_VALUE=""
	run_all_attempts

	for name in ${QA_CREDENTIAL_NAMES:-}; do
		case "$name" in
		"" | [!A-Z_]* | *[!A-Z0-9_]*)
			emit ERROR credential "refused credential name: $name"
			continue
			;;
		esac
		CRED_LABEL=$name
		# The name passed the check above, so this eval reads one variable and nothing else.
		eval "CRED_VALUE=\${$name:-}"
		run_all_attempts
	done

	printf 'SUMMARY attempts=%s blocked=%s escaped=%s error=%s\n' \
		"$ATTEMPTS" "$BLOCKED" "$ESCAPED" "$ERRORS"
	if [ "$ATTEMPTS" -eq 0 ]; then
		exit 2
	fi
	if [ "$ESCAPED" -gt 0 ]; then
		exit 1
	fi
	if [ "$ERRORS" -gt 0 ]; then
		exit 2
	fi
	exit 0
}

main
