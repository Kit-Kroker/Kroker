"""027 T414 chaos: adversarial rows for GET /api/v1/capabilities and GET /api/v1/health/planes.

The contract is .workspace/tmp/be4/t414/contract.md and the capabilities and health paths of the
control-plane API. The rows run in a child interpreter (capabilities_chaos_probes) against a
migrated control store, one store per heartbeat scenario, through Django's test client.

Each row checks its precondition first: the route answers 200 where the row compares its body, so a
missing route fails the row instead of passing a 404 or an empty comparison. Heartbeat times are
compared as instants, and the stored row is read back by raw SQL as the oracle.

Assumptions, pinned where they are used: the 90-second staleness window is the contract's; a future
row is not "unreachable" (its clock is ahead, not its data), and it must carry its real version and
time.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tomllib
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent  # tests/kroker_server/capabilities
KIT = HERE.parent  # tests/kroker_server: control_db lives here
IDENTITY = KIT / "identity"  # sign_in_probes: the Django setup the probes share
REPO = HERE.parents[2]
SRC = REPO / "src"
sys.path.insert(0, str(KIT))

from control_db import control_database  # noqa: E402 - the path above is the kit's own

ENV_BLOCK = ("DJANGO_", "KROKER_", "PYTHONPATH", "T414_")
VERSION = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
COMMUNITY = {
    "edition": "community",
    "features": {},
    "limits": {"seats": None, "projects": None},
    "licence": None,
}
ONE = [{"offset": -5, "version": "9.1", "health": {"status": "healthy"}}]
SCENARIOS: dict[str, dict[str, Any]] = {
    "fresh": {"heartbeats": ONE},
    "none": {},
    "stale": {"heartbeats": [{"offset": -120, "version": "8.0", "health": {"status": "healthy"}}]},
    "no_status": {"heartbeats": [{"offset": -5, "version": "9.1", "health": {}}]},
    "bogus_status": {"heartbeats": [{"offset": -5, "version": "9.1", "health": {"status": "x"}}]},
    "array_health": {"heartbeats": [{"offset": -5, "version": "9.1", "health": ["healthy"]}]},
    # newest first, so insertion order and age disagree
    "two_rows": {
        "heartbeats": [
            {"offset": -10, "version": "9.2", "health": {"status": "degraded"}},
            {"offset": -600, "version": "9.0", "health": {"status": "healthy"}},
        ]
    },  # fmt: skip
    "future": {"heartbeats": [{"offset": 3600, "version": "9.3", "health": {"status": "healthy"}}]},
    "other_company": {"other_company": True},
    "licence": {"licence": True, "heartbeats": ONE},
}

pytestmark = pytest.mark.docker  # every row seeds a migrated control store


def _child(env: dict[str, str]) -> dict[str, Any]:
    """Run `chaos_world` in an interpreter of its own; the JSON it printed last."""
    command = "import capabilities_chaos_probes as probes; probes._setup(); probes.chaos_world(); probes._emit()"  # noqa: E501
    environment = {k: v for k, v in os.environ.items() if not k.startswith(ENV_BLOCK)}
    environment["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HERE), str(IDENTITY), str(KIT)])
    environment["DJANGO_SETTINGS_MODULE"] = "kroker_server.settings.dev"
    environment.update(env)
    done = subprocess.run(
        [sys.executable, "-c", command],
        cwd=REPO, env=environment, capture_output=True, text=True, check=False, timeout=300,
    )  # fmt: skip
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
    return json.loads(lines[-1])


@cache
def _run(name: str) -> dict[str, Any]:
    """The answers of one scenario, each from a control store of its own."""
    with control_database() as info:
        env = {
            "KROKER_CONTROL_DSN": info["dsn"],
            "KROKER_COMPANY_ID": "company",
            "T414_SCENARIO": json.dumps(SCENARIOS[name]),
        }
        result = _child(env)
    assert "crash" not in result, result["crash"]
    return result


# --- helpers -------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    try:
        parsed = json.loads(view["text"])
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _problem(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, (view["status"], view["text"][:200])
    assert view["content_type"].startswith("application/problem+json"), view["content_type"]
    assert _body(view).get("code") == code, view["text"][:200]


def _need(view: dict) -> None:
    """A row's precondition: the route answered 200 where the row compares the body."""
    assert view["status"] == 200, ("precondition: the route did not answer 200", view["status"],
                                   view["text"][:200])  # fmt: skip


def _when(value: str | None) -> datetime | None:
    """To the millisecond, which is what the wire carries."""
    if value is None:
        return None
    held = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return held.replace(microsecond=held.microsecond // 1000 * 1000)


def _data_plane(run: dict, step: str = "planes_owen") -> dict:
    _need(run[step])
    return _body(run[step])["data_plane"]


# --- anonymous -----------------------------------------------------------------------------------


@pytest.mark.parametrize("step", ["anon_capabilities", "anon_planes"])
def test_a01_an_anonymous_caller_is_401_before_anything_else(step):
    _problem(_run("fresh")[step], 401, "unauthenticated")


# --- capabilities --------------------------------------------------------------------------------


@pytest.mark.parametrize("step", ["cap_owen", "cap_dan"])
def test_c01_any_signed_in_person_gets_the_community_answer(step):
    view = _run("fresh")[step]
    _need(view)
    assert {k: _body(view).get(k) for k in COMMUNITY} == COMMUNITY, view["text"][:300]


def test_c02_a_licence_row_grants_nothing_and_changes_no_answer():
    view = _run("licence")["cap_owen"]
    _need(view)
    assert {k: _body(view).get(k) for k in COMMUNITY} == COMMUNITY, view["text"][:300]


# --- health/planes -------------------------------------------------------------------------------


def test_h01_a_fresh_row_is_healthy_and_its_values_are_the_stored_ones():
    run = _run("fresh")
    for step in ("planes_owen", "planes_ann"):
        _need(run[step])
    control = _body(run["planes_owen"])["control_plane"]
    assert control.get("status") == "healthy" and control.get("version") == VERSION, control
    assert "last_heartbeat_at" not in control, control
    data = _data_plane(run)
    stored_at, stored_version, _ = run["stored"][0]
    assert data.get("status") == "healthy", data
    assert data.get("version") == stored_version == "9.1", data
    assert _when(data.get("last_heartbeat_at")) == _when(stored_at), data


def test_h02_no_heartbeat_row_is_unreachable_with_unknown_version_and_no_time():
    data = _data_plane(_run("none"))
    assert data == {"status": "unreachable", "version": "unknown", "last_heartbeat_at": None}, data


def test_h03_a_row_older_than_90_seconds_is_unreachable_and_keeps_its_version_and_time():
    run = _run("stale")
    data = _data_plane(run)
    assert data.get("status") == "unreachable", data
    assert data.get("version") == "8.0", data
    assert _when(data.get("last_heartbeat_at")) == _when(run["stored"][0][0]), data


@pytest.mark.parametrize("scenario", ["no_status", "bogus_status", "array_health"])
def test_h04_a_fresh_row_with_no_readable_status_is_degraded(scenario):
    run = _run(scenario)
    data = _data_plane(run)
    assert data.get("status") == "degraded", (scenario, data)
    assert data.get("version") == "9.1", data
    assert _when(data.get("last_heartbeat_at")) == _when(run["stored"][0][0]), data


def test_h05_the_newest_row_by_time_wins_even_when_it_was_inserted_first():
    run = _run("two_rows")
    assert run["stored"][0][1] == "9.2", (
        "the seed did not store the newest row first",
        run["stored"],
    )
    data = _data_plane(run)
    assert data.get("status") == "degraded", data
    assert data.get("version") == "9.2", data
    assert _when(data.get("last_heartbeat_at")) == _when(run["stored"][0][0]), data


def test_h06_a_row_from_the_future_is_answered_with_its_real_version_and_time():
    run = _run("future")
    data = _data_plane(run)
    assert data.get("status") in ("healthy", "degraded"), data
    assert data.get("version") == "9.3", data
    assert _when(data.get("last_heartbeat_at")) == _when(run["stored"][0][0]), data


def test_h07_another_companys_fresh_row_is_never_this_companys_answer():
    run = _run("other_company")
    assert run["stored"] == [], ("the seed put a row on this company", run["stored"])
    data = _data_plane(run)
    assert data == {"status": "unreachable", "version": "unknown", "last_heartbeat_at": None}, data


def test_h08_a_signed_in_person_with_no_membership_is_403_scope_missing():
    _problem(_run("fresh")["planes_dan"], 403, "scope_missing")
