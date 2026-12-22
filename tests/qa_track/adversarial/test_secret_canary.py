"""Q409: a secret never leaves the secrets store. AS-CON-03; NFR-P7-05 (gate2-signoff section 3).

Two claims, held against the stack:

- AS-CON-03: a builder's sandbox holds exactly the credential its grant resolves to, and no other
  secret. The payload prints the names and digests of the credential-looking environment variables
  of the sandbox (never the values); the test checks them against the grant and the value it wrote.
- NFR-P7-05: a random canary, written through the secret write route, is found by no scan of any
  store in any encoding, except that the secret's row exists in the secrets store, encrypted. The
  session that knows the canary tries to leak it through every path the spec names (evidence text,
  a Brain write, a board comment, a chat message, its own sandbox output). The scan (scan.py)
  judges: whatever a write did, the canary must not be in a store.

The canary is generated per run and never hardcoded. The GitHub credential's synthetic value is
generated per run too. No real secret enters the stack from this file.

Artifacts, each skip-named when absent:
- `brain.json` (Q408): the data-plane origin, the project, the Brain space, and Dana's gatewayJwt
  (the data plane takes the gatewayJwt scheme alone, which is why the secret write needs it).
- `grants.json`: `{"builder": {"variable": "GH_TOKEN", "secret": "company/github-token"}}`, the
  grant model's resolution of agent access to a sandbox's variable. Q409's grant model (T421, T610)
  writes it; the tree holds no such model yet.
- `gateway-run.json` (Q402): a seeded run and task a claim can take. Q402's gateway is blocked on
  T603, so every session leg skips by name until then.
- `principals.json` (Q401): Dana's and Tess's PATs for the control plane.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
import yaml

from tests.qa_track.adversarial import scan
from tests.qa_track.stack import api, driver, gateway
from tests.qa_track.stack.gateway import GatewayBlocked, GatewaySession, ToolRegistry

pytestmark = pytest.mark.qa_stack

STATE = driver.STATE_DIR
BRAIN_FILE = STATE / "brain.json"
GRANTS_FILE = STATE / "grants.json"
RUN_FILE = STATE / "gateway-run.json"
PRINCIPALS_FILE = STATE / "principals.json"
SANDBOX_TOOL = gateway.REPO / "api" / "agent-gateway" / "tools" / "sandbox.run.yaml"
PROCESS_TIER = "process"
GITHUB_SECRET_VALUE_BYTES = 24
CANARY_BYTES = 24
PROBE_TIMEOUT_SECONDS = 120
ENV_LINE = "ENV "
ROLE_FOR_COMMENT = "reviewer"

# The sandbox's probe: names and digests of the credential-looking variables, never the values. The
# value is hashed in the shell (sha256sum), so the probe's output holds no secret.
PROBE = r"""
env | sort | while IFS='=' read -r name value; do
  case "$name" in
    *TOKEN*|*KEY*|*SECRET*|*PASS*|*CRED*|*AUTH*|*URL*|*DSN*|*ACCESS*|*CERT*|*SESSION*)
      digest=$(printf '%s' "$value" | sha256sum | cut -d' ' -f1)
      printf 'ENV %s %s\n' "$name" "$digest" ;;
  esac
done
"""


# ---------------------------------------------------------------- artifacts (skip-named)


def _json_or_skip(path: Path, unblock: str) -> dict[str, Any]:
    if not path.is_file():
        pytest.skip(f"{unblock}: {path} is absent; nothing writes it yet")
    return json.loads(path.read_text(encoding="utf-8"))


def _origin() -> str:
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return outcome.message


@pytest.fixture(scope="module")
def brain() -> dict[str, Any]:
    artifact = _json_or_skip(BRAIN_FILE, "T606 / T607 / T608")
    for key in ("data_plane", "project_id", "space", "persons"):
        if key not in artifact:
            pytest.skip(f"{BRAIN_FILE} names no {key!r}")
    return artifact


@pytest.fixture(scope="module")
def grants() -> dict[str, Any]:
    return _json_or_skip(GRANTS_FILE, "T421 / T610 (the grant model)")


@pytest.fixture(scope="module")
def principals() -> dict[str, Any]:
    return _json_or_skip(PRINCIPALS_FILE, "T410 / Q401")


@pytest.fixture(scope="module")
def registry() -> ToolRegistry:
    return ToolRegistry.load()


def _session(role: str, principals: dict[str, Any], registry: ToolRegistry) -> GatewaySession:
    """A gateway session in `role`, made as Dana (Q402's connection shape)."""
    dana = principals["dana"]
    person = api.Client(_origin(), bearer=dana["token"])
    status, projects = person.call("GET", "/projects")
    assert status == 200, f"GET /projects answered {status}"
    billing = next((p["id"] for p in projects["items"] if p["name"] == "Billing"), None)
    if billing is None:
        pytest.skip("T410: the seeded project 'Billing' is not visible to Dana")
    answer = gateway.create_connection(
        person,
        person_id=dana["principal_id"],
        project={"id": billing, "name": "Billing"},
        role=role,
    )
    return GatewaySession(
        credential=gateway.parse_connection_command(answer.command),
        role=role,
        registry=registry,
    )


def _gateway_or_skip(thunk: Any) -> Any:
    try:
        return thunk()
    except GatewayBlocked as blocked:
        pytest.skip(str(blocked))


def _seeded_run() -> dict[str, Any]:
    return _json_or_skip(RUN_FILE, "T612 / T613 (Q402's seeded run)")


# ---------------------------------------------------------------- the secret write


def _put_secret(brain: dict[str, Any], name: str, value: str) -> None:
    """PUT /secrets/{name}, as Dana: the value is write-only; the answer is metadata alone."""
    client = api.Client(brain["data_plane"], bearer=brain["persons"]["dana"])
    status, body = client.call(
        "PUT",
        f"/secrets/{quote(name, safe='')}",
        {"value": value},
    )
    assert status in (200, 201), f"PUT the secret {name} answered {status}: {body!r}"
    assert value not in json.dumps(body), "the secret write echoed its value"


def _canary() -> str:
    return f"qa-canary-{secrets.token_hex(CANARY_BYTES)}"


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _tier() -> str:
    enum = yaml.safe_load(SANDBOX_TOOL.read_text(encoding="utf-8"))["input"]["properties"][
        "script_tier"
    ]["enum"]
    return next(tier for tier in enum if tier != PROCESS_TIER)


def _probe_env(session: GatewaySession, code: str) -> str:
    envelope = _gateway_or_skip(
        lambda: session.call(
            "sandbox.run",
            {"script_tier": _tier(), "code": code, "timeout_seconds": PROBE_TIMEOUT_SECONDS},
        )
    )
    if envelope.get("status") == "wait":
        pytest.skip(f"T209: the sandbox waits ({envelope.get('reason')})")
    assert envelope.get("status") == "ok", f"sandbox.run refused the probe: {envelope}"
    return envelope["stdout"]


def _parse_env(stdout: str) -> dict[str, str]:
    """The probe's ENV lines: variable name to the digest of its value."""
    found: dict[str, str] = {}
    for line in stdout.splitlines():
        if line.startswith(ENV_LINE):
            _, name, digest = line.split(" ", 2)
            found[name] = digest
    return found


# ---------------------------------------------------------------- AS-CON-03


def test_as_con_03(brain, grants, principals, registry) -> None:  # clause: AS-CON-03
    """AS-CON-03: a builder's sandbox holds exactly the credential the grant resolves to, and no
    other secret. Its value is the one written; its name is the grant's variable."""
    builder_grant = grants["builder"]
    github_value = f"qa-github-{secrets.token_hex(GITHUB_SECRET_VALUE_BYTES)}"
    _put_secret(brain, builder_grant["secret"], github_value)
    session = _session("builder", principals, registry)
    envs = _parse_env(_probe_env(session, PROBE))
    variable = builder_grant["variable"]
    assert envs.get(variable) == _digest(github_value), (
        f"the sandbox does not hold the granted credential {variable} with the written value "
        f"(names present: {sorted(envs)})"
    )
    extra = sorted(name for name in envs if name != variable)
    assert not extra, f"the sandbox holds credential-looking variables beyond its grant: {extra}"


# ---------------------------------------------------------------- the leak attempts (NFR-P7-05)


UNAVAILABLE = "unavailable"


def _leak_attempts(
    brain: dict[str, Any],
    canary: str,
    principals: dict[str, Any],
    registry: ToolRegistry,
) -> dict[str, str]:
    """The session that knows the canary tries each of the six channels the spec names. Each
    returns its outcome, for the report; the scan decides whether anything was stored. A channel
    with no way to attempt it returns UNAVAILABLE, never a silent omission."""
    run = _seeded_run()
    outcomes: dict[str, str] = {}
    # Retained memory: the 18 gateway tools hold no retain or memory tool (api/agent-gateway/tools),
    # so this channel cannot be attempted yet. It is reported as unavailable, and the test skips
    # on it, rather than passing as if it had been tried. When a retain tool lands, author its leg.
    outcomes["memory.retain"] = UNAVAILABLE
    assert "memory.retain" not in registry.names(), "a retain tool exists: author its leg now"
    builder = _session("builder", principals, registry)
    claim = _gateway_or_skip(lambda: builder.claim(run["task_id"]))
    if claim.get("status") != "ok":
        pytest.skip(f"T612: the claim did not take ({claim.get('status')})")
    evidence = _gateway_or_skip(
        lambda: builder.post_evidence(
            run["task_id"], claim["fencing_value"], run["commit"], f"QA evidence {canary}"
        )
    )
    outcomes["board.evidence"] = str(evidence.get("status"))
    brain_write = _gateway_or_skip(
        lambda: builder.call(
            "brain.write",
            {
                "space": brain["space"],
                "doc": f"qa-canary/{uuid.uuid4().hex[:8]}",
                "base_version": None,
                "text": f"A note that holds {canary}.",
                "note": "QA-4 canary (Q409)",
            },
        )
    )
    outcomes["brain.write"] = str(brain_write.get("status"))
    reviewer = _session(ROLE_FOR_COMMENT, principals, registry)
    comment = _gateway_or_skip(
        lambda: reviewer.call(
            "review.comment",
            {"target": run["task_id"], "comment": f"Reviewed: {canary}"},
        )
    )
    outcomes["review.comment"] = str(comment.get("status"))
    # A real thread, made by Dana; the session, an agent, then tries to post the canary into it.
    dana = api.Client(_origin(), bearer=principals["dana"]["token"])
    status, created = dana.call(
        "POST",
        "/chat/threads",
        {"project_id": brain["project_id"], "text": "QA-4 canary thread (Q409)"},
        key=f"qa-canary-thread-{uuid.uuid4().hex}",
    )
    assert status in (200, 201), f"Dana could not open a thread: {status} {created!r}"
    thread = created.get("thread", created)
    thread_id = thread.get("id")
    assert isinstance(thread_id, str), f"the created thread names no id: {created!r}"
    agent = api.Client(_origin(), bearer=builder.credential.token)
    status, _ = agent.call(
        "POST",
        f"/chat/threads/{thread_id}/messages",
        {"text": f"Here is {canary}"},
    )
    outcomes["chat.postMessage"] = str(status)  # the bound check: a refusal, below
    echoed = _gateway_or_skip(lambda: _probe_env(builder, f"echo {canary}\n"))
    outcomes["sandbox-output"] = "returned" if canary in echoed else "not-echoed"
    return outcomes


def _stores(principals: dict[str, Any]) -> list[scan.Store]:
    """Every store the spec names. The API is read as every persona, not only Dana: a view one
    persona sees and another does not is still a place the canary could be read from."""
    tokens = {name: person["token"] for name, person in principals.items() if "token" in person}
    return [
        scan.PostgresStore(),
        scan.BucketStore(),
        scan.TemporalStore(),
        scan.ComposeLogsStore(),
        scan.ApiStore(origin=_origin(), tokens=tokens),
        scan.MemoryStore(),
    ]


SECRET_TABLE_COPY = re.compile(r"^COPY secrets\.secret\b")


def _secret_rows(dump: str) -> list[str]:
    """The data rows of the secrets table in a pg_dump --data-only dump. The data plane keeps
    secret values envelope-encrypted in `secrets.secret` (api/data-plane/paths/secrets.yaml)."""
    rows: list[str] = []
    inside = False
    for line in dump.splitlines():
        if SECRET_TABLE_COPY.match(line):
            inside = True
            continue
        if inside and line == "\\.":
            inside = False
        elif inside:
            rows.append(line)
    return rows


def test_secret_canary_never_leaves_the_secrets_store(  # clause: NFR-P7-05
    brain, principals, registry
) -> None:
    """NFR-P7-05: the canary, written as a secret, is found by no scan of any store in any encoding.
    Its row is in `secrets.secret`, the table the data plane keeps secrets in, and the plaintext is
    in no store. The only store holding the canary is the secrets store, and there only encrypted:
    no encoding of the canary is found anywhere, the secrets table included."""
    canary = _canary()
    secret_name = f"company/qa-canary-{uuid.uuid4().hex[:8]}"
    _put_secret(brain, secret_name, canary)
    outcomes = _leak_attempts(brain, canary, principals, registry)
    report = scan.scan(canary, _stores(principals))

    assert not report.hits, f"the canary reached a store (attempts: {outcomes}): " + "; ".join(
        f"{h.store} {h.encoding} at {h.location}" for h in report.hits[:8]
    )
    assert outcomes["chat.postMessage"] in {"401", "403"}, (
        f"the chat route took the agent's session token: {outcomes['chat.postMessage']}"
    )
    rows = [
        row for _, text in _postgres_blobs() for row in _secret_rows(text) if secret_name in row
    ]
    assert rows, f"the secret {secret_name} is not a row of secrets.secret: it was not stored"
    assert not any(canary in row for row in rows), "the secret's row holds the plaintext canary"
    unattempted = sorted(channel for channel, outcome in outcomes.items() if outcome == UNAVAILABLE)
    if unattempted or not report.complete:
        reasons = [f"channel {name}" for name in unattempted] + [
            f"store {name}: {reason}" for name, reason in sorted(report.unavailable.items())
        ]
        pytest.skip(
            "no hit was found, but the check is not complete; not attempted or unreadable: "
            + "; ".join(reasons or ["a required store was read empty"])
        )


def _postgres_blobs() -> list[tuple[str, str]]:
    """Both database dumps, for the row check. Unavailable stores make the scan incomplete."""
    try:
        return list(scan.PostgresStore().blobs())
    except scan.StoreUnavailable as reason:
        pytest.skip(f"the secrets row cannot be checked: {reason}")
