"""027 T414: GET /capabilities and GET /health/planes. Real Postgres and real HTTP (Django's test
client) in child interpreters; capabilities_probes.py holds what runs there, on the company T412
and T413 use. Each scenario is one store with its own heartbeat rows and licence row. Rows: c
(capabilities), h (plane health), k (the contract). uploadLicense stays pending and is not tested
(no licence format is specified)."""

from __future__ import annotations

import json
import sys
import tomllib
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml
from capabilities_kit import Stub, child, control_database, oidc_env

REPO = Path(__file__).resolve().parents[3]
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
sys.path.insert(0, str(REPO / "tests" / "conformance"))  # emit_kit lives with the conformance tests
from emit_kit import emitted  # noqa: E402 - the path above is the conformance kit's own

CLIENT = "kroker-test-console"
PROBLEM = "application/problem+json"
COMMUNITY = {"edition": "community", "features": {}, "limits": {"seats": None, "projects": None},
             "licence": None}  # fmt: skip
CONTROL_VERSION = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"][
    "version"
]  # fmt: skip


def _body(view: dict) -> dict:
    return json.loads(view["text"]) if view["text"] else {}


def _ok(view: dict) -> dict:
    assert view["status"] == 200, view
    return _body(view)


def _problem(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, view
    assert view["content_type"].startswith(PROBLEM), view
    assert _body(view).get("code") == code, view


def _world(stub, spec: dict) -> dict:
    with control_database() as info:
        result = child("capabilities_scenario", {**oidc_env(stub, dsn=info["dsn"]),
                                                  "T414_SCENARIO": json.dumps(spec)})  # fmt: skip
    assert "crash" not in result, result
    return result


def _stamp(world: dict, age_s: int) -> datetime:
    """The time a heartbeat stored `age_s` seconds before the probe ran."""
    return datetime.fromisoformat(world["now"]) - timedelta(seconds=age_s)


def _moment(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


@pytest.fixture(scope="module")
def stub():
    with Stub(client_id=CLIENT) as running:
        yield running


@pytest.fixture(scope="module")
def none_world(stub):
    return _world(stub, {"heartbeats": [], "licence": False})


@pytest.fixture(scope="module")
def licence_world(stub):
    fresh = {"age_s": 20, "version": "0.0.1-hb", "health": {"status": "healthy"}}
    return _world(stub, {"heartbeats": [fresh], "licence": True})


@pytest.fixture(scope="module")
def stale_world(stub):
    old = {"age_s": 300, "version": "0.0.1-stale", "health": {"status": "healthy"}}
    return _world(stub, {"heartbeats": [old], "licence": False})


@pytest.fixture(scope="module")
def degraded_world(stub):
    row = {"age_s": 20, "version": "0.0.1-deg", "health": {"status": "degraded", "queue": "full"}}
    return _world(stub, {"heartbeats": [row], "licence": False})


@pytest.fixture(scope="module")
def newest_world(stub):
    older = {"age_s": 600, "version": "0.0.0-old", "health": {"status": "healthy"}}
    newer = {"age_s": 10, "version": "0.0.1-new", "health": {}}
    return _world(stub, {"heartbeats": [older, newer], "licence": False})


# --- capabilities: GET /capabilities


@pytest.mark.docker
def test_c01_the_capabilities_need_a_session(none_world):
    _problem(none_world["anon_caps"], 401, "unauthenticated")


@pytest.mark.docker
def test_c02_any_signed_in_person_gets_the_community_answer_with_no_licence(none_world):
    # the permission is self: a person with no membership at all may read it
    assert _ok(none_world["dan_caps"]) == COMMUNITY
    assert _ok(none_world["ann_caps"]) == COMMUNITY


@pytest.mark.docker
def test_c03_a_licence_row_that_is_not_verified_grants_nothing(licence_world):
    assert _ok(licence_world["dan_caps"]) == COMMUNITY
    assert _ok(licence_world["ann_caps"]) == COMMUNITY


# --- plane health: GET /health/planes


@pytest.mark.docker
def test_h01_the_plane_health_needs_a_session(none_world):
    _problem(none_world["anon_health"], 401, "unauthenticated")


@pytest.mark.docker
def test_h02_a_signed_in_person_with_no_membership_is_403_scope_missing(none_world):
    _problem(none_world["dan_health"], 403, "scope_missing")


@pytest.mark.docker
def test_h03_a_member_and_the_company_owner_without_projects_both_read_it(none_world):
    _ok(none_world["ann_health"])
    _ok(none_world["owen_health"])


@pytest.mark.docker
def test_h04_the_control_plane_card_is_healthy_at_the_package_version_with_no_heartbeat_time(
    none_world,
):
    card = _ok(none_world["ann_health"])["control_plane"]
    assert card == {"status": "healthy", "version": CONTROL_VERSION}, card


@pytest.mark.docker
def test_h05_with_no_heartbeat_the_data_plane_is_unreachable_and_unknown(none_world):
    card = _ok(none_world["ann_health"])["data_plane"]
    assert card == {"status": "unreachable", "version": "unknown", "last_heartbeat_at": None}, card


@pytest.mark.docker
def test_h06_a_fresh_healthy_heartbeat_is_the_data_plane_card_with_its_real_version_and_time(
    licence_world,
):
    card = _ok(licence_world["ann_health"])["data_plane"]
    assert card["status"] == "healthy", card
    assert card["version"] == "0.0.1-hb", card
    assert abs((_moment(card["last_heartbeat_at"]) - _stamp(licence_world, 20)).total_seconds()) < 2


@pytest.mark.docker
def test_h07_a_heartbeat_older_than_90_seconds_is_unreachable_and_keeps_its_version_and_time(
    stale_world,
):
    card = _ok(stale_world["ann_health"])["data_plane"]
    assert card["status"] == "unreachable", card
    assert card["version"] == "0.0.1-stale", card
    assert abs((_moment(card["last_heartbeat_at"]) - _stamp(stale_world, 300)).total_seconds()) < 2


@pytest.mark.docker
def test_h08_a_fresh_heartbeat_that_reports_degraded_is_degraded(degraded_world):
    assert _ok(degraded_world["ann_health"])["data_plane"]["status"] == "degraded"


@pytest.mark.docker
def test_h09_a_fresh_heartbeat_with_no_readable_status_is_degraded(newest_world):
    assert _ok(newest_world["ann_health"])["data_plane"]["status"] == "degraded"


@pytest.mark.docker
def test_h10_only_the_newest_heartbeat_row_counts(newest_world):
    card = _ok(newest_world["ann_health"])["data_plane"]
    assert card["version"] == "0.0.1-new", card
    assert abs((_moment(card["last_heartbeat_at"]) - _stamp(newest_world, 10)).total_seconds()) < 2


@pytest.mark.docker
def test_h11_the_company_owner_without_projects_sees_the_same_card_as_a_member(none_world):
    assert _ok(none_world["owen_health"]) == _ok(none_world["ann_health"])


# --- the contract


def test_k01_both_operations_are_off_the_pending_list():
    by_plane = yaml.safe_load(PENDING.read_text(encoding="utf-8"))
    pending = {operation for operations in by_plane.values() for operation in operations}
    assert "capabilities_getCapabilities" not in pending
    assert "capabilities_getPlaneHealth" not in pending


def test_k02_the_emitted_control_plane_carries_both_under_api_v1():
    paths = emitted("control-plane")["paths"]
    assert paths["/api/v1/capabilities"]["get"]["operationId"] == "capabilities_getCapabilities"
    assert paths["/api/v1/health/planes"]["get"]["operationId"] == "capabilities_getPlaneHealth"
