"""027 T417: the child-interpreter probes behind test_run_gateway.py.

Each function sets Django up from the environment (control_probes._setup), runs its checks against
the run gateway through the fake client of run_gateway_kit, and prints one JSON object as its last
line (control_probes._emit). A check records one outcome under its name:

- {"returned": <the value, in JSON shapes>} when the call returned;
- {"problem": {"status", "code", "detail"}} when it raised an ApiProblem;
- {"raised": "<type>: <message>"} for anything else (a missing module is one of these, so the rows
  that need the module fail with its reason, and no others);

plus the fake's record: "calls" (every call, in order), "updates", "started", "cancelled".

Environment: a probe may drop some variables and then apply the JSON object in T417_ENV (see
_apply_env), so a row states the deployment and the Temporal settings it runs under.
"""

from __future__ import annotations

import asyncio
import base64
import dataclasses
import hashlib
import importlib
import inspect
import json
import os
from datetime import UTC, datetime
from typing import Any

from control_probes import RESULTS, _emit, _setup
from run_gateway_kit import COMPLETED, RUNNING, FakeClient, FakeRun

ENV_KEY = "T417_ENV"
TEMPORAL_KEYS = (
    "TEMPORAL_HOST",
    "TEMPORAL_NAMESPACE",
    "TEMPORAL_TLS_CA",
    "TEMPORAL_TLS_CERT",
    "TEMPORAL_TLS_KEY",
    "TEMPORAL_TLS_SERVER_NAME",
)
T0 = datetime(2026, 12, 30, 9, 0, tzinfo=UTC)
QUESTION = "q1"


def _apply_env(removed: tuple[str, ...]) -> None:
    for key in removed:
        os.environ.pop(key, None)
    os.environ.update(json.loads(os.environ.get(ENV_KEY, "{}")))


def _gw(name: str):
    return importlib.import_module(f"kroker_server.run_gateway.{name}")


def _canonical_sha(value: Any) -> str:
    """The store's canonical form of a document: sorted keys, compact, UTF-8 (graph/store.py)."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _plain(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: _plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return repr(value)


async def _outcome(make, client: FakeClient) -> dict[str, Any]:
    from kroker_server.http.problems import ApiProblem

    try:
        value = make()
        if inspect.isawaitable(value):
            value = await value
        outcome: dict[str, Any] = {"returned": _plain(value)}
    except ApiProblem as problem:
        outcome = {
            "problem": {"status": problem.status, "code": problem.code, "detail": problem.detail}
        }
    except Exception as error:  # noqa: BLE001 - the outcome is the result a row reads
        outcome = {"raised": f"{type(error).__name__}: {str(error)[:300]}"}
    outcome.update(client.summary())
    return outcome


def _run_checks(checks: list) -> None:
    """Each check is (name, make, client): make() is called inside the loop, so one failing import
    fails one check. Every check runs in one event loop, so a store connection stays one."""

    async def go() -> None:
        for name, make, client in checks:
            RESULTS[name] = await _outcome(make, client)

    asyncio.run(go())
    _emit()


def _case(name: str, module: str, function: str, *args: Any, client=None, **kwargs: Any):
    """A check that calls one gateway function with the given client (a fresh fake by default)."""
    fake = client if client is not None else FakeClient()

    def make() -> Any:
        return getattr(_gw(module), function)(*args, client=fake, **kwargs)

    return name, make, fake


def _card(run_id: str, project: str):
    from sdlc.pending import ClarifyPending, decision_card

    pending = ClarifyPending(
        key=QUESTION, question="Which region?", why_it_matters="Latency.", opened_at=T0
    )
    return decision_card(pending, workflow_id=run_id, project_id=project)


def _decision(workflow_id: str, *, principal: str = "usr_a", version: int = 1):
    from sdlc.contracts.ids import encode_decision_id
    from sdlc.contracts.principals import Principal
    from sdlc.contracts.signals import Decide
    from sdlc.pending import address_key

    return Decide(
        decision_id=encode_decision_id(workflow_id, address_key(QUESTION)),
        decision_version=version,
        outcome="answer",
        guidance="yes",
        principal=Principal(id=principal, kind="person"),
        channel="browser",
    )


# --- the client ----------------------------------------------------------------------------------


def client_connect() -> None:
    """client.connect(): one cached Client, from the environment, with the engine's converter."""
    _setup()
    _apply_env(TEMPORAL_KEYS)
    import temporalio.client as sdk

    from sdlc.converter import sdlc_data_converter
    from sdlc.temporal_tls import tls_from_env

    calls: list[dict[str, Any]] = []

    async def fake_connect(target_host: str, **kwargs: Any) -> object:
        calls.append(
            {
                "target": target_host,
                "namespace": kwargs.get("namespace"),
                "converter_is_sdlc": kwargs.get("data_converter") is sdlc_data_converter,
                "tls_is_env": kwargs.get("tls") == tls_from_env(),
            }
        )
        return object()

    sdk.Client.connect = staticmethod(fake_connect)  # type: ignore[method-assign]

    async def go() -> dict[str, Any]:
        gateway = _gw("client")
        first = await gateway.connect()
        second = await gateway.connect()
        return {
            "first_is_second": first is second,
            "queue": gateway.ORCHESTRATOR_QUEUE,
        }

    try:
        RESULTS["connect"] = asyncio.run(go())
    except Exception as error:  # noqa: BLE001 - recorded for the row that reads it
        RESULTS["connect"] = {"raised": f"{type(error).__name__}: {str(error)[:300]}"}
    RESULTS["calls"] = calls
    _emit()


# --- the deployment setting ----------------------------------------------------------------------


def settings_self_hosted() -> None:
    """SELF_HOSTED from KROKER_DEPLOYMENT, read once the settings are set up. A value the settings
    do not know refuses the setup itself: a server that cannot say where it runs does not start."""
    _apply_env(("KROKER_DEPLOYMENT",))
    try:
        _setup()
        RESULTS["setup"] = {"ok": True}
    except BaseException as error:  # noqa: BLE001 - the refusal is the result
        RESULTS["setup"] = {"error": f"{type(error).__name__}: {str(error)[:200]}"}
        _emit()
        return
    try:
        from django.conf import settings

        value = settings.SELF_HOSTED
        RESULTS["self_hosted"] = {"value": value, "type": type(value).__name__}
    except BaseException as error:  # noqa: BLE001
        RESULTS["self_hosted"] = {"error": f"{type(error).__name__}: {str(error)[:200]}"}
    _emit()


# --- starts: the pure parts and the refusals (no store) ------------------------------------------


def _start_mapping(
    project: str = "p1",
    *,
    principal: dict[str, Any] | None = None,
    title: str = "Greenfield 417",
    drop: tuple[str, ...] = (),
    company: str = "acme",
    repository: dict[str, str] | None = None,
) -> dict[str, Any]:
    from sdlc.core.models import PipelineConfig

    config = {"config": PipelineConfig().model_dump(mode="json"), "roles": {}}
    graph = {"nodes": []}
    mapping = {
        "project_id": project,
        "company_id": company,  # CR-P3-05 §5: the settings company
        "repository": repository,  # CR-P3-05 §5: None is greenfield
        "principal": principal or {"id": "usr_417", "kind": "person"},
        "mode": "chain",
        "source": "api",
        "external_ref": None,
        "title": title,
        "description": "Build a small thing.",
        "channel": "browser",
        "graph": {"value": graph, "sha": _canonical_sha(graph)},
        "agent_config": {"value": config, "sha": _canonical_sha(config)},
        "agent_overrides": {"value": {}, "sha": _canonical_sha({})},
        "budget_usd": None,
        "gate_overrides": {},
    }
    for key in drop:
        mapping.pop(key)
    return mapping


AGENT_PRINCIPAL = {
    "id": "ses_417",
    "kind": "agent_session",
    "agent_session": {"role": "builder", "on_behalf_of": {"type": "person", "id": "usr_417"}},
}


def starts_refusals() -> None:
    _setup()
    from kroker_server.db.scoping import Scope
    from sdlc.core.models import PipelineConfig, RoleConfig

    cfg = PipelineConfig()
    roles = {"builder": RoleConfig(model="claude-sonnet-5-6")}
    expected = {
        "config": cfg.model_dump(mode="json"),
        "roles": {name: role.model_dump(mode="json") for name, role in roles.items()},
    }
    RESULTS["agent_config_expected"] = {"value": expected, "sha": _canonical_sha(expected)}
    visible = Scope("acme", frozenset({"p1", "p2"}))
    _run_checks(
        [
            (
                "agent_config",
                lambda: _gw("starts").agent_config(cfg, roles),
                FakeClient(),
            ),
            _case(
                "no_project",
                "starts",
                "start_chain",
                visible,
                _start_mapping(drop=("project_id",)),
                run_id="run-417-a",
            ),
            _case(
                "agent_principal",
                "starts",
                "start_chain",
                visible,
                _start_mapping(principal=AGENT_PRINCIPAL),
                run_id="run-417-b",
            ),
            _case(
                "out_of_scope",
                "starts",
                "start_chain",
                visible,
                _start_mapping("p9"),
                run_id="run-417-c",
            ),
            _case(
                "run_id_space", "starts", "start_chain", visible, _start_mapping(), run_id="bad id"
            ),
            _case("run_id_dot", "starts", "start_chain", visible, _start_mapping(), run_id="a.b"),
            _case("run_id_empty", "starts", "start_chain", visible, _start_mapping(), run_id=""),
            _case(
                "run_id_secret",
                "starts",
                "start_chain",
                visible,
                _start_mapping(),
                run_id="SECRET-417 bad",
            ),
        ]
    )


# --- starts: against the control store -----------------------------------------------------------


def starts_store() -> None:
    """A start that reaches the store: the project's existence, its repository, the company, the
    run id. Run under KROKER_CONTROL_DSN; T417_ENV picks the deployment, applied before the
    settings are set up (they read it then)."""
    _apply_env(("KROKER_DEPLOYMENT",))
    _setup()
    from kroker_server.db.scoping import Scope
    from sdlc.contracts.starts import GraphStart

    scope = Scope("acme", frozenset({"p1", "p2", "p9"}))
    other = Scope("other", frozenset({"p2"}))
    from sdlc.core.models import PipelineConfig

    RESULTS["expected_hours"] = PipelineConfig().execution_timeout_hours
    try:
        from django.conf import settings

        RESULTS["deployment"] = {"SELF_HOSTED": settings.SELF_HOSTED}
    except BaseException as error:  # noqa: BLE001
        RESULTS["deployment"] = {"error": f"{type(error).__name__}: {str(error)[:200]}"}
    # the object door is d03's own row: if the model refuses the mapping, the other rows still run
    try:
        as_object = GraphStart.model_validate(_start_mapping("p1"))
    except ValueError as error:
        as_object = None
        RESULTS["object_door"] = {"error": f"{type(error).__name__}: {str(error)[:200]}"}
    objects = (
        []
        if as_object is None
        else [_case("object", "starts", "start_chain", scope, as_object, run_id="run-417-object")]
    )
    _run_checks(
        [
            _case(
                "greenfield",
                "starts",
                "start_chain",
                scope,
                _start_mapping("p1"),
                run_id="run-417-green",
            ),
            *objects,
            _case(
                "brownfield",
                "starts",
                "start_chain",
                scope,
                _start_mapping("p2"),
                run_id="run-417-brown",
            ),
            _case(
                "bound_matching",
                "starts",
                "start_chain",
                scope,
                _start_mapping("p2", repository={"url": "repo-p2", "base_branch": "main"}),
                run_id="run-417-bound",
            ),
            _case(
                "unknown_project",
                "starts",
                "start_chain",
                scope,
                _start_mapping("p9"),
                run_id="run-417-unknown",
            ),
            _case(
                "other_company",
                "starts",
                "start_chain",
                other,
                _start_mapping("p2"),
                run_id="run-417-other",
            ),
            _case(
                "in_use",
                "starts",
                "start_chain",
                scope,
                _start_mapping("p1"),
                run_id="run-417-used",
                client=FakeClient([FakeRun("run-417-used", RUNNING, project="p1")]),
            ),
        ]
    )


# --- queries --------------------------------------------------------------------------------------


def _query_fleet() -> FakeClient:
    return FakeClient(
        [
            FakeRun("run-p1", RUNNING, project="p1", source="api", cards=[_card("run-p1", "p1")]),
            FakeRun("run-p2", RUNNING, project="p2", source="chat"),
            FakeRun("run-p3", COMPLETED, project="p3", outcome="completed", source="api"),
            FakeRun("run-closed", COMPLETED, project="p1", outcome="completed", source="api"),
            FakeRun("run-noproj", RUNNING, project=None, source="api"),
        ]
    )


def queries_fake() -> None:
    _setup()
    from kroker_server.db.scoping import Scope

    visible = Scope("acme", frozenset({"p1", "p2"}))
    empty = Scope("acme", frozenset())
    with_bad_id = Scope("acme", frozenset({"p1", "bad id"}))
    RESULTS["cards_expected"] = [_plain(_card("run-p1", "p1"))]
    pages_fleet = _query_fleet()

    async def pages() -> dict[str, Any]:
        gateway = _gw("queries")
        first_rows, token = await gateway.list_runs(visible, limit=2, client=pages_fleet)
        second_rows, after = await gateway.list_runs(
            visible, limit=2, page_token=token, client=pages_fleet
        )
        return {
            "first": _plain(first_rows),
            "token": token is not None,
            "second": _plain(second_rows),
            "after": after is not None,
        }

    _run_checks(
        [
            _case(
                "run_project_ok", "queries", "run_project", visible, "run-p1", client=_query_fleet()
            ),
            _case(
                "run_project_out_of_scope",
                "queries",
                "run_project",
                visible,
                "run-p3",
                client=_query_fleet(),
            ),
            _case(
                "run_project_no_project",
                "queries",
                "run_project",
                visible,
                "run-noproj",
                client=_query_fleet(),
            ),
            _case(
                "run_project_unknown",
                "queries",
                "run_project",
                visible,
                "run-missing",
                client=_query_fleet(),
            ),
            _case(
                "run_project_secret",
                "queries",
                "run_project",
                visible,
                "SECRET-417-RUN",
                client=_query_fleet(),
            ),
            _case(
                "cards_ok", "queries", "decision_cards", visible, "run-p1", client=_query_fleet()
            ),
            _case(
                "cards_out_of_scope",
                "queries",
                "decision_cards",
                visible,
                "run-p3",
                client=_query_fleet(),
            ),
            _case(
                "cards_no_project",
                "queries",
                "decision_cards",
                visible,
                "run-noproj",
                client=_query_fleet(),
            ),
            _case("list_visible", "queries", "list_runs", visible, client=_query_fleet()),
            _case(
                "list_outcome",
                "queries",
                "list_runs",
                visible,
                outcome="completed",
                client=_query_fleet(),
            ),
            _case(
                "list_source", "queries", "list_runs", visible, source="chat", client=_query_fleet()
            ),
            _case(
                "list_limit_zero", "queries", "list_runs", visible, limit=0, client=_query_fleet()
            ),
            _case(
                "list_limit_over", "queries", "list_runs", visible, limit=201, client=_query_fleet()
            ),
            _case(
                "list_limit_top", "queries", "list_runs", visible, limit=200, client=_query_fleet()
            ),
            _case(
                "list_bad_outcome",
                "queries",
                "list_runs",
                visible,
                outcome='x" OR 1=1',
                client=_query_fleet(),
            ),
            _case(
                "list_bad_source",
                "queries",
                "list_runs",
                visible,
                source="chat x",
                client=_query_fleet(),
            ),
            _case(
                "list_bad_project_id", "queries", "list_runs", with_bad_id, client=_query_fleet()
            ),
            _case("list_no_projects", "queries", "list_runs", empty, client=_query_fleet()),
            _case(
                "list_forged_cursor",
                "queries",
                "list_runs",
                visible,
                page_token=base64.urlsafe_b64encode(b"junk").decode("ascii").rstrip("="),
                client=_query_fleet(),
            ),
            ("list_pages", pages, pages_fleet),
            _case("count_visible", "queries", "count_runs", visible, client=_query_fleet()),
            _case(
                "count_outcome",
                "queries",
                "count_runs",
                visible,
                outcome="completed",
                client=_query_fleet(),
            ),
            _case(
                "count_bad_filter",
                "queries",
                "count_runs",
                visible,
                outcome='x" OR 1=1',
                client=_query_fleet(),
            ),
            _case("count_no_projects", "queries", "count_runs", empty, client=_query_fleet()),
        ]
    )


# --- signals --------------------------------------------------------------------------------------


def _signal_fleet(refusal: str | None = None) -> FakeClient:
    from sdlc.contracts.answers import AnswerResult
    from sdlc.contracts.principals import Principal

    won = AnswerResult(result="won", winner=Principal(id="usr_a", kind="person"))
    return FakeClient(
        [
            FakeRun("run-p1", RUNNING, project="p1", decide_refusal=refusal, decide_result=won),
            FakeRun("run-p3", RUNNING, project="p3", decide_result=won),
            FakeRun("run-closed", COMPLETED, project="p1", decide_result=won),
        ]
    )


def signals_fake() -> None:
    _setup()
    from kroker_server.db.scoping import Scope

    visible = Scope("acme", frozenset({"p1", "p2"}))
    _run_checks(
        [
            _case(
                "decide_won",
                "signals",
                "decide",
                visible,
                "run-p1",
                _decision("run-p1"),
                client=_signal_fleet(),
            ),
            _case(
                "decide_stale",
                "signals",
                "decide",
                visible,
                "run-p1",
                _decision("run-p1"),
                client=_signal_fleet("decision_stale"),
            ),
            _case(
                "decide_not_a_person",
                "signals",
                "decide",
                visible,
                "run-p1",
                _decision("run-p1"),
                client=_signal_fleet("not_a_person"),
            ),
            _case(
                "decide_unknown",
                "signals",
                "decide",
                visible,
                "run-p1",
                _decision("run-p1"),
                client=_signal_fleet("decision_unknown"),
            ),
            _case(
                "decide_invalid",
                "signals",
                "decide",
                visible,
                "run-p1",
                _decision("run-p1"),
                client=_signal_fleet("decision_invalid"),
            ),
            _case(
                "decide_closed",
                "signals",
                "decide",
                visible,
                "run-closed",
                _decision("run-closed"),
                client=_signal_fleet(),
            ),
            _case(
                "decide_other_run",
                "signals",
                "decide",
                visible,
                "run-p1",
                _decision("run-other"),
                client=_signal_fleet(),
            ),
            _case(
                "decide_out_of_scope",
                "signals",
                "decide",
                visible,
                "run-p3",
                _decision("run-p3"),
                client=_signal_fleet(),
            ),
            _case(
                "decide_unknown_run",
                "signals",
                "decide",
                visible,
                "run-missing",
                _decision("run-missing"),
                client=_signal_fleet(),
            ),
            _case("cancel_ok", "signals", "cancel", visible, "run-p1", client=_signal_fleet()),
            _case(
                "cancel_closed", "signals", "cancel", visible, "run-closed", client=_signal_fleet()
            ),
            _case(
                "cancel_out_of_scope",
                "signals",
                "cancel",
                visible,
                "run-p3",
                client=_signal_fleet(),
            ),
        ]
    )
