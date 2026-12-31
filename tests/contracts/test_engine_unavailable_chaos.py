"""CR-P3-06 chaos: the engine that cannot be reached is a registered 503.

Contract: .workspace/tmp/be4/cr06/contract.md. Its three items are pinned here:
1. core.yaml's ProblemCode registers `engine_unavailable`, and the generated enum matches it;
2. exactly the sixteen run-gateway operations declare a 503 problem+json that admits this code and
   nothing else, with an example; no other operation declares a 503;
3. the generated Problem model accepts what `run_gateway.client.EngineUnavailable` emits.

The rows also hold the error to its own text: a transport error's message, class and host reach
neither the error's attributes nor the emitted body, and an unreachable engine raises with no cause.

Everything that imports `kroker_server` or renders a response runs in one child interpreter (the
`PROBE` below), which sets up Django with the dev settings module itself. This process never
configures Django, so a full run keeps the settings that tests/kroker_server/test_skeleton reads.
"""

from __future__ import annotations

import json
import subprocess
import sys
from functools import cache
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml

from kroker_api.control_plane.core import Problem, ProblemCode
from tests.conftest import child_env

REPO = Path(__file__).resolve().parents[2]
CONTROL = REPO / "api" / "control-plane"
PATHS = CONTROL / "paths"
CORE = CONTROL / "components" / "schemas" / "core" / "core.yaml"
METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options", "trace"})
CODE = "engine_unavailable"
PROBLEM_JSON = "application/problem+json"
DETAIL = "The workflow engine could not be reached."
ENGINE_OPS = [
    "work_listRuns", "work_getRun", "work_getRunCounters", "work_getRunGraph",
    "work_listRunDecisions", "work_startRun", "work_steerRun", "work_cancelRun",
    "work_pullTask", "work_pushTask", "work_releaseTask", "decisions_listDecisions",
    "decisions_getDecision", "decisions_answerDecision", "chat_confirmCard", "automations_runNow",
]  # fmt: skip
HOSTILE = "tls handshake to 10.0.0.5:7233 failed; token kpat_SECRETXYZ7731; leak-marker"
MARKERS = ("10.0.0.5", "7233", "kpat_SECRETXYZ7731", "leak-marker", "RuntimeError", "Traceback")
GOOD = {"type": "about:blank", "title": "Service Unavailable", "status": 503, "detail": DETAIL,
        "code": CODE}  # fmt: skip

# The child: renders what the engine's failure emits and runs connect() against a closed port.
PROBE = """
import asyncio, json, os
import django
django.setup()
from kroker_server.http.problems import problem_response
from kroker_server.run_gateway import client as engine
from kroker_server.run_gateway.client import EngineUnavailable, unavailable

out = {}
error = unavailable(RuntimeError(os.environ["HOSTILE"]))
out["error"] = {
    "str": str(error), "detail": error.detail, "title": error.title,
    "instance": error.instance, "cause": error.__cause__ is not None,
    "status": error.status, "code": error.code,
}
for name, value in (("fresh", EngineUnavailable()), ("from_unavailable", error)):
    try:
        response = problem_response(value)
        out[name] = {
            "status": response.status_code,
            "content_type": response["Content-Type"],
            "body": response.content.decode("utf-8"),
        }
    except Exception as failure:
        out[name] = {"raised": f"{type(failure).__name__}: {failure}"}


async def connect_once():
    engine._client = None
    try:
        await asyncio.wait_for(engine.connect(), timeout=60)
        return {"raised": None}
    except EngineUnavailable as refused:
        return {
            "type": "EngineUnavailable", "cause": refused.__cause__ is not None,
            "suppressed": refused.__suppress_context__, "str": str(refused),
            "status": refused.status, "code": refused.code,
        }
    except BaseException as other:
        return {"raised": type(other).__name__}


out["connect"] = asyncio.run(connect_once())
print(json.dumps(out))
"""


@cache
def _probe() -> dict[str, Any]:
    """The child's report: one interpreter for every row that needs Django or the engine client."""
    env = child_env(
        PYTHONPATH=str(REPO / "src"),
        DJANGO_SETTINGS_MODULE="kroker_server.settings.dev",
        HOSTILE=HOSTILE,
        TEMPORAL_HOST="127.0.0.1:1",
    )
    done = subprocess.run(
        [sys.executable, "-c", PROBE],
        cwd=REPO, env=env, capture_output=True, text=True, check=False, timeout=240,
    )  # fmt: skip
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        pytest.fail(f"the probe crashed (exit {done.returncode}):\n{done.stderr[-2000:]}", False)
    return json.loads(lines[-1])


def _rendered(name: str) -> dict[str, Any]:
    """One rendering of the probe: a row that reads it fails with what the emitter raised."""
    outcome = _probe()[name]
    if "raised" in outcome:
        pytest.fail(f"problem_response raised for {name}: {outcome['raised']}", pytrace=False)
    return outcome


def _body(name: str = "from_unavailable") -> dict[str, Any]:
    return json.loads(_rendered(name)["body"])


@cache
def _doc(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _resolve(node: Any, file: Path, hops: int = 0) -> Any:
    """The node with every local and file `$ref` inlined; a reference chain of 50 is a failure."""
    if isinstance(node, dict):
        if "$ref" in node:
            assert hops < 50, f"a $ref chain of 50 at {file.name}"
            name, _, fragment = node["$ref"].partition("#")
            target_file = (file.parent / name).resolve() if name else file
            target = _doc(target_file)
            for part in (p for p in fragment.split("/") if p):
                target = target[part]
            return _resolve(target, target_file, hops + 1)
        return {key: _resolve(value, file, hops) for key, value in node.items()}
    if isinstance(node, list):
        return [_resolve(value, file, hops) for value in node]
    return node


def _operations() -> dict[str, tuple[Path, str, str, dict]]:
    """operationId -> (path file, route, method, operation), over every path file."""
    found: dict[str, tuple[Path, str, str, dict]] = {}
    for path in sorted(PATHS.glob("*.yaml")):
        for route, item in (_doc(path) or {}).items():
            if not isinstance(item, dict):
                continue
            for method, operation in item.items():
                if method in METHODS and isinstance(operation, dict):
                    found[operation.get("operationId")] = (path, route, method, operation)
    return found


def _schema(path: Path, responses: dict, status: str) -> dict | None:
    """The resolved problem+json schema of one response, or None if the response is absent."""
    response = responses.get(status)
    if response is None:
        return None
    media = (response.get("content") or {}).get(PROBLEM_JSON)
    return None if media is None else _resolve(media["schema"], path)


def _admits(schema: dict, body: dict) -> bool:
    try:
        jsonschema.validate(body, schema)
    except jsonschema.ValidationError:
        return False
    return True


def _every(failures: list, label: str) -> None:
    assert failures == [], f"{label}:\n" + "\n".join(map(str, failures))


def _pins_status(node: Any, status: int) -> bool:
    """True if some `status` property of the schema admits 503 by const or enum."""
    if isinstance(node, dict):
        props = node.get("properties", {})
        if isinstance(props, dict) and isinstance(props.get("status"), dict):
            status_schema = props["status"]
            if status_schema.get("const") == status or status in status_schema.get("enum", []):
                return True
        return any(_pins_status(value, status) for value in node.values())
    if isinstance(node, list):
        return any(_pins_status(value, status) for value in node)
    return False


# --- item 1: the registry ------------------------------------------------------------------------


def test_a01_core_registers_engine_unavailable() -> None:
    enum = _resolve(_doc(CORE)["ProblemCode"], CORE).get("enum", [])
    assert CODE in enum, f"core.yaml's ProblemCode does not register {CODE}"


def test_a02_the_generated_enum_is_the_registry_exactly() -> None:
    enum = _doc(CORE)["ProblemCode"]["enum"]
    generated = [member.value for member in ProblemCode]
    assert len(generated) == len(set(generated)), "a generated code is listed twice"
    assert sorted(generated) == sorted(enum), (
        f"generated only: {sorted(set(generated) - set(enum))}; "
        f"registry only: {sorted(set(enum) - set(generated))}"
    )


# --- item 2: the operations ----------------------------------------------------------------------


def test_b01_exactly_the_sixteen_operations_declare_a_503() -> None:
    operations = _operations()
    missing = [op for op in ENGINE_OPS if op not in operations]
    assert missing == [], f"operations not in the control plane: {missing}"
    declaring = sorted(
        op_id for op_id, (_, _, _, op) in operations.items() if "503" in op.get("responses", {})
    )
    assert declaring == sorted(ENGINE_OPS), f"declare 503: {declaring}; expected the sixteen"


def test_b02_each_503_admits_the_code_only_at_status_503() -> None:
    operations = _operations()
    failures = []
    for op_id in ENGINE_OPS:
        path, _, _, op = operations[op_id]
        schema = _schema(path, op.get("responses", {}), "503")
        if schema is None:
            failures.append((op_id, "no 503 application/problem+json schema"))
            continue
        if not _admits(schema, GOOD):
            failures.append((op_id, "does not admit the engine_unavailable body"))
        if _admits(schema, {**GOOD, "code": "not_found"}):
            failures.append((op_id, "admits a code other than engine_unavailable"))
        if _admits(schema, {**GOOD, "status": 500}):
            failures.append((op_id, "admits a status other than 503"))
    _every(failures, "the 503 schemas")


def test_b03_each_503_has_an_example_that_names_the_code() -> None:
    operations = _operations()
    failures = []
    for op_id in ENGINE_OPS:
        path, _, _, op = operations[op_id]
        media = op["responses"].get("503", {}).get("content", {}).get(PROBLEM_JSON)
        examples = (media or {}).get("examples") or {}
        if not examples:
            failures.append((op_id, "no 503 example"))
            continue
        for name, example in examples.items():
            value = _resolve(example, path).get("value", {})
            if value.get("status") != 503 or value.get("code") != CODE:
                failures.append((op_id, name, value.get("status"), value.get("code")))
    _every(failures, "the 503 examples")


def test_b04_no_other_operation_declares_a_503() -> None:
    operations = _operations()
    failures = []
    for op_id, (path, _, _, op) in operations.items():
        if op_id in ENGINE_OPS:
            continue
        responses = op.get("responses", {})
        for status in responses:
            if status in ("503", "5XX"):
                failures.append((op_id, status))
            schema = _schema(path, responses, status)
            if schema is not None and _pins_status(schema, 503):
                failures.append((op_id, status, "schema pins status 503"))
    _every(failures, "the other operations")


# --- item 3: the emitter and the model -----------------------------------------------------------


def test_c01_the_emitter_renders_the_error_as_problem_json() -> None:
    rendered = _rendered("fresh")
    assert rendered["status"] == 503, rendered["status"]
    assert rendered["content_type"] == PROBLEM_JSON, rendered["content_type"]


def test_c02_the_generated_problem_accepts_the_emitted_body() -> None:
    body = _body()
    assert set(body) == {"type", "title", "status", "detail", "code"}, sorted(body)
    assert body["status"] == 503 and body["code"] == CODE, body
    try:
        Problem.model_validate(body)
    except Exception as error:  # pydantic's refusal names the field
        pytest.fail(f"generated Problem refuses the body: {error}", pytrace=False)


def test_c03_the_emitted_body_passes_each_declared_503_schema() -> None:
    operations = _operations()
    body = _body()
    failures = []
    for op_id in ENGINE_OPS:
        path, _, _, op = operations[op_id]
        schema = _schema(path, op.get("responses", {}), "503")
        if schema is None:
            failures.append((op_id, "no 503 schema to validate against"))
        elif not _admits(schema, body):
            failures.append((op_id, "refuses the emitted body"))
    _every(failures, "the emitted body against each 503")


def test_c04_the_error_keeps_nothing_of_the_transport_error() -> None:
    error = _probe()["error"]
    kept = [error["str"], error["detail"], error["title"], str(error["instance"])]
    leaked = [marker for marker in MARKERS for text in kept if marker in text]
    assert leaked == [], f"the error carries the transport error: {leaked}"
    assert error["detail"] == DETAIL, error["detail"]
    assert error["cause"] is False, "the error chains the transport error"


def test_c05_the_emitted_body_keeps_nothing_of_the_transport_error() -> None:
    text = _rendered("from_unavailable")["body"]
    leaked = [marker for marker in MARKERS if marker in text]
    assert leaked == [], f"the body carries the transport error: {leaked}"


def test_c06_an_unreachable_engine_raises_with_no_cause() -> None:
    raised = _probe()["connect"]
    assert raised.get("type") == "EngineUnavailable", f"connect() did not refuse: {raised}"
    assert raised["cause"] is False, "the refusal chains the transport error"
    assert raised["suppressed"] is True, "the transport error is not suppressed"
    leaked = [text for text in ("127.0.0.1", ":1", "Connect", "refused") if text in raised["str"]]
    assert leaked == [], leaked
    assert (raised["status"], raised["code"]) == (503, CODE), raised
