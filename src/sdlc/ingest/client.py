"""The engine's client of the ingest API (027 T214, ``api/ingest/openapi.yaml``).

    async with IngestClient.from_env() as ingest:         in an activity or a service
        await ingest.post_hints([hint])
        grants = await ingest.get_agent_access("prj_a")

The data plane only ever calls out, with its installation token (concept.md §6.2). The
``published_*`` writes join this client in T511.

Retries. Only what may pass on its own (no connection, a time-out, 408, 429, 5xx), at most
``attempts`` tries with exponential backoff. ``post_audit`` writes a row and the document gives
it no idempotency key, so it is tried again only when the request certainly never left.

No error holds the token: each is built from the status and the problem document's ``code``
alone, and raised outside the ``except`` block that saw the library's own exception.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx

from ..contracts.hints import EventHint
from ..contracts.principals import Principal

URL_VAR = "KROKER_INGEST_URL"
TOKEN_VAR = "KROKER_INGEST_TOKEN"

# the path parameters' patterns, as the document writes them
_PROJECT_ID = re.compile(r"prj_[A-Za-z0-9_-]+")
_AUTOMATION_ID = re.compile(r"aut_[A-Za-z0-9_-]+")
_SESSION_ID = re.compile(r"ses_[A-Za-z0-9_-]+")
_SECRET_REF = re.compile(
    r"company/[a-z0-9][a-z0-9_-]*|project/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*"
)


class IngestError(Exception):
    """An ingest call that did not give its answer."""

    def __init__(self, message: str, status: int | None = None, code: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code


class IngestNotFound(IngestError):
    """404: the control plane knows no such thing."""


class IngestRefused(IngestError):
    """Another 4xx: the same request will be refused again."""


class IngestUnavailable(IngestError):
    """No answer, or one that says to try later."""


class IngestProtocolError(IngestError):
    """An answer the document does not give."""


class IngestConfigError(IngestError):
    """The environment does not say where the ingest API is, or who is calling."""


def _path_value(value: str, pattern: re.Pattern[str], name: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"{name} does not have the form the ingest API requires")
    return quote(value, safe="")


def _timestamp(at: datetime) -> str:
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("at must be timezone-aware")
    return at.isoformat()


def _problem_code(response: httpx.Response) -> str | None:
    try:
        body = response.json()
    except (ValueError, RecursionError):
        return None
    code = body.get("code") if isinstance(body, dict) else None
    return code if isinstance(code, str) else None


def _answer(response: httpx.Response, expected: int, what: str) -> dict[str, Any]:
    status = response.status_code
    if status == expected:
        body: Any = None
        try:
            body = response.json()
        except (ValueError, RecursionError):  # a body nested too deep is not an answer either
            body = None
        if isinstance(body, dict):
            return body
        raise IngestProtocolError(f"{what}: the answer is not a JSON object", status)
    code = _problem_code(response)
    message = f"{what}: HTTP {status}" + (f" ({code})" if code else "")
    if status == 404:
        raise IngestNotFound(message, status, code)
    if status in (408, 429) or status >= 500:
        raise IngestUnavailable(message, status, code)
    if status >= 400:
        raise IngestRefused(message, status, code)
    raise IngestProtocolError(message, status, code)


class IngestClient:
    """One method per operation of the ``hints`` and ``lookups`` tags."""

    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        timeout_s: float = 10.0,
        attempts: int = 3,
        backoff_s: float = 0.2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s
        self._attempts = max(1, attempts)
        self._backoff_s = backoff_s
        self._http = httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout_s,
            transport=transport,
            follow_redirects=False,
        )

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None, **kwargs: Any) -> IngestClient:
        environ = os.environ if env is None else env
        url = environ.get(URL_VAR, "").strip()
        token = environ.get(TOKEN_VAR, "").strip()
        if not url:
            raise IngestConfigError(f"{URL_VAR} is required")
        if not token:
            raise IngestConfigError(f"{TOKEN_VAR} is required")
        parsed: httpx.URL | None = None
        try:
            parsed = httpx.URL(url)
        except httpx.InvalidURL:
            parsed = None
        if parsed is None or parsed.scheme not in ("http", "https") or not parsed.host:
            raise IngestConfigError(f"{URL_VAR} must be an http or https URL")
        return cls(url, token, **kwargs)

    def __repr__(self) -> str:
        return f"IngestClient({httpx.URL(self._base_url).host!r})"

    async def __aenter__(self) -> IngestClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    # ----------------------------------------------------------------------------- hints

    async def post_hints(self, hints: Sequence[EventHint]) -> dict[str, Any]:
        if not hints:
            raise ValueError("a batch of event hints is not empty")
        batch = [hint.model_dump(mode="json", exclude_none=True) for hint in hints]
        return await self._post("hints_postHints", "/events", {"hints": batch}, 202)

    async def post_heartbeat(
        self, *, at: datetime, version: str, status: str, health: Mapping[str, Any]
    ) -> dict[str, Any]:
        body = {"at": _timestamp(at), "version": version, "status": status, "health": dict(health)}
        return await self._post("hints_postHeartbeat", "/heartbeat", body, 200)

    async def post_audit(
        self,
        *,
        principal: Principal,
        channel: str,
        action: str,
        object: str,
        at: datetime,
        project: str | None = None,
        policy_diff: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        body = {
            "principal": principal.model_dump(mode="json", exclude_none=True),
            "channel": channel,
            "action": action,
            "object": object,
            "at": _timestamp(at),
            "project": project,
            "policy_diff": None if policy_diff is None else dict(policy_diff),
        }
        return await self._post("hints_postAudit", "/audit", body, 201, repeatable=False)

    # --------------------------------------------------------------------------- lookups

    async def get_agent_access(self, project_id: str) -> dict[str, Any]:
        project = _path_value(project_id, _PROJECT_ID, "project_id")
        return await self._get("lookups_getAgentAccess", f"/projects/{project}/agent-access")

    async def resolve_secret_ref(self, ref: str) -> dict[str, Any]:
        """The reference's metadata; the value never crosses this channel (FR-CON-011)."""
        encoded = _path_value(ref, _SECRET_REF, "ref")
        return await self._get("lookups_resolveSecretRef", f"/secret-refs/{encoded}")

    async def get_run_as(self, automation_id: str) -> dict[str, Any]:
        automation = _path_value(automation_id, _AUTOMATION_ID, "automation_id")
        return await self._get("lookups_getRunAs", f"/automations/{automation}/run-as")

    async def get_agent_session(self, session_id: str) -> dict[str, Any]:
        session = _path_value(session_id, _SESSION_ID, "session_id")
        return await self._get("lookups_getAgentSession", f"/agent-sessions/{session}")

    async def get_brain_space_permissions(self, project_id: str) -> dict[str, Any]:
        project = _path_value(project_id, _PROJECT_ID, "project_id")
        return await self._get(
            "lookups_getBrainSpacePermissions", f"/projects/{project}/brain-spaces"
        )

    async def get_quota_settings(self, project_id: str) -> dict[str, Any]:
        project = _path_value(project_id, _PROJECT_ID, "project_id")
        return await self._get("lookups_getQuotaSettings", f"/projects/{project}/quotas")

    # ------------------------------------------------------------------------- transport

    async def get_jwks(self) -> dict[str, Any]:
        """The public keys of the API's gateway tokens (ADR-30; CR-P3-02 a)."""
        return await self._get("get_jwks", "/jwks")

    async def list_projects(self, ids: Sequence[str]) -> dict[str, Any]:
        """The refs of the projects that exist among `ids`, 1 to 100 of them (CR-P3-02 d)."""
        if not 0 < len(ids) <= 100:
            raise ValueError("list_projects takes 1 to 100 project ids")
        wanted = ",".join(_path_value(value, _PROJECT_ID, "project_id") for value in ids)
        return await self._get("list_projects", f"/projects?ids={wanted}")

    async def _get(self, what: str, path: str) -> dict[str, Any]:
        return await self._call(what, "GET", path, None, 200, repeatable=True)

    async def _post(
        self,
        what: str,
        path: str,
        body: Mapping[str, Any],
        expected: int,
        repeatable: bool = True,
    ) -> dict[str, Any]:
        content = json.dumps(body, allow_nan=False).encode("utf-8")  # fails before any send
        return await self._call(what, "POST", path, content, expected, repeatable=repeatable)

    async def _call(
        self,
        what: str,
        method: str,
        path: str,
        content: bytes | None,
        expected: int,
        *,
        repeatable: bool,
    ) -> dict[str, Any]:
        headers = {} if content is None else {"Content-Type": "application/json"}
        attempt = 1
        while True:
            never_sent = False
            failure: IngestError
            try:
                # httpx bounds each read and write; this bounds the whole try
                async with asyncio.timeout(self._timeout_s):
                    response = await self._http.request(
                        method, self._base_url + path, content=content, headers=headers
                    )
                return _answer(response, expected, what)
            except IngestUnavailable as exc:
                failure = exc.with_traceback(None)
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                never_sent = True
                failure = IngestUnavailable(f"{what}: {type(exc).__name__}")
            except (httpx.TransportError, TimeoutError) as exc:
                failure = IngestUnavailable(f"{what}: {type(exc).__name__}")
            except httpx.HTTPError as exc:  # a body that cannot be decoded, and the like
                failure = IngestProtocolError(f"{what}: {type(exc).__name__}")
            if (
                not isinstance(failure, IngestUnavailable)
                or attempt >= self._attempts
                or not (repeatable or never_sent)
            ):
                raise failure
            await asyncio.sleep(self._backoff_s * 2 ** (attempt - 1))
            attempt += 1
