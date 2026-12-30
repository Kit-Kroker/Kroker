"""027 T411: the child-interpreter probe behind test_gateway_token.py.

The company, people and memberships are projects_probes' (Ann: tech_lead on BILLING, developer on
SEARCH; Owen: the company Owner with no row; Dan: no membership). This adds the Brain spaces the
grants are computed from, then mints gateway tokens through Django's test client under /api/v1,
each request as its row names it. The probe also records the public signing key set the token is
verified against (the key the first signing key of apps/ingest/keys gives).
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from typing import Any

from projects_probes import (  # noqa: F401 - the kit calls _setup and _emit on this module
    BASE,
    BILLING,
    PLAIN,
    RESULTS,
    SEARCH,
    _all,
    _client,
    _emit,
    _seed_world,
    _services,
    _setup,
    _view,
)

MINT = f"{BASE}/gateway-tokens"
INGEST_TOKEN = os.environ.get("KROKER_INGEST_TOKEN", "")
SPACES = (
    # id, project, protected, role_permissions
    ("spc_how", BILLING, False, {"tech_lead": ["brain.write", "brain.revert"]}),
    ("spc_decisions", BILLING, True,
     {"tech_lead": ["brain.write", "brain.revert", "brain.quarantine"]}),
    ("spc_empty", BILLING, False, {"developer": ["brain.write"]}),
    ("spc_search", SEARCH, False, {"developer": ["brain.write", "brain.quarantine"]}),
    ("spc_plain", PLAIN, False, {"tech_lead": ["brain.write"]}),
)  # fmt: skip


def _seed_spaces() -> None:
    from kroker_server.apps.agent_access.models import BrainSpaceSetting

    for row_id, project, protected, roles in SPACES:
        BrainSpaceSetting.objects.create_in(
            _all(), id=row_id, project=project, name=row_id, protected=protected, cap_mb=None,
            role_permissions=roles,
        )  # fmt: skip


def _mint(
    name: str,
    *,
    token: str | None = None,
    csrf: str | None = None,
    body: Any = None,
    bearer: str | None = None,
) -> dict[str, Any]:
    """One POST to /gateway-tokens, as a client sends it; the view of the answer under `name`."""
    headers: dict[str, str] = {}
    if csrf is not None:
        headers["HTTP_X_CSRF_TOKEN"] = csrf
    if bearer is not None:
        headers["HTTP_AUTHORIZATION"] = f"Bearer {bearer}"
    client = _client(token)
    if body is None:
        response = client.post(MINT, **headers)  # an omitted body, not an empty one
    else:
        payload = json.dumps(body)
        response = client.post(MINT, data=payload, content_type="application/json", **headers)
    RESULTS[name] = _view(response)
    return RESULTS[name]


def gateway_token_world() -> None:
    _seed_world()
    _seed_spaces()
    RESULTS["now"] = datetime.now(UTC).isoformat()
    from kroker_server.apps.ingest.keys import jwk_set

    RESULTS["signing"] = jwk_set()
    signed = {
        person: _services()._open_session(person, "/")
        for person in ("usr_ann", "usr_owen", "usr_dan")
    }  # fmt: skip
    tok = {person: value.session_token for person, value in signed.items()}
    csrf = {person: value.csrf_token for person, value in signed.items()}

    _mint("m_anon")
    _mint("m_bearer", bearer=INGEST_TOKEN or "t411-no-token-configured-x")
    _mint("m_no_csrf", token=tok["usr_ann"])
    _mint("m_ann_all", token=tok["usr_ann"], csrf=csrf["usr_ann"])
    _mint("m_ann_billing", token=tok["usr_ann"], csrf=csrf["usr_ann"],
          body={"project_ids": [BILLING]})  # fmt: skip
    _mint("m_ann_plain", token=tok["usr_ann"], csrf=csrf["usr_ann"],
          body={"project_ids": [PLAIN]})  # fmt: skip
    _mint("m_ann_empty", token=tok["usr_ann"], csrf=csrf["usr_ann"], body={"project_ids": []})
    _mint("m_ann_bad_id", token=tok["usr_ann"], csrf=csrf["usr_ann"],
          body={"project_ids": ["usr_ann"]})  # fmt: skip
    _mint("m_owen", token=tok["usr_owen"], csrf=csrf["usr_owen"])
    _mint("m_owen_named", token=tok["usr_owen"], csrf=csrf["usr_owen"],
          body={"project_ids": [BILLING]})  # fmt: skip
    _mint("m_dan", token=tok["usr_dan"], csrf=csrf["usr_dan"])
