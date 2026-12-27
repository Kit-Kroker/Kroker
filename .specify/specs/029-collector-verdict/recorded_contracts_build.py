"""Build tests/qa/fixtures/recorded_contracts.json from read-only 027 and r026 plans."""

import glob
import json
import os
import re

ROOT = "/home/maksim/work"
REPO = os.path.join(ROOT, "Kroker-029-collector-verdict")
OUT = os.path.join(REPO, "tests", "qa", "fixtures", "recorded_contracts.json")

SOURCES = sorted(
    glob.glob(os.path.join(ROOT, "kroker-fleet-runs-027/pipeline/bench-*/*/artifacts/plan-v*.json"))
)
SMOKE = glob.glob(
    os.path.join(
        ROOT,
        "Kroker/docs/evidence/r026/evidence/case-smoke-1-pipeline/*/artifacts/plan-v1.json",
    )
)
assert len(SOURCES) == 8, SOURCES
assert len(SMOKE) == 1, SMOKE


def run_id(path: str) -> str:
    if "case-smoke-1-pipeline" in path:
        return "smoke-1"
    bench = re.search(r"/bench-([^/]+)/", path).group(1)
    m = re.search(r"-(\d+-[0-9a-f]+)$", bench)
    assert m, bench
    return m.group(1)


contracts = []
for path in SOURCES + SMOKE:
    with open(path, encoding="utf-8") as fh:
        plan = json.load(fh)
    for task in plan["tasks"]:
        commands = task["contract"]["test_commands"]
        assert isinstance(commands, list)
        assert all(isinstance(c, str) for c in commands)
        contracts.append({"run": run_id(path), "task": task["id"], "commands": list(commands)})

contracts.sort(key=lambda c: (c["run"], c["task"]))

doc = {
    "source": "verbatim",
    "note": (
        "test_commands of every task contract in 8 plan-v*.json files of round 027 "
        "(kroker-fleet-runs-027 bench runs) and smoke-1 plan-v1.json of round 026, "
        "copied by a stdlib script (build_recorded_contracts.py). "
        "Commands are verbatim; empty lists are kept."
    ),
    "contracts": contracts,
}

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fh:
    fh.write(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")

total_cmds = sum(len(c["commands"]) for c in contracts)
print("contracts", len(contracts))
print("commands", total_cmds)
