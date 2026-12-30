"""027 T409: principals and the audit log (FR-ID-070, FR-ID-072; AS-ID-20/21). The contract is
.workspace/tmp/be4/t409/contract.md.

Three kinds of row, each against real Postgres:

- the listing, over real HTTP through Django's test client (audit_log_probes.world_reads): who may
  read what, the filters, the order and the paging, the entry's shape, and the refusals;
- the one writer, record(), and the rules that keep the log append-only (writer_cases): what it
  stores, what it refuses, how it meets a transaction, and the bootstrap's write through it;
- the company-wide scope and the session auth's kind (writer_cases, the same store).

Every row is RED until the audit service, its API and the identity principals exist. The shapes the
contract leaves open are assumptions, marked where they are used: the error a record() refuses
with (ValueError for a bad channel or an agent without its role or on-behalf-of), and the error a
scoped write is refused with (OutOfScope or UnscopedQuery, the scoping's own).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import psycopg
import pytest
import yaml
from audit_kit import child, connect, control_database

REPO = Path(__file__).resolve().parents[3]
PENDING = REPO / "tests" / "conformance" / "pending_operations.yaml"
sys.path.insert(0, str(REPO / "tests" / "conformance"))  # emit_kit lives with the conformance tests
from emit_kit import emitted  # noqa: E402 - the path above is the conformance kit's own

PROBLEM = "application/problem+json"
BILLING = "prj_billing_01"
MOBILE = "prj_mobile_01"
CONTRACT_CHANNELS = ["browser", "token", "chat_confirm", "notification", "automation", "gateway"]
APPEND_ONLY_REFUSALS = {"OutOfScope", "UnscopedQuery"}


# --- fixtures: one store per module, each run once ----------------------------------------------


@pytest.fixture(scope="module")
def world():
    with control_database() as info:
        result = child("world_reads", {"KROKER_CONTROL_DSN": info["dsn"]})
        assert "crash" not in result, result["crash"]
        yield result


@pytest.fixture(scope="module")
def writes_run():
    with control_database() as info:
        result = child("writer_cases", {"KROKER_CONTROL_DSN": info["dsn"]})
        assert "crash" not in result, result["crash"]
        yield info, result


@pytest.fixture(scope="module")
def writes(writes_run):
    return writes_run[1]


# --- helpers ------------------------------------------------------------------------------------


def _body(view: dict) -> dict:
    return json.loads(view["text"])


def _problem(view: dict, status: int, code: str) -> None:
    assert view["status"] == status, view
    assert view["content_type"].startswith(PROBLEM), view
    assert _body(view).get("code") == code, view


def _items(view: dict) -> list[dict]:
    assert view["status"] == 200, view
    return _body(view)["items"]


def _ids(view: dict) -> list[int]:
    return [item["id"] for item in _items(view)]


def _by_id(view: dict) -> dict[int, dict]:
    return {item["id"]: item for item in _items(view)}


def _value(result: dict, key: str):
    """A data result of the writer probe: the value, or the error that stopped reading it."""
    value = result.get(key, {"raised": "KeyError", "message": f"{key} was never recorded"})
    assert not (isinstance(value, dict) and "raised" in value), (key, value)
    return value


def _pick(world: dict, *labels: str) -> set[int]:
    return {world["ids"][label] for label in labels}


ALL = ("bootstrap", "olga_pat_revoke", "research_session", "olga_decider", "dev_chat",
       "tess_start", "kroker_proposal", "company_note", "gateway_session")  # fmt: skip
BILLING_ROWS = ("research_session", "olga_decider", "dev_chat")
MOBILE_ROWS = ("tess_start", "kroker_proposal", "gateway_session")
NO_PROJECT_ROWS = ("bootstrap", "olga_pat_revoke", "company_note")


def _item(world: dict, label: str) -> dict:
    return _by_id(world["owner"])[world["ids"][label]]


# --- the listing: who may read it ----------------------------------------------------------------


@pytest.mark.docker
def test_l01_an_anonymous_read_is_401_unauthenticated(world):
    _problem(world["anon"], 401, "unauthenticated")


@pytest.mark.docker
def test_l02_authentication_comes_before_the_query_so_a_bad_query_is_still_401(world):
    _problem(world["anon_bad_query"], 401, "unauthenticated")


@pytest.mark.docker
def test_l03_a_bearer_token_alone_is_401_until_the_pat_row_lands(world):
    _problem(world["bearer"], 401, "unauthenticated")


@pytest.mark.docker
def test_l04_an_unknown_session_cookie_is_401(world):
    _problem(world["unknown_session"], 401, "unauthenticated")


@pytest.mark.docker
def test_l05_a_revoked_session_is_401(world):
    _problem(world["revoked"], 401, "unauthenticated")


@pytest.mark.docker
def test_l06_an_expired_session_is_401(world):
    _problem(world["expired"], 401, "unauthenticated")


@pytest.mark.docker
def test_v01_the_company_owner_sees_every_entry_including_those_with_no_project(world):
    assert set(_ids(world["owner"])) == _pick(world, *ALL)
    assert set(_ids(world["owner"])) >= _pick(world, *NO_PROJECT_ROWS)


@pytest.mark.docker
def test_v02_the_owner_reads_a_project_they_hold_no_membership_in(world):
    # the company Owner holds no project row, and still reads Mobile's entries
    assert set(_ids(world["owner_mobile"])) == _pick(world, *MOBILE_ROWS)


@pytest.mark.docker
def test_v03_a_project_owner_sees_only_their_projects_entries(world):
    assert set(_ids(world["olga"])) == _pick(world, *BILLING_ROWS)


@pytest.mark.docker
def test_v04_a_project_owner_never_sees_a_row_with_no_project(world):
    seen = set(_ids(world["olga"]))
    assert not seen & _pick(world, *NO_PROJECT_ROWS)


@pytest.mark.docker
def test_v05_a_project_owner_asking_for_their_own_project_gets_it(world):
    assert set(_ids(world["owner_billing"])) == _pick(world, *BILLING_ROWS)


@pytest.mark.docker
def test_v06_a_project_owner_asking_for_another_project_is_403_scope_missing(world):
    _problem(world["olga_mobile"], 403, "scope_missing")


@pytest.mark.docker
def test_v07_a_tech_lead_sees_their_projects_entries_only(world):
    assert set(_ids(world["tess"])) == _pick(world, *MOBILE_ROWS)


@pytest.mark.docker
def test_v08_a_second_tech_lead_sees_billing(world):
    assert set(_ids(world["lee"])) == _pick(world, *BILLING_ROWS)


@pytest.mark.docker
def test_v09_a_tech_lead_asking_for_another_project_is_403(world):
    _problem(world["tess_billing"], 403, "scope_missing")


@pytest.mark.docker
def test_v10_a_developer_is_403_scope_missing(world):
    _problem(world["dev"], 403, "scope_missing")


@pytest.mark.docker
def test_v11_a_developer_asking_for_their_own_project_is_still_403(world):
    _problem(world["dev_billing"], 403, "scope_missing")


@pytest.mark.docker
def test_v12_a_product_owner_is_403(world):
    _problem(world["po"], 403, "scope_missing")


@pytest.mark.docker
def test_v13_a_viewer_is_403(world):
    _problem(world["viewer"], 403, "scope_missing")


@pytest.mark.docker
def test_v14_a_person_with_no_membership_is_403(world):
    _problem(world["nobody"], 403, "scope_missing")


@pytest.mark.docker
def test_v15_a_person_with_two_roles_sees_only_the_project_they_own(world):
    assert set(_ids(world["multi"])) == _pick(world, *BILLING_ROWS)
    _problem(world["multi_mobile"], 403, "scope_missing")


@pytest.mark.docker
def test_v17_a_project_with_no_entries_is_an_empty_page(world):
    body = _body(world["owner_empty"])
    assert world["owner_empty"]["status"] == 200, world["owner_empty"]
    assert body == {"items": [], "next_cursor": None}


@pytest.mark.docker
def test_v18_a_role_change_applies_on_the_next_request(world):
    assert world["demoted"]["status"] == 403, world["demoted"]
    assert _body(world["demoted"])["code"] == "scope_missing"
    assert set(_ids(world["restored"])) == _pick(world, *ALL)


@pytest.mark.docker
def test_r01_a_get_needs_no_csrf_header(world):
    assert world["owner"]["status"] == 200, world["owner"]


@pytest.mark.docker
def test_r02_the_listing_has_no_write_operation_and_a_post_writes_nothing(world):
    assert world["post_list"]["status"] in (404, 405), world["post_list"]
    before, after = (outcome.get("returned") for outcome in world["rows_around_post"])
    assert before is not None and before == after, world["rows_around_post"]


# --- the listing: a bad query is 422, from a signed-in caller ------------------------------------


@pytest.mark.docker
def test_q01_a_project_without_the_prj_prefix_is_422(world):
    _problem(world["owner_bad_project"], 422, "validation_failed")


@pytest.mark.docker
def test_q02_a_developer_with_a_bad_project_is_422_not_403(world):
    _problem(world["dev_bad_project"], 422, "validation_failed")


@pytest.mark.docker
def test_q03_a_bad_from_is_422(world):
    _problem(world["owner_bad_from"], 422, "validation_failed")


@pytest.mark.docker
def test_q04_a_bad_to_is_422(world):
    _problem(world["owner_bad_to"], 422, "validation_failed")


@pytest.mark.docker
def test_q05_a_limit_below_one_is_422(world):
    _problem(world["owner_limit_zero"], 422, "validation_failed")


@pytest.mark.docker
def test_q06_a_non_integer_limit_is_422(world):
    _problem(world["owner_limit_text"], 422, "validation_failed")


@pytest.mark.docker
def test_q07_a_cursor_this_list_did_not_give_is_422(world):
    _problem(world["owner_foreign_cursor"], 422, "validation_failed")


# --- the listing: the filters --------------------------------------------------------------------


@pytest.mark.docker
def test_f01_a_principal_filter_gives_that_persons_entries(world):
    assert set(_ids(world["owner_principal_olga"])) == _pick(
        world, "olga_pat_revoke", "olga_decider"
    )


@pytest.mark.docker
def test_f02_a_principal_filter_takes_an_agent_session_id(world):
    assert set(_ids(world["owner_principal_session"])) == _pick(world, "research_session")


@pytest.mark.docker
def test_f03_an_action_is_an_exact_match(world):
    assert set(_ids(world["owner_action_exact"])) == _pick(world, "olga_decider")


@pytest.mark.docker
def test_f04_a_partial_action_matches_nothing(world):
    assert _ids(world["owner_action_partial"]) == []


@pytest.mark.docker
def test_f05_from_is_inclusive(world):
    # the 04:12 entries are at the bound; the 04:05 one is before it
    assert set(_ids(world["owner_from_exact"])) == _pick(
        world, "olga_decider", "dev_chat", "tess_start", "kroker_proposal", "company_note",
        "gateway_session",
    )  # fmt: skip


@pytest.mark.docker
def test_f06_to_is_exclusive(world):
    assert set(_ids(world["owner_to_exact"])) == _pick(
        world, "bootstrap", "olga_pat_revoke", "research_session"
    )


@pytest.mark.docker
def test_f07_from_and_to_make_a_half_open_window(world):
    assert set(_ids(world["owner_window"])) == _pick(
        world, "research_session", "olga_decider", "dev_chat", "tess_start"
    )


@pytest.mark.docker
def test_f08_an_offset_time_and_a_zulu_time_mean_the_same_instant(world):
    assert set(_ids(world["owner_offset"])) == set(_ids(world["owner_from_exact"]))


@pytest.mark.docker
def test_f09_filters_combine_with_and(world):
    assert set(_ids(world["owner_combined"])) == _pick(world, "olga_decider")
    assert _ids(world["owner_combined_none"]) == []


# --- the listing: order and paging ---------------------------------------------------------------


@pytest.mark.docker
def test_p01_the_list_is_newest_first_by_time_then_id(world):
    keys = [(datetime.fromisoformat(item["at"]), item["id"]) for item in _items(world["owner"])]
    assert keys == sorted(keys, reverse=True), keys


@pytest.mark.docker
def test_p02_entries_at_the_same_time_are_newest_id_first(world):
    ids = _ids(world["owner"])
    later, earlier = world["ids"]["dev_chat"], world["ids"]["olga_decider"]
    assert later > earlier  # the fixture wrote dev_chat after olga_decider
    assert ids.index(later) < ids.index(earlier), ids


@pytest.mark.docker
def test_p03_walking_the_pages_yields_every_entry_once_in_the_same_order(world):
    walked = [item["id"] for page in world["pages_limit2"] for item in _items(page)]
    assert walked == _ids(world["owner"]), walked
    assert len(walked) == len(set(walked))


@pytest.mark.docker
def test_p04_every_page_but_the_last_has_a_cursor_and_the_last_is_null(world):
    pages = world["pages_limit2"]
    assert len(pages) == 5, [len(_items(page)) for page in pages]  # nine entries, two a page
    cursors = [_body(page)["next_cursor"] for page in pages]
    assert all(cursor is not None for cursor in cursors[:-1]), cursors
    assert cursors[-1] is None


@pytest.mark.docker
def test_p05_a_larger_page_walks_to_the_same_list(world):
    walked = [item["id"] for page in world["pages_limit4"] for item in _items(page)]
    assert walked == _ids(world["owner"])
    assert len(world["pages_limit4"]) == 3


# --- the listing: an entry's shape ---------------------------------------------------------------


@pytest.mark.docker
def test_s01_each_entry_carries_the_contract_fields_and_an_integer_id(world):
    for item in _items(world["owner"]):
        assert isinstance(item["id"], int), item
        for field in ("principal", "channel", "action", "object", "at"):
            assert field in item, (field, item)
        assert "project" in item and "policy_diff" in item, item


@pytest.mark.docker
def test_s02_a_person_takes_their_display_name_from_the_person_table(world):
    assert _item(world, "olga_decider")["principal"] == {
        "id": "usr_olga", "kind": "person", "display_name": "Olga",
    }  # fmt: skip


@pytest.mark.docker
def test_s03_kroker_is_the_kroker_principal_with_its_own_name(world):
    assert _item(world, "kroker_proposal")["principal"] == {
        "id": "kroker", "kind": "kroker", "display_name": "Kroker",
    }  # fmt: skip


@pytest.mark.docker
def test_s04_an_agent_session_names_its_role_and_the_person_it_acts_for(world):
    principal = _item(world, "research_session")["principal"]
    assert principal["kind"] == "agent_session", principal
    assert principal["agent_session"] == {
        "role": "researcher", "on_behalf_of": {"type": "person", "id": "usr_olga"},
    }  # fmt: skip


@pytest.mark.docker
def test_s05_an_agent_acting_for_a_project_says_so_by_its_prefix(world):
    principal = _item(world, "gateway_session")["principal"]
    assert principal["agent_session"]["on_behalf_of"] == {"type": "project", "id": MOBILE}


@pytest.mark.docker
def test_s06_a_project_is_a_ref_with_its_colour_when_it_has_one(world):
    assert _item(world, "olga_decider")["project"] == {
        "id": BILLING, "name": "Billing", "colour": "#4C6FFF",
    }  # fmt: skip


@pytest.mark.docker
def test_s07_a_project_without_a_colour_has_no_colour_key(world):
    project = _item(world, "tess_start")["project"]
    assert project == {"id": MOBILE, "name": "Mobile"}, project


@pytest.mark.docker
def test_s08_a_row_with_no_project_has_project_null(world):
    item = _item(world, "olga_pat_revoke")
    assert "project" in item and item["project"] is None, item


@pytest.mark.docker
def test_s09_policy_diff_is_before_and_after_for_a_policy_change_and_null_otherwise(world):
    assert _item(world, "olga_decider")["policy_diff"] == {
        "before": {"gate.plan": "tech_lead"}, "after": {"gate.plan": "product_owner"},
    }  # fmt: skip
    assert _item(world, "tess_start")["policy_diff"] is None


@pytest.mark.docker
def test_s10_no_optional_field_is_null_where_the_contract_has_none(world):
    for item in _items(world["owner"]):
        principal = item["principal"]
        assert all(value is not None for value in principal.values()), principal
        if item["project"] is not None:
            assert all(value is not None for value in item["project"].values())


@pytest.mark.docker
def test_s11_at_is_a_timestamp_with_a_timezone(world):
    for item in _items(world["owner"]):
        assert datetime.fromisoformat(item["at"]).tzinfo is not None, item["at"]


@pytest.mark.docker
def test_s12_the_envelope_is_items_and_next_cursor(world):
    body = _body(world["owner"])
    assert set(body) == {"items", "next_cursor"}, body


# --- the one writer: record() --------------------------------------------------------------------


@pytest.mark.docker
def test_w01_record_returns_the_entry_id_and_stores_the_entry(writes):
    returned = writes["w_person"].get("returned")
    assert isinstance(returned, int), writes["w_person"]
    row = _value(writes, "rows")["w_person"]
    assert row == {
        "principal": "usr_w1", "principal_kind": "person", "agent_role": None,
        "on_behalf_of": None, "channel": "browser", "action": "member.role.change",
        "object": "mbr_1", "project": None, "policy_diff": None, "at": row["at"],
    }, row  # fmt: skip
    assert row["at"] is not None


@pytest.mark.docker
def test_w02_the_kroker_principal_is_stored_as_kroker(writes):
    row = _value(writes, "rows")["w_kroker"]
    assert (row["principal"], row["principal_kind"]) == ("kroker", "kroker"), row
    assert row["channel"] == "automation"


@pytest.mark.docker
def test_w03_a_policy_diff_is_stored_and_read_back(writes):
    assert _value(writes, "rows")["w_policy"]["policy_diff"] == {
        "before": {"gate.plan": "tech_lead"}, "after": {"gate.plan": "product_owner"},
    }  # fmt: skip


@pytest.mark.docker
def test_w04_a_project_is_stored_on_the_row(writes):
    assert _value(writes, "rows")["w_kroker"]["project"] == MOBILE
    assert _value(writes, "rows")["w_policy"]["project"] == BILLING


@pytest.mark.docker
def test_w05_an_agent_session_stores_its_role_and_who_it_acts_for(writes):
    row = _value(writes, "rows")["w_agent"]
    assert (row["principal"], row["principal_kind"]) == ("ses_w1", "agent_session"), row
    assert (row["agent_role"], row["on_behalf_of"]) == ("researcher", "usr_olga"), row


@pytest.mark.docker
def test_w06_an_agent_session_without_its_role_is_a_value_error_and_writes_nothing(writes):
    outcome = writes["w_agent_no_role"]  # assumption: ValueError
    assert outcome.get("raised") == "ValueError", outcome
    assert outcome["written"] == 0


@pytest.mark.docker
def test_w07_an_agent_session_without_on_behalf_of_is_a_value_error_and_writes_nothing(writes):
    outcome = writes["w_agent_no_behalf"]  # assumption: ValueError
    assert outcome.get("raised") == "ValueError", outcome
    assert outcome["written"] == 0


@pytest.mark.docker
def test_w08_a_channel_outside_the_contract_is_refused_and_writes_nothing(writes):
    outcome = writes["w_bad_channel"]  # assumption: ValueError
    assert outcome.get("raised") == "ValueError", outcome
    assert outcome["written"] == 0


@pytest.mark.docker
@pytest.mark.parametrize("channel", CONTRACT_CHANNELS)
def test_w09_each_channel_of_the_contract_is_accepted_and_stored(writes, channel):
    outcome = _value(writes, "w_channels")[channel]
    assert isinstance(outcome.get("returned"), int), outcome
    assert outcome["stored"] == channel, outcome


@pytest.mark.docker
def test_w10_record_outside_a_transaction_is_a_runtime_error_and_writes_nothing(writes):
    outcome = writes["w_outside_transaction"]
    assert outcome.get("raised") == "RuntimeError", outcome
    assert outcome["written"] == 0


@pytest.mark.docker
def test_w11_a_rolled_back_transaction_takes_its_entry_with_it(writes):
    rollback = _value(writes, "w_rollback")
    assert isinstance(rollback.get("id"), int), rollback  # the entry was made, then rolled back
    assert rollback["written"] == 0, rollback
    assert rollback["row"] is None


@pytest.mark.docker
def test_w12_a_committed_transaction_keeps_its_entry(writes):
    assert isinstance(writes["w_commit"].get("returned"), int), writes["w_commit"]
    assert writes["w_commit"]["written"] == 1, writes["w_commit"]


# --- the bootstrap writes through record ---------------------------------------------------------


@pytest.mark.docker
def test_w13_bootstrap_owner_writes_its_entry_through_record(writes):
    assert "returned" in writes["bootstrap"], writes["bootstrap"]
    spy = writes.get("bootstrap_spy", {"calls": None})
    assert spy["calls"] == 1, spy
    assert spy["action"] == "company.bootstrap_owner", spy


@pytest.mark.docker
def test_w14_the_bootstrap_entry_is_the_persons_browser_entry_with_no_project(writes):
    row = _value(writes, "bootstrap_row")
    assert row is not None, "no company.bootstrap_owner entry"
    assert (row["principal"], row["principal_kind"]) == ("usr_boot", "person"), row
    assert (row["channel"], row["object"], row["project"]) == ("browser", "company", None), row


# --- append-only ---------------------------------------------------------------------------------


@pytest.mark.docker
def test_a01_a_scoped_update_is_refused_and_leaves_the_row(writes):
    assert writes["a_update"].get("raised") in APPEND_ONLY_REFUSALS, writes["a_update"]
    assert _value(writes, "a_row_after") == _value(writes, "a_row_before")


@pytest.mark.docker
def test_a02_a_scoped_delete_is_refused_and_leaves_the_row(writes):
    assert writes["a_delete"].get("raised") in APPEND_ONLY_REFUSALS, writes["a_delete"]
    assert _value(writes, "a_row_after") is not None


@pytest.mark.docker
def test_a03_a_scoped_bulk_update_is_refused(writes):
    assert writes["a_bulk_update"].get("raised") in APPEND_ONLY_REFUSALS, writes["a_bulk_update"]


@pytest.mark.docker
def test_a04_saving_an_entry_instance_is_refused(writes):
    assert writes["a_instance_save"].get("raised") in APPEND_ONLY_REFUSALS, writes[
        "a_instance_save"
    ]  # fmt: skip


@pytest.mark.docker
def test_a05_the_database_refuses_update_and_delete_to_the_control_role(writes_run):
    info, _ = writes_run
    refused = []
    with connect(info, autocommit=True) as conn:
        # the row is the superuser's, so the rule under test is the grant alone
        entry = conn.execute(
            "INSERT INTO audit_entry (company_id, principal, principal_kind, channel, action,"
            " object, at) VALUES ('company', 'kroker', 'kroker', 'automation', 'db.seed', 'o',"
            " now()) RETURNING id"
        ).fetchone()[0]
        for sql in (
            "UPDATE audit_entry SET action = 'tampered' WHERE id = %s",
            "DELETE FROM audit_entry WHERE id = %s",
        ):
            conn.execute("SET ROLE kroker_control")
            try:
                conn.execute(sql, [entry])
            except psycopg.errors.InsufficientPrivilege:
                refused.append(sql.split()[0])
            finally:
                conn.execute("RESET ROLE")
    assert refused == ["UPDATE", "DELETE"], refused


@pytest.mark.docker
def test_a06_the_control_role_may_still_insert_and_read_the_log(writes_run):
    info, _ = writes_run
    with connect(info, autocommit=True) as conn:
        conn.execute("SET ROLE kroker_control")
        try:
            conn.execute(
                "INSERT INTO audit_entry (company_id, principal, principal_kind, channel, action,"
                " object, at) VALUES ('company', 'kroker', 'kroker', 'automation', 'db.insert',"
                " 'o', now())"
            )
            count = conn.execute("SELECT count(*) FROM audit_entry").fetchone()[0]
        finally:
            conn.execute("RESET ROLE")
    assert count >= 1


# --- the company-wide scope and the session auth -------------------------------------------------


@pytest.mark.docker
def test_x01_the_company_wide_scope_reads_every_project_and_the_rows_with_none(writes):
    wide = set(_value(writes, "scope_company_wide"))
    assert set(writes["scope_writer_ids"].values()) <= wide, (
        writes["scope_writer_ids"],
        wide,
    )


@pytest.mark.docker
def test_x02_a_scope_without_it_never_reads_a_row_with_no_project(writes):
    assert writes["w_person"]["returned"] not in _value(writes, "scope_default")


@pytest.mark.docker
def test_x03_a_scope_reads_its_own_projects_and_no_other(writes):
    billing = set(_value(writes, "scope_billing"))
    assert writes["w_policy"]["returned"] in billing
    assert writes["w_agent"]["returned"] in billing
    assert writes["w_kroker"]["returned"] not in billing  # Mobile
    assert writes["w_person"]["returned"] not in billing  # no project


@pytest.mark.docker
def test_x04_the_company_wide_scope_never_reads_another_company(writes):
    assert writes["other_row_id"] not in _value(writes, "scope_company_wide")


@pytest.mark.docker
def test_k01_the_session_auth_is_a_dmr_sync_auth(writes):
    assert writes["session_auth"] == {"returned": True}, writes["session_auth"]


# --- the contract's own files --------------------------------------------------------------------


def test_c01_audit_list_entries_is_off_the_pending_list():
    by_plane = yaml.safe_load(PENDING.read_text(encoding="utf-8"))
    pending = {operation for operations in by_plane.values() for operation in operations}
    assert "audit_listEntries" not in pending


def test_c02_the_emitted_control_plane_carries_get_audit():
    paths = emitted("control-plane")["paths"]
    assert paths.get("/api/v1/audit", {}).get("get", {}).get("operationId") == "audit_listEntries"
