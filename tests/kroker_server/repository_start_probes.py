"""CR-P3-05 probes: the chain start's company and repository, run in a child interpreter.

Each probe sets Django up from the environment (control_probes._setup) and calls the real
`start_chain` once per case, with a fresh fake Temporal client, against the control store the
row seeded (KROKER_CONTROL_DSN). Every case's outcome is one JSON entry in RESULTS: what it
returned, the problem it raised, and what the fake client was asked to start.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Any

from control_probes import RESULTS, _emit, _setup
from run_gateway_kit import FakeClient

BOUND = "https://git.example.test/o/bound.git"
SECOND_BOUND = "git@git.example.test:o/second.git"
UNBOUND = "https://git.example.test/o/other.git"


def _canonical_sha(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _mapping(
    project: str = "p1",
    *,
    company: str | None = "acme",
    repository: dict | None = None,
    base_branch: str = "main",
) -> dict[str, Any]:
    """A chain start as a starter's client writes it (the gateway reads it as a mapping)."""
    from sdlc.core.models import PipelineConfig

    config = {"config": PipelineConfig().model_dump(mode="json"), "roles": {}}
    graph = {"nodes": []}
    mapping: dict[str, Any] = {
        "project_id": project,
        "principal": {"id": "usr_cr05", "kind": "person"},
        "mode": "chain",
        "source": "api",
        "external_ref": None,
        "title": "Repository 05",
        "description": "Build a small thing.",
        "channel": "browser",
        "graph": {"value": graph, "sha": _canonical_sha(graph)},
        "agent_config": {"value": config, "sha": _canonical_sha(config)},
        "agent_overrides": {"value": {}, "sha": _canonical_sha({})},
        "budget_usd": None,
        "gate_overrides": {},
    }
    if company is not None:
        mapping["company_id"] = company
    if repository is not None:
        mapping["repository"] = repository
    return mapping


def _repo(url: str, branch: str = "main") -> dict[str, str]:
    return {"url": url, "base_branch": branch}


CASES: dict[str, tuple[str, dict[str, Any]]] = {
    # (project, mapping)
    "greenfield_unbound": ("p1", _mapping("p1")),
    "wrong_company": ("p1", _mapping("p1", company="other")),
    "company_omitted": ("p1", _mapping("p1", company=None)),
    "bound_match": ("p2", _mapping("p2", repository=_repo(BOUND))),
    "bound_second_match": ("p2", _mapping("p2", repository=_repo(SECOND_BOUND))),
    "bound_mismatch": ("p2", _mapping("p2", repository=_repo(UNBOUND))),
    "bound_greenfield": ("p2", _mapping("p2")),
    "unbound_with_repository": ("p1", _mapping("p1", repository=_repo(BOUND))),
    "bound_password": (
        "p2",
        _mapping("p2", repository=_repo("https://u:pw-SECRET-cr05@git.example.test/o/b.git")),
    ),
    "bound_file_url": ("p2", _mapping("p2", repository=_repo("file:///srv/repos/x"))),
    "bound_hostile_branch": ("p2", _mapping("p2", repository=_repo(BOUND, "-x"))),
    "bound_branch_with_space": ("p2", _mapping("p2", repository=_repo(BOUND, "a b"))),
}


async def _run(name: str, project: str, mapping: dict[str, Any]) -> dict[str, Any]:
    from kroker_server.db.scoping import Scope
    from kroker_server.http.problems import ApiProblem
    from kroker_server.run_gateway.starts import start_chain

    scope = Scope("acme", frozenset({"p1", "p2"}))
    client = FakeClient()
    try:
        value = await start_chain(scope, mapping, run_id=f"run-{name}", client=client)
        outcome: dict[str, Any] = {"returned": value}
    except ApiProblem as problem:
        outcome = {
            "problem": {"status": problem.status, "code": problem.code, "detail": problem.detail}
        }
    except Exception as error:  # noqa: BLE001 - the outcome is what the row reads
        outcome = {"raised": f"{type(error).__name__}: {str(error)[:300]}"}
    outcome["started"] = [call["id"] for call in client.started]
    outcome["project"] = project
    return outcome


def starts() -> None:
    """Every case, in one child: one event loop, one store connection."""
    _setup()

    async def go() -> None:
        for name, (project, mapping) in CASES.items():
            RESULTS[name] = await _run(name, project, mapping)

    asyncio.run(go())
    _emit()
