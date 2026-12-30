"""027 T420: the claim route and the gateway's idempotency ledger (FR-SWM-007, FR-SWM-034).

Contract: .workspace/tmp/be4/t420/contract.md. The same real store, child interpreter and stub as
test_board.py (board_kit.py). The claim sequence runs in ONE child, in the order the rows read, so a
replay sees the first claim; the race has a world of its own. Rows: c (a claim, its replay, and the
conflicts), r (eight concurrent claims of one task). Every row is RED until the claim route and
gateway.idempotency_key are written.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from board_kit import BILLING, IngestStub, make_keys, store, world

PROBLEM = "application/problem+json"
LEASE_MINUTES = 20

pytestmark = pytest.mark.docker


def _body(view: dict):
    return view["body"]


def _ok(view: dict, status: int = 201):
    assert view["status"] == status, view
    assert _body(view) is not None, view
    return _body(view)


def _problem(view: dict, status: int, code: str | None = None) -> None:
    assert view["status"] == status, view
    assert view["content_type"].startswith(PROBLEM), view
    if code is not None:
        assert (_body(view) or {}).get("code") == code, view


def _changed(view: dict) -> set[str]:
    assert "before" in view and "after" in view, view
    return {zone for zone in view["before"] if view["before"][zone] != view["after"][zone]}


def _live(store_rows: list[list], task: str) -> list[list]:
    """The claim rows of a task that are unreleased (the claims zone's released column is 4)."""
    key = f"{BILLING}:2:{task}"
    return [row for row in store_rows if row[1] == key and row[4] is None]


@pytest.fixture(scope="module")
def keys():
    return make_keys()


@pytest.fixture(scope="module")
def stub(keys):
    with IngestStub(keys.jwks()) as running:
        yield running


@pytest.fixture(scope="module")
def db():
    with store() as running:
        yield running


@pytest.fixture(scope="module")
def claims_world(db, stub, keys):
    return world("claims", db, stub, keys)


@pytest.fixture(scope="module")
def race_world(db, stub, keys):
    return world("race", db, stub, keys)


# --- the claim: its answer, and what it writes -------------------------------------------------


def test_c01_a_first_claim_is_201_with_the_caller_the_next_fence_and_a_twenty_minute_lease(
    claims_world,
):
    claim = _ok(claims_world["c_first"])
    assert claim["claimer"] == "usr_ann", claim
    assert claim["fencing_value"] == 1, claim
    assert claim["released_at"] is None, claim
    lease = datetime.fromisoformat(claim["lease_expires_at"].replace("Z", "+00:00"))
    assert abs(lease - (datetime.now(UTC) + timedelta(minutes=LEASE_MINUTES))) < timedelta(
        minutes=5
    ), claim  # fmt: skip


def test_c02_a_claim_writes_its_claim_and_its_ledger_row_and_no_other_zone(claims_world):
    view = claims_world["c_first"]
    assert _changed(view) <= {"claims", "idempotency"}, _changed(view)
    assert len(_live(view["after"]["claims"], "T1")) == 1, view["after"]["claims"]
    assert any(row[0] == "usr_ann" and row[2] == "k-1" for row in view["after"]["idempotency"])


def test_c03_a_replay_of_the_same_key_on_the_same_task_is_the_same_claim_and_writes_nothing(
    claims_world,
):
    first, replay = _ok(claims_world["c_first"]), _ok(claims_world["c_replay"])
    assert replay["id"] == first["id"], (first, replay)
    assert _changed(claims_world["c_replay"]) == set(), _changed(claims_world["c_replay"])


@pytest.mark.parametrize("name", ["c_other_task", "c_other_run"])
def test_c04_a_key_replayed_on_another_task_or_run_is_409_idempotency_mismatch(claims_world, name):
    _problem(claims_world[name], 409, "idempotency_mismatch")
    assert _changed(claims_world[name]) == set(), _changed(claims_world[name])


@pytest.mark.parametrize("name", ["c_live", "c_evidence", "c_verified", "c_rejected"])
def test_c05_a_task_with_a_live_claim_posted_evidence_or_a_verdict_is_409_task_locked(
    claims_world, name
):  # fmt: skip
    _problem(claims_world[name], 409, "task_locked")
    assert _changed(claims_world[name]) == set(), _changed(claims_world[name])


def test_c06_an_expired_unreleased_claim_is_released_and_the_next_claim_takes_its_fence(
    claims_world,
):
    view = claims_world["c_expired"]
    claim = _ok(view)
    assert claim["fencing_value"] == 3, claim  # one more than the task's highest, 2
    assert claim["claimer"] == "usr_ann" and claim["released_at"] is None, claim
    released = [row for row in view["after"]["claims"] if row[0] == "clm_2b"]
    assert released and released[0][4] is not None, view["after"]["claims"]


def test_c07_a_claim_with_no_idempotency_key_is_refused_and_writes_nothing(claims_world):
    view = claims_world["c_nokey"]
    assert 400 <= view["status"] < 500 and view["content_type"].startswith(PROBLEM), view
    assert _changed(view) == set(), _changed(view)


def test_c08_a_claim_on_a_run_of_a_project_outside_the_token_is_404_and_writes_nothing(
    claims_world,
):
    _problem(claims_world["c_plain"], 404, "not_found")
    assert _changed(claims_world["c_plain"]) == set(), _changed(claims_world["c_plain"])


@pytest.mark.parametrize("name", ["c_anon", "c_expired_token"])
def test_c09_a_claim_with_no_valid_gateway_token_is_401_and_writes_nothing(claims_world, name):
    _problem(claims_world[name], 401, "unauthenticated")
    assert _changed(claims_world[name]) == set(), _changed(claims_world[name])


def test_c10_an_agent_session_may_not_claim_a_task_as_a_person_and_writes_nothing(claims_world):
    _problem(claims_world["c_agent"], 403, "not_a_person")
    assert _changed(claims_world["c_agent"]) == set(), _changed(claims_world["c_agent"])


# --- eight concurrent claims of one task -------------------------------------------------------


def test_r01_eight_concurrent_claims_of_one_task_give_exactly_one_201(race_world):
    statuses = [answer.get("status") for answer in race_world["race"]]
    assert statuses.count(201) == 1, statuses
    assert statuses.count(409) == 7, statuses


def test_r02_the_losers_of_the_race_are_409_task_locked_and_one_live_claim_stands(race_world):
    losers = [a for a in race_world["race"] if a.get("status") != 201]
    assert all('"task_locked"' in a.get("text", "") for a in losers), losers
    live = _live(race_world["race_store"]["claims"], "T9")
    assert len(live) == 1, race_world["race_store"]["claims"]
