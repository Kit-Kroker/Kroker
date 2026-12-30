"""027 T409 (be4): the audit log and its principals under hostile input, beyond test_audit_log.py.

Contract: .workspace/tmp/be4/t409/contract.md (FR-ID-070, FR-ID-072; AS-ID-20/21). The rows press
what the happy file does not: a filter that is a wildcard, a repeated parameter, or a cursor from
another project's listing; a role that changes between two pages of one walk; a ghost principal and
a rival company's entries; the one writer outside and inside transactions; the ORM and the database
refusing every write that would change or remove an entry; and the company-wide scope.

Three worlds run once each, in child interpreters (audit_log_chaos_probes.py), one company each on
one docker control store. Every row is RED until the audit service, its API and the principals
exist, and the scope gains company_wide. A missing module answers 404 or records a raised step, and
the row says so.

Assumptions the contract leaves open, marked where they are used:
- an invalid query value (project without prj_, a bad date, limit < 1, a malformed or foreign
  cursor) is 422 validation_failed for a signed-in caller (the T409 contract; the path file lists
  200, 401 and 403 only, which is a gap in the contract file, not in this test);
- record() refuses with RuntimeError outside a transaction and with ValueError for a bad agent;
- a scoped write is refused with OutOfScope or UnscopedQuery, the scoping's own errors.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent  # tests/kroker_server/audit
KIT = HERE.parent  # tests/kroker_server: control_db lives here
IDENTITY = KIT / "identity"  # sign_in_probes: the Django setup the probes share
REPO = HERE.parents[2]
SRC = REPO / "src"
sys.path.insert(0, str(KIT))

from control_db import control_database  # noqa: E402 - the path above is the kit's own

LIST = "/api/v1/audit"
PROBLEM = "application/problem+json"
COMPANY = {"listing": "company", "writer": "writer-co", "paging": "page-co"}
REFUSED_WRITE = {"OutOfScope", "UnscopedQuery"}
HOSTILE_PROJECT = [
    "hostile_project_nul",
    "hostile_project_wildcard",
    "hostile_project_bare_prefix",
    "hostile_project_lookalike",
    "hostile_project_long",
]
HOSTILE_QUERY = [
    "dup_limit",
    "from_year_9999",
    "from_year_0",
    "from_leap_second",
    "from_epoch",
    "from_array",
    "from_no_zone",
    "to_before_from",
    "limit_huge",
    "limit_negative_zero",
    "limit_exponent",
    "limit_nul",
    "limit_fraction",
    "cursor_garbage",
    "cursor_nul",
    "cursor_long",
    "action_underscore",
    "action_percent",
    "action_case",
    "action_nul",
    "principal_percent_owner",
    "principal_percent_dev",
    "dup_principal",
]  # fmt: skip


def _child(world: str, company: str, dsn: str) -> dict[str, Any]:
    """Run `audit_log_chaos_probes.<world>()` in its own interpreter; return the JSON it printed.

    The environment is the caller's without any KROKER_ or DJANGO_ variable, plus the world's
    company and the store. A child that fails returns {"crash": <its stderr tail>}, so the rows
    that read it fail with the reason rather than with a KeyError.
    """
    command = (
        "import audit_log_chaos_probes as probes; probes._setup(); "
        f"probes.{world}(); probes._emit()"
    )
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "KROKER_", "PYTHONPATH"))
    }
    environment["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HERE), str(IDENTITY), str(KIT)])
    environment["DJANGO_SETTINGS_MODULE"] = "kroker_server.settings.dev"
    environment["KROKER_CONTROL_DSN"] = dsn
    environment["KROKER_COMPANY_ID"] = company
    done = subprocess.run(
        [sys.executable, "-c", command],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
    return json.loads(lines[-1])


@pytest.fixture(scope="module")
def store():
    with control_database() as info:
        yield info


@pytest.fixture(scope="module")
def listing(store):
    result = _child("listing_world", COMPANY["listing"], store["dsn"])
    assert "crash" not in result, result["crash"]
    return result


@pytest.fixture(scope="module")
def writer(store):
    result = _child("writer_world", COMPANY["writer"], store["dsn"])
    assert "crash" not in result, result["crash"]
    return result


@pytest.fixture(scope="module")
def paging(store):
    result = _child("paging_world", COMPANY["paging"], store["dsn"])
    assert "crash" not in result, result["crash"]
    return result


# --- helpers -----------------------------------------------------------------------------------


def _view(run: dict[str, Any], key: str) -> dict[str, Any]:
    """A recorded response: its status, its body parsed, its text."""
    assert key in run, f"the probe recorded no {key!r}"
    view = run[key]
    assert "status" in view, f"{key}: no response was recorded: {view}"
    return view


def _items(view: dict[str, Any]) -> list[dict[str, Any]]:
    """The items of a 200 listing; anything else fails with the status it actually gave."""
    assert view["status"] == 200, (view["status"], view["text"][:300])
    body = view.get("json")
    assert isinstance(body, dict) and isinstance(body.get("items"), list), view["text"][:300]
    return body["items"]


def _ids(view: dict[str, Any]) -> list[int]:
    return [item["id"] for item in _items(view)]


def _items_text(view: dict[str, Any]) -> str:
    """The text of a 200 listing, so a leak check reads a body that is the listing's."""
    _items(view)
    return view["text"]


def _code(view: dict[str, Any]) -> str | None:
    try:
        body = json.loads(view["text"])
    except ValueError:
        return None
    return body.get("code") if isinstance(body, dict) else None


def _labels(run: dict[str, Any], ids: list[int]) -> list[str]:
    inverse = {value: label for label, value in run["ids"].items()}
    return [inverse.get(value, f"?{value}") for value in ids]


def _before(writer: dict[str, Any], key: str) -> dict[str, Any]:
    """The precondition of an append-only row: the entry it works on was written; its columns."""
    assert writer[f"{key}_before"] is not None, ("no entry to test against", key)
    return writer[f"{key}_before"]


def _expected_ids(run: dict[str, Any], labels: list[str]) -> list[int]:
    return sorted(run["ids"][label] for label in labels)


# --- anonymous: 401 whatever the caller sends, before anything is parsed -------------------------


@pytest.mark.docker
@pytest.mark.parametrize(
    "key",
    [
        "anon_plain",
        "anon_bad_params",
        "anon_bad_utf8",
        "anon_huge",
        "anon_session_as_bearer",
        "anon_session_in_query",
        "anon_empty_cookie",
    ],
)
def test_a01_an_anonymous_caller_is_401_whatever_it_sends(listing, key: str) -> None:
    """A session is a cookie: a bearer or a query holding a live session token is no session."""
    view = _view(listing, key)
    assert view["status"] == 401, (view["status"], view["text"][:200])
    assert _code(view) == "unauthenticated", view["text"][:200]
    assert view["content_type"].startswith(PROBLEM), view["content_type"]


@pytest.mark.docker
@pytest.mark.parametrize("key", ["anon_post", "anon_delete"])
def test_a02_an_anonymous_write_is_refused_and_never_served(listing, key: str) -> None:
    view = _view(listing, key)
    assert view["status"] in (401, 405), (view["status"], view["text"][:200])


# --- hostile values from a signed-in caller: never a 500, never another project's rows ----------


@pytest.mark.docker
@pytest.mark.parametrize("key", HOSTILE_PROJECT)
def test_h01_a_hostile_project_is_refused_and_never_lists_another_project(listing, key: str):
    view = _view(listing, key)
    assert view["status"] in (403, 422), (view["status"], view["text"][:200])
    body = view.get("json") or {}
    assert not body.get("items"), view["text"][:200]


@pytest.mark.docker
@pytest.mark.parametrize("key", HOSTILE_QUERY)
def test_h02_a_hostile_query_value_is_never_a_500(listing, key: str) -> None:
    view = _view(listing, key)
    assert view["status"] != 500, view["text"][:200]
    assert view["status"] in (200, 422, 403), (view["status"], view["text"][:200])


@pytest.mark.docker
@pytest.mark.parametrize("key", ["principal_percent_dev", "dup_principal"])
def test_h03_a_billing_leads_principal_wildcard_or_repeat_never_reaches_another_project(
    listing, key: str
) -> None:
    """A Billing tech lead asks for every principal (or two): only Billing rows may answer."""
    view = _view(listing, key)
    assert view["status"] in (200, 422), (view["status"], view["text"][:200])
    if view["status"] == 200:
        assert set(_labels(listing, _ids(view))) <= set(listing["expected"]["billing"]), (
            key,
            _labels(listing, _ids(view)),
        )


@pytest.mark.docker
def test_h04_a_repeated_project_parameter_never_widens_a_billing_leads_listing(listing) -> None:
    """Two project values: the scope reads one of them, the filter must not read the other."""
    for key in ("dup_project_billing_then_mobile", "dup_project_mobile_then_billing"):
        view = _view(listing, key)
        assert view["status"] in (200, 403, 422), (key, view["status"], view["text"][:200])
        mobile = set(listing["expected"]["mobile"])
        leaked = mobile & set(_labels(listing, _ids(view)) if view["status"] == 200 else [])
        assert not leaked, (key, sorted(leaked))


@pytest.mark.docker
def test_h05_a_billing_leads_listing_is_still_only_the_billing_rows(listing) -> None:
    """The control: the wildcard rows above are refusals, not an empty listing that hides a leak."""
    view = _view(listing, "lee_full")
    assert view["status"] == 200, view["text"][:200]
    assert sorted(_ids(view)) == _expected_ids(listing, listing["expected"]["billing"])


@pytest.mark.docker
def test_h06_a_cursor_from_another_projects_listing_reveals_no_other_row(listing) -> None:
    view = _view(listing, "lee_uses_mobile_cursor")
    assert view["status"] in (200, 422, 403), (view["status"], view["text"][:200])
    if view["status"] == 200:
        assert set(_labels(listing, _ids(view))) <= set(listing["expected"]["billing"])


# --- who sees what -----------------------------------------------------------------------------


@pytest.mark.docker
def test_v01_the_company_owner_sees_every_entry_and_no_rival_company_entry(listing) -> None:
    view = _view(listing, "owner_full")
    assert view["status"] == 200, (view["status"], view["text"][:200])
    assert sorted(_ids(view)) == _expected_ids(listing, listing["expected"]["owner"])
    assert not set(_ids(view)) & set(listing["rival_ids"]), "a rival company's entry leaked"


@pytest.mark.docker
def test_v02_a_billing_owner_or_developer_sees_exactly_the_billing_rows(listing) -> None:
    expected = _expected_ids(listing, listing["expected"]["billing"])
    for key in ("olga_full", "lee_full"):
        view = _view(listing, key)
        assert view["status"] == 200, (key, view["status"], view["text"][:200])
        assert sorted(_ids(view)) == expected, key


@pytest.mark.docker
def test_v03_a_mobile_tech_lead_sees_exactly_the_mobile_rows(listing) -> None:
    view = _view(listing, "tess_full")
    assert view["status"] == 200, (view["status"], view["text"][:200])
    assert sorted(_ids(view)) == _expected_ids(listing, listing["expected"]["mobile"])


@pytest.mark.docker
@pytest.mark.parametrize("key", ["tess_billing", "viewer_full", "lee_forbidden_project"])
def test_v04_a_project_another_role_does_not_hold_is_403_scope_missing(listing, key: str) -> None:
    view = _view(listing, key)
    assert view["status"] == 403, (view["status"], view["text"][:200])
    assert _code(view) == "scope_missing", view["text"][:200]


@pytest.mark.docker
def test_v05_a_filter_cannot_widen_what_the_scope_allows(listing) -> None:
    view = _view(listing, "lee_combined_leak")
    assert view["status"] == 200, (view["status"], view["text"][:200])
    assert _ids(view) == [], "a principal's rows of another project came through a Billing scope"


@pytest.mark.docker
def test_v06_an_exact_action_is_exact(listing) -> None:
    """`_` and `%` are not wildcards: the action filter is the name, not a pattern."""
    for key in ("action_underscore", "action_percent", "action_case", "owner_principal_wildcard"):
        view = _view(listing, key)
        assert view["status"] == 200, (key, view["status"], view["text"][:200])
        assert _ids(view) == [], key
    exact = _view(listing, "owner_action_exact")
    assert _ids(exact) == [listing["ids"]["olga_decider"]], exact["text"][:200]


@pytest.mark.docker
def test_v07_a_nobody_is_refused_then_sees_the_company_once_promoted(listing):
    before = _view(listing, "nobody_before_promotion")
    assert before["status"] == 403 and _code(before) == "scope_missing", before["text"][:200]
    after = _view(listing, "nobody_after_promotion")
    assert after["status"] == 200, (after["status"], after["text"][:200])
    assert sorted(_ids(after)) == _expected_ids(listing, listing["expected"]["owner"])


# --- leaks in bodies, headers and refusals -----------------------------------------------------


@pytest.mark.docker
def test_l01_no_listing_body_carries_a_session_token_a_csrf_token_or_a_secret(listing) -> None:
    secrets = listing["secret_values"]
    markers = ["@example.test", "sub-usr_", "token_hash", "csrf_hash", "oidc_subject"]
    for key in ("owner_full", "lee_full", "shape_ghost", "shape_agent"):
        text = _items_text(_view(listing, key))
        leaked = [
            value for value in secrets["session_tokens"] + secrets["csrf_tokens"] if value in text
        ]
        found = [marker for marker in markers if marker in text]
        assert not leaked and not found, (key, found, len(leaked))


@pytest.mark.docker
def test_l02_a_refusal_does_not_say_whether_another_projects_id_exists(listing) -> None:
    """A project that exists and is not theirs, and one that does not exist: the same answer."""
    forbidden = _view(listing, "lee_forbidden_project")
    missing = _view(listing, "lee_missing_project")
    assert forbidden["status"] == 403 and _code(forbidden) == "scope_missing", forbidden["text"][
        :200
    ]
    assert forbidden["status"] == missing["status"], (forbidden["status"], missing["status"])
    assert _code(forbidden) == _code(missing), (_code(forbidden), _code(missing))
    assert "Mobile" not in forbidden["text"], forbidden["text"][:200]


@pytest.mark.docker
def test_l03_a_post_to_the_listing_writes_nothing_and_is_refused(listing) -> None:
    view = _view(listing, "post_without_csrf")
    assert view["status"] in (403, 405), (view["status"], view["text"][:200])
    before, after = listing["post_rows_around"]
    assert before == after, "a refused write changed the listing"


# --- the entry's shape -------------------------------------------------------------------------


@pytest.mark.docker
def test_s01_an_agent_entry_names_its_role_and_its_on_behalf_of(listing) -> None:
    items = _items(_view(listing, "shape_agent"))
    assert len(items) == 1, items
    principal = items[0]["principal"]
    assert principal["kind"] == "agent_session", principal
    assert principal["agent_session"]["role"] == "researcher", principal
    assert principal["agent_session"]["on_behalf_of"] == {"type": "person", "id": "usr_olga"}


@pytest.mark.docker
def test_s02_kroker_is_named_kroker_and_a_row_with_no_project_says_so(listing) -> None:
    items = _items(_view(listing, "shape_kroker"))
    assert items, "the kroker rows did not come through the owner's listing"
    for item in items:
        assert item["principal"]["display_name"] == "Kroker", item["principal"]
    no_project = [item for item in items if item["id"] == listing["ids"]["kroker_note"]]
    assert no_project and no_project[0]["project"] is None, no_project


@pytest.mark.docker
def test_s03_a_project_is_named_and_its_colour_is_absent_not_null(listing) -> None:
    items = _items(_view(listing, "shape_mobile"))
    assert items, "the Mobile rows did not come through the owner's listing"
    project = items[0]["project"]
    assert project["id"] == "prj_mobile_01" and project["name"] == "Mobile", project
    assert "colour" not in project, "an absent optional came out as a key"


@pytest.mark.docker
def test_s04_a_principal_with_no_person_row_has_no_display_name_key(listing) -> None:
    items = _items(_view(listing, "shape_ghost"))
    assert items, "the ghost principal's row did not come through"
    principal = items[0]["principal"]
    assert principal["kind"] == "person" and principal["id"] == "usr_ghost", principal
    assert "display_name" not in principal, "an absent display name came out as a key"


@pytest.mark.docker
def test_s05_a_person_is_named_from_the_person_table(listing) -> None:
    items = _items(_view(listing, "shape_agent"))
    assert items, "the agent row did not come through"
    decider = next(
        item
        for item in _items(_view(listing, "owner_full"))
        if item["id"] == listing["ids"]["olga_decider"]
    )
    assert decider["principal"]["display_name"] == "Olga", decider["principal"]
    assert decider["policy_diff"] == {
        "before": {"gate.plan": "tech_lead"},
        "after": {"gate.plan": "product_owner"},
    }, decider["policy_diff"]


@pytest.mark.docker
def test_s06_no_optional_field_is_null_where_the_contract_has_no_null(listing) -> None:
    """Only project and policy_diff may be null; every other optional is omitted, never null."""
    allowed = {"project", "policy_diff"}
    for item in _items(_view(listing, "owner_full")):
        for key, value in item.items():
            if value is None and key not in allowed:
                pytest.fail(f"{key} is null on {item['id']}")
        principal = item["principal"]
        for key, value in principal.items():
            if value is None:
                pytest.fail(f"principal.{key} is null on {item['id']}")
        if "agent_session" in principal:
            for key, value in principal["agent_session"].items():
                if value is None:
                    pytest.fail(f"principal.agent_session.{key} is null on {item['id']}")


# --- the walk: a role or a session that changes between two pages ----------------------------


@pytest.mark.docker
def test_m01_a_walk_that_begins_as_owner_is_refused_on_its_next_page_after_demotion(
    listing,
) -> None:
    first = _view(listing, "walk_olga_page1")
    assert first["status"] == 200 and len(_ids(first)) == 1, first["text"][:200]
    assert first["json"].get("next_cursor"), "the precondition: a second page exists"
    second = _view(listing, "walk_olga_page2_after_demotion")
    assert second["status"] == 403 and _code(second) == "scope_missing", second["text"][:200]
    assert "items" not in second["json"] or not second["json"]["items"]


@pytest.mark.docker
def test_m02_a_tech_lead_whose_role_changed_mid_walk_is_refused_on_the_next_page(listing) -> None:
    first = _view(listing, "walk_lee_page1")
    assert first["status"] == 200 and first["json"].get("next_cursor"), first["text"][:200]
    second = _view(listing, "walk_lee_page2_after_role_change")
    assert second["status"] == 403 and _code(second) == "scope_missing", second["text"][:200]


@pytest.mark.docker
def test_m03_a_session_revoked_mid_walk_is_401_on_its_next_page(listing) -> None:
    first = _view(listing, "walk_revoked_page1")
    assert first["status"] == 200 and first["json"].get("next_cursor"), first["text"][:200]
    second = _view(listing, "walk_revoked_page2")
    assert second["status"] == 401 and _code(second) == "unauthenticated", second["text"][:200]


@pytest.mark.docker
def test_m04_a_removed_company_membership_is_refused_on_the_next_request(listing) -> None:
    before = _view(listing, "temp_owner_before_removal")
    assert before["status"] == 200, (before["status"], before["text"][:200])
    after = _view(listing, "temp_owner_after_removal")
    assert after["status"] == 403 and _code(after) == "scope_missing", after["text"][:200]


# --- the one writer ----------------------------------------------------------------------------


@pytest.mark.docker
def test_w01_record_outside_a_transaction_is_a_runtime_error_and_writes_nothing(writer) -> None:
    result = writer["w_outside_transaction"]
    assert result.get("raised") == "RuntimeError", result
    assert result["written"] == 0, result


@pytest.mark.docker
def test_w02_record_inside_a_block_commits_with_it_and_not_after_it(writer) -> None:
    result = writer["w_block_then_again"]
    assert "returned" in result["first"], result["first"]
    assert result["second"].get("raised") == "RuntimeError", result["second"]
    assert result["written"] == 1, result


@pytest.mark.docker
def test_w03_a_rolled_back_savepoint_takes_only_its_own_row(writer) -> None:
    result = writer["w_savepoint"]
    assert result["kept"] is not None, ("the kept entry was not written", writer["w_savepoint"])
    assert result["kept"]["action"] == "sp.kept", result
    assert result["dropped"] is None, result


@pytest.mark.docker
@pytest.mark.parametrize(
    "key",
    ["w_agent_empty_behalf", "w_agent_empty_role", "w_agent_unknown_role",
     "w_robot_kind", "w_channel_case",
     "w_channel_space", "w_policy_unserialisable"],
)  # fmt: skip
def test_w04_a_value_the_writer_does_not_accept_is_refused_and_writes_nothing(writer, key) -> None:
    result = writer[key]
    assert result.get("raised") in {"ValueError", "TypeError"}, result
    assert result["written"] == 0, result


@pytest.mark.docker
def test_w05_an_agent_on_behalf_of_another_kind_of_id_is_refused_or_never_rendered(writer) -> None:
    result = writer["w_agent_foreign_behalf"]
    if "returned" in result:
        row = writer["w_agent_foreign_behalf_row"]
        assert row["on_behalf_of"].startswith(("usr_", "prj_")), row
    else:
        assert result.get("raised") == "ValueError" and result["written"] == 0, result


@pytest.mark.docker
def test_w06_a_person_given_an_agent_role_is_refused_or_stored_without_one(writer) -> None:
    result = writer["w_person_with_agent_role"]
    if "returned" in result:
        assert writer["w_person_with_agent_role_row"]["agent_role"] is None, result
    else:
        assert result.get("raised") == "ValueError" and result["written"] == 0, result


# --- append-only: the ORM and the database refuse every write that changes a row ---------------


@pytest.mark.docker
@pytest.mark.parametrize(
    "key",
    ["a_bulk_upsert", "a_raw_delete", "a_move_project", "a_update_all", "a_delete_all"],
)
def test_a01_a_scoped_write_that_changes_or_removes_an_entry_is_refused(writer, key: str) -> None:
    before = _before(writer, key)
    result = writer[key]
    assert result.get("raised") in REFUSED_WRITE, result
    assert writer[f"{key}_row"] == before, (key, writer[f"{key}_row"])


@pytest.mark.docker
def test_a02_saving_an_instance_over_an_existing_id_is_refused(writer) -> None:
    before = _before(writer, "a_same_pk_save")
    result = writer["a_same_pk_save"]
    assert result.get("raised") in REFUSED_WRITE, result
    assert writer["a_same_pk_save_row"] == before


@pytest.mark.docker
@pytest.mark.parametrize("key", ["sql_update", "sql_delete", "sql_truncate"])
def test_a03_the_control_role_has_no_update_delete_or_truncate_on_the_table(writer, key) -> None:
    """The database's own grant: as kroker_control, the statement is refused."""
    before = _before(writer, key)
    result = writer[key]
    assert "raised" in result, result
    assert "permission denied" in result.get("message", "").lower(), result
    assert writer[f"{key}_row"] == before, writer[f"{key}_row"]


# --- the company-wide scope --------------------------------------------------------------------


@pytest.mark.docker
def test_c01_the_company_wide_scope_reads_every_project_and_the_rows_with_none(writer) -> None:
    result = writer["scope_company_wide"]
    assert "returned" in result, result
    assert result["returned"] == writer["all_company_ids"], result


@pytest.mark.docker
def test_c02_the_company_wide_scope_never_reads_another_company(writer) -> None:
    result = writer["scope_company_wide"]
    assert "returned" in result, result
    assert writer["rival_id"] not in result["returned"], "a rival company's row came through"


@pytest.mark.docker
def test_c03_a_scope_with_no_projects_reads_no_row_with_no_project(writer) -> None:
    result = writer["scope_default_empty"]
    assert result == {"returned": []}, result


@pytest.mark.docker
def test_c04_a_billing_scope_reads_only_billing_rows(writer) -> None:
    result = writer["scope_billing"]
    assert "returned" in result, result
    projects = writer["stored_projects"]  # JSON keys are strings
    assert "prj_billing_01" in projects.values(), "the precondition: a Billing row exists"
    billing = sorted(int(row) for row, project in projects.items() if project == "prj_billing_01")
    assert sorted(result["returned"]) == billing, (result["returned"], billing)


@pytest.mark.docker
def test_c05_a_scope_takes_a_collection_of_projects_not_one_string(writer) -> None:
    assert writer["scope_rejects_string_projects"].get("raised") == "TypeError", writer[
        "scope_rejects_string_projects"
    ]


# --- paging: ties on `at`, and a write that lands between two pages ---------------------------


@pytest.mark.docker
@pytest.mark.parametrize("walk", ["walk_ties_limit2", "walk_ties_limit1"])
def test_p01_entries_that_share_a_time_come_back_once_each_in_order(paging, walk: str) -> None:
    """Newest first by (at, id): the five that share a minute come back by id, then the older."""
    result = paging[walk]
    assert set(result["statuses"]) == {200}, result["statuses"]
    expected = list(reversed(paging["tied"])) + [paging["older"]]
    assert result["ids"] == expected, (result["ids"], expected)


@pytest.mark.docker
def test_p02_a_write_between_two_pages_is_not_repeated_and_skips_no_row(paging) -> None:
    result = paging["mid_walk"]
    assert result["statuses"] == [200, 200], result
    tied = list(reversed(paging["tied"]))
    assert result["first"] == tied[:2], result
    assert result["second"] == tied[2:4], result
    assert paging["late"] not in result["second"], "a row written after the first page came back"


@pytest.mark.docker
def test_v08_a_developer_is_refused_the_listing_whatever_it_asks(listing) -> None:
    """Only a company owner, or a per-project owner or tech lead, may list (the contract)."""
    view = _view(listing, "dev_full")
    assert view["status"] == 403, (view["status"], view["text"][:200])
    assert _code(view) == "scope_missing", view["text"][:200]
    body = view.get("json") or {}
    assert not body.get("items"), view["text"][:200]
