"""027 CR-P3-06: the engine that cannot be reached is a registered 503.

The sixteen control-plane operations built on kroker_server.run_gateway declare a 503
application/problem+json response whose code is engine_unavailable. Rows: e01 the code is in the
ProblemCode registry (core.yaml) and in the generated model; e02, one row per operation, its 503
names that code in its schema and its examples; e03 no other operation declares a 503; e04 the
generated Problem model accepts the body run_gateway.client.EngineUnavailable emits. A row reads
the tree and writes nothing."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from kroker_api.control_plane.core import Problem, ProblemCode
from tests.conftest import child_env

ROOT = Path(__file__).resolve().parents[2]
CONTROL = ROOT / "api" / "control-plane"
CORE = CONTROL / "components" / "schemas" / "core" / "core.yaml"
PATHS = CONTROL / "paths"
CODE = "engine_unavailable"
METHODS = {"get", "post", "put", "patch", "delete"}
ENGINE_OPERATIONS = sorted(
    [
        "work_listRuns",
        "work_getRun",
        "work_getRunCounters",
        "work_getRunGraph",
        "work_listRunDecisions",
        "work_startRun",
        "work_steerRun",
        "work_cancelRun",
        "work_pullTask",
        "work_pushTask",
        "work_releaseTask",
        "decisions_listDecisions",
        "decisions_getDecision",
        "decisions_answerDecision",
        "chat_confirmCard",
        "automations_runNow",
    ]
)


# problem_response encodes its body with the default charset, which needs settings: the child
# configures them alone, so this process never does (a settings.configure here would lock them).
RENDER = """
import json
from django.conf import settings

settings.configure(DEFAULT_CHARSET="utf-8")
from kroker_server.http.problems import problem_response
from kroker_server.run_gateway.client import EngineUnavailable

print(json.dumps(json.loads(problem_response(EngineUnavailable()).content)))
"""


def _load(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _operations() -> dict[str, tuple[Path, dict[str, Any]]]:
    """Every operation of the control plane, by operationId, with the file that holds it."""
    found: dict[str, tuple[Path, dict[str, Any]]] = {}
    for file in sorted(PATHS.glob("*.yaml")):
        for item in _load(file).values():
            if not isinstance(item, dict):
                continue
            for method, op in item.items():
                if method in METHODS and isinstance(op, dict) and "operationId" in op:
                    found[op["operationId"]] = (file, op)
    return found


def _status_keys(op: dict[str, Any]) -> set[str]:
    return {str(status) for status in op.get("responses", {})}


def _resolve(file: Path, ref: str) -> Any:
    """A `$ref` of a paths file: a file relative to it, then an optional JSON pointer."""
    target, _, pointer = ref.partition("#")
    node = _load((file.parent / target).resolve())
    for part in filter(None, pointer.split("/")):
        node = node[part.replace("~1", "/").replace("~0", "~")]
    return node


def _code_enums(node: Any) -> list[list[str]]:
    """The values allowed for each `code` property, wherever a schema nests it."""
    found: list[list[str]] = []
    if isinstance(node, dict):
        code = node.get("code")
        if isinstance(code, dict) and "enum" in code:
            found.append(code["enum"])
        for value in node.values():
            found.extend(_code_enums(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_code_enums(value))
    return found


def test_e01_the_code_is_registered_in_core_yaml_and_in_the_generated_model():
    assert CODE in _load(CORE)["ProblemCode"]["enum"]
    assert CODE in {code.value for code in ProblemCode}


@pytest.mark.parametrize("name", ENGINE_OPERATIONS)
def test_e02_the_engine_operation_declares_a_503_problem_with_engine_unavailable(name):
    file, op = _operations()[name]
    response = op["responses"]["503"]
    content = response["content"]["application/problem+json"]
    assert _code_enums(_resolve(file, content["schema"]["$ref"])) == [[CODE]], name
    examples = content["examples"]
    assert examples, name
    for example in examples.values():
        value = _resolve(file, example["$ref"])
        value = value.get("value", value)
        assert value["status"] == 503 and value["code"] == CODE, (name, value)


def test_e03_no_other_operation_declares_a_503():
    declared = {name for name, (_, op) in _operations().items() if "503" in _status_keys(op)}
    assert declared == set(ENGINE_OPERATIONS), sorted(declared ^ set(ENGINE_OPERATIONS))


def test_e04_the_generated_problem_accepts_the_body_the_engine_client_emits():
    done = subprocess.run(
        [sys.executable, "-c", RENDER],
        cwd=ROOT,
        env=child_env(PYTHONPATH=str(ROOT / "src")),
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    body = json.loads(done.stdout.strip().splitlines()[-1])
    assert body["code"] == CODE and body["status"] == 503, body
    problem = Problem.model_validate(body)
    assert problem.status == 503 and problem.code == CODE
