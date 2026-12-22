"""Q402: the agent-gateway client. QA plays the external agent session: it creates a connection as a
person (agent-access, api-v1.0.0), then calls the gateway's MCP tools by name, with arguments
validated against each tool's schema in api/agent-gateway/tools/<tool>.yaml.

This is how QA runs code inside a real Kroker sandbox at no token cost: it claims a task, pushes its
own branch with repo.write, and posts evidence with board.evidence. Kroker then verifies the
evidence in a sandbox (AS-EXIT4-03). The client never decides a verdict; the verdict is Kroker's.

Layers:
- ToolRegistry: loads the 18 tool files, checks each one's name, zone, roles and permission.
- validate_arguments / validate_envelope: JSON Schema 2020-12 checks, with $ref resolved from the
  tool file's own location (the output schemas reference data-plane files).
- GatewayTransport: the MCP wire. The contract names no HTTP or stdio endpoint for it (README:
  "MCP, not REST"), so the default transport raises GatewayBlocked (T603) rather than invent one.
- GatewaySession: one locked-role session, from the connection's command, with schema-checked calls.

The bearer token from a connection command is a credential: it is never printed, logged or put in
an assertion message. repr() of every credential-carrying object redacts it.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from kroker_api.control_plane import agent_access, projects
from tests.qa_track.stack.api import ApiError

REPO = Path(__file__).resolve().parents[3]
TOOLS_DIR = REPO / "api" / "agent-gateway" / "tools"
ROLES_FILE = REPO / "api" / "agent-gateway" / "roles.yaml"
ZONE = "agent"
PERMISSION_FIELD = "x-kroker-permission"
CONNECTION_COMMAND = re.compile(r"--session\s+([^\s\"]+)\s+--token\s+([^\s\"]+)")
# The one-shot command carries the credential; redact it wherever it might print.
_REDACTED = "<redacted>"


class GatewayBlocked(Exception):
    """The gateway cannot be reached yet. Names the task that unblocks it."""

    def __init__(self, unblock: str, reason: str) -> None:
        self.unblock = unblock
        super().__init__(f"BLOCKED ({unblock}): {reason}")


class ToolArgumentError(ValueError):
    """Arguments that the tool's input schema refuses. Raised before anything is sent."""


class EnvelopeError(ValueError):
    """A tool answer that the tool's output schema refuses."""


class ConnectionCommandError(ValueError):
    """The connection command does not carry a session id and a credential."""


# ------------------------------------------------------------------ tool registry


@dataclass(frozen=True)
class Tool:
    name: str
    path: Path
    zone: str
    roles: tuple[str, ...]
    quota: str
    permission: str
    refusals: tuple[str, ...]
    input_schema: Mapping[str, Any]
    output_schema: Mapping[str, Any]

    def __repr__(self) -> str:
        return f"Tool({self.name!r}, roles={list(self.roles)})"


def _load_yaml(path: Path) -> dict[str, Any]:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError(f"{path} is not a mapping")
    return document


# The five gateway roles, read from roles.yaml: the table the tool files are checked against.
ROLES: tuple[str, ...] = tuple(_load_yaml(ROLES_FILE)["roles"])


def _retrieve(uri: str) -> Resource[Any]:
    """Resolves a file: $ref from a tool file, so a data-plane schema loads by its relative path.

    The registry calls it with the URI alone (referencing's Retrieve protocol is one-argument)."""
    if not uri.startswith("file:"):
        raise ValueError(f"tool schemas reference only file: URIs, got {uri}")
    path = Path(uri.removeprefix("file://"))
    return Resource.from_contents(_load_yaml(path), default_specification=DRAFT202012)


def _registry_with_retrieve(hook: Callable[[str], Resource[Any]]) -> Registry[Resource[Any]]:
    """A Registry whose retriever is `hook` (the dataclass alias confuses this mypy)."""
    return Registry(retrieve=hook)  # type: ignore[call-arg]  # the alias is real at runtime


class ToolRegistry:
    """The gateway's tools, loaded from api/agent-gateway/tools/*.yaml."""

    def __init__(self, tools: Mapping[str, Tool]) -> None:
        self._tools = dict(tools)
        # The retrieve hook resolves `file:` $refs from tool files (a data-plane schema loads by
        # its relative path). The `retrieve` kwarg is a dataclass field alias that this mypy
        # version does not honor, hence the scoped ignore; the runtime accepts it.
        self._registry: Registry[Resource[Any]] = _registry_with_retrieve(_retrieve)

    @classmethod
    def load(cls, directory: Path = TOOLS_DIR) -> ToolRegistry:
        tools: dict[str, Tool] = {}
        for path in sorted(directory.glob("*.yaml")):
            tool = _tool_from(path)
            if tool.name in tools:
                raise ValueError(f"tool {tool.name} is declared twice")
            tools[tool.name] = tool
        return cls(tools)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def refusal_codes(self) -> set[str]:
        """Every refusal code any tool's output schema declares: the gateway's own set."""
        return {code for tool in self._tools.values() for code in tool.refusals}

    def __len__(self) -> int:
        return len(self._tools)

    def __contains__(self, name: object) -> bool:
        return name in self._tools

    def get(self, name: str) -> Tool:
        if name not in self._tools:
            raise KeyError(f"no gateway tool named {name!r}; the tools are {self.names()}")
        return self._tools[name]

    def validate_arguments(self, name: str, arguments: Mapping[str, Any]) -> None:
        tool = self.get(name)
        validator = Draft202012Validator(tool.input_schema, registry=self._registry)
        error = _first_error(validator, arguments)
        if error is not None:
            raise ToolArgumentError(f"{name}: {error}")

    def validate_envelope(self, name: str, envelope: Mapping[str, Any]) -> None:
        tool = self.get(name)
        validator = Draft202012Validator(tool.output_schema, registry=self._registry)
        error = _first_error(validator, envelope)
        if error is not None:
            raise EnvelopeError(f"{name} answered an envelope the contract refuses: {error}")


def _first_error(validator: Draft202012Validator, instance: Any) -> str | None:
    # Keys are str-compared: a path can mix array indexes and property names, which do not sort.
    errors = sorted(
        validator.iter_errors(instance),
        key=lambda e: [str(part) for part in e.absolute_path],
    )
    if not errors:
        return None
    first: ValidationError = errors[0]
    where = "/".join(str(part) for part in first.absolute_path) or "(root)"
    return f"{where}: {first.message}"


def _refused_codes(name: str, output_schema: Mapping[str, Any]) -> set[str]:
    """The `code` enum of the output schema's arm whose status is `refused`."""
    for arm in output_schema.get("oneOf", []):
        properties = arm.get("properties", {})
        if properties.get("status", {}).get("const") == "refused":
            codes = properties.get("code", {}).get("enum")
            if not isinstance(codes, list) or not codes:
                raise ValueError(f"{name}: its refused arm names no code enum")
            return set(codes)
    raise ValueError(f"{name}: its output schema has no refused arm")


def _tool_from(path: Path) -> Tool:
    document = _load_yaml(path)
    name = document.get("name")
    if name != path.stem:
        raise ValueError(f"{path.name} declares name {name!r}; the file name is the tool name")
    zone = document.get("x-kroker-zone")
    if zone != ZONE:
        raise ValueError(f"{name} is in zone {zone!r}; every gateway tool is agent-zone")
    roles = tuple(document.get("x-kroker-roles", ()))
    unknown = set(roles) - set(ROLES)
    if unknown:
        raise ValueError(f"{name} grants unknown roles {sorted(unknown)}")
    permission = document.get(PERMISSION_FIELD)
    if not isinstance(permission, str) or not permission:
        raise ValueError(f"{name} names no {PERMISSION_FIELD}")
    input_schema = document.get("input")
    output_schema = document.get("output")
    if not isinstance(input_schema, dict) or not isinstance(output_schema, dict):
        raise ValueError(f"{name} needs both input and output schemas")
    # The refusal codes are the output's own `refused` arm, not a list kept beside it: the
    # marker must agree with the schema the envelopes are checked against.
    declared = set(document.get("x-kroker-refusals", ()))
    refusals = tuple(sorted(_refused_codes(name, output_schema)))
    if declared != set(refusals):
        raise ValueError(
            f"{name} marks refusals {sorted(declared)} but its schema refuses {refusals}"
        )
    # The root $id is the file's own URI, so the relative $refs resolve from the tool's location.
    base = path.resolve().as_uri()
    return Tool(
        name=name,
        path=path,
        zone=zone,
        roles=roles,
        quota=str(document.get("x-kroker-quota", "")),
        permission=permission,
        refusals=refusals,
        input_schema={"$id": base, **input_schema},
        output_schema={"$id": base, **output_schema},
    )


# ------------------------------------------------------------------ transport and session


class GatewayTransport(Protocol):
    def call(self, session_id: str, token: str, name: str, arguments: Mapping[str, Any]) -> Any:
        """One MCP tools/call. Returns the decoded envelope."""


class UnpublishedTransport:
    """The default transport. The contract names no endpoint for the gateway's MCP wire (T603)."""

    def call(self, session_id: str, token: str, name: str, arguments: Mapping[str, Any]) -> Any:
        raise GatewayBlocked(
            "T603",
            "the gateway's MCP transport is not published in api-v1.0.0 (MCP, not REST); "
            "the gateway core must name it before a tool can be called",
        )


@dataclass(frozen=True)
class SessionCredential:
    session_id: str
    token: str = field(repr=False)

    def __repr__(self) -> str:
        return f"SessionCredential(session_id={self.session_id!r}, token={_REDACTED})"


def parse_connection_command(command: str) -> SessionCredential:
    """The session id and credential from the command a connection answers with."""
    found = CONNECTION_COMMAND.search(command)
    if found is None:
        raise ConnectionCommandError("the connection command carries no --session and --token")
    return SessionCredential(session_id=found.group(1), token=found.group(2))


@dataclass
class GatewaySession:
    """One locked-role session. Every call is checked against the tool's schema twice: the
    arguments before they are sent, the envelope after they come back."""

    credential: SessionCredential
    role: str
    registry: ToolRegistry
    transport: GatewayTransport = field(default_factory=UnpublishedTransport)

    def __repr__(self) -> str:
        return f"GatewaySession(role={self.role!r}, credential={_REDACTED})"

    def call(self, name: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        tool = self.registry.get(name)
        if self.role not in tool.roles:
            raise PermissionError(
                f"{name} is not granted to role {self.role!r}; the gateway would answer role_locked"
            )
        self.registry.validate_arguments(name, arguments)
        envelope = self.transport.call(
            self.credential.session_id, self.credential.token, name, dict(arguments)
        )
        if not isinstance(envelope, dict):
            raise EnvelopeError(f"{name} answered a non-object envelope")
        self.registry.validate_envelope(name, envelope)
        return envelope

    # The AS-EXIT4-03 path, one call per step.

    def claim(self, task_id: str) -> dict[str, Any]:
        return self.call("board.claim", {"task_id": task_id})

    def push_branch(self, branch: str, commit: str, fencing_value: int) -> dict[str, Any]:
        return self.call(
            "repo.write",
            {"branch": branch, "commit": commit, "fencing_value": fencing_value},
        )

    def post_evidence(
        self, task_id: str, fencing_value: int, commit: str, summary: str
    ) -> dict[str, Any]:
        return self.call(
            "board.evidence",
            {
                "task_id": task_id,
                "fencing_value": fencing_value,
                "commit": commit,
                "summary": summary,
            },
        )

    def read_board(self, run_id: str) -> dict[str, Any]:
        return self.call("board.read", {"run_id": run_id})


# ------------------------------------------------------------------ connection as a person


class PersonClient(Protocol):
    """The surface of a person's API client that a gateway flow needs."""

    def call(
        self, method: str, path: str, body: Any = None, *, key: str | None = None
    ) -> tuple[int, Any]: ...


def create_connection(
    person: PersonClient,
    *,
    person_id: str,
    project: projects.ProjectModel | Mapping[str, str],
    role: str,
    client: str = "claude_code",
    model_family: str = "synthetic-model-family",
    idempotency_key: str | None = None,
) -> agent_access.AgentConnectionCreated:
    """agentAccess_createConnection, as the person: the session waits for its first call, with the
    role's tools granted. The answer's `command` is shown once; keep it, do not log it. The
    operation requires an Idempotency-Key header (agentAccess_createConnection), so one is sent."""
    if role not in ROLES:
        raise ValueError(f"role {role!r} is not one of the gateway roles {ROLES}")
    project_id, project_name = _project_fields(project)
    body = agent_access.AgentConnectionCreate(
        client=client,
        on_behalf_of=person_id,
        role=role,
        project={"id": project_id, "name": project_name},
        model_family=model_family,
    )
    key = idempotency_key or f"qa-connection-{uuid.uuid4().hex}"
    status, decoded = person.call("POST", "/agent-connections", body, key=key)
    if status != 201:
        # The 201 body holds the credential command; a failure body is redacted before it can
        # reach an assertion message.
        raise ApiError("POST", "/agent-connections", status, _redacted(decoded))
    return agent_access.AgentConnectionCreated.model_validate(decoded)


def _project_fields(project: projects.ProjectModel | Mapping[str, str]) -> tuple[str, str]:
    if isinstance(project, Mapping):
        return project["id"], project["name"]
    return project.id, project.name


def tool_names_of(answer: agent_access.AgentConnectionCreated) -> set[str]:
    """The tools the connection answer grants; the test pins them to roles.yaml."""
    return set(answer.session.tools)


def roles_table(path: Path = ROLES_FILE) -> dict[str, list[str]]:
    """role -> tool names, from roles.yaml (the table the tool files are checked against)."""
    document = _load_yaml(path)
    return {role: list(entry["tools"]) for role, entry in document["roles"].items()}


def _redacted(value: Any) -> Any:
    """The value with every connection command's session and token replaced, structure kept."""
    if isinstance(value, str):
        return CONNECTION_COMMAND.sub(f"--session {_REDACTED} --token {_REDACTED}", value)
    if isinstance(value, dict):
        return {key: _redacted(child) for key, child in value.items()}
    if isinstance(value, list):
        return [_redacted(child) for child in value]
    return value


def dump_for_log(value: Any) -> str:
    """A JSON rendering for an assertion message, with any credential-looking field redacted."""
    return json.dumps(_redacted(value), default=str, sort_keys=True)
