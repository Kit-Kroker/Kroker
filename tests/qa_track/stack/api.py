"""Q401: the API-call helpers the seed and the stack-tier tests share.

Built on `kroker_api`, the generated contract DTOs (api/control-plane, allowed for the QA track by
AGENTS.md). Nothing here imports `sdlc`: the stack is reached over HTTP with the origin and the
tokens the driver wrote to /var/tmp/kroker-qa.

Each helper sends the request the contract names, validates the answer with the matching DTO, and
raises `ApiError` with the status and body on any refusal, so a caller never reads a refused answer
as a success. The opener ignores the environment's proxies: the stack's origin is local.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel

from kroker_api.control_plane import core, identity, projects

API_PREFIX = "/api/v1"
TIMEOUT_SECONDS = 30
WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
SESSION_COOKIE = "kroker_session"

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
Model = TypeVar("Model", bound=BaseModel)


class ApiError(Exception):
    """A refusal or a failure from the API: the status and the decoded body, never a success."""

    def __init__(self, method: str, path: str, status: int, body: Any) -> None:
        self.method = method
        self.path = path
        self.status = status
        self.body = body
        code = body.get("code") if isinstance(body, dict) else None
        super().__init__(f"{method} {path} answered {status} ({code or 'no code'}): {body!r}")


def _decode(raw: bytes) -> Any:
    text = raw.decode("utf-8", errors="replace")
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return {"raw": text}


@dataclass
class Client:
    """One caller: the origin, and whichever credentials it holds. A session cookie and its CSRF
    token travel with every write; a bearer token travels as `Authorization`."""

    base_url: str
    bearer: str | None = None
    session: str | None = None
    csrf: str | None = None
    headers: dict[str, str] = field(default_factory=dict)

    def call(
        self,
        method: str,
        path: str,
        body: Mapping[str, Any] | BaseModel | None = None,
        *,
        key: str | None = None,
    ) -> tuple[int, Any]:
        """One request. Returns (status, decoded body); a refusal is returned, not raised."""
        headers = {"Accept": "application/json", **self.headers}
        if self.bearer is not None:
            headers["Authorization"] = f"Bearer {self.bearer}"
        if self.session is not None:
            headers["Cookie"] = f"{SESSION_COOKIE}={self.session}"
        if method in WRITE_METHODS and self.csrf is not None:
            headers["X-CSRF-Token"] = self.csrf
        if key is not None:
            headers["Idempotency-Key"] = key
        data = None
        if body is not None:
            payload = body.model_dump(mode="json") if isinstance(body, BaseModel) else dict(body)
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            self.base_url.rstrip("/") + API_PREFIX + path,
            data=data,
            method=method,
            headers=headers,
        )
        try:
            with _OPENER.open(request, timeout=TIMEOUT_SECONDS) as response:
                return response.status, _decode(response.read())
        except urllib.error.HTTPError as error:
            return error.code, _decode(error.read())

    def expect(
        self,
        method: str,
        path: str,
        answer: type[Model],
        body: Mapping[str, Any] | BaseModel | None = None,
        *,
        status: int,
        key: str | None = None,
    ) -> Model:
        """One request that must answer `status`, validated as `answer`; anything else raises."""
        got, decoded = self.call(method, path, body, key=key)
        if got != status:
            raise ApiError(method, path, got, decoded)
        return answer.model_validate(decoded)


def get_me(client: Client) -> identity.Me:
    """identity_getMe: the caller's principal and projects."""
    return client.expect("GET", "/me", identity.Me, status=200)


def bootstrap_owner(client: Client, bootstrap_token: str, key: str) -> core.Principal:
    """identity_bootstrapOwner: the installer becomes the company Owner. The link is single-use."""
    request = identity.BootstrapOwnerRequest(bootstrap_token=bootstrap_token)
    return client.expect("POST", "/bootstrap/owner", core.Principal, request, status=201, key=key)


def create_project(client: Client, name: str) -> core.ProjectRef:
    """projects_createProject: the caller becomes the project's Owner."""
    request = projects.ProjectCreateRequest(name=name)
    return client.expect("POST", "/projects", core.ProjectRef, request, status=201)


def invite_member(client: Client, project_id: str, email: str, role: str) -> projects.Invite:
    """projects_inviteMember: an invite for an email, naming the role the person gets."""
    request = projects.InviteRequest(email=email, role=role)
    return client.expect(
        "POST", f"/projects/{project_id}/members", projects.Invite, request, status=201
    )


def create_pat(
    client: Client,
    name: str,
    project_scope: list[str],
    expires_at: str,
    *,
    decision_scope: bool = False,
) -> identity.PatCreated:
    """identity_createPat: a personal access token for the caller; its secret is shown once."""
    request = identity.PatCreateRequest(
        name=name,
        project_scope=project_scope,
        expires_at=expires_at,
        decision_scope=decision_scope,
    )
    return client.expect("POST", "/me/pats", identity.PatCreated, request, status=201)


def origin_of(stack: Mapping[str, Any]) -> str:
    """The API origin in stack.json: its `baseURL`, the key target.ts reads."""
    base = stack.get("baseURL")
    if not isinstance(base, str) or not base.startswith("http"):
        raise ValueError(f"stack.json has no HTTP baseURL: {stack!r}")
    return base
