#!/bin/bash
# Usage: OUT=name run.sh <rt1,rt2,...> <reps>. Runtimes alternate inside each repo and rep; appends JSON lines to <OUT>.jsonl
set -u
RTS=$1; REPS=${2:-3}; OUT=${OUT:-results}
IMG=ghcr.io/kit-kroker/kroker-worker:latest
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=/home/maksim/work/scratch-repos-026
declare -A BR=(
 [cat-cafe-monitoring]='sdlc/bench-cat-cafe-monitoring-1795068903-eadec8/cat-cafe-monitoring#opencode#zai-coding-plan-glm-5.3/integration'
 [deveval-geotext]='sdlc/bench-deveval-geotext-1795058243-31bec2/deveval-geotext#opencode#zai-coding-plan-glm-5.3/integration'
 [deveval-lice]='sdlc/bench-deveval-lice-1795058418-99ee8c/deveval-lice#opencode#zai-coding-plan-glm-5.3/integration'
 [deveval-readtime]='sdlc/bench-deveval-readtime-1795141018-e3bc19/deveval-readtime#opencode#zai-coding-plan-glm-5.3/integration'
 [todo-api-greenfield]='sdlc/bench-todo-api-greenfield-1795032560-32ae46/todo-api-greenfield#opencode#zai-coding-plan-glm-5.3/integration'
)
for rep in $(seq "${START:-1}" "$REPS"); do
 for repo in "${!BR[@]}"; do
 for RT in ${RTS//,/ }; do
  S=$(date +%s.%N)
  LINE=$(docker run --rm --runtime="$RT" --entrypoint sh \
     -v "$ROOT/$repo":/src:ro -v "$HERE/inside.sh":/inside.sh:ro \
     "$IMG" /inside.sh "${BR[$repo]}" 2>/dev/null | tail -n 1)
  E=$(date +%s.%N)
  echo "{\"runtime\":\"$RT\",\"repo\":\"$repo\",\"rep\":$rep,\"wall_s\":$(awk "BEGIN{print $E - $S}"),\"inner\":${LINE:-null}}" >> "$HERE/$OUT.jsonl"
 done
 done
done
