"""Q501: the install drill. AS-ID-05 and AS-ID-06.

From nothing, the documented install runs; then two identity flows are held against the stack:

- AS-ID-05 (bootstrap): the one-time bootstrap link, spent by the first sign-in, makes the person
  who completes sign-in the company Owner. A second bootstrap with the same link is refused
  (`bootstrap_link_invalid`) and changes nothing. The audit log records the bootstrap.
- AS-ID-06 (invite, bundled identity provider): a person invited through projects_inviteMember
  follows the invite link and signs in with a local account through the same sign-in flow as the
  Owner. The invite email is caught by the SMTP sink (smtp_sink.py) once the mail settings name it.

Run-time bindings (each skip-named when absent):
- The install: docs/operations/production.md (T117) must exist; the drill then runs the install
  command (driver.INSTALL_COMMAND, the prod profile) after `down --volumes` for the kroker-qa
  project, so the install starts from nothing. The command's source is named in the driver; the
  drill does not invent it.
- `install-link.json` in the state directory (T117's installer): `{"bootstrap_token": "...",
  "owner_email": "..."}`.
- The bundled identity provider's local sign-in (T407), used through seed.BundledProvider: the same
  flow for the Owner and the invitee.
- `invite-links.json` (T407): `{"<email>": "<invite link>"}`, the link the bundled profile issues.
  The link leg needs it; the email leg reads the link from the sink instead.
- `mail.json` (T117's mail settings, ruling 8): `{"listen_port": <int>}`, the port the stack's
  mail settings name for the sink. Until it exists, the email leg is recorded as not run.

Recorded, not failed: the email leg while mail.json is absent (record_property "email_leg").
"""

from __future__ import annotations

import html
import json
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

import pytest
import yaml

from kroker_api.control_plane import projects
from tests.qa_track.stack import api, driver, seed
from tests.qa_track.stack.smtp_sink import HOST, SmtpSink, addressed_to

pytestmark = pytest.mark.qa_stack

REPO = driver.REPO_ROOT
COMPOSE_FILE = REPO / "docker-compose.yml"
PRODUCTION_DOC = REPO / "docs" / "operations" / "production.md"
MAX_AUDIT_PAGES = 50
INSTALL_LINK = driver.STATE_DIR / "install-link.json"
INVITE_LINKS = driver.STATE_DIR / "invite-links.json"
MAIL_FILE = driver.STATE_DIR / "mail.json"
INSTALL_TIMEOUT_SECONDS = 1800
TEARDOWN_TIMEOUT_SECONDS = 600
MAIL_WAIT_SECONDS = 60
PROJECT = "Billing"
BOOTSTRAP_REFUSED_CODE = "bootstrap_link_invalid"
BOOTSTRAP_PATH = "/bootstrap/owner"
EMAIL_NOT_RUN = (
    "not run: docs/operations/production.md does not name the mail settings yet (ruling 8, T117 "
    "revise); the link leg below still proves the flow"
)


# ---------------------------------------------------------------- artifacts and the install


def _json_or_skip(path: Path, unblock: str) -> Any:
    try:
        return seed.read_json(path, unblock=unblock, what=path.name)
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))


def _prod_profile_defined() -> bool:
    """Whether docker-compose.yml defines a service in the `prod` profile (M2). The install command
    runs `--profile prod`; without one it fails, which is not the install under test."""
    if not COMPOSE_FILE.is_file():
        return False
    document = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8")) or {}
    services = (document.get("services") or {}).values()
    return any("prod" in (service.get("profiles") or []) for service in services)


@pytest.fixture(scope="module")
def installed() -> str:
    """Runs the documented install from nothing and returns the stack's API origin. Every
    precondition is checked before the teardown, so a missing install is a skip, never a
    teardown of a stack that then cannot be rebuilt."""
    if not PRODUCTION_DOC.is_file():
        pytest.skip("T117: docs/operations/production.md is absent; the install is not documented")
    if not _prod_profile_defined():
        pytest.skip("M2: docker-compose.yml has no prod profile; the install command is undefined")
    down = subprocess.run(
        [*driver.TEARDOWN_COMMAND, "--volumes"],
        cwd=REPO,
        env=driver.compose_environment(),
        capture_output=True,
        text=True,
        timeout=TEARDOWN_TIMEOUT_SECONDS,
        check=False,
    )
    assert down.returncode == 0, f"the teardown before the install failed: {down.stderr[-400:]}"
    up = subprocess.run(
        list(driver.INSTALL_COMMAND),
        cwd=REPO,
        env=driver.compose_environment(),
        capture_output=True,
        text=True,
        timeout=INSTALL_TIMEOUT_SECONDS,
        check=False,
    )
    assert up.returncode == 0, f"the documented install failed: {up.stderr[-800:]}"
    outcome = driver.cmd_origin()
    if outcome.code != driver.EXIT_OK:
        pytest.skip(outcome.message)
    return outcome.message


@pytest.fixture(scope="module")
def install_link() -> dict[str, Any]:
    link = _json_or_skip(INSTALL_LINK, "T117")
    for key in ("bootstrap_token", "owner_email"):
        if not link.get(key):
            pytest.skip(f"T117: {INSTALL_LINK} names no {key!r}")
    return link


def _audit_entries(owner: api.Client, principal_id: str) -> list[dict[str, Any]]:
    """Every audit entry of one principal, following the cursor: a page-one read would miss a
    bootstrap entry that lands on a later page."""
    entries: list[dict[str, Any]] = []
    cursor: str | None = None
    for _ in range(MAX_AUDIT_PAGES):
        query = {"principal": principal_id}
        if cursor:
            query["cursor"] = cursor
        status, page = owner.call("GET", f"/audit?{urllib.parse.urlencode(query)}")
        assert status == 200, f"the audit log answered {status}: {page!r}"
        entries.extend(page.get("items", []))
        cursor = page.get("next_cursor")
        if not cursor:
            return entries
    pytest.fail(f"the audit log for {principal_id} has more than {MAX_AUDIT_PAGES} pages")


def _owner_session(base: str, email: str) -> api.Client:
    """The local sign-in of the bundled identity provider (T407), the same flow for every person."""
    provider = seed.BundledProvider()
    try:
        session = provider.sign_in(base, email)
        return api.Client(base, session=session, csrf=provider.csrf_token(base, session))
    except seed.SeedBlocked as blocked:
        pytest.skip(str(blocked))


# ---------------------------------------------------------------- AS-ID-05


def test_as_id_05(installed: str, install_link: dict[str, Any]) -> None:  # clause: AS-ID-05
    """AS-ID-05: the first bootstrap makes the signed-in person the company Owner; the second
    bootstrap with the same link is refused and changes nothing; the audit log records it."""
    anonymous = api.Client(installed)
    token = install_link["bootstrap_token"]
    status, created = anonymous.call(
        "POST", BOOTSTRAP_PATH, {"bootstrap_token": token}, key=str(uuid.uuid4())
    )
    assert status == 201, f"the bootstrap answered {status}, not 201: {created!r}"
    owner_id = created["id"]
    assert created["kind"] == "person" and owner_id.startswith("usr_"), created

    status, spent = anonymous.call(
        "POST", BOOTSTRAP_PATH, {"bootstrap_token": token}, key=str(uuid.uuid4())
    )
    assert status == 403, f"the spent link answered {status}, not 403: {spent!r}"
    assert spent.get("code") == BOOTSTRAP_REFUSED_CODE, f"the refusal is {spent!r}"
    # "Changes nothing": a refusal creates no principal, so the body names none.
    assert not {"id", "kind"} & set(spent), f"the refused bootstrap named a principal: {spent!r}"

    owner = _owner_session(installed, install_link["owner_email"])
    me = api.get_me(owner)
    assert me.principal.id == owner_id, (
        f"the signed-in person {me.principal.id} is not the bootstrapped Owner {owner_id}"
    )
    # Owner-only: a company-level read and a no-op company update (the same name) answer 200
    # for the Owner. The Owner's binding is the permission row company.update, owner: company_owner.
    company = owner.call("GET", "/company")
    assert company[0] == 200, f"the Owner could not read the company: {company!r}"
    status, body = owner.call("PATCH", "/company", {"name": company[1]["name"]})
    assert status == 200, f"the Owner could not update the company: {status} {body!r}"

    # FLAG: the contract names no audit action for the bootstrap, so the match is a substring of
    # "bootstrap". The exact action name belongs in the contract; until then the check is loose.
    actions = [entry.get("action", "") for entry in _audit_entries(owner, owner_id)]
    assert any("bootstrap" in action for action in actions), (
        f"the audit log records no bootstrap for {owner_id}: {actions}"
    )


# ---------------------------------------------------------------- AS-ID-06


def _invite_link(email: str) -> str:
    links = _json_or_skip(INVITE_LINKS, "T407")
    link = links.get(email)
    if not link:
        pytest.skip(f"T407: {INVITE_LINKS} names no invite link for {email}")
    return link


def _open_mail_sink() -> SmtpSink | None:
    """The sink the stack's mail settings name. It must listen BEFORE the invite is sent: the
    invite mail goes out during projects_inviteMember, and a sink opened afterwards never sees it.
    None while mail.json is absent (the email leg is then recorded as not run).

    FLAG for T117's doc: `listen_port` is chaos's own key name; T117 must name it. `listen_host` is
    optional: the sink binds loopback unless the mail settings name another address, because a
    containerised stack cannot reach 127.0.0.1 on the host."""
    if not MAIL_FILE.is_file():
        return None
    settings = json.loads(MAIL_FILE.read_text(encoding="utf-8"))
    port = settings.get("listen_port")
    if not isinstance(port, int):
        pytest.skip("T117: mail.json names no listen_port for the sink")
    return SmtpSink(host=settings.get("listen_host", HOST), port=port).start()


def _check_invite_mail(sink: SmtpSink | None, email: str, link: str, record: Any) -> None:
    """The email leg: the invite reached the sink and carries the link. The link is compared
    unescaped: an HTML part carries it as `&amp;`, which is the same link."""
    if sink is None:
        record("email_leg", EMAIL_NOT_RUN)
        return
    message = sink.wait_for(addressed_to(email), MAIL_WAIT_SECONDS)
    assert message is not None, f"no invite email reached the sink for {email}"
    assert link in html.unescape(message.body_text()), (
        "the invite email does not carry the invite link"
    )
    record("email_leg", "run: the invite email reached the sink and carries the link")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


def _follow_link_once(link: str) -> int:
    """One GET of the invite link, without following its redirect: the status it answers. Proxies
    from the environment are bypassed: a proxy would answer for the stack, not the link."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    try:
        with opener.open(link, timeout=30) as response:
            return int(response.status)
    except urllib.error.HTTPError as refusal:
        return int(refusal.code)


def test_as_id_06(  # clause: AS-ID-06
    installed: str,
    install_link: dict[str, Any],
    record_property: Any,
) -> None:
    """AS-ID-06: a person invited through projects_inviteMember follows the invite link and signs
    in with a local account through the same sign-in flow; the invitee is then a member of Billing
    in the role the invite named."""
    owner = _owner_session(installed, install_link["owner_email"])
    listing = owner.expect("GET", "/projects", projects.ProjectList, status=200)
    project_id = next((p.id for p in listing.items if p.name == PROJECT), None)
    if project_id is None:
        pytest.skip(f"T410: the project {PROJECT!r} is not in the install")

    tess = next(persona for persona in seed.ROSTER if persona.key == "tess")
    role = tess.memberships[PROJECT]
    sink = _open_mail_sink()
    try:
        invite = api.invite_member(owner, project_id, tess.email, role)
        assert invite.email == tess.email and invite.accepted_at is None, (
            f"the new invite is not open: {invite!r}"
        )
        link = _invite_link(tess.email)
        _check_invite_mail(sink, tess.email, link, record_property)
    finally:
        if sink is not None:
            sink.close()

    status = _follow_link_once(link)
    assert status in {200, 302, 303}, f"the invite link answered {status}"

    invitee = _owner_session(installed, tess.email)
    invitee_me = api.get_me(invitee)
    assert any(p.id == project_id for p in invitee_me.projects), (
        "the invitee's own view names no Billing membership"
    )

    members = owner.expect(
        "GET", f"/projects/{project_id}/members", projects.MemberList, status=200
    )
    member = next((m for m in members.items if m.person.id == invitee_me.principal.id), None)
    assert member is not None, "the invitee is not a member of Billing after signing in"
    assert member.role == role, f"the invitee's role is {member.role!r}, not {role!r}"
