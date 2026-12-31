"""027 T427 (BE-4): the emitted document, and the contract models, under adversarial routes.

Contract: .workspace/tmp/be4/t427/contract.md (option A). `kroker_api._emit.assemble` takes a dmr
document and the plane's metadata, and must not let a wrong route look right. The round-A file
(test_emitted_exact.py) covers the exact route and four one-sided variants. These rows add the ways
assembly could still pass a wrong route:

- swapped DTOs and swapped operationIds, an extra or swapped method, path and prefix drift,
  array and inline schemas for a response or a body, a status moved to another code;
- assembly-level properties: no read of `api/**` at runtime, an unknown plane refused, the input
  document not mutated, and the output not shared with the next call.

Stated limit: dmr builds a route's path parameters from its pydantic path model and ignores Django's
converter, so a path parameter whose type drifts (`<int:>` where the contract says string) cannot
show in any emitted document. No row here covers it; runtime conformance would.

The emitted document of each route is built in a child interpreter from real dmr controllers
(CHILD below, under the service settings) and assembled there; `scripts/contracts/diff_emitted.py`
then compares it with the control-plane contract, unchanged. Every adversarial route must be refused
(exit 1); the exact route must pass (exit 0), so that the refusals are the defects' and not the
harness's.

The contract models (`kroker_api._base.ContractModel`, already in the tree) are tested in process:
an explicit null for a non-nullable optional field is refused on input (by name or by wire name, at
any depth, in a list, from JSON, from attributes), and is never serialised as null: an unset field
is left out, or sent with its declared non-null default (after model_copy and construct too). Every
generated non-nullable field of the three planes behaves so.

Assumptions the contract does not fix (each is pinned where it is used): assemble refuses an
unknown plane by raising.
"""

from __future__ import annotations

import functools
import importlib
import json
import pkgutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pydantic
import pytest
import yaml
from pydantic import Field

from kroker_api._base import NON_NULL, ContractModel
from scripts.contracts.bundle import bundle, root_for
from tests.conftest import child_env

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
API_DIR = REPO / "api"
SETTINGS = "kroker_server.settings.dev"
LOGOUT = "identity_logoutSession"
RELEASE = "work_releaseTask"
PLANES = ("control_plane", "data_plane", "ingest")
METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}


CHILD = r"""
import json
import os
import sys
from http import HTTPStatus

import django

django.setup()

import pydantic
from dmr import Body, Controller, ResponseSpec, modify
from dmr.components import Path as PathParam
from dmr.openapi import build_schema
from dmr.plugins.pydantic import PydanticSerializer
from dmr.routing import Router, path

from kroker_api._emit import assemble
from kroker_api.control_plane.core import (
    Problem401Unauthenticated,
    Problem403CsrfRejected,
    Problem404NotFound2,
    Problem401Unauthenticated2,
    Problem422ValidationFailed2,
    Problem503EngineUnavailable,
)
from kroker_api.control_plane.work import (
    Problem403ActionForbidden,
    Problem409ReleaseConflict,
    TaskFencing,
    TaskLock,
)

LOGOUT = "identity_logoutSession"
RELEASE = "work_releaseTask"


class Base(Controller[PydanticSerializer]):
    pass


class ReleasePath(pydantic.BaseModel):
    run_id: str
    task_id: str


def logout_responses(unauth=Problem401Unauthenticated, csrf=Problem403CsrfRejected):
    return [
        ResponseSpec(unauth, status_code=HTTPStatus.UNAUTHORIZED,
                     description="Unauthenticated - no valid session cookie (FR-ID-004)."),
        ResponseSpec(csrf, status_code=HTTPStatus.FORBIDDEN,
                     description="Forbidden - the write carried no valid X-CSRF-Token."),
    ]  # fmt: skip


def named(method, function):
    # dmr takes the HTTP method from the function's name, so the handler must carry it.
    function.__name__ = function.__qualname__ = method
    return function


def logout_class(responses=None, *, status=HTTPStatus.NO_CONTENT, operation_id=LOGOUT,
                 method="post", extra_get=False):
    def handler(self) -> None:
        return None

    attrs = {method: modify(operation_id=operation_id, summary="End the session",
                           tags=["identity"], status_code=status,
                           security=[{"sessionCookie": []}],
                           extra_responses=(
                               logout_responses() if responses is None else responses
                           ))(named(method, handler))}  # fmt: skip
    if extra_get:
        def probe(self) -> None:
            return None

        attrs["get"] = modify(operation_id="identity_logoutProbe", summary="a probe",
                              tags=["identity"], status_code=HTTPStatus.OK,
                              security=[{"sessionCookie": []}], extra_responses=[],
                              )(named("get", probe))
    return type("Logout", (Base,), attrs)


def release_responses(
    *,
    status_409=Problem409ReleaseConflict,
    status_403=Problem403ActionForbidden,
):
    return [
        ResponseSpec(Problem401Unauthenticated2, status_code=HTTPStatus.UNAUTHORIZED,
                     description="Unauthenticated - no valid session cookie or token."),
        ResponseSpec(status_403, status_code=HTTPStatus.FORBIDDEN,
                     description="Forbidden - an agent principal (not_a_person)."),
        ResponseSpec(Problem404NotFound2, status_code=HTTPStatus.NOT_FOUND,
                     description="Not found - an unknown run, or a task the run does not hold."),
        ResponseSpec(status_409, status_code=HTTPStatus.CONFLICT,
                     description="Conflict - no lock of the caller's holding."),
        ResponseSpec(Problem422ValidationFailed2, status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
                     description="Unprocessable - a run id or a task id outside the allowed set."),
        ResponseSpec(Problem503EngineUnavailable, status_code=HTTPStatus.SERVICE_UNAVAILABLE,
                     description="Service unavailable - the workflow engine could not be reached "
                                 "(engine_unavailable)."),
    ]  # fmt: skip


def release_class(responses=None, *, path_model=ReleasePath, body=TaskFencing,
                  success=TaskLock, operation_id=RELEASE):
    def handler(self, parsed_path: PathParam[path_model], parsed_body: Body[body]) -> success:
        raise NotImplementedError

    decorated = modify(operation_id=operation_id, summary="Release a pulled task",
                       tags=["work"], status_code=HTTPStatus.OK,
                       security=[{"sessionCookie": []}, {"patBearer": []}],
                       extra_responses=(
                           release_responses() if responses is None else responses
                       ))(named("post", handler))  # fmt: skip
    return type("Release", (Base,), {"post": decorated})


RELEASE_PATH = "runs/<str:run_id>/tasks/<str:task_id>/release"
CASES = {
    "logout-exact": lambda: Router("api/v1/", [path("auth/logout", logout_class().as_view())]),
    "logout-method-swapped": lambda: Router(
        "api/v1/", [path("auth/logout", logout_class(method="get").as_view())]),
    "logout-extra-method": lambda: Router(
        "api/v1/", [path("auth/logout", logout_class(extra_get=True).as_view())]),
    "logout-path-drift": lambda: Router(
        "api/v1/", [path("auth/sign-out", logout_class().as_view())]),
    "logout-trailing-slash": lambda: Router(
        "api/v1/", [path("auth/logout/", logout_class().as_view())]),
    "logout-prefix-drift": lambda: Router(
        "api/v2/", [path("auth/logout", logout_class().as_view())]),
    "logout-swapped-dtos": lambda: Router("api/v1/", [path("auth/logout", logout_class(
        logout_responses(unauth=Problem403CsrfRejected, csrf=Problem401Unauthenticated)
    ).as_view())]),
    "logout-status-drift": lambda: Router("api/v1/", [path("auth/logout", logout_class(
        status=HTTPStatus.OK).as_view())]),
    "logout-array-of-wrong-item": lambda: Router("api/v1/", [path("auth/logout", logout_class(
        logout_responses(unauth=list[Problem401Unauthenticated])).as_view())]),
    "logout-inline-response": lambda: Router("api/v1/", [path("auth/logout", logout_class(
        logout_responses(csrf=dict[str, str])).as_view())]),
    "logout-operation-ids-swapped": lambda: Router("api/v1/", [
        path("auth/logout", logout_class(operation_id=RELEASE).as_view()),
        path(RELEASE_PATH, release_class(operation_id=LOGOUT).as_view()),
    ]),
    "release-exact": lambda: Router("api/v1/", [path(RELEASE_PATH, release_class().as_view())]),
    "release-body-wrong-dto": lambda: Router("api/v1/", [path(
        RELEASE_PATH, release_class(body=ReleasePath).as_view())]),
    "release-body-inline": lambda: Router("api/v1/", [path(
        RELEASE_PATH, release_class(body=dict[str, str]).as_view())]),
    "release-success-array": lambda: Router("api/v1/", [path(
        RELEASE_PATH, release_class(success=list[TaskFencing]).as_view())]),
    "release-409-403-swapped": lambda: Router("api/v1/", [path(RELEASE_PATH, release_class(
        release_responses(status_409=Problem403ActionForbidden,
                          status_403=Problem409ReleaseConflict)).as_view())]),
}

MODE = sys.argv[1]
if MODE in CASES:
    document = dict(build_schema(CASES[MODE]()).convert())
    print(json.dumps(assemble(document, "control-plane"), default=str))
elif MODE == "audit":
    api_dir = os.environ["PROBE_API_DIR"]
    document = dict(build_schema(CASES["logout-exact"]()).convert())
    opened = []

    def hook(event, args):
        if event == "open" and args and isinstance(args[0], str) and args[0].startswith(api_dir):
            opened.append(args[0])

    sys.addaudithook(hook)
    assemble(document, "control-plane")
    print(json.dumps({"api_reads": opened}))
elif MODE == "plane":
    document = dict(build_schema(CASES["logout-exact"]()).convert())
    try:
        assemble(document, "admin-plane")
        print(json.dumps({"raised": None}))
    except Exception as error:
        print(json.dumps({"raised": type(error).__name__}))
elif MODE == "pure":
    import copy as copies

    document = dict(build_schema(CASES["logout-exact"]()).convert())
    before = copies.deepcopy(document)
    first = assemble(document, "control-plane")
    kept = copies.deepcopy(first)
    first["paths"].clear()
    second = assemble(document, "control-plane")
    print(json.dumps({"input_unchanged": document == before, "same": second == kept}))
else:
    raise SystemExit(f"no such mode: {MODE}")
"""


def _child(mode: str, *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    environment = child_env(
        DJANGO_SETTINGS_MODULE=SETTINGS,
        PYTHONPATH=str(SRC),
        PROBE_API_DIR=str(API_DIR),
        **(env or {}),
    )
    return subprocess.run(
        [sys.executable, "-c", CHILD, mode],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )


def _as_json(done: subprocess.CompletedProcess) -> dict[str, Any]:
    assert done.returncode == 0, done.stderr[-1500:]
    return json.loads(done.stdout.strip().splitlines()[-1])


@functools.cache
def _control_ids() -> tuple[str, ...]:
    """Every operationId of the control-plane contract, from the bundle."""
    import tempfile

    with tempfile.TemporaryDirectory() as scratch:
        output = bundle(root_for("control-plane"), Path(scratch) / "control-plane.yaml")
        contract = yaml.safe_load(Path(output).read_text(encoding="utf-8"))
    return tuple(
        op["operationId"]
        for item in contract["paths"].values()
        for method, op in item.items()
        if method in METHODS
    )


def _emitted(case: str, tmp_path: Path) -> Path:
    document = _as_json(_child(case))
    path = tmp_path / f"{case}.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _diff(case: str, keep: tuple[str, ...], tmp_path: Path) -> subprocess.CompletedProcess:
    """diff_emitted.py on the case's emitted document; the pending list is every operation but
    `keep`, so the diff compares exactly the operations the case emits."""
    document = _emitted(case, tmp_path)
    pending = tmp_path / f"pending-{case}.yaml"
    pending.write_text(
        yaml.safe_dump({"control-plane": sorted(set(_control_ids()) - set(keep))}),
        encoding="utf-8",
    )
    return subprocess.run(
        [
            sys.executable,
            "scripts/contracts/diff_emitted.py",
            str(document),
            "control-plane",
            "--pending",
            str(pending),
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )


def _refused(case: str, keep: tuple[str, ...], tmp_path: Path) -> None:
    result = _diff(case, keep, tmp_path)
    assert result.returncode == 1, (case, result.stdout, result.stderr[-1500:])
    assert result.stdout == "", case
    assert "Traceback" not in result.stderr, case


# --- assembly: the exact routes (controls) --------------------------------------------------------


@pytest.mark.parametrize(
    ("case", "keep"),
    [
        pytest.param("logout-exact", (LOGOUT,), id="logout"),
        pytest.param("release-exact", (RELEASE,), id="release-path-and-body"),
    ],
)
def test_c01_control_the_exact_route_assembles_to_the_contract(case, keep, tmp_path):
    result = _diff(case, keep, tmp_path)
    assert result.returncode == 0, (case, result.stdout, result.stderr[-1500:])


# ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case",
    [
        "logout-method-swapped",
        "logout-extra-method",
        "logout-path-drift",
        "logout-trailing-slash",
        "logout-prefix-drift",
        "logout-swapped-dtos",
        "logout-status-drift",
        "logout-array-of-wrong-item",
        "logout-inline-response",
    ],
)
def test_a01_a_logout_route_that_differs_from_the_contract_is_refused(case, tmp_path):
    _refused(case, (LOGOUT,), tmp_path)


def test_a02_two_operationIds_on_each_others_paths_are_refused(tmp_path):
    _refused("logout-operation-ids-swapped", (LOGOUT, RELEASE), tmp_path)


@pytest.mark.parametrize(
    "case",
    [
        "release-body-wrong-dto",
        "release-body-inline",
        "release-success-array",
        "release-409-403-swapped",
    ],
)
def test_a03_a_release_route_that_differs_from_the_contract_is_refused(case, tmp_path):
    _refused(case, (RELEASE,), tmp_path)


# ----------------------------------------------------------------------------------------------


def test_p01_assembly_reads_nothing_under_api_at_runtime():
    reads = _as_json(_child("audit"))["api_reads"]
    assert reads == [], reads


def test_p02_an_unknown_plane_is_refused_by_raising():
    raised = _as_json(_child("plane"))["raised"]
    assert raised is not None, "assemble emitted a document for a plane it does not know"


def test_p03_assembly_leaves_its_input_unchanged_and_shares_nothing_with_its_output():
    result = _as_json(_child("pure"))
    assert result["input_unchanged"] is True, result
    assert result["same"] is True, result


# ----------------------------------------------------------------------------------------------


class Sample(ContractModel):
    name: str
    note: str | None = Field(default=None, json_schema_extra={NON_NULL: True})
    kind: str | None = Field(default=None, alias="type", json_schema_extra={NON_NULL: True})
    tag: str | None = None


class Outer(ContractModel):
    child: Sample


class Listed(ContractModel):
    items: list[Sample]


class Attributes:
    """An object that carries the fields as attributes, for from_attributes."""

    name = "a"
    note = None
    kind = None
    tag = None


def _refused_null(call, wire: str) -> None:
    with pytest.raises(ValueError) as info:
        call()
    assert "never null" in str(info.value) and wire in str(info.value), str(info.value)


def test_n01_an_explicit_null_for_a_non_nullable_field_is_refused_by_its_name():
    _refused_null(lambda: Sample.model_validate({"name": "a", "note": None}), "note")


def test_n02_an_explicit_null_for_an_aliased_field_is_refused_by_its_wire_name():
    _refused_null(lambda: Sample.model_validate({"name": "a", "type": None}), "type")


def test_n03_an_explicit_null_under_the_python_name_of_an_aliased_field_is_refused():
    _refused_null(lambda: Sample.model_validate({"name": "a", "kind": None}), "type")


def test_n04_a_null_at_a_nested_depth_is_refused():
    _refused_null(lambda: Outer.model_validate({"child": {"name": "a", "note": None}}), "note")


def test_n05_a_null_inside_a_list_item_is_refused():
    _refused_null(lambda: Listed.model_validate({"items": [{"name": "a", "note": None}]}), "note")


def test_n06_a_null_in_json_input_is_refused():
    _refused_null(lambda: Sample.model_validate_json('{"name": "a", "note": null}'), "note")


def test_n07_a_null_taken_from_attributes_is_refused():
    _refused_null(lambda: Sample.model_validate(Attributes(), from_attributes=True), "note")


def test_n08_an_unset_field_is_not_serialised_by_any_path():
    sample = Sample(name="a")
    for dumped in (
        sample.model_dump(),
        sample.model_dump(by_alias=True),
        json.loads(sample.model_dump_json()),
        json.loads(sample.model_dump_json(by_alias=True)),
    ):
        assert "note" not in dumped and "type" not in dumped and "kind" not in dumped, dumped


def test_n09_an_unset_field_is_not_serialised_inside_a_nested_model():
    dumped = Outer(child=Sample(name="a")).model_dump()
    assert "note" not in dumped["child"] and "type" not in dumped["child"], dumped


def test_n10_a_nulled_copy_does_not_serialise_the_null():
    copy_ = Sample(name="a", note="x").model_copy(update={"note": None})
    assert "note" not in copy_.model_dump(), copy_.model_dump()


def test_n11_a_constructed_null_does_not_serialise_the_null():
    built = Sample.model_construct(name="a", note=None)
    assert "note" not in built.model_dump(), built.model_dump()


def test_n12_a_nullable_field_still_accepts_and_serialises_null():
    dumped = Sample.model_validate({"name": "a", "tag": None}).model_dump()
    assert dumped["tag"] is None and "note" not in dumped, dumped


# ----------------------------------------------------------------------------------------------


def _generated_models() -> list[tuple[str, type[pydantic.BaseModel]]]:
    found: list[tuple[str, type[pydantic.BaseModel]]] = []
    for plane in PLANES:
        package = importlib.import_module(f"kroker_api.{plane}")
        for info in pkgutil.iter_modules(package.__path__):
            module = importlib.import_module(f"kroker_api.{plane}.{info.name}")
            for name, value in vars(module).items():
                if (
                    isinstance(value, type)
                    and issubclass(value, pydantic.BaseModel)
                    and value.__module__ == module.__name__
                    and value.model_fields
                    and not issubclass(value, pydantic.RootModel)
                ):
                    found.append((f"{plane}.{info.name}.{name}", value))
    return found


GENERATED = _generated_models()
NON_NULL_MODELS = [
    (name, model)
    for name, model in GENERATED
    if any(
        isinstance(field.json_schema_extra, dict) and field.json_schema_extra.get(NON_NULL)
        for field in model.model_fields.values()
    )
]


def test_g00_every_generated_model_with_fields_is_a_contract_model():
    offenders = [name for name, model in GENERATED if not issubclass(model, ContractModel)]
    assert offenders == [], offenders


@pytest.mark.parametrize(
    ("name", "model"), NON_NULL_MODELS, ids=[name for name, _ in NON_NULL_MODELS]
)
def test_g01_a_generated_non_nullable_field_refuses_null_and_is_never_serialised_as_null(
    name, model
):
    fields = {
        field.alias or key: field
        for key, field in model.model_fields.items()
        if isinstance(field.json_schema_extra, dict) and field.json_schema_extra.get(NON_NULL)
    }
    problems = []
    dumped = model.model_construct().model_dump(by_alias=True)
    for wire in fields:
        if wire in dumped and dumped[wire] is None:
            problems.append(f"{wire} is serialised as null when unset")
        try:
            model.model_validate({wire: None})
        except ValueError as error:
            if "never null" not in str(error):
                problems.append(f"{wire}: refused for another reason ({str(error)[:120]})")
        else:
            problems.append(f"{wire}: an explicit null is accepted")
    assert problems == [], (name, problems)
