"""027 T413 chaos: adversarial rows for "Who decides" (GET and PUT /api/v1/projects/{p}/deciders).

The contract is .workspace/tmp/be4/t413/contract.md and api/control-plane/paths/projects.yaml. The
rows run in a child interpreter (deciders_chaos_probes) against a migrated control store, through
Django's test client. The race rows use real threads, each on its own database connection.

Each row first checks its precondition: the route answers 200 where the row reads it, so a missing
route fails the row instead of passing a 404 or an empty comparison.

Assumptions, pinned where they are used: a PUT that changes nothing is 200 and may or may not write
an audit row (the contract leaves it open), so audit rows with an empty diff are not compared; a
body the server cannot use is a 4xx (400, 413, 415 or 422), never a 5xx; a cross-site text/plain
PUT without the CSRF token is refused as csrf_rejected.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from projects_kit import control_database

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SRC = REPO / "src"
KIT = HERE.parent
IDENTITY = KIT / "identity"
BILLING, SEARCH, PLAIN = "prj_billing_01", "prj_search_01", "prj_plain_01"
ENV_BLOCK = ("DJANGO_", "KROKER_", "PYTHONPATH")
DEFAULTS = {
    "clarify": "product_owner",
    "design.review": "designer",
    "budget": "owner",
    "lab.finalists": "owner",
    "brain.revert_protected": "owner",
}
KINDS = [
    "clarify", "triage.hold", "gate.architecture", "gate.plan", "gate.task", "tool.escalation",
    "design.review", "gate.merge", "gate.deploy", "budget", "factory.measured", "lab.finalists",
    "swarm.checks_undecided", "agent.risky_action", "brain.revert_protected",
]  # fmt: skip
HOSTILE = [
    "invalid_json", "json_array", "json_string", "null_mapping", "role_nul", "role_number",
    "kind_nul", "mappings_object", "mappings_huge", "deep", "two_megabytes",
]  # fmt: skip

pytestmark = pytest.mark.docker


def _child(probe: str, env: dict[str, str]) -> dict[str, Any]:
    """Run `deciders_chaos_world` in an interpreter of its own; its last JSON line."""
    command = (
        f"import deciders_chaos_probes as probes; probes._setup(); probes.{probe}(); probes._emit()"
    )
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


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        env = {"KROKER_CONTROL_DSN": info["dsn"], "KROKER_COMPANY_ID": "company"}
        result = _child("deciders_chaos_world", env)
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


def _need(view: dict, status: int = 200) -> None:
    """A row's precondition: the route answered as the row needs it to answer."""
    assert view["status"] == status, ("precondition: the route did not answer", view["status"],
                                      view["text"][:200])  # fmt: skip


def _live(world: dict) -> None:
    """The deciders route exists and answers a member's read with a table."""
    _need(world["table_before_refusals"])


def _table(view: dict) -> dict[str, str]:
    return {row["decision_kind"]: row["role"] for row in _body(view)["mappings"]}


def _delta(before: dict[str, str], after: dict[str, str]) -> dict[str, Any]:
    changed = [kind for kind in KINDS if before[kind] != after[kind]]
    return {
        "before": {kind: before[kind] for kind in changed},
        "after": {kind: after[kind] for kind in changed},
    }


def _diffs(rows: list[dict]) -> list[dict]:
    """The policy diffs of the audit rows that record a change (an empty one is not compared)."""
    kept = []
    for row in rows:
        diff = row["policy_diff"]
        if diff and (diff.get("before") or diff.get("after")):
            kept.append(diff)
    return kept


# --- anonymous -----------------------------------------------------------------------------------


@pytest.mark.parametrize("step", ["anon_get", "anon_put"])
def test_a01_an_anonymous_caller_is_401_before_anything_else(world, step):
    _problem(world[step], 401, "unauthenticated")


# --- reads ---------------------------------------------------------------------------------------


def test_r01_a_project_with_no_stored_table_shows_the_catalogue_defaults(world):
    view = world["table_plain_owen"]
    _need(view)
    body = _body(view)
    assert set(body) == {"project_id", "mappings"}, body.keys()
    assert body["project_id"] == PLAIN
    assert [row["decision_kind"] for row in body["mappings"]] == KINDS, "every kind once, in order"
    assert all(set(row) == {"decision_kind", "role", "held"} for row in body["mappings"]), body[
        "mappings"
    ]  # the flag is on every mapping (CR-P3-10)
    assert _table(view) == {kind: DEFAULTS.get(kind, "tech_lead") for kind in KINDS}


def test_r02_a_read_carries_a_strong_etag(world):
    view = world["table_plain_owen"]
    _need(view)
    assert view["etag"] and not view["etag"].startswith("W/"), view["etag"]


@pytest.mark.parametrize("step", ["get_plain_bob", "get_search_bob", "get_billing_dan",
                                  "get_unknown"])  # fmt: skip
def test_r03_a_non_member_or_unknown_project_is_404_not_found(world, step):
    _live(world)
    _problem(world[step], 404, "not_found")


def test_r04_a_viewer_reads_the_table_of_their_project(world):
    _live(world)
    assert world["get_billing_vic"]["status"] == 200, world["get_billing_vic"]["status"]
    assert world["get_search_cara"]["status"] == 200, world["get_search_cara"]["status"]


@pytest.mark.parametrize("step", ["get_hostile_path", "get_nul_path", "hostile_path_put"])
def test_r05_a_hostile_project_id_is_404_never_a_server_error(world, step):
    _live(world)
    assert world[step]["status"] == 404, (step, world[step]["status"])


# --- refusals: the role, the project, the tag, the token -----------------------------------------


@pytest.mark.parametrize("step", ["bob_put", "pat_put", "dez_put", "vic_put", "ann_put_search",
                                  "cara_put_search"])  # fmt: skip
def test_b01_a_role_without_deciders_update_is_403_scope_missing(world, step):
    _live(world)
    _problem(world[step], 403, "scope_missing")


@pytest.mark.parametrize("step", ["cara_put_billing", "bob_put_search"])
def test_b02_a_non_member_is_404_not_found_not_403(world, step):
    _live(world)
    _problem(world[step], 404, "not_found")


def test_b03_no_refused_write_changes_the_table_or_writes_an_audit_row(world):
    _need(world["table_before_refusals"])
    _need(world["table_after_refusals"])
    assert _table(world["table_before_refusals"]) == _table(world["table_after_refusals"])
    before, after = world["audit_refusals"]
    assert before == after, (before, after)


def test_b04_a_write_without_csrf_or_with_a_missing_stale_or_weak_tag_is_refused(world):
    _live(world)
    _problem(world["ann_put_no_csrf"], 403, "csrf_rejected")
    for step in ("ann_put_no_tag", "ann_put_stale", "ann_put_weak"):
        _problem(world[step], 412, "stale_if_match")


def test_b05_a_cross_site_text_plain_put_without_the_csrf_token_is_refused(world):
    _live(world)
    _problem(world["cross_site_text_put"], 403, "csrf_rejected")


# --- 422s: named, and nothing written ------------------------------------------------------------


def test_v01_a_viewer_mapping_is_422_and_names_exactly_that_row(world):
    _live(world)
    view = world["v_viewer"]
    _problem(view, 422, "validation_failed")
    errors = _body(view)["errors"]
    assert [(e["decision_kind"], e["role"]) for e in errors] == [("clarify", "viewer")], errors
    assert all(isinstance(e.get("reason"), str) and e["reason"] for e in errors), errors


def test_v02_every_offending_row_is_named_and_none_is_written(world):
    _live(world)
    view = world["v_three"]
    _problem(view, 422, "validation_failed")
    named = {(e["decision_kind"], e["role"]) for e in _body(view)["errors"]}
    assert named == {
        ("clarify", "viewer"),
        ("factory.measured", "developer"),
        ("brain.revert_protected", "tech_lead"),
    }, named


@pytest.mark.parametrize(
    ("step", "kind"),
    [("v_factory_qa", "factory.measured"), ("v_brain_tech", "brain.revert_protected")],
)
def test_v03_an_extra_permission_is_checked_per_kind(world, step, kind):
    _live(world)
    view = world[step]
    _problem(view, 422, "validation_failed")
    assert kind in {e["decision_kind"] for e in _body(view)["errors"]}, view["text"][:300]


@pytest.mark.parametrize("step", ["v_missing_kind", "v_duplicate", "v_unknown_kind",
                                  "v_unknown_role", "v_empty", "v_extra_field"])  # fmt: skip
def test_v04_a_structurally_wrong_table_is_422_validation_failed(world, step):
    _live(world)
    _problem(world[step], 422, "validation_failed")


def test_v05_a_422_writes_nothing_not_even_part_of_the_table(world):
    _need(world["table_before_422"])
    _need(world["table_after_422"])
    assert _table(world["table_before_422"]) == _table(world["table_after_422"])
    before, after = world["audit_422"]
    assert before == after, (before, after)


# --- accepted writes: the stored table, applied at once, audited with the diff of what changed --


def test_u01_an_accepted_write_is_the_stored_table_at_once(world):
    _need(world["put_one"])
    _need(world["table_after_one"])
    assert _table(world["table_after_one"])["clarify"] == "tech_lead"
    assert _body(world["put_one"])["mappings"] == _body(world["table_after_one"])["mappings"]


def test_u02_each_audit_row_records_exactly_the_kinds_that_changed(world):
    steps = ["one", "two", "multi", "olga"]
    for step in steps:
        _need(world[f"put_{step}"])
    expected = [
        _delta(_table(world[f"table_before_{s}"]), _table(world[f"table_after_{s}"])) for s in steps
    ]
    assert _diffs(world["audit_after_steps"]) == expected


def test_u03_a_write_that_changes_nothing_leaves_the_table_as_it_was(world):
    _need(world["put_noop"])
    _need(world["table_before_noop"])
    assert _table(world["table_before_noop"]) == _table(world["table_after_noop"])


def test_u04_every_audit_row_names_the_person_and_the_browser_and_the_project(world):
    _need(world["put_one"])
    rows = [r for r in world["audit_after_steps"] if _diffs([r])]
    assert rows, "the accepted writes wrote no audit rows"
    for row in rows:
        assert row["principal"] in ("usr_ann", "usr_olga"), row
        assert row["channel"] == "browser", row
        assert row["project"] == BILLING, row


def test_u05_the_company_owner_holds_no_project_role_so_writes_and_audits_nothing(world):
    assert world["put_owen_plain"]["status"] == 403, world["put_owen_plain"]
    assert _table(world["table_after_owen_plain"]) == _table(world["table_before_owen_plain"])
    assert _diffs(world["audit_plain"]) == []


# --- the race ------------------------------------------------------------------------------------


def test_h01_two_writes_with_one_tag_exactly_one_lands_and_only_its_table_is_stored(world):
    _need(world["table_after_race"])
    statuses = [view.get("status") for view in world["race"]]
    assert sorted(statuses) == [200, 412], statuses
    winning = ["developer", "designer"][statuses.index(200)]
    assert _table(world["table_after_race"])["clarify"] == winning, statuses


def test_h02_the_race_writes_one_audit_row_for_the_one_change(world):
    _need(world["table_after_race"])
    before, after = _table(world["table_before_race"]), _table(world["table_after_race"])
    diffs = _diffs(world["audit_after_race"])
    assert diffs[len(_diffs(world["audit_after_steps"])) :] == [_delta(before, after)], diffs


def test_h03_the_tag_the_race_used_is_stale_after_it(world):
    _live(world)
    _problem(world["replay_pre_race_tag"], 412, "stale_if_match")


# --- hostile bodies ------------------------------------------------------------------------------


@pytest.mark.parametrize("name", HOSTILE)
def test_i01_a_hostile_body_is_refused_as_4xx_never_a_server_error(world, name):
    _live(world)
    status = world[f"hostile_{name}"]["status"]
    assert status in (400, 413, 415, 422), (name, status, world[f"hostile_{name}"]["text"][:200])


def test_i02_no_hostile_body_changes_the_table_or_writes_an_audit_row(world):
    _need(world["table_after_hostile"])
    _need(world["table_after_race"])
    assert _table(world["table_after_hostile"]) == _table(world["table_after_race"])
    assert len(world["audit_after_hostile"]) == len(world["audit_after_race"])


# --- the unheld kinds (FR-ID-023) ----------------------------------------------------------------


def test_j01_a_kind_whose_role_nobody_holds_is_reported_unheld(world):
    unheld = world["unheld_plain"]
    assert isinstance(unheld, list), unheld
    assert {"design.review", "gate.architecture"} <= set(unheld), unheld
    assert "lab.finalists" not in unheld, "the company Owner holds the owner role everywhere"


def test_j02_a_held_role_is_not_reported_unheld(world):
    unheld = world["unheld_billing"]
    assert isinstance(unheld, list), unheld
    assert not {"gate.architecture", "design.review", "lab.finalists"} & set(unheld), unheld
