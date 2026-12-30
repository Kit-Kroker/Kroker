"""The schemathesis harness (T026, R-08): a contract checked for what it answers.

Two checks — `response_schema_conformance` and `status_code_conformance`, the ones an examples
server can honour — over four targets: the fixture document under `fixtures/` and the three
planes, bundled at run time. By default the examples stub (`stub_server.py`) serves each of them.
The input is not validated here because the stub validates none; the CLI harnesses do that.

Two environment variables:

- `KROKER_CONTRACT_BASE_URL` — the origin, with an optional path prefix, under which the targets
  are served by some other server (`https://kroker.example.com/prefix`). Then no stub is started.
- `KROKER_CONTRACT_PLANE` — the targets to run, comma-separated: `fixture`, `control-plane`,
  `data-plane`, `ingest`. All four by default; the three planes when a base URL is given.

And for a real stack (027 T425, `scripts/check_conformance.py`):

- `KROKER_CONTRACT_PENDING` — a YAML file mapping each plane to the operationIds no server has
  yet; they are not exercised.
- `KROKER_CONTRACT_TOKEN` — sent as `Authorization: Bearer`.
- `KROKER_CONTRACT_CA` — the bundle the server's certificate is verified against.

A value that cannot be honoured stops the run with exit code 4 before any test runs. The check
is made when the first test of this module runs, never at import: the default tier collects
this module and deselects it, and is never touched by either variable. No request goes through
a proxy — one session that ignores the environment carries them all.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
import requests
import schemathesis
import yaml
from hypothesis import HealthCheck, settings
from schemathesis.config import ChecksConfig
from schemathesis.generation import GenerationMode
from schemathesis.generation.stateful import run_state_machine_as_test

from scripts.contracts.bundle import BundleError, bundle, root_for
from scripts.contracts.codegen_common import CodegenError
from scripts.contracts.codegen_ts import server_url
from scripts.contracts.validate_examples import iter_operations
from tests.schemathesis.stub_server import ExamplesStub, StubError, build_table, start_stub

pytestmark = pytest.mark.contract

FIXTURE = "fixture"
PLANES = ("control-plane", "data-plane", "ingest")
TARGETS = (FIXTURE, *PLANES)
BASE_URL = "KROKER_CONTRACT_BASE_URL"
PLANE = "KROKER_CONTRACT_PLANE"
PENDING = "KROKER_CONTRACT_PENDING"
TOKEN = "KROKER_CONTRACT_TOKEN"
CA = "KROKER_CONTRACT_CA"
FIXTURES = Path(__file__).parent / "fixtures"
EXAMPLES = Path(__file__).resolve().parents[2] / "api" / "examples"
STATELESS_EXAMPLES = 25
STATEFUL_EXAMPLES = 15
ONLY_TWO_CHECKS = {
    "enabled": False,
    "response_schema_conformance": {"enabled": True},
    "status_code_conformance": {"enabled": True},
}
SESSION = requests.Session()
SESSION.trust_env = False

_STUBS: dict[str, ExamplesStub] = {}


def _named(value: str) -> tuple[list[str], list[str]]:
    """What a value of `KROKER_CONTRACT_PLANE` names: the known targets in `TARGETS` order, and the
    unknown names in the value's order. Spaces around names and repeats are ignored."""
    names = [part.strip() for part in value.split(",")]
    names = [name for name in names if name]
    known = [target for target in TARGETS if target in names]
    unknown = list(dict.fromkeys(name for name in names if name not in TARGETS))
    return known, unknown


def _given_base_url() -> str:
    """`KROKER_CONTRACT_BASE_URL` without its trailing slashes; empty when it is not set."""
    return os.environ.get(BASE_URL, "").rstrip("/")


def _problem() -> str | None:
    """Why the environment cannot be honoured — the message the run stops with; None when it can."""
    given = os.environ.get(BASE_URL, "")
    if given.rstrip("/") and not given.startswith(("http://", "https://")):
        return f"{BASE_URL} must start with http:// or https://: got '{given}'"
    chosen = os.environ.get(PLANE, "")
    if chosen:
        known, unknown = _named(chosen)
        if unknown:
            return f"{PLANE}: unknown target '{unknown[0]}' (expected one of {', '.join(TARGETS)})"
        if not known:
            return f"{PLANE} names no target"
    if os.environ.get(PENDING):
        try:
            _pending()
        except (OSError, ValueError, yaml.YAMLError, AttributeError, TypeError) as error:
            return f"{PENDING}: {error}"
    ca = os.environ.get(CA)
    if ca and not Path(ca).is_file():
        return f"{CA}: {ca} is no file"
    return None


def _pending() -> dict[str, list[str]]:
    """What `KROKER_CONTRACT_PENDING` lists, per plane; empty when it is not set."""
    named = os.environ.get(PENDING)
    if not named:
        return {}
    held = yaml.safe_load(Path(named).read_text(encoding="utf-8"))
    for ids in held.values():
        if not isinstance(ids, list):
            raise TypeError("each plane lists its operationIds")
    return {plane: [str(item) for item in ids] for plane, ids in held.items()}


def _selected() -> tuple[str, ...]:
    """The targets whose tests exist, read leniently: the known names among the variable's
    values, the default set when it names none — a bad value still has a test to stop the run."""
    known, _ = _named(os.environ.get(PLANE, ""))
    if known:
        return tuple(known)
    return PLANES if _given_base_url() else TARGETS


def _stub(target: str, table) -> ExamplesStub:
    """The target's stub, started once per run."""
    if target not in _STUBS:
        _STUBS[target] = start_stub(table)
    return _STUBS[target]


def _document(target: str, directory: Path) -> tuple[Path, Path]:
    """The target's document and its examples directory. A plane is bundled at run time; a bundling
    failure fails the test with the bundler's message, it is never a skip."""
    if target == FIXTURE:
        return FIXTURES / "openapi.yaml", FIXTURES / "examples"
    output = directory / f"{target}.yaml"
    if not output.is_file():
        try:
            bundle(root_for(target), output)
        except BundleError as error:
            pytest.fail(str(error))
    return output, EXAMPLES / target


def _base_url(target: str, document, examples: Path) -> str:
    """Where the target is served: the given base URL, or the stub's, and the document's server
    path behind it — a schema-level base URL does not keep the document's own."""
    try:
        server_path = server_url(document) or ""
    except CodegenError as error:
        pytest.fail(str(error))
    given = _given_base_url()
    if given:
        return given + server_path
    try:
        table = build_table(document, examples)
    except StubError as error:
        pytest.fail(str(error))
    return _stub(target, table).base_url + server_path


def _load(target: str, directory: Path):
    """The target as a schema, based and configured with exactly the two checks."""
    path, examples = _document(target, directory)
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if next(iter_operations(document), None) is None:
        pytest.skip(f"{target}: its contract declares no operation yet")
    config = schemathesis.Config()
    config.projects.default.update(base_url=_base_url(target, document, examples))
    config.projects.default.checks = ChecksConfig.from_dict(ONLY_TWO_CHECKS)
    if os.environ.get(CA):
        # schemathesis passes its own `verify` with every request, over the session's
        config.projects.default.tls_verify = os.environ[CA]
    if not _given_base_url():
        # The examples stub validates no request input, so negative mutations do not exercise
        # input validation while adding runtime and triggering Schemathesis 4.34.2's
        # filter_too_much rejections at mutations.py:476/506. Live KROKER_CONTRACT_BASE_URL
        # runs keep full POSITIVE + NEGATIVE generation.
        config.projects.default.generation.modes = [GenerationMode.POSITIVE]
    schema = schemathesis.openapi.from_path(path, config=config)
    pending = _pending().get(target)
    return schema.exclude(operation_id=pending) if pending else schema


def _schema_name(target: str) -> str:
    return "schema_" + target.replace("-", "_")


def _loader(target: str):
    @pytest.fixture
    def load(tmp_path_factory: pytest.TempPathFactory):
        return _load(target, tmp_path_factory.mktemp("contracts"))

    return load


def _stateless(target: str):
    schema = schemathesis.pytest.from_fixture(_schema_name(target))
    # A lazy schema's filters replace the loaded one's, so the pending list is applied here too.
    try:
        pending = _pending().get(target) if os.environ.get(PENDING) else None
    except (OSError, ValueError, AttributeError, yaml.YAMLError):
        pending = None  # `_environment` stops the run and says why
    if pending:
        schema = schema.exclude(operation_id=pending)

    @schema.parametrize()
    @settings(max_examples=STATELESS_EXAMPLES, deadline=None)
    def test(case) -> None:
        case.call_and_validate(session=SESSION)

    return test


for _target in _selected():
    globals()[_schema_name(_target)] = _loader(_target)
    globals()[f"test_stateless_{_target.replace('-', '_')}"] = _stateless(_target)


@pytest.fixture(autouse=True, scope="module")
def _environment() -> Iterator[None]:
    """The check that can stop the run, and the stubs' end."""
    problem = _problem()
    if problem is not None:
        pytest.exit(problem, returncode=4)
    if os.environ.get(TOKEN):
        SESSION.headers["Authorization"] = f"Bearer {os.environ[TOKEN]}"
    yield
    for stub in _STUBS.values():
        stub.close()
    _STUBS.clear()
    SESSION.close()


@pytest.mark.parametrize("target", _selected())
def test_stateful(target: str, request: pytest.FixtureRequest) -> None:
    """The state machine over the document's links: calls after one another, values carried over."""
    schema = request.getfixturevalue(_schema_name(target))
    if schema.statistic.transitions.total == 0:
        pytest.skip(f"{target}: its contract declares no OpenAPI link yet (T073)")

    if schema.statistic.transitions.selected == 0:
        pytest.skip(f"{target}: no link joins two implemented operations")

    class WithSession(schema.as_state_machine()):
        def get_call_kwargs(self, case) -> dict:
            return {"session": SESSION}

    # On live KROKER_CONTRACT_BASE_URL runs (which keep POSITIVE + NEGATIVE), Schemathesis
    # 4.34.2's negative mutator (mutations.py:476/506) can trip HealthCheck.filter_too_much
    # when its random swarm mask finds no applicable operator; Schemathesis's own fuzz
    # executor (engine/fuzz/_executor.py:158) suppresses the same health check.
    suppress = (HealthCheck.filter_too_much,) if _given_base_url() else ()
    run_state_machine_as_test(
        WithSession,
        settings=settings(
            max_examples=STATEFUL_EXAMPLES,
            deadline=None,
            suppress_health_check=suppress,
        ),
    )
