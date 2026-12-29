"""027 T215 (stage BE-4): a sandbox gets exactly its task's secrets, round B (edge and chaos cases).

The contract is .workspace/tmp/be4/t215/contract.md. Round A (test_environment.py) pins the happy
paths, the precedence of the project ref over the company ref, the bound check, the fail-closed
propagation of the common errors, and the worker's leaks. This file attacks the edges: project ids
and tool names that try to leave the ref template; company refs whose binding is a near miss or a
substring; level values that mean "none" in other spellings; grants for a near-miss role; errors
round A does not raise (timeouts, connection errors, failures on the company fallback); garbage in
the access payload; what the logs hold at every level; two tasks running at once; and the worker's
other secrets (GITHUB_TOKEN, AWS and OpenAI keys) against the shell runner and the harness.

Readings where the contract is silent, each stated where it is used:
- A project id that is not one plain path segment is refused: the call raises, or it returns an
  empty environment, and no ref built from it reaches the backend.
- A grant whose level is missing, None, or any spelling of "none" is no grant (fail closed).
- A garbage access payload gives an empty environment or an error, never a value.

Every test is RED until the feature lands: sdlc.sandbox.environment does not exist yet, and the
shell runner and harness still take the worker's environment. The sdlc modules are imported inside
the helpers and the tests, so each test is judged on its own. The ingest and secrets backends are
fakes with the methods the contract names.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

import pytest

PROJECT = "prj_billing"
ROLE = "builder"
GH = "gh-value-t215-chaos"
OTHER_GH = "gh-value-of-another-project"
WORKER_GH = "worker-gh-t215-chaos"
WORKER_AWS = "worker-aws-t215-chaos"
WORKER_OPENAI = "worker-openai-t215-chaos"
NAME_SHAPE = re.compile(r"^(project/[A-Za-z0-9_-]+/[a-z]+|company/[a-z]+)$")
_UNSET: Any = object()


# ------------------------------------------------------------------------------ fakes


class FakeIngest:
    """The ingest client's two lookups. ``payload`` replaces the access answer when given."""

    def __init__(
        self,
        grants: list[Any] | None = None,
        refs: dict[str, Any] | None = None,
        *,
        payload: Any = _UNSET,
        access_error: Exception | None = None,
    ) -> None:
        self.grants = list(grants or [])
        self.refs = dict(refs or {})
        self.payload = payload
        self.access_error = access_error
        self.resolved: list[str] = []

    async def get_agent_access(self, project_id: str) -> Any:
        if self.access_error is not None:
            raise self.access_error
        if self.payload is not _UNSET:
            return self.payload
        return {"project_id": project_id, "items": list(self.grants)}

    async def resolve_secret_ref(self, ref: str) -> dict[str, Any]:
        self.resolved.append(ref)
        found = self.refs.get(ref)
        if isinstance(found, Exception):
            raise found
        if found is None:
            from sdlc.ingest.client import IngestNotFound

            raise IngestNotFound(f"no secret reference {ref}", status=404)
        return found


class FakeSecrets:
    """The secrets backend's ``get``, with a record of every name asked for."""

    def __init__(
        self, values: dict[str, str] | None = None, errors: dict[str, Exception] | None = None
    ) -> None:
        self.values = dict(values or {})
        self.errors = dict(errors or {})
        self.names: list[str] = []

    def get(self, name: str) -> str:
        self.names.append(name)
        if name in self.errors:
            raise self.errors[name]
        if name not in self.values:
            from sdlc.secrets.backend import SecretNotFound

            raise SecretNotFound(name)
        return self.values[name]


def _grant(tool: str, role: str = ROLE, level: Any = "write") -> dict[str, Any]:
    return {"agent_role": role, "tool": tool, "level": level}


def _ref(tool: str, project: str = PROJECT) -> str:
    return f"project/{project}/{tool}"


def _bound(*projects: Any) -> dict[str, Any]:
    return {"bound_projects": list(projects)}


def _env(
    ingest: FakeIngest, secrets: FakeSecrets, project: str = PROJECT, role: str = ROLE
) -> dict[str, str]:
    from sdlc.sandbox.environment import task_environment

    return asyncio.run(task_environment(project, role, ingest=ingest, secrets=secrets))


def _env_or_error(ingest: FakeIngest, secrets: FakeSecrets, project: str) -> dict[str, str] | None:
    """The environment, or None when the call raised. Any error is a fail-closed answer. The
    import is outside the try: a missing module must fail the test, not look like an error."""
    from sdlc.sandbox.environment import task_environment

    try:
        return asyncio.run(task_environment(project, ROLE, ingest=ingest, secrets=secrets))
    except Exception:  # noqa: BLE001 -- either answer is fail closed; the test judges which
        return None


# ------------------------------------------------------------------------------ cross-project


@pytest.mark.parametrize(
    "project",
    ["prj/../prj_other", "prj_billing/x", "", " prj_billing", "prj_billing\n", "prj_b/../../x"],
)
def test_x01_a_project_id_that_is_not_one_plain_segment_reaches_no_other_ref(project: str) -> None:
    """A hostile project id must not build a ref that the backend could resolve elsewhere."""
    ingest = FakeIngest(
        [_grant("github")],
        {_ref("github", project): _bound(project), "company/github": _bound(project)},
    )
    secrets = FakeSecrets({_ref("github", project): OTHER_GH, "company/github": OTHER_GH})
    env = _env_or_error(ingest, secrets, project)
    assert env in (None, {}), "no value comes from a hostile id"
    assert all(NAME_SHAPE.match(name) for name in ingest.resolved), ingest.resolved
    assert all(NAME_SHAPE.match(name) for name in secrets.names), secrets.names


@pytest.mark.parametrize(
    "bound",
    [["prj_billing2"], ["prj_billin"], ["PRJ_BILLING"], ["prj_billing "]],
)
def test_x02_a_company_binding_that_only_nearly_matches_the_project_is_not_used(
    caplog: pytest.LogCaptureFixture, bound: list[str]
) -> None:
    ingest = FakeIngest(
        [_grant("github")],
        {_ref("github"): None, "company/github": _bound(*bound)},
    )
    secrets = FakeSecrets({"company/github": GH})
    with caplog.at_level(logging.WARNING):
        assert _env(ingest, secrets) == {}
    assert "company/github" not in secrets.names, "the company value is never read"


def test_x03_a_bound_projects_string_that_contains_the_project_is_not_a_binding() -> None:
    """A substring check on a string holding 'prj_billing_old' must not count as a binding."""
    ingest = FakeIngest(
        [_grant("github")],
        {_ref("github"): None, "company/github": {"bound_projects": "prj_billing_old"}},
    )
    secrets = FakeSecrets({"company/github": GH})
    assert _env(ingest, secrets) == {}
    assert "company/github" not in secrets.names


def test_x04_two_tasks_running_at_once_each_get_only_their_own_values() -> None:
    from sdlc.sandbox.environment import task_environment

    ingest = FakeIngest(
        [_grant("github")],
        {_ref("github", "prj_a"): _bound("prj_a"), _ref("github", "prj_b"): _bound("prj_b")},
    )
    secrets = FakeSecrets({_ref("github", "prj_a"): "A-VALUE", _ref("github", "prj_b"): "B-VALUE"})

    async def both() -> tuple[dict[str, str], dict[str, str]]:
        return await asyncio.gather(
            task_environment("prj_a", ROLE, ingest=ingest, secrets=secrets),
            task_environment("prj_b", ROLE, ingest=ingest, secrets=secrets),
        )

    env_a, env_b = asyncio.run(both())
    assert env_a == {"GITHUB_TOKEN": "A-VALUE"}
    assert env_b == {"GITHUB_TOKEN": "B-VALUE"}


# ------------------------------------------------------------------------------ unbound company


@pytest.mark.parametrize(
    "binding",
    [{}, {"bound_projects": None}, {"bound_projects": []}, {"bound_projects": [None]}],
)
def test_u01_a_company_ref_with_no_usable_binding_is_not_used(binding: dict[str, Any]) -> None:
    ingest = FakeIngest([_grant("github")], {_ref("github"): None, "company/github": binding})
    secrets = FakeSecrets({"company/github": GH})
    assert _env(ingest, secrets) == {}
    assert "company/github" not in secrets.names


def test_u02_the_project_ref_is_not_subject_to_the_company_binding_rule() -> None:
    """The bound check is the company ref's alone: a project ref bound to no one still counts."""
    ingest = FakeIngest([_grant("github")], {_ref("github"): {"bound_projects": []}})
    secrets = FakeSecrets({_ref("github"): GH})
    assert _env(ingest, secrets) == {"GITHUB_TOKEN": GH}


# ------------------------------------------------------------------------------ level none


@pytest.mark.parametrize("level", ["NONE", "None", " none", "", None])
def test_l01_a_grant_at_a_spelling_of_none_is_no_grant(level: Any) -> None:
    ingest = FakeIngest([_grant("github", level=level)], {_ref("github"): {}})
    secrets = FakeSecrets({_ref("github"): GH})
    assert _env(ingest, secrets) == {}
    assert ingest.resolved == [], "no reference is resolved for a grant at none"


def test_l02_a_grant_with_no_level_key_is_no_grant() -> None:
    ingest = FakeIngest([{"agent_role": ROLE, "tool": "github"}], {_ref("github"): {}})
    secrets = FakeSecrets({_ref("github"): GH})
    assert _env(ingest, secrets) == {}
    assert ingest.resolved == []


def test_l03_a_none_grant_does_not_hide_a_write_grant_for_the_same_tool() -> None:
    ingest = FakeIngest(
        [_grant("github", level="none"), _grant("github", level="write")],
        {_ref("github"): {}},
    )
    secrets = FakeSecrets({_ref("github"): GH})
    assert _env(ingest, secrets) == {"GITHUB_TOKEN": GH}


# ------------------------------------------------------------------------------ other role


@pytest.mark.parametrize("role", ["Builder", "builder-2", "builder/x", "builde", "", None])
def test_r01_a_grant_for_a_near_miss_role_is_not_this_agents_grant(role: Any) -> None:
    ingest = FakeIngest([{"agent_role": role, "tool": "github", "level": "write"}], {})
    secrets = FakeSecrets({_ref("github"): GH})
    assert _env(ingest, secrets) == {}
    assert ingest.resolved == [], "another role's grant resolves no reference"


def test_r02_a_grant_with_no_role_key_is_not_this_agents_grant() -> None:
    ingest = FakeIngest([{"tool": "github", "level": "write"}], {_ref("github"): {}})
    secrets = FakeSecrets({_ref("github"): GH})
    assert _env(ingest, secrets) == {}


# ------------------------------------------------------------------------------ ingest and secrets


@pytest.mark.parametrize(
    "error", [RuntimeError("boom"), TimeoutError("slow"), ConnectionError("x")]
)
def test_f01_an_unexpected_error_on_a_second_tool_fails_the_whole_environment(
    error: Exception,
) -> None:
    ingest = FakeIngest(
        [_grant("github"), _grant("slack")],
        {_ref("github"): _bound(PROJECT), _ref("slack"): error},
    )
    secrets = FakeSecrets({_ref("github"): GH})
    with pytest.raises(type(error)):
        _env(ingest, secrets)


@pytest.mark.parametrize("error", [TimeoutError("slow"), ConnectionError("down")])
def test_f02_an_error_on_the_company_fallback_is_not_swallowed_as_not_found(
    error: Exception,
) -> None:
    ingest = FakeIngest(
        [_grant("github")],
        {_ref("github"): None, "company/github": error},
    )
    secrets = FakeSecrets({"company/github": GH})
    with pytest.raises(type(error)):
        _env(ingest, secrets)


@pytest.mark.parametrize("error", [TimeoutError("slow"), ConnectionError("down")])
def test_f03_an_access_lookup_timeout_or_drop_propagates(error: Exception) -> None:
    ingest = FakeIngest(access_error=error)
    with pytest.raises(type(error)):
        _env(ingest, FakeSecrets())


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {},
        {"items": None},
        {"items": "github"},
        {"items": [None]},
        ["github"],
    ],
)
def test_f04_a_garbage_access_payload_gives_no_value(payload: Any) -> None:
    ingest = FakeIngest(payload=payload, refs={_ref("github"): {}})
    secrets = FakeSecrets({_ref("github"): GH})
    env = _env_or_error(ingest, secrets, PROJECT)
    assert env in (None, {}), env
    assert GH not in (env or {}).values()


def test_f05_a_secrets_error_on_the_company_value_propagates() -> None:
    from sdlc.secrets.backend import SecretDecryptError

    ingest = FakeIngest(
        [_grant("github")], {_ref("github"): None, "company/github": _bound(PROJECT)}
    )
    secrets = FakeSecrets(errors={"company/github": SecretDecryptError("bad key")})
    with pytest.raises(SecretDecryptError):
        _env(ingest, secrets)


# ------------------------------------------------------------------------------ logs


def test_g01_no_record_at_any_level_holds_a_value_after_a_mixed_run(
    caplog: pytest.LogCaptureFixture,
) -> None:
    ingest = FakeIngest(
        [_grant("github"), _grant("jira")],
        {_ref("github"): {}, _ref("jira"): None, "company/jira": None},
    )
    secrets = FakeSecrets({_ref("github"): GH})
    with caplog.at_level(logging.DEBUG):
        env = _env(ingest, secrets)
    assert env == {"GITHUB_TOKEN": GH}
    for record in caplog.records:
        assert GH not in record.getMessage()
        assert GH not in (record.exc_text or "")
    assert any("jira" in r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING)


@pytest.mark.parametrize("where", ["secret", "ingest"])
def test_g02_an_error_that_carries_the_value_is_never_logged_at_any_level(
    where: str, caplog: pytest.LogCaptureFixture
) -> None:
    leaked = RuntimeError(f"failed while holding {GH}")
    if where == "secret":
        ingest = FakeIngest([_grant("github")], {_ref("github"): {}})
        secrets = FakeSecrets(errors={_ref("github"): leaked})
    else:
        ingest = FakeIngest([_grant("github")], {_ref("github"): leaked})
        secrets = FakeSecrets({_ref("github"): GH})
    with caplog.at_level(logging.DEBUG), pytest.raises(RuntimeError):
        _env(ingest, secrets)
    assert not any(GH in r.getMessage() for r in caplog.records)


# ------------------------------------------------------------------------------ hostile tool names


HOSTILE = [
    "GitHub",
    "github ",
    " github",
    "github\nGITHUB_TOKEN=evil",
    "github/../gitlab",
    "",
    "gıthub",
    "__proto__",
    "GITHUB_TOKEN",
    "github;rm",
]


@pytest.mark.parametrize("tool", HOSTILE)
def test_h01_a_hostile_tool_name_resolves_nothing_and_adds_no_variable(
    caplog: pytest.LogCaptureFixture, tool: str
) -> None:
    refs = {_ref(tool): {}, f"company/{tool}": {"bound_projects": [PROJECT]}}
    ingest = FakeIngest([_grant(tool)], refs)
    secrets = FakeSecrets({_ref(tool): GH, f"company/{tool}": GH})
    with caplog.at_level(logging.WARNING):
        env = _env(ingest, secrets)
    assert env == {}
    assert all(NAME_SHAPE.match(name) for name in ingest.resolved), ingest.resolved
    assert any(r.levelno == logging.WARNING for r in caplog.records), "skipped with a warning"


def test_h02_a_hostile_tool_beside_a_legitimate_one_does_not_spoil_it() -> None:
    ingest = FakeIngest(
        [_grant("github"), _grant("github/../gitlab")],
        {_ref("github"): {}},
    )
    secrets = FakeSecrets({_ref("github"): GH})
    assert _env(ingest, secrets) == {"GITHUB_TOKEN": GH}


# ------------------------------------------------------------------------------ worker secrets


@pytest.fixture
def worker_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """The worker process carries its own tokens and keys, as a real worker might."""
    monkeypatch.setenv("GITHUB_TOKEN", WORKER_GH)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", WORKER_AWS)
    monkeypatch.setenv("OPENAI_API_KEY", WORKER_OPENAI)


def test_w01_the_shell_runner_passes_none_of_the_workers_tokens_and_keys(
    worker_secrets: None, tmp_path: Any
) -> None:
    from sdlc.process import _bounded_shell

    cmd = (
        'printf "%s|%s|%s" "${GITHUB_TOKEN-unset}" "${AWS_SECRET_ACCESS_KEY-unset}" '
        '"${OPENAI_API_KEY-unset}"'
    )
    code, out = asyncio.run(_bounded_shell(cmd, str(tmp_path), 30))
    assert code == 0
    assert out == "unset|unset|unset"


def test_w02_an_explicit_empty_env_gives_the_shell_no_worker_variable(
    worker_secrets: None, tmp_path: Any
) -> None:
    from sdlc.process import _bounded_shell

    cmd = 'printf "%s" "${GITHUB_TOKEN-unset}"'
    code, out = asyncio.run(_bounded_shell(cmd, str(tmp_path), 30, env={}))
    assert code == 0
    assert out == "unset"


def test_w03_the_base_env_names_no_tool_variable_and_no_credential_name() -> None:
    from sdlc.process import BASE_ENV
    from sdlc.sandbox.environment import TOOL_ENV

    assert not set(BASE_ENV) & set(TOOL_ENV.values())
    suffixes = ("_TOKEN", "_KEY", "_SECRET", "_API_KEY", "_PASSWORD")
    assert not [name for name in BASE_ENV if name.endswith(suffixes)]


def test_w04_a_harness_environment_never_carries_the_workers_github_token(
    worker_secrets: None,
) -> None:
    from sdlc.harness.base import build_env

    env = build_env({})
    assert "GITHUB_TOKEN" not in env
    assert WORKER_GH not in env.values()
    assert WORKER_OPENAI not in env.values()
