"""027 T411 chaos: the child-interpreter probes behind test_gateway_token_chaos.py.

`gateway_world` seeds the T412 company (Billing, Search, Plain; six people, their memberships),
another company with one project, and three Brain spaces on Billing and Search. It then mints
gateway tokens through Django's test client, as the browser sends them: a session cookie, the CSRF
header, and a JSON body that is sometimes absent, sometimes hostile. Each answer is recorded whole.
The signing key is the PEM the test process wrote (KROKER_SIGNING_KEY_FILES), so the test can
verify the token it receives. Each request records its own answer; one missing route fails only its
rows.
"""

from __future__ import annotations

import importlib
import json
from typing import Any

from projects_chaos_probes import (  # noqa: F401 - the seed the T412 rows use
    BILLING,
    PEOPLE,
    PLAIN,
    SEARCH,
    _client,
    _company,
    _models,
    _scope,
    _seed_world,
    _services,
    _view,
)
from sign_in_probes import RESULTS, _emit, _setup  # noqa: F401 - the runner calls these

MINT = "/api/v1/gateway-tokens"
OTHER, OTHER_PROJECT = "company_other", "prj_other_01"
# id -> (project, protected, role_permissions keyed by the caller's role, as the contract words it)
SPACES: dict[str, tuple[str, bool, dict[str, list[str]]]] = {
    "spc_billing_notes": (
        BILLING,
        False,
        {
            "owner": ["brain.write", "brain.revert", "brain.quarantine"],
            "tech_lead": ["brain.write", "brain.revert"],
            "developer": ["brain.write", "brain.revert", "brain.quarantine"],
            "viewer": ["brain.write"],
        },
    ),
    "spc_billing_lab": (
        BILLING,
        True,
        {
            "owner": ["brain.write", "brain.revert", "brain.quarantine"],
            "tech_lead": ["brain.write", "brain.revert"],
            "developer": ["brain.write", "brain.revert", "brain.quarantine"],
            "viewer": ["brain.write"],
        },
    ),
    "spc_search_notes": (
        SEARCH,
        False,
        {
            "developer": ["brain.write", "brain.revert", "brain.quarantine"],
            "viewer": ["brain.write"],
        },
    ),
}


def _seed_extras() -> None:
    scoping = importlib.import_module("kroker_server.db.scoping")
    projects = importlib.import_module("kroker_server.apps.projects.models")
    access = importlib.import_module("kroker_server.apps.agent_access.models")
    other = scoping.Scope(OTHER, frozenset({OTHER_PROJECT, ""}))
    _models().Company.objects.create_in(other, id=OTHER, name="Other", licence_ref=None)
    projects.Project.objects.create_in(
        other, id=OTHER_PROJECT, name="Other", colour=None, description=""
    )
    scope = _scope()
    for space, (project, protected, matrix) in SPACES.items():
        access.BrainSpaceSetting.objects.create_in(
            scope,
            id=space,
            project=project,
            name=space,
            protected=protected,
            cap_mb=None,
            role_permissions=matrix,
        )


def _post(
    name: str,
    data: str,
    *,
    token: str | None = None,
    csrf: str | None = None,
    content_type: str = "application/json",
    **headers: str,
) -> None:
    if csrf is not None:
        headers["HTTP_X_CSRF_TOKEN"] = csrf
    response = _client(token).post(MINT, data=data, content_type=content_type, **headers)
    RESULTS[name] = _view(response)


def _body(**fields: Any) -> str:
    return json.dumps(fields)


def gateway_world() -> None:
    _seed_world()
    _seed_extras()
    services = _services()
    sessions = {person: services._open_session(person, "/") for person in PEOPLE}
    tok = {p: (s.session_token, s.csrf_token) for p, s in sessions.items()}
    RESULTS["secrets"] = [value for pair in tok.values() for value in pair]
    ann, bob, cara = tok["usr_ann"], tok["usr_bob"], tok["usr_cara"]
    olga, owen, dan = tok["usr_olga"], tok["usr_owen"], tok["usr_dan"]

    # who is asking: a refused caller gets no token, whatever it sends
    _post("anon", "{}")
    _post("ingest_bearer", "{}", HTTP_AUTHORIZATION="Bearer " + "i" * 32)
    _post("pat_bearer", "{}", HTTP_AUTHORIZATION="Bearer kpat_" + "a" * 40)
    _post("bogus_cookie", "{}", token="not-a-session")

    # the minting itself: an absent body means every project, an empty object the same
    _post("ann_all", "", token=ann[0], csrf=ann[1])
    _post("ann_all_json", "{}", token=ann[0], csrf=ann[1])
    _post("ann_billing_only", _body(project_ids=[BILLING]), token=ann[0], csrf=ann[1])
    _post("bob_all", "", token=bob[0], csrf=bob[1])
    _post("cara_all", "", token=cara[0], csrf=cara[1])
    _post("olga_all", "", token=olga[0], csrf=olga[1])
    _post("owen_all", "", token=owen[0], csrf=owen[1])
    _post("owen_billing", _body(project_ids=[BILLING]), token=owen[0], csrf=owen[1])
    _post("dan_all", "", token=dan[0], csrf=dan[1])
    _post("dan_billing", _body(project_ids=[BILLING]), token=dan[0], csrf=dan[1])

    # cross-site and forged writes: the CSRF token is required on every cookie write
    _post("ann_no_csrf", "{}", token=ann[0])
    _post("ann_wrong_csrf", "{}", token=ann[0], csrf=bob[1])
    _post("ann_text_plain", "{}", token=ann[0], content_type="text/plain")

    # a project the caller does not belong to, named alone, with another, or in another company
    _post("ann_plain", _body(project_ids=[PLAIN]), token=ann[0], csrf=ann[1])
    _post("ann_mixed", _body(project_ids=[BILLING, PLAIN]), token=ann[0], csrf=ann[1])
    _post("ann_other_company", _body(project_ids=[OTHER_PROJECT]), token=ann[0], csrf=ann[1])
    _post("ann_unknown", _body(project_ids=["prj_nope_99"]), token=ann[0], csrf=ann[1])

    # hostile bodies: refused, and no token
    _post("h_empty_list", _body(project_ids=[]), token=ann[0], csrf=ann[1])
    _post("h_name", _body(project_ids=["Billing"]), token=ann[0], csrf=ann[1])
    _post("h_string", _body(project_ids=BILLING), token=ann[0], csrf=ann[1])
    _post("h_extra_role", _body(project_ids=[BILLING], role="owner"), token=ann[0], csrf=ann[1])
    _post("h_array", "[]", token=ann[0], csrf=ann[1])
    _post("h_raw", "{not json", token=ann[0], csrf=ann[1])
    _post("h_nul", _body(project_ids=[BILLING + "\x00"]), token=ann[0], csrf=ann[1])
    _post("h_many", _body(project_ids=[BILLING] * 1000), token=ann[0], csrf=ann[1])

    # the wrong verb never answers with a token
    RESULTS["get_mint"] = _view(_client(ann[0]).get(MINT))
    RESULTS["get_mint_owen"] = _view(_client(owen[0]).get(MINT))
