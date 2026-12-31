"""027 T417 chaos probes: the child-interpreter checks behind test_run_gateway_chaos.py.

Each function sets Django up from the environment, runs its checks against the run gateway through
the fake client of run_gateway_kit (or a client that fails), and prints one JSON object as its last
line. A check records one outcome under its name:

- {"returned": <the value in JSON shapes>} when the call returned;
- {"problem": {"status", "code", "detail"}} when it raised an ApiProblem;
- {"raised": "<type>: <message>"} for anything else, including a timeout of the check itself;

plus the fake's record: "calls", "updates", "started", "cancelled".

Every check runs under PER_CHECK_SECONDS, and the whole probe under PROBE_SECONDS, so a gateway that
waits on a client that never answers fails its rows instead of hanging the suite.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import inspect
import json
import os
from typing import Any

from run_gateway_kit import COMPLETED, RUNNING, FakeClient, FakeRun
from temporalio.service import RPCError, RPCStatusCode

ENV_KEY = "T417_ENV"
PER_CHECK_SECONDS = 20
PROBE_SECONDS = 240
INTERNAL = "dial tcp 10.0.0.5:7233: connection refused, key /etc/kroker/tls.key"
VISIBLE = ("p1", "p2")
QUESTION = "q1"
AGENT_PRINCIPAL = {
    "id": "ses_417",
    "kind": "agent_session",
    "agent_session": {"role": "builder", "on_behalf_of": {"type": "person", "id": "usr_417"}},
}
RESULTS: dict[str, Any] = {}


# --- helpers ------------------------------------------------------------------------------------


def _emit() -> None:
    print(json.dumps(RESULTS, sort_keys=True))


def _apply_env(removed: tuple[str, ...]) -> None:
    for key in removed:
        os.environ.pop(key, None)
    os.environ.update(json.loads(os.environ.get(ENV_KEY, "{}")))


def _setup() -> None:
    import django

    django.setup()


def _gw(module: str):
    return importlib.import_module(f"kroker_server.run_gateway.{module}")


def _scope(company: str, projects: tuple[str, ...] | list[str]):
    from kroker_server.db.scoping import Scope

    return Scope(company, frozenset(projects))


def _canonical_sha(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _plain(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if hasattr(value, "__dataclass_fields__") and not isinstance(value, type):
        return {name: _plain(getattr(value, name)) for name in value.__dataclass_fields__}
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
            value = await asyncio.wait_for(value, PER_CHECK_SECONDS)
        outcome: dict[str, Any] = {"returned": _plain(value)}
    except ApiProblem as problem:
        outcome = {
            "problem": {"status": problem.status, "code": problem.code, "detail": problem.detail}
        }
    except Exception as error:  # noqa: BLE001 - the outcome is the result a row reads
        outcome = {"raised": f"{type(error).__name__}: {str(error)[:300]}"}
    outcome.update(client.summary())
    return outcome


def _run(checks: list) -> None:
    """Each check is (name, make, client). Every check shares one loop, so one store connection
    serves the probe; a failing check does not stop the others."""

    async def go() -> None:
        for name, make, client in checks:
            RESULTS[name] = await _outcome(make, client)

    asyncio.run(asyncio.wait_for(go(), PROBE_SECONDS))
    _emit()


def _case(name: str, module: str, function: str, *args: Any, client=None, **kwargs: Any):
    fake = client if client is not None else FakeClient()

    def make() -> Any:
        return getattr(_gw(module), function)(*args, client=fake, **kwargs)

    return name, make, fake


def _fleet() -> FakeClient:
    """Visible runs (p1, p2), a foreign run (p3), a run with no project attribute, and a closed run
    of a visible project."""
    return FakeClient(
        [
            FakeRun("run-p1", RUNNING, project="p1", source="api"),
            FakeRun("run-p2", RUNNING, project="p2", source="chat"),
            FakeRun("run-p3", RUNNING, project="p3", outcome="completed", source="api"),
            FakeRun("run-noproj", RUNNING, project=None, source="api"),
            FakeRun("run-closed", COMPLETED, project="p1", outcome="completed", source="api"),
        ]
    )


def _decision(workflow_id: str, *, principal: str = "usr_a"):
    from sdlc.contracts.ids import encode_decision_id
    from sdlc.contracts.principals import Principal
    from sdlc.contracts.signals import Decide
    from sdlc.pending import address_key

    return Decide(
        decision_id=encode_decision_id(workflow_id, address_key(QUESTION)),
        decision_version=1,
        outcome="answer",
        guidance="yes",
        principal=Principal(id=principal, kind="person"),
        channel="browser",
    )


def _start_mapping(
    project: str = "p1",
    *,
    principal: dict[str, Any] | None = None,
    title: str = "Greenfield 417",
    drop: tuple[str, ...] = (),
) -> dict[str, Any]:
    from sdlc.core.models import PipelineConfig

    config = {"config": PipelineConfig().model_dump(mode="json"), "roles": {}}
    graph = {"nodes": []}
    mapping = {
        "project_id": project,
        "company_id": "acme",  # CR-P3-05 §1: the settings company of these probes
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


class _BrokenHandle:
    """A handle whose every call fails the way a dead server does: with its own address in the
    message, as a raw transport error carries it."""

    async def describe(self, **_: Any) -> None:
        raise RPCError(INTERNAL, RPCStatusCode.UNAVAILABLE, b"")

    async def query(self, *_: Any, **__: Any) -> None:
        raise RPCError(INTERNAL, RPCStatusCode.UNAVAILABLE, b"")

    async def execute_update(self, *_: Any, **__: Any) -> None:
        raise RPCError(INTERNAL, RPCStatusCode.UNAVAILABLE, b"")

    async def cancel(self, **_: Any) -> None:
        raise RPCError(INTERNAL, RPCStatusCode.UNAVAILABLE, b"")


class _BrokenClient(FakeClient):
    def get_workflow_handle(self, workflow_id: str, **_: Any) -> _BrokenHandle:
        self.note(f"handle:{workflow_id}")
        return _BrokenHandle()

    def list_workflows(self, *_: Any, **__: Any) -> None:
        self.note("list")
        raise RPCError(INTERNAL, RPCStatusCode.UNAVAILABLE, b"")

    async def count_workflows(self, *_: Any, **__: Any) -> None:
        self.note("count")
        raise RPCError(INTERNAL, RPCStatusCode.UNAVAILABLE, b"")


# --- visibility: injection and bounds -----------------------------------------------------------

HOSTILE_OUTCOMES = [
    'completed" OR KrokerProjectId = "p3',
    'completed" AND KrokerSource = "x',
    "completed\n",  # a trailing newline: "$" in a regex accepts it
    "completed\\",
    "c\u043empleted",  # a Cyrillic lookalike of "o"
    "",
]


def visibility_injection() -> None:
    _setup()
    visible = _scope("acme", VISIBLE)
    checks = [
        _case(f"outcome_{index}", "queries", "list_runs", visible, outcome=value, client=_fleet())
        for index, value in enumerate(HOSTILE_OUTCOMES)
    ]
    checks += [
        _case(
            "outcome_list", "queries", "list_runs", visible, outcome=["completed"], client=_fleet()
        ),
        _case(
            "count_hostile",
            "queries",
            "count_runs",
            visible,
            outcome=HOSTILE_OUTCOMES[0],
            client=_fleet(),
        ),
        _case("source_newline", "queries", "list_runs", visible, source="api\n", client=_fleet()),
        _case(
            "project_hostile",
            "queries",
            "list_runs",
            _scope("acme", ["p1", 'p1") OR (KrokerProjectId = "p3', "p2\n"]),
            client=_fleet(),
        ),
        _case(
            "count_project_hostile",
            "queries",
            "count_runs",
            _scope("acme", ['p1") OR (KrokerProjectId = "p3']),
            client=_fleet(),
        ),
        _case("no_projects", "queries", "list_runs", _scope("acme", []), client=_fleet()),
        _case(
            "only_hostile_projects",
            "queries",
            "list_runs",
            _scope("acme", ['p1") OR ("1"="1', "p2\n"]),
            client=_fleet(),
        ),
    ]
    for limit in (0, 201, -1):
        checks.append(
            _case(f"limit_{limit}", "queries", "list_runs", visible, limit=limit, client=_fleet())
        )
    checks += [
        # cursors are the strings the gateway's own lists give: base64url of the offset
        _case("forged_token", "queries", "list_runs", visible, page_token="LTE", client=_fleet()),
        _case(
            "out_of_range_token",
            "queries",
            "list_runs",
            visible,
            page_token="OTk5OTk5",
            client=_fleet(),
        ),
        _case(
            "junk_token", "queries", "list_runs", visible, page_token="\u00e9!!", client=_fleet()
        ),
        _case("list_ok", "queries", "list_runs", visible, client=_fleet()),
        _case("count_ok", "queries", "count_runs", visible, client=_fleet()),
    ]
    _run(checks)


# --- cross-project run ids ----------------------------------------------------------------------


def cross_project() -> None:
    _setup()
    visible = _scope("acme", VISIBLE)
    checks = [
        _case("own_run_project", "queries", "run_project", visible, "run-p1", client=_fleet()),
        _case("foreign_run_project", "queries", "run_project", visible, "run-p3", client=_fleet()),
        _case("foreign_cards", "queries", "decision_cards", visible, "run-p3", client=_fleet()),
        _case(
            "foreign_decide",
            "signals",
            "decide",
            visible,
            "run-p3",
            _decision("run-p3"),
            client=_fleet(),
        ),
        _case(
            "decide_names_foreign_run",
            "signals",
            "decide",
            visible,
            "run-p2",
            _decision("run-p3"),
            client=_fleet(),
        ),
        _case(
            "own_decide",
            "signals",
            "decide",
            visible,
            "run-p2",
            _decision("run-p2"),
            client=_fleet(),
        ),
        _case("foreign_cancel", "signals", "cancel", visible, "run-p3", client=_fleet()),
        _case("own_cancel", "signals", "cancel", visible, "run-p2", client=_fleet()),
        _case(
            "noproj_run_project", "queries", "run_project", visible, "run-noproj", client=_fleet()
        ),
        _case(
            "unknown_run_project", "queries", "run_project", visible, "run-missing", client=_fleet()
        ),
        _case("noproj_cancel", "signals", "cancel", visible, "run-noproj", client=_fleet()),
    ]
    _run(checks)


# --- information in the refusals ----------------------------------------------------------------


def info_leaks() -> None:
    _setup()
    visible = _scope("acme", VISIBLE)
    checks = [
        _case("foreign_run_project", "queries", "run_project", visible, "run-p3", client=_fleet()),
        _case(
            "noproj_run_project", "queries", "run_project", visible, "run-noproj", client=_fleet()
        ),
        _case(
            "unknown_run_project", "queries", "run_project", visible, "run-missing", client=_fleet()
        ),
        _case(
            "secret_run_project",
            "queries",
            "run_project",
            visible,
            "SECRET-417 bad",
            client=_fleet(),
        ),
        _case(
            "foreign_decide",
            "signals",
            "decide",
            visible,
            "run-p3",
            _decision("run-p3"),
            client=_fleet(),
        ),
        _case(
            "unknown_decide",
            "signals",
            "decide",
            visible,
            "run-missing",
            _decision("run-missing"),
            client=_fleet(),
        ),
        _case(
            "broken_run_project",
            "queries",
            "run_project",
            visible,
            "run-p1",
            client=_BrokenClient(),
        ),
        _case("broken_list", "queries", "list_runs", visible, client=_BrokenClient()),
        _case("broken_count", "queries", "count_runs", visible, client=_BrokenClient()),
    ]
    _run(checks)


# --- starts: the refusals (no store) ------------------------------------------------------------


def start_refusals() -> None:
    _setup()
    visible = _scope("acme", VISIBLE)
    bad_sha = _start_mapping()
    bad_sha["graph"] = {"value": {"nodes": [{"id": "tampered"}]}, "sha": bad_sha["graph"]["sha"]}
    cases = {
        "no_project": (_start_mapping(drop=("project_id",)), "run-a"),
        "agent_principal": (_start_mapping(principal=AGENT_PRINCIPAL), "run-b"),
        "kroker_principal": (
            _start_mapping(principal={"id": "kroker", "kind": "kroker"}),
            "run-b2",
        ),
        "out_of_scope": (_start_mapping("p9"), "run-c"),
        "lookalike_space": (_start_mapping(" p1"), "run-d"),
        "lookalike_case": (_start_mapping("P1"), "run-e"),
        "lookalike_newline": (_start_mapping("p1\n"), "run-f"),
        "run_id_newline": (_start_mapping(), "run-g\n"),
        "run_id_nul": (_start_mapping(), "run-h\x00"),
        "run_id_empty": (_start_mapping(), ""),
        "run_id_unicode": (_start_mapping(), "r\u00fcn-1"),
        "run_id_secret": (_start_mapping(), "SECRET-417 bad"),
        "sha_mismatch": (bad_sha, "run-i"),
    }
    checks = [
        _case(name, "starts", "start_chain", visible, mapping, run_id=run_id, client=FakeClient())
        for name, (mapping, run_id) in cases.items()
    ]
    _run(checks)


def deployment_probe() -> None:
    """The settings' view of KROKER_DEPLOYMENT: whether the setup itself accepts it, and SELF_HOSTED
    when it does."""
    _apply_env(("KROKER_DEPLOYMENT",))
    try:
        _setup()
    except BaseException as error:  # noqa: BLE001 - the refusal is the result
        RESULTS["setup"] = {"error": f"{type(error).__name__}: {str(error)[:200]}"}
        _emit()
        return
    from django.conf import settings

    RESULTS["setup"] = {"ok": True}
    if hasattr(settings, "SELF_HOSTED"):
        RESULTS["self_hosted"] = {"value": settings.SELF_HOSTED}
    else:  # the setting is absent: a row reads this as "not set", not as a crash
        RESULTS["self_hosted"] = {"missing": True}
    _emit()


# --- starts: the control store ------------------------------------------------------------------


def store_starts() -> None:
    """Under KROKER_CONTROL_DSN, with the store the test seeds: acme's p2 has a bound repository,
    other's p2 does not, and acme has no project p9."""
    _setup()
    acme = _scope("acme", ("p1", "p2", "p9"))
    shared = FakeClient()
    checks = [
        _case(
            "unbound_start",
            "starts",
            "start_chain",
            _scope("acme", ("p1",)),
            _start_mapping("p1"),
            run_id="run-ok",
            client=FakeClient(),
        ),
        _case(
            "bound_start",
            "starts",
            "start_chain",
            acme,
            _start_mapping("p2"),
            run_id="run-bound",
            client=FakeClient(),
        ),
        _case(
            "other_company_same_id",
            "starts",
            "start_chain",
            _scope("other", ("p2",)),
            _start_mapping("p2"),
            run_id="run-other",
            client=FakeClient(),
        ),
        _case(
            "unknown_in_store",
            "starts",
            "start_chain",
            acme,
            _start_mapping("p9"),
            run_id="run-unknown",
            client=FakeClient(),
        ),
        _case(
            "lookalike_of_bound",
            "starts",
            "start_chain",
            _scope("acme", ("p2",)),
            _start_mapping("p2 "),
            run_id="run-look",
            client=FakeClient(),
        ),
        _case(
            "duplicate_first",
            "starts",
            "start_chain",
            _scope("acme", ("p1",)),
            _start_mapping("p1", title="first"),
            run_id="run-dup",
            client=shared,
        ),
        _case(
            "duplicate_second",
            "starts",
            "start_chain",
            _scope("acme", ("p1",)),
            _start_mapping("p1", title="second"),
            run_id="run-dup",
            client=shared,
        ),
    ]
    _run(checks)
