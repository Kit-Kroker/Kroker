"""027 T406: the shared HTTP behaviour: problems, the handler, paging, ETag, Idempotency-Key.

Contract: .workspace/tmp/be4/t406/contract.md. The problem, handler, tag, paging-validation and
key-format rows run in child interpreters that open no connection, so the default run (which
deselects docker) keeps a meaningful core. The rows that read or write the control store are
docker-marked: a real postgres:16.16, migrated by kroker_migrate and seeded here, read and written
through the managers and the paging and idempotency code.

Every row is RED until src/kroker_server/http/{problems,paging,etag,idempotency}.py exist and the
server settings name the handler (Settings.global_error_handler).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from http import HTTPStatus
from typing import Any

import pytest
from control_db import control_database
from models_kit import child

PROBE = "http_probes"
PROBE_DSN = "postgresql://probe@127.0.0.1:5432/kroker_control"
DSN = "KROKER_CONTROL_DSN"
PROBLEM_JSON = "application/problem+json"
SECRET_QUERY = "SECRET-QUERY-7731"
SECRET_BODY = "SECRET-BODY-4419"
PAYLOAD = "SECRET-PAYLOAD-0042"
EXPECTED_KEYS = [f"k{index:03d}" for index in range(260)]

SEED = [
    "INSERT INTO project (company_id, id, name) VALUES ('acme', 'p1', 'P1')",
    "INSERT INTO audit_entry "
    "(company_id, principal, principal_kind, channel, action, object, at, project) "
    "VALUES ('acme', 'u1', 'person', 'web', 'first', 'x', now(), 'p1'), "
    "('acme', 'u1', 'person', 'web', 'second', 'x', now(), 'p1')",
    "INSERT INTO idempotency_key (company_id, key, principal, operation, body_hash, response_ref) "
    "SELECT 'acme', 'k' || lpad(g::text, 3, '0'), 'u1', 'op1', 'h', 'r' "
    "FROM generate_series(0, 259) AS g",
    "INSERT INTO idempotency_key (company_id, key, principal, operation, body_hash, response_ref) "
    "SELECT 'other', 'z' || lpad(g::text, 3, '0'), 'u1', 'op1', 'h', 'r' "
    "FROM generate_series(0, 4) AS g",
]


def _value(probe: dict, key: str):
    if "crash" in probe:
        pytest.fail(f"the probe crashed:\n{probe['crash']}", pytrace=False)
    if key not in probe:
        pytest.fail(f"the probe reported nothing for {key!r}", pytrace=False)
    value = probe[key]
    if isinstance(value, dict) and "error" in value:
        pytest.fail(f"{key}: {value['error']}", pytrace=False)
    return value


def _response(probe: dict, key: str) -> dict[str, Any]:
    """A call's response as the probe recorded it; a call that raised fails with what it raised."""
    value = _value(probe, key)
    if "raised" in value:
        pytest.fail(f"{key}: raised {value['raised']}: {value.get('message', '')}", pytrace=False)
    return value


# --- probes -------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def problems_probe() -> dict:
    return child("problems", env={DSN: PROBE_DSN}, module=PROBE)


@pytest.fixture(scope="module")
def handler_probe() -> dict:
    return child("handler", env={DSN: PROBE_DSN}, module=PROBE)


@pytest.fixture(scope="module")
def paging_probe() -> dict:
    return child("paging_validation", env={DSN: PROBE_DSN}, module=PROBE)


@pytest.fixture(scope="module")
def etag_probe() -> dict:
    return child("etag_checks", env={DSN: PROBE_DSN}, module=PROBE)


@pytest.fixture(scope="module")
def key_probe() -> dict:
    return child("idempotency_keys", env={DSN: PROBE_DSN}, module=PROBE)


@pytest.fixture(scope="module")
def control_store() -> Iterator[dict[str, Any]]:
    with control_database(SEED) as info:
        yield info


@pytest.fixture(scope="module")
def paging_results(control_store) -> dict:
    return child("paging_db", env={DSN: control_store["dsn"]}, module=PROBE)


@pytest.fixture(scope="module")
def idempotency_results(control_store) -> dict:
    """Runs on the same store as paging_results; the paging rows read only their own operation."""
    return child("idempotency_db", env={DSN: control_store["dsn"]}, module=PROBE)


# --- problems: the document and its code --------------------------------------------------------


def test_p01_an_unregistered_code_is_refused_at_construction(problems_probe):
    assert _value(problems_probe, "problem:unregistered_code").get("raised") == "ValueError"


def test_p02_a_registered_code_constructs(problems_probe):
    assert _value(problems_probe, "problem:registered_code") == {"returned": True}


def test_p03_the_response_is_problem_json_with_the_status(problems_probe):
    view = _response(problems_probe, "problem:response")
    assert view["status"] == 422, view
    assert view["content_type"].startswith(PROBLEM_JSON), view["content_type"]


def test_p04_the_body_has_the_problem_members(problems_probe):
    body = _response(problems_probe, "problem:response")["body"]
    assert body["type"] == "about:blank", body
    assert body["status"] == 422, body
    assert body["code"] == "validation_failed", body
    assert body["detail"] == "limit is not a number", body
    assert body["title"] == HTTPStatus(422).phrase, body


def test_p05_an_explicit_title_is_used(problems_probe):
    assert _response(problems_probe, "problem:explicit_title")["body"]["title"] == "Bad input"


def test_p06_the_instance_is_carried_when_given_and_left_out_when_not(problems_probe):
    assert _response(problems_probe, "problem:response")["body"]["instance"] == "/api/v1/x"
    assert "instance" not in _response(problems_probe, "problem:no_instance")["body"]


def test_p07_the_default_title_is_the_status_phrase(problems_probe):
    view = _response(problems_probe, "problem:response_412")
    assert view["status"] == 412, view
    assert view["body"]["title"] == HTTPStatus(412).phrase, view["body"]


@pytest.mark.parametrize("status", [409, 412, 422])
def test_p08_the_body_is_a_valid_core_problem(problems_probe, status):
    assert _value(problems_probe, f"problem:dto:{status}") == {"valid": True}


# --- the handler, through dmr's own dispatch ----------------------------------------------------


def test_h01_the_server_settings_name_the_handler(handler_probe):
    assert _value(handler_probe, "handler:setting") == "kroker_server.http.problems.handle_error"


def test_h02_a_clean_answer_is_a_200(handler_probe):
    view = _response(handler_probe, "handler:ok")
    assert view["status"] == 200 and view["body"] == {"ok": True}, view


def test_h03_a_valid_query_is_answered(handler_probe):
    view = _response(handler_probe, "handler:query_ok")
    assert view["status"] == 200 and view["body"] == {"limit": 12}, view


def test_h04_an_api_problem_from_a_controller_is_its_problem_response(handler_probe):
    view = _response(handler_probe, "handler:problem")
    assert view["status"] == 409, view
    assert view["content_type"].startswith(PROBLEM_JSON), view["content_type"]
    assert view["body"]["code"] == "idempotency_mismatch", view["body"]
    assert view["body"]["detail"] == "the key was used with another body", view["body"]


def test_h05_a_query_that_does_not_parse_is_422_validation_failed(handler_probe):
    view = _response(handler_probe, "handler:query_invalid")
    assert view["status"] == 422, view
    assert view["content_type"].startswith(PROBLEM_JSON), view["content_type"]
    assert view["body"]["code"] == "validation_failed", view["body"]
    assert isinstance(view["body"]["detail"], str) and view["body"]["detail"], view["body"]
    assert SECRET_QUERY not in view["text"], "the detail echoes the input value"


def test_h06_a_body_that_does_not_validate_is_422_validation_failed(handler_probe):
    view = _response(handler_probe, "handler:body_invalid")
    assert view["status"] == 422, view
    assert view["content_type"].startswith(PROBLEM_JSON), view["content_type"]
    assert view["body"]["code"] == "validation_failed", view["body"]
    assert SECRET_BODY not in view["text"], "the detail echoes the input value"


def test_h07_an_unauthenticated_endpoint_is_401_unauthenticated(handler_probe):
    view = _response(handler_probe, "handler:unauthenticated")
    assert view["status"] == 401, view
    assert view["content_type"].startswith(PROBLEM_JSON), view["content_type"]
    assert view["body"]["code"] == "unauthenticated", view["body"]


def test_h08_an_exception_the_handler_does_not_own_is_dmrs_default(handler_probe):
    view = _response(handler_probe, "handler:crash")
    assert view["status"] == 500, view
    assert PROBLEM_JSON not in view["content_type"], view["content_type"]


def test_h09_an_unowned_exception_is_reraised_as_the_same_object(handler_probe):
    assert _value(handler_probe, "handler:direct_unknown") == {
        "raised": "RuntimeError",
        "same_object": True,
    }


# --- paging: validation, before any row is read -----------------------------------------------


@pytest.mark.parametrize(
    "name", ["limit_zero", "limit_negative", "cursor_malformed", "cursor_garbage"]
)
def test_g01_a_bad_limit_or_cursor_is_422_validation_failed(paging_probe, name):
    assert _value(paging_probe, f"paging:{name}") == {
        "status": 422,
        "code": "validation_failed",
    }


# --- ETag and If-Match --------------------------------------------------------------------------


def test_e01_the_tag_is_a_strong_quoted_tag(etag_probe):
    tag = _value(etag_probe, "etag:tag")
    assert isinstance(tag, str) and len(tag) >= 2, tag
    assert tag.startswith('"') and tag.endswith('"'), tag
    assert not tag.startswith("W/"), tag


def test_e02_the_same_value_gives_the_same_tag(etag_probe):
    assert _value(etag_probe, "etag:deterministic") is True


def test_e03_the_text_and_its_bytes_give_the_same_tag(etag_probe):
    assert _value(etag_probe, "etag:bytes_match_text") is True


def test_e04_a_different_value_gives_a_different_tag(etag_probe):
    assert _value(etag_probe, "etag:differs") is True


def test_e05_an_if_match_that_is_exactly_current_passes(etag_probe):
    assert _value(etag_probe, "etag:if_match_current") == {"returned": True}


def test_e06_a_stale_if_match_is_412_stale_if_match(etag_probe):
    assert _value(etag_probe, "etag:if_match_stale") == {
        "status": 412,
        "code": "stale_if_match",
    }


def test_e07_a_missing_if_match_is_412_stale_if_match(etag_probe):
    assert _value(etag_probe, "etag:if_match_missing") == {
        "status": 412,
        "code": "stale_if_match",
    }


def test_e08_a_weak_form_of_the_current_tag_is_412(etag_probe):
    assert _value(etag_probe, "etag:if_match_weak") == {
        "status": 412,
        "code": "stale_if_match",
    }


def test_e09_an_unquoted_current_tag_is_412(etag_probe):
    assert _value(etag_probe, "etag:if_match_unquoted") == {
        "status": 412,
        "code": "stale_if_match",
    }


# --- Idempotency-Key: a key that is not visible ASCII, or not 1 to 255 characters ---------------


@pytest.mark.parametrize(
    "name", ["empty", "over_255", "space", "tab", "newline", "non_ascii", "delete"]
)
def test_i01_a_bad_key_is_422_and_the_action_never_runs(key_probe, name):
    assert _value(key_probe, f"idem:invalid:{name}") == {
        "status": 422,
        "code": "validation_failed",
        "action_calls": 0,
    }


# --- paging against the control store (docker) --------------------------------------------------


@pytest.mark.docker
def test_g10_the_first_page_holds_fifty_items_and_a_cursor(paging_results):
    page = _value(paging_results, "paging:default_page")
    assert page["count"] == 50, page
    assert page["first"] == "k000", page
    assert isinstance(page["cursor"], str), page


@pytest.mark.docker
def test_g11_following_the_cursors_visits_every_row_once_in_order(paging_results):
    walk = _value(paging_results, "paging:walk")
    assert walk["keys"] == EXPECTED_KEYS, (len(walk["keys"]), walk["keys"][:3])
    assert walk["pages"] == 6, walk["pages"]
    assert walk["last_cursor"] is None, walk["last_cursor"]


@pytest.mark.docker
def test_g12_a_limit_above_the_cap_is_capped_at_two_hundred(paging_results):
    assert _value(paging_results, "paging:limit_500")["count"] == 200


@pytest.mark.docker
def test_g13_a_limit_of_two_hundred_is_honoured(paging_results):
    assert _value(paging_results, "paging:limit_200")["count"] == 200


@pytest.mark.docker
def test_g14_a_descending_order_starts_at_the_largest_key(paging_results):
    assert _value(paging_results, "paging:descending")["first"] == "k259"


@pytest.mark.docker
def test_g15_a_cursor_from_another_order_is_422_validation_failed(paging_results):
    assert _value(paging_results, "paging:foreign_order") == {
        "status": 422,
        "code": "validation_failed",
    }


@pytest.mark.docker
def test_g16_a_cursor_of_the_wrong_type_is_422_validation_failed(paging_results):
    value = _value(paging_results, "paging:wrong_typed")
    assert value["cursor_issued"] is True, value
    assert value.get("status") == 422 and value.get("code") == "validation_failed", value


@pytest.mark.docker
def test_g17_the_cursor_is_opaque_base64url(paging_results):
    cursor = _value(paging_results, "paging:default_page")["cursor"]
    assert re.fullmatch(r"[A-Za-z0-9_=-]+", cursor), cursor


# --- Idempotency-Key against the control store (docker) -----------------------------------------


@pytest.mark.docker
def test_i10_the_first_call_runs_the_action_and_returns_its_pair(idempotency_results):
    assert _value(idempotency_results, "idem:first") == {"returned": [201, "m1"], "ran": 1}


@pytest.mark.docker
def test_i11_the_same_key_and_body_replay_the_recorded_pair_without_the_action(
    idempotency_results,
):
    assert _value(idempotency_results, "idem:replay") == {"returned": [201, "m1"], "ran": 0}


@pytest.mark.docker
def test_i12_the_same_key_with_another_body_is_409_idempotency_mismatch(idempotency_results):
    assert _value(idempotency_results, "idem:mismatch") == {
        "status": 409,
        "code": "idempotency_mismatch",
        "ran": 0,
    }


@pytest.mark.docker
def test_i13_the_key_is_per_operation(idempotency_results):
    assert _value(idempotency_results, "idem:other_operation") == {
        "returned": [202, "m2"],
        "ran": 1,
    }


@pytest.mark.docker
def test_i14_the_key_is_per_principal(idempotency_results):
    assert _value(idempotency_results, "idem:other_principal") == {
        "returned": [203, "m3"],
        "ran": 1,
    }


@pytest.mark.docker
def test_i15_the_key_is_per_company(idempotency_results):
    assert _value(idempotency_results, "idem:other_company") == {
        "returned": [204, "m4"],
        "ran": 1,
    }


@pytest.mark.docker
def test_i16_an_action_that_raises_records_nothing(idempotency_results):
    value = _value(idempotency_results, "idem:action_raises")
    assert value.get("raised") == "RuntimeError", value
    assert value["ran"] == 1, value


@pytest.mark.docker
def test_i17_the_failed_key_left_no_row(idempotency_results):
    value = _value(idempotency_results, "idem:no_row_after_failure")
    assert value == {"rows": 0, "raised": "RuntimeError", "ran": 1}, value


@pytest.mark.docker
def test_i18_the_key_is_free_again_after_a_failure(idempotency_results):
    assert _value(idempotency_results, "idem:key_free_after_failure") == {
        "returned": [201, "m5"],
        "ran": 1,
    }


@pytest.mark.docker
def test_i19_the_row_records_the_reference_and_never_the_body(idempotency_results):
    stored = _value(idempotency_results, "idem:stored")
    assert len(stored["first"]) == 1, stored["first"]
    assert stored["first"][0]["response_ref"] == "201 m1", stored["first"]
    assert stored["payload_stored"] is False, "the request body is stored in a row"


@pytest.mark.docker
def test_i20_the_longest_key_and_a_symbol_key_are_accepted(idempotency_results):
    assert _value(idempotency_results, "idem:boundary_key") == {
        "returned": [201, "m6"],
        "ran": 1,
    }
    assert _value(idempotency_results, "idem:visible_key") == {
        "returned": [201, "m7"],
        "ran": 1,
    }


@pytest.mark.docker
def test_i21_two_calls_with_one_key_at_once_run_the_action_once(idempotency_results):
    value = _value(idempotency_results, "idem:concurrent")
    assert value["ran"] == 1, value
    assert len(value["results"]) == 2, value
    assert all(result.get("returned") == [201, "m10"] for result in value["results"]), value
