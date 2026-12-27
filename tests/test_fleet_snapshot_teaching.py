"""The project_key teaching of the fleet snapshot's build() (006-B3, spec 8).

The dashboard mock this snapshot was dumped for retired in FE-7 (commit
87747164: the legacy v5 mock and its committed __fixtures__/ are gone; the
fidelity harness replaced them), and with it the fixture-freshness row and
its two sibling files. What survives here is the model-level teaching the
generator still pins: exactly three rows stay key-ABSENT (the dashboard
mapper maps absent and null alike, and its absent -> null path needs a live
example), the two kroker rows carry the string, and the two graph rows
carry an explicit null. Deleting the omission list turns this red instead
of silently un-teaching the cases.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "dump_dashboard_fixtures",
    Path(__file__).resolve().parents[1] / "scripts" / "dump_dashboard_fixtures.py",
)
assert _spec and _spec.loader
dump = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dump)

# The R-2 teaching build() pins: these rows stay
# key-ABSENT on purpose, the kroker rows carry the string, and the graph
# rows carry an explicit null -- three states the TS mapper must tell
# apart. A renamed run must break this test, not silently un-teach it.
OMITTED: set[str] = {"feature-unpriced", "fix-payment-retry", "feature-flag-cleanup"}
KROKER_ROWS: set[str] = {"feature-add-sso", "feature-dark-mode"}
GRAPH_ROWS: set[str] = {"graph-run-live", "graph-run-closed"}


def test_project_key_states_are_exactly_as_taught():
    built = dump.build()
    rows = {r["run_id"]: r for r in [*built["runs"], *built["closed"]]}
    lacking = {rid for rid, r in rows.items() if "project_key" not in r}
    kroker = {rid for rid, r in rows.items() if r.get("project_key") == "kroker"}
    # get() cannot tell absent from null -- the explicit-null check needs
    # the key-present guard, that distinction IS the teaching.
    nulls = {rid for rid, r in rows.items() if "project_key" in r and r["project_key"] is None}
    assert lacking == OMITTED
    assert kroker == KROKER_ROWS
    assert nulls == GRAPH_ROWS
    assert lacking | kroker | nulls == set(rows)  # every row in exactly one state
