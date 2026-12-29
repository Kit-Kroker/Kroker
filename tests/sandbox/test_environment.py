"""027 T215 (stage BE-4): a sandbox gets exactly its task's secrets (FR-CON-006).

The contract is .workspace/tmp/be4/t215/contract.md. ``task_environment`` builds the environment of
a task's sandbox from its grants: for each granted tool with a mapped variable it resolves the
project's secret reference, then the company's when that one is bound to the project, and reads the
value from the secrets backend. The result holds those variables and nothing else. Two leaks are
closed alongside: the shell runner no longer inherits the worker's environment, and the harness's
allowlist no longer carries SSH_AUTH_SOCK.

Every test is RED until the feature lands. The sdlc modules are imported inside the helpers and the
tests, so each test is judged on its own. The ingest and secrets backends are fakes with the
methods the contract names; the docker row runs a real container tier under a SandboxSpec built from
the granted environment, with a canary and SSH_AUTH_SOCK set on the worker.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from typing import Any

import pytest

PROJECT = "prj_billing"
CANARY = "T215_WORKER_CANARY"
WORKER_SECRET = "worker-only-canary-t215"
AGENT_SOCK = "/tmp/worker-agent-t215.sock"
GITHUB_VALUE = "gh-value-t215"


# ------------------------------------------------------------------------------ fakes


class FakeIngest:
    """The ingest client's two lookups, with a memory of what was asked."""

    def __init__(
        self,
        grants: list[dict[str, Any]] | None = None,
        refs: dict[str, Any] | None = None,
        access_error: Exception | None = None,
    ) -> None:
        self.grants = list(grants or [])
        self.refs = dict(refs or {})  # ref -> metadata dict, or an exception to raise
        self.access_error = access_error
        self.resolved: list[str] = []

    async def get_agent_access(self, project_id: str) -> dict[str, Any]:
        if self.access_error is not None:
            raise self.access_error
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
    """The secrets backend's ``get``, with a memory of the threads it ran on."""

    def __init__(
        self, values: dict[str, str] | None = None, errors: dict[str, Exception] | None = None
    ) -> None:
        self.values = dict(values or {})
        self.errors = dict(errors or {})
        self.threads: list[int] = []

    def get(self, name: str) -> str:
        self.threads.append(threading.get_ident())
        if name in self.errors:
            raise self.errors[name]
        if name not in self.values:
            from sdlc.secrets.backend import SecretNotFound

            raise SecretNotFound(name)
        return self.values[name]


def _grant(tool: str, role: str = "builder", level: str = "write") -> dict[str, Any]:
    return {"agent_role": role, "tool": tool, "level": level}


def _ref_for(project: str, tool: str) -> str:
    return f"project/{project}/{tool}"


def _task_env(ingest: FakeIngest, secrets: FakeSecrets, role: str = "builder") -> dict[str, str]:
    from sdlc.sandbox.environment import task_environment

    return asyncio.run(task_environment(PROJECT, role, ingest=ingest, secrets=secrets))


# ------------------------------------------------------------------------------ the mapping


def test_the_tool_mapping_names_the_five_variables() -> None:
    from sdlc.sandbox.environment import TOOL_ENV

    assert dict(TOOL_ENV) == {
        "github": "GITHUB_TOKEN",
        "gitlab": "GITLAB_TOKEN",
        "jira": "JIRA_API_TOKEN",
        "linear": "LINEAR_API_KEY",
        "slack": "SLACK_BOT_TOKEN",
    }


@pytest.mark.parametrize(
    "tool, variable",
    [
        ("github", "GITHUB_TOKEN"),
        ("gitlab", "GITLAB_TOKEN"),
        ("jira", "JIRA_API_TOKEN"),
        ("linear", "LINEAR_API_KEY"),
        ("slack", "SLACK_BOT_TOKEN"),
    ],
)
def test_a_granted_tool_gets_its_variable_from_the_project_ref(tool: str, variable: str) -> None:
    ingest = FakeIngest([_grant(tool)], {_ref_for(PROJECT, tool): {"bound_projects": [PROJECT]}})
    secrets = FakeSecrets({_ref_for(PROJECT, tool): f"value-{tool}"})
    assert _task_env(ingest, secrets) == {variable: f"value-{tool}"}


# ------------------------------------------------------------------------------ grants and refs


def test_the_project_ref_is_tried_before_the_company_ref() -> None:
    ingest = FakeIngest(
        [_grant("github")],
        {
            _ref_for(PROJECT, "github"): {"bound_projects": [PROJECT]},
            "company/github": {"bound_projects": [PROJECT]},
        },
    )
    secrets = FakeSecrets(
        {_ref_for(PROJECT, "github"): "project-value", "company/github": "company-value"}
    )
    env = _task_env(ingest, secrets)
    assert env == {"GITHUB_TOKEN": "project-value"}
    assert ingest.resolved == [_ref_for(PROJECT, "github")]


def test_a_company_ref_counts_when_it_is_bound_to_the_project() -> None:
    from sdlc.ingest.client import IngestNotFound

    ingest = FakeIngest(
        [_grant("github")],
        {
            _ref_for(PROJECT, "github"): IngestNotFound("none", status=404),
            "company/github": {"bound_projects": [PROJECT, "prj_other"]},
        },
    )
    secrets = FakeSecrets({"company/github": "company-value"})
    assert _task_env(ingest, secrets) == {"GITHUB_TOKEN": "company-value"}


def test_a_company_ref_bound_only_to_another_project_is_not_used(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from sdlc.ingest.client import IngestNotFound

    ingest = FakeIngest(
        [_grant("github")],
        {
            _ref_for(PROJECT, "github"): IngestNotFound("none", status=404),
            "company/github": {"bound_projects": ["prj_other"]},
        },
    )
    secrets = FakeSecrets({"company/github": "company-value"})
    with caplog.at_level(logging.WARNING):
        env = _task_env(ingest, secrets)
    assert env == {}
    assert any(r.levelno == logging.WARNING for r in caplog.records)


def test_only_this_agents_granted_tools_count() -> None:
    ingest = FakeIngest(
        [
            _grant("github", role="builder", level="write"),
            _grant("linear", role="builder", level="none"),
            _grant("slack", role="reviewer", level="comment"),
        ],
        {
            _ref_for(PROJECT, "github"): {"bound_projects": [PROJECT]},
            _ref_for(PROJECT, "linear"): {"bound_projects": [PROJECT]},
            _ref_for(PROJECT, "slack"): {"bound_projects": [PROJECT]},
        },
    )
    secrets = FakeSecrets(
        {
            _ref_for(PROJECT, "github"): "gh",
            _ref_for(PROJECT, "linear"): "lin",
            _ref_for(PROJECT, "slack"): "sl",
        }
    )
    assert _task_env(ingest, secrets, role="builder") == {"GITHUB_TOKEN": "gh"}


def test_no_grants_means_an_empty_environment() -> None:
    assert _task_env(FakeIngest([]), FakeSecrets()) == {}


def test_a_granted_tool_with_no_secret_is_skipped_with_a_warning_and_no_value_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from sdlc.ingest.client import IngestNotFound

    ingest = FakeIngest(
        [_grant("github"), _grant("jira")],
        {
            _ref_for(PROJECT, "github"): {"bound_projects": [PROJECT]},
            _ref_for(PROJECT, "jira"): IngestNotFound("none", status=404),
            "company/jira": IngestNotFound("none", status=404),
        },
    )
    secrets = FakeSecrets({_ref_for(PROJECT, "github"): GITHUB_VALUE})
    with caplog.at_level(logging.WARNING):
        env = _task_env(ingest, secrets)
    assert env == {"GITHUB_TOKEN": GITHUB_VALUE}
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert any("jira" in message for message in warnings)
    assert not any(GITHUB_VALUE in r.getMessage() for r in caplog.records), "no value in a log"


def test_a_granted_tool_outside_the_mapping_is_skipped_with_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    ingest = FakeIngest([_grant("notion")], {_ref_for(PROJECT, "notion"): {}})
    secrets = FakeSecrets({_ref_for(PROJECT, "notion"): "n"})
    with caplog.at_level(logging.WARNING):
        env = _task_env(ingest, secrets)
    assert env == {}
    assert any(r.levelno == logging.WARNING and "notion" in r.getMessage() for r in caplog.records)


def test_the_value_is_read_off_the_event_loop() -> None:
    from sdlc.sandbox.environment import task_environment

    ingest = FakeIngest([_grant("github")], {_ref_for(PROJECT, "github"): {}})
    secrets = FakeSecrets({_ref_for(PROJECT, "github"): GITHUB_VALUE})

    async def run() -> int:
        loop_thread = threading.get_ident()
        await task_environment(PROJECT, "builder", ingest=ingest, secrets=secrets)
        return loop_thread

    loop_thread = asyncio.run(run())
    assert secrets.threads, "the secrets backend was read"
    assert all(thread != loop_thread for thread in secrets.threads)


# ------------------------------------------------------------------------------ fail closed


def test_an_ingest_error_other_than_not_found_propagates_with_no_partial_environment() -> None:
    from sdlc.ingest.client import IngestError

    ingest = FakeIngest(
        [_grant("github"), _grant("slack")],
        {
            _ref_for(PROJECT, "github"): {"bound_projects": [PROJECT]},
            _ref_for(PROJECT, "slack"): IngestError("control plane down", status=503),
        },
    )
    secrets = FakeSecrets({_ref_for(PROJECT, "github"): GITHUB_VALUE})
    with pytest.raises(IngestError):
        _task_env(ingest, secrets)


def test_an_access_lookup_error_propagates() -> None:
    from sdlc.ingest.client import IngestRefused

    ingest = FakeIngest(access_error=IngestRefused("forbidden", status=403))
    with pytest.raises(IngestRefused):
        _task_env(ingest, FakeSecrets())


def test_a_secrets_error_propagates() -> None:
    from sdlc.secrets.backend import SecretDecryptError

    ingest = FakeIngest([_grant("github")], {_ref_for(PROJECT, "github"): {}})
    secrets = FakeSecrets(errors={_ref_for(PROJECT, "github"): SecretDecryptError("bad key")})
    with pytest.raises(SecretDecryptError):
        _task_env(ingest, secrets)


def test_a_ref_the_ingest_knows_but_the_backend_lacks_propagates() -> None:
    from sdlc.secrets.backend import SecretNotFound

    ingest = FakeIngest([_grant("github")], {_ref_for(PROJECT, "github"): {}})
    with pytest.raises(SecretNotFound):
        _task_env(ingest, FakeSecrets())


# ------------------------------------------------------------------------------ the worker's leaks


@pytest.fixture
def worker(monkeypatch: pytest.MonkeyPatch) -> None:
    """The worker process carries a canary and an agent socket, as a real worker might."""
    monkeypatch.setenv(CANARY, WORKER_SECRET)
    monkeypatch.setenv("SSH_AUTH_SOCK", AGENT_SOCK)
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.t215:3128")


def test_the_result_holds_the_granted_variables_and_nothing_of_the_worker(worker: None) -> None:
    ingest = FakeIngest([_grant("github")], {_ref_for(PROJECT, "github"): {}})
    secrets = FakeSecrets({_ref_for(PROJECT, "github"): GITHUB_VALUE})
    env = _task_env(ingest, secrets)
    assert set(env) == {"GITHUB_TOKEN"}
    assert CANARY not in env and "SSH_AUTH_SOCK" not in env and "HTTPS_PROXY" not in env


def test_the_shell_runner_without_an_env_gets_the_base_allowlist_only(
    worker: None, tmp_path: Any
) -> None:
    from sdlc.process import _bounded_shell

    cmd = (
        'printf "%s|%s|%s" "${T215_WORKER_CANARY-unset}" "${SSH_AUTH_SOCK-unset}" '
        '"${HTTPS_PROXY-unset}"'
    )
    code, out = asyncio.run(_bounded_shell(cmd, str(tmp_path), 30))
    assert code == 0
    assert out == "unset|unset|http://proxy.t215:3128"


def test_the_shell_runner_with_an_explicit_env_passes_it_as_given(
    worker: None, tmp_path: Any
) -> None:
    from sdlc.process import _bounded_shell

    cmd = 'printf "%s|%s|%s" "${ONLY-unset}" "${T215_WORKER_CANARY-unset}" "${HTTPS_PROXY-unset}"'
    code, out = asyncio.run(_bounded_shell(cmd, str(tmp_path), 30, env={"ONLY": "x"}))
    assert code == 0
    assert out == "x|unset|unset"


def test_the_base_env_is_the_harness_allowlist_without_ssh_auth_sock() -> None:
    from sdlc.process import BASE_ENV

    assert {"PATH", "HOME", "TMPDIR", "GIT_EXEC_PATH"} <= set(BASE_ENV)
    assert "SSH_AUTH_SOCK" not in BASE_ENV


def test_the_base_env_carries_the_proxy_variables_in_both_cases() -> None:
    from sdlc.process import BASE_ENV

    for name in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy"):
        assert name in BASE_ENV, name


def test_the_harness_allowlist_is_the_base_env_and_drops_ssh_auth_sock() -> None:
    from sdlc.harness.base import ENV_ALLOWLIST
    from sdlc.process import BASE_ENV

    assert set(ENV_ALLOWLIST) == set(BASE_ENV)
    assert "SSH_AUTH_SOCK" not in ENV_ALLOWLIST


def test_build_env_never_passes_ssh_auth_sock_to_a_harness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sdlc.harness.base import build_env

    monkeypatch.setenv("SSH_AUTH_SOCK", AGENT_SOCK)
    assert "SSH_AUTH_SOCK" not in build_env({})


# ------------------------------------------------------------------------------ the round trip


@pytest.mark.docker
def test_docker_a_sandbox_made_from_the_granted_env_shows_the_grants_and_none_of_the_worker(
    needs_engine: None,
    sandbox_image: str,
    no_leftover_sandboxes: list[str],
    unique_id: str,
    worker: None,
) -> None:
    from sdlc.sandbox.container import NAME_PREFIX, ContainerRuntime
    from sdlc.sandbox.runtime import SandboxSpec, sandbox_id_for

    ingest = FakeIngest([_grant("github")], {_ref_for(PROJECT, "github"): {}})
    secrets = FakeSecrets({_ref_for(PROJECT, "github"): GITHUB_VALUE})
    env = _task_env(ingest, secrets)

    sandbox_id = sandbox_id_for("run-t215", unique_id)
    no_leftover_sandboxes.append(NAME_PREFIX + sandbox_id)
    runtime = ContainerRuntime()
    sandbox = runtime.ensure(SandboxSpec(sandbox_id=sandbox_id, image=sandbox_image, env=env))
    try:
        result = runtime.exec(sandbox, ["sh", "-c", "env"])
    finally:
        runtime.stop(sandbox)
    assert result.exit_code == 0, result.stderr
    inside = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    assert inside.get("GITHUB_TOKEN") == GITHUB_VALUE
    assert CANARY not in inside
    assert "SSH_AUTH_SOCK" not in inside
    assert WORKER_SECRET not in result.stdout
    assert AGENT_SOCK not in result.stdout


# ---------------------------------------------------------------------------- QA shell

QA_API_KEY = "sk-ant-worker-canary-t215-qa"


@pytest.fixture
def qa_worker(monkeypatch: pytest.MonkeyPatch) -> str:
    """The worker carries an API key, a canary and an agent socket. Returns the worker's PATH."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", QA_API_KEY)
    monkeypatch.setenv(CANARY, WORKER_SECRET)
    monkeypatch.setenv("SSH_AUTH_SOCK", AGENT_SOCK)
    return os.environ["PATH"]


def test_q01_the_qa_shell_without_an_env_drops_the_worker_secrets_and_keeps_path(
    qa_worker: str, tmp_path: Any
) -> None:
    """sdlc.stages.qa.activities has its own shell runner, and its env=None inherits the worker's
    environment. The command gets PATH and none of the worker's secrets."""
    from sdlc.stages.qa.activities import _bounded_shell

    cmd = (
        'printf "%s|%s|%s|%s" "${ANTHROPIC_API_KEY-unset}" "${T215_WORKER_CANARY-unset}" '
        '"${SSH_AUTH_SOCK-unset}" "${PATH-unset}"'
    )
    code, out = asyncio.run(_bounded_shell(cmd, str(tmp_path), 30))
    assert code == 0
    assert out == f"unset|unset|unset|{qa_worker}", out


def test_q02_the_qa_shell_with_an_explicit_env_passes_it_as_given(
    qa_worker: str, tmp_path: Any
) -> None:
    """Guard: an explicit env reaches the command as given, with none of the worker's variables.
    HOME is the probe: /bin/sh supplies its own default PATH when none is set, so PATH would not
    show what the env carried."""
    from sdlc.stages.qa.activities import _bounded_shell

    cmd = 'printf "%s|%s|%s" "${ONLY-unset}" "${ANTHROPIC_API_KEY-unset}" "${HOME-unset}"'
    code, out = asyncio.run(_bounded_shell(cmd, str(tmp_path), 30, env={"ONLY": "x"}))
    assert code == 0
    assert out == "x|unset|unset"
