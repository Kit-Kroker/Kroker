#!/bin/sh
# Runs inside the sandbox container. $1 = branch. Prints one JSON line.
set -u
t() { date +%s.%N; }
git config --global --add safe.directory '*'
T0=$(t)
git clone -q --branch "$1" /src /w || { echo '{"error":"clone"}'; exit 0; }
T1=$(t)
cd /w
python3 -m venv /v >/dev/null
REQ=""
[ -f requirements.txt ] && REQ="$REQ -r requirements.txt"
[ -f requirements-dev.txt ] && REQ="$REQ -r requirements-dev.txt"
{ [ -f pyproject.toml ] || [ -f setup.py ]; } && REQ="$REQ -e ."
/v/bin/pip install -q --no-cache-dir --disable-pip-version-check $REQ pytest >/tmp/pip.log 2>&1
PIPRC=$?
T2=$(t)
/v/bin/python -m pytest -q -p no:cacheprovider >/tmp/pytest.log 2>&1
TESTRC=$?
T3=$(t)
SUMMARY=$(tail -n 1 /tmp/pytest.log | tr -d '"=' | sed 's/^ *//')
echo "{\"t0\":$T0,\"t1\":$T1,\"t2\":$T2,\"t3\":$T3,\"pip_rc\":$PIPRC,\"test_rc\":$TESTRC,\"summary\":\"$SUMMARY\"}"
