"""tests for scripts/contracts/parity.py (T019, R-21, CR-10)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

import scripts.contracts.parity as parity
from scripts.contracts.bundle import REPO_ROOT, output_for, root_for

API = "src/sdlc/dashboard/api.py"
READ = "src/sdlc/dashboard/read_routes.py"
BOARD = "src/sdlc/board/api.py"
AGENT = "src/sdlc/operator/agent.py"

DASHBOARD_API = """\
from fastapi import APIRouter


def create_router(poller):
    router = APIRouter()

    @router.get("/runs")
    async def runs():
        return []

    @router.post("/runs")
    async def start():
        return {}

    @router.post(
        "/runs/{run_id}/answer",
    )
    async def answer(run_id: str):
        return {}

    router.include_router(register_read_routes(poller))
    return router
"""
READ_ROUTES = """\
from fastapi import APIRouter


def register_read_routes(poller) -> APIRouter:
    router = APIRouter()

    @router.get("/fleet/summary")
    async def fleet():
        return {}

    @router.get("/compare")
    async def compare():
        return {}
    return router
"""
BOARD_API = """\
from fastapi import FastAPI


def create_app():
    app = FastAPI(title="SDLC Agent Board", version="1.0")

    @app.get("/projects")
    def projects():
        return []

    @app.post("/projects/{project}/tasks/{task_id}/claim")
    def claim(project: str, task_id: str):
        return {}
    return app
"""
OPERATOR_AGENT = """\
def _starts_a_turn(scope) -> bool:
    return scope.get("method", "").upper() == "POST" and scope.get("path", "").endswith("/chat")
"""
FILES = {API: DASHBOARD_API, READ: READ_ROUTES, BOARD: BOARD_API, AGENT: OPERATOR_AGENT}
BROKEN = "def broken(:\n"
NOT_A_ROUTE = (
    "    @app.exception_handler(404)\n"
    "    def missing(request):\n"
    "        return {}\n"
    "\n"
    '    @app.middleware("http")\n'
    "    async def trace(request, call_next):\n"
    "        return await call_next(request)\n"
    "\n"
    '    @app.get("/projects")'
)
TWICE = (
    '    @app.get("/projects")\n'
    "    def projects_again():\n"
    "        return []\n"
    "\n"
    '    @app.post("/projects/{project}/tasks/{task_id}/claim")'
)
MISSING = object()
CLAIM = "/projects/{project}/tasks/{task_id}/claim"
CONTROL = [
    ("get", "/v1/runs", "runs_list", ["GET /runs", "/fleet/summary"]),
    ("post", "/v1/runs", "runs_start", "POST /runs"),
    ("post", "/v1/runs/{run_id}/answer", "runs_answer", "/runs/{run_id}/answer"),
    ("get", "/v1/compare", "factory_compare", "/compare"),
    ("post", "/v1/chat/messages", "chat_postMessage", "/chat"),
]
DATA = [
    ("get", "/v1/projects", "board_projects", "/projects"),
    ("post", "/v1/projects/{project}/tasks/{task_id}/claim", "board_claim", CLAIM),
]
START, ANSWER, CHAT = CONTROL[1], CONTROL[2], CONTROL[4]
LIST_BARE = ("get", "/v1/runs", "runs_list", "/runs")


def make_root(root: Path, changes: dict[str, str | None] | None = None) -> Path:
    """Write the four source files under `root`; a change maps a file to new
    text, or to None to leave it out."""
    for relative, text in {**FILES, **(changes or {})}.items():
        if text is not None:
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    return root


def document(*rows: tuple[str, str, str | None, object]) -> dict:
    """(method, path, operationId, parity value); MISSING leaves the extension out."""
    paths: dict[str, dict] = {}
    for method, path, operation_id, value in rows:
        operation: dict = {} if operation_id is None else {"operationId": operation_id}
        if value is not MISSING:
            operation["x-kroker-parity"] = value
        paths.setdefault(path, {})[method] = operation
    return {"paths": paths}


def ctrl(*rows: tuple[str, str, str | None, object]) -> dict:
    return {"control-plane": document(*rows), "data-plane": document(*DATA)}


def data(*rows: tuple[str, str, str | None, object]) -> dict:
    return {"control-plane": document(*CONTROL), "data-plane": document(*rows)}


CLEAN = ctrl(*CONTROL)


def findings(result: list) -> list[tuple[str | None, str]]:
    return [(str(f.path) if f.path is not None else None, f.message) for f in result]


def mentions(result: list) -> list[tuple]:
    return [(m.plane, m.where, m.value, m.method, m.path) for m in result]


def test_a_routes_of_the_fixture(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.todays_routes(root)
    assert [(r.method, r.path, r.surface) for r in result[0]] + findings(result[1]) == [
        ("get", "/runs", "dashboard"),
        ("post", "/runs", "dashboard"),
        ("post", "/runs/{run_id}/answer", "dashboard"),
        ("get", "/fleet/summary", "dashboard"),
        ("get", "/compare", "dashboard"),
        ("get", "/projects", "board"),
        ("post", "/projects/{project}/tasks/{task_id}/claim", "board"),
        ("post", "/chat", "operator"),
    ]


def test_b_clean_document_set(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == []


def test_c_route_carried_by_no_operation(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(root, ctrl(*(row for row in CONTROL if row[1] != "/v1/compare")))
    assert findings(result) == [
        (None, "today's route GET /compare (dashboard) is carried by no operation"),
    ]


def test_d_route_carried_by_two_operations(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(
        root, data(*DATA, ("get", "/v1/projects/{project}/compare", "board_compare", "/compare"))
    )
    assert findings(result) == [
        (
            None,
            "today's route GET /compare is carried 2 times, by control-plane GET /v1/compare "
            "(factory_compare), data-plane GET "
            "/v1/projects/{project}/compare (board_compare); expected exactly once",
        ),
    ]


def test_e_findings_come_in_a_fixed_order(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(
        root,
        {
            "control-plane": document(
                ("get", "/v1/runs", "runs_list", ["/runs", "/fleet/summary"]),
                ("get", "/v1/run", "runs_list_again", "/run"),
                START,
                ANSWER,
                CHAT,
            ),
            "data-plane": document(
                *DATA, ("get", "/v1/projects/{project}", "board_project", "/projects")
            ),
        },
    )
    assert findings(result) == [
        (None, "today's route GET /compare (dashboard) is carried by no operation"),
        (
            None,
            "today's route GET /projects is carried 2 times, by data-plane GET /v1/projects "
            "(board_projects), data-plane GET "
            "/v1/projects/{project} (board_project); expected exactly once",
        ),
        (
            None,
            "control-plane GET /v1/runs (runs_list) carries '/runs', "
            "which today's code serves as GET and POST: write the method",
        ),
        (
            None,
            "control-plane GET /v1/run (runs_list_again) "
            "carries '/run', which today's code does not serve",
        ),
    ]


def test_g_bare_path_for_two_methods_is_refused(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(root, ctrl(LIST_BARE, START, ANSWER, CONTROL[3], CHAT))
    assert findings(result) == [
        (None, "today's route GET /fleet/summary (dashboard) is carried by no operation"),
        (
            None,
            "control-plane GET /v1/runs (runs_list) carries '/runs', "
            "which today's code serves as GET and POST: write the method",
        ),
    ]


def test_h1_value_with_method_names_its_route(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(
        root,
        ctrl(
            CONTROL[0], ("post", "/v1/runs", "runs_start", "GET /compare"), ANSWER, CONTROL[3], CHAT
        ),
    )
    assert findings(result) == [
        (None, "today's route POST /runs (dashboard) is carried by no operation"),
        (
            None,
            "today's route GET /compare is carried 2 times, by control-plane POST /v1/runs "
            "(runs_start), control-plane GET /v1/compare (factory_compare); expected exactly once",
        ),
    ]


def test_h2b_value_with_lowercase_method_names_its_route(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(
        root,
        ctrl(
            CONTROL[0], ("post", "/v1/runs", "runs_start", "post /runs"), ANSWER, CONTROL[3], CHAT
        ),
    )
    assert findings(result) == []


def test_i1b_value_naming_no_route_of_today(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(root, ctrl(*CONTROL, ("get", "/v1/nope", "nope", "GET /nope")))
    assert findings(result) == [
        (
            None,
            "control-plane GET /v1/nope (nope) carries "
            "'GET /nope', which today's code does not serve",
        ),
    ]


def test_i2b_value_naming_no_route_bare_method(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(root, ctrl(*CONTROL, ("get", "/v1/x", "bare_method", "POST")))
    assert findings(result) == [
        (
            None,
            "control-plane GET /v1/x (bare_method) "
            "carries 'POST', which today's code does not serve",
        ),
    ]


def test_i3b_value_naming_no_route_delete(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(
        root, ctrl(*CONTROL, ("delete", "/v1/runs", "odd", "DELETE /runs"))
    )
    assert findings(result) == [
        (
            None,
            "control-plane DELETE /v1/runs (odd) carries "
            "'DELETE /runs', which today's code does not serve",
        ),
    ]


def test_w_mentions_read_from_every_plane_in_order(tmp_path: Path):
    make_root(tmp_path, {})
    got, problems = parity.parity_mentions(CLEAN)
    assert mentions(got) + findings(problems) == [
        ("control-plane", "GET /v1/runs (runs_list)", "GET /runs", "get", "/runs"),
        ("control-plane", "GET /v1/runs (runs_list)", "/fleet/summary", None, "/fleet/summary"),
        ("control-plane", "POST /v1/runs (runs_start)", "POST /runs", "post", "/runs"),
        (
            "control-plane",
            "POST /v1/runs/{run_id}/answer (runs_answer)",
            "/runs/{run_id}/answer",
            None,
            "/runs/{run_id}/answer",
        ),
        ("control-plane", "GET /v1/compare (factory_compare)", "/compare", None, "/compare"),
        ("control-plane", "POST /v1/chat/messages (chat_postMessage)", "/chat", None, "/chat"),
        ("data-plane", "GET /v1/projects (board_projects)", "/projects", None, "/projects"),
        (
            "data-plane",
            "POST /v1/projects/{project}/tasks/{task_id}/claim (board_claim)",
            "/projects/{project}/tasks/{task_id}/claim",
            None,
            "/projects/{project}/tasks/{task_id}/claim",
        ),
    ]


def test_todays_routes_of_the_real_repository():
    routes, problems = parity.todays_routes()
    assert problems == []
    assert routes == [
        parity.Route("get", "/runs", "dashboard"),
        parity.Route("get", "/runs/{run_id}", "dashboard"),
        parity.Route("get", "/inbox", "dashboard"),
        parity.Route("get", "/events", "dashboard"),
        parity.Route("post", "/runs/{run_id}/answer", "dashboard"),
        parity.Route("post", "/runs/{run_id}/decide", "dashboard"),
        parity.Route("get", "/graphs/catalog", "dashboard"),
        parity.Route("post", "/graphs/parse", "dashboard"),
        parity.Route("post", "/graphs/serialize", "dashboard"),
        parity.Route("post", "/graphs/validate", "dashboard"),
        parity.Route("post", "/graphs", "dashboard"),
        parity.Route("get", "/graphs/{sha}", "dashboard"),
        parity.Route("get", "/runs/{run_id}/graph", "dashboard"),
        parity.Route("get", "/runs/{run_id}/graph_state", "dashboard"),
        parity.Route("post", "/runs", "dashboard"),
        parity.Route("get", "/fleet/summary", "dashboard"),
        parity.Route("get", "/graphs/shipped", "dashboard"),
        parity.Route("get", "/compare", "dashboard"),
        parity.Route("get", "/interfaces", "dashboard"),
        parity.Route("get", "/projects", "board"),
        parity.Route("get", "/projects/{project}", "board"),
        parity.Route("get", "/projects/{project}/artifacts/{key}", "board"),
        parity.Route("get", "/projects/{project}/artifacts/{key}/versions/{version_id}", "board"),
        parity.Route("get", "/projects/{project}/artifacts/{key}/current/markdown", "board"),
        parity.Route(
            "get", "/projects/{project}/artifacts/{key}/versions/{version_id}/markdown", "board"
        ),
        parity.Route("get", "/projects/{project}/tasks", "board"),
        parity.Route("get", "/projects/{project}/tasks/{task_id}", "board"),
        parity.Route("get", "/projects/{project}/events", "board"),
        parity.Route("get", "/projects/{project}/stats", "board"),
        parity.Route("post", "/projects/{project}/tasks/{task_id}/claim", "board"),
        parity.Route("patch", "/projects/{project}/tasks/{task_id}", "board"),
        parity.Route("post", "/chat", "operator"),
    ]


def test_every_todays_route_is_carried_exactly_once(tmp_path: Path):
    documents, problems = parity.load_documents(directory=tmp_path)
    assert problems == []
    assert parity.check_parity(None, documents) == []


def test_main_reports_a_plane_that_cannot_be_bundled_and_compares_nothing(capsys):
    assert parity.main(["no-such-plane"]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == (
        f"{output_for('no-such-plane')}: redocly bundle failed for {root_for('no-such-plane')}:"
    )
    # The detail lines are redocly's own error output and vary by environment
    # (CI runners emit more diagnostic lines than a local checkout); the tool's
    # contract is the header plus a failed-bundle report with no comparison.
    assert len(lines) >= 2
    assert "does not exist" in "\n".join(lines)
    assert not any("carried by" in line or "parity ok" in line for line in lines)


def test_f1_typed_value(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(
        root,
        ctrl(
            ("get", "/v1/runs", "runs_list", ["DELETE /runs", "/fleet/summary"]),
            START,
            ANSWER,
            CONTROL[3],
            CHAT,
        ),
    )
    assert findings(result) == [
        (None, "today's route GET /runs (dashboard) is carried by no operation"),
        (
            None,
            "control-plane GET /v1/runs (runs_list) carries 'DELETE /runs', which today's code "
            "does not serve",
        ),
    ]


def test_f2_typed_value(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(root, ctrl(*CONTROL, ("get", "/v1/nope", "nope", "GET /nope")))
    assert findings(result) == [
        (
            None,
            "control-plane GET /v1/nope (nope) carries 'GET /nope', which today's code does not "
            "serve",
        ),
    ]


def test_f3_a_method_word_with_no_path_is(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(root, ctrl(*CONTROL, ("get", "/v1/x", "bare_method", "POST")))
    assert findings(result) == [
        (
            None,
            "control-plane GET /v1/x (bare_method) carries 'POST', which today's code does not "
            "serve",
        ),
    ]


def test_h2_the_path_of_a_typed_value_is(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(
        root,
        ctrl(
            CONTROL[0], ("post", "/v1/runs", "runs_start", "POST /RUNS"), ANSWER, CONTROL[3], CHAT
        ),
    )
    assert findings(result) == [
        (None, "today's route POST /runs (dashboard) is carried by no operation"),
        (
            None,
            "control-plane POST /v1/runs (runs_start) carries 'POST /RUNS', which today's code "
            "does not serve",
        ),
    ]


def test_x_an_operation_without_an_operationid_still_counts(tmp_path: Path):
    make_root(tmp_path, {})
    got, problems = parity.parity_mentions(ctrl(("get", "/v1/runs", None, "/compare")))
    assert mentions(got) + findings(problems) == [
        ("control-plane", "GET /v1/runs", "/compare", None, "/compare"),
        ("data-plane", "GET /v1/projects (board_projects)", "/projects", None, "/projects"),
        (
            "data-plane",
            "POST /v1/projects/{project}/tasks/{task_id}/claim (board_claim)",
            "/projects/{project}/tasks/{task_id}/claim",
            None,
            "/projects/{project}/tasks/{task_id}/claim",
        ),
    ]


def test_y_the_same_route_twice_in_one_list(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(
        root,
        ctrl(
            ("get", "/v1/runs", "runs_list", ["/fleet/summary", "/compare", "/compare"]),
            *CONTROL[1:],
        ),
    )
    assert findings(result) == [
        (None, "today's route GET /runs (dashboard) is carried by no operation"),
        (
            None,
            "today's route GET /compare is carried 3 times, by control-plane GET /v1/runs "
            "(runs_list), control-plane GET /v1/runs (runs_list), control-plane GET /v1/compare "
            "(factory_compare); expected exactly once",
        ),
    ]


def test_i1_paths_that_are_an_f_string_every(tmp_path: Path):
    root = make_root(
        tmp_path, {"src/sdlc/dashboard/api.py": DASHBOARD_API.replace('"/runs"', 'f"/runs/{base}"')}
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        (
            "src/sdlc/dashboard/api.py",
            "@router.get(): the route path is not a plain string literal",
        ),
        (
            "src/sdlc/dashboard/api.py",
            "@router.post(): the route path is not a plain string literal",
        ),
    ]


def test_i2_paths_given_as_a_keyword_argument(tmp_path: Path):
    root = make_root(
        tmp_path, {"src/sdlc/dashboard/api.py": DASHBOARD_API.replace('"/runs"', 'path="/runs"')}
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        (
            "src/sdlc/dashboard/api.py",
            "@router.get(): the route path is not a plain string literal",
        ),
        (
            "src/sdlc/dashboard/api.py",
            "@router.post(): the route path is not a plain string literal",
        ),
    ]


def test_j1_routes_on_a_name_that_is_not(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            "src/sdlc/dashboard/api.py": DASHBOARD_API.replace(
                "    router = APIRouter()\n", "    router = build()\n"
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        ("src/sdlc/dashboard/api.py", "@router.get(): not on a router or app built in this file"),
        ("src/sdlc/dashboard/api.py", "@router.post(): not on a router or app built in this file"),
        ("src/sdlc/dashboard/api.py", "@router.post(): not on a router or app built in this file"),
    ]


def test_j2_an_alias_of_the_router(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            "src/sdlc/dashboard/api.py": DASHBOARD_API.replace(
                "    @router.get(", "    api = router\n    @api.get("
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        ("src/sdlc/dashboard/api.py", "@api.get(): not on a router or app built in this file"),
    ]


def test_k1_include_router_with_a_prefix(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            "src/sdlc/dashboard/api.py": DASHBOARD_API.replace(
                "register_read_routes(poller)", 'register_read_routes(poller), prefix="/api"'
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        (
            "src/sdlc/dashboard/api.py",
            "include_router(...): a router prefix this check does not join",
        ),
    ]


def test_k2_apirouter_with_a_prefix(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            "src/sdlc/dashboard/read_routes.py": READ_ROUTES.replace(
                "APIRouter()", 'APIRouter(prefix="/api")'
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        (
            "src/sdlc/dashboard/read_routes.py",
            "APIRouter(...): a router prefix this check does not join",
        ),
    ]


def test_k3_an_empty_prefix_is_fine(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            "src/sdlc/dashboard/read_routes.py": READ_ROUTES.replace(
                "APIRouter()", 'APIRouter(prefix="")'
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == []


def test_l1_a_websocket_route(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            "src/sdlc/board/api.py": BOARD_API.replace(
                '    @app.get("/projects")',
                '    @app.websocket("/ws")\n    def ws(websocket):\n        pass\n\n'
                '    @app.get("/projects")',
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        ("src/sdlc/board/api.py", "app.websocket(): a route style this check does not read"),
    ]


def test_l2_app_mount(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            "src/sdlc/board/api.py": BOARD_API.replace(
                "    return app", '    app.mount("/sub", sub)\n    return app'
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        ("src/sdlc/board/api.py", "app.mount(): a route style this check does not read"),
    ]


def test_l3_app_add_api_route(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            "src/sdlc/board/api.py": BOARD_API.replace(
                "    return app", '    app.add_api_route("/x", handler)\n    return app'
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        ("src/sdlc/board/api.py", "app.add_api_route(): a route style this check does not read"),
    ]


def test_l4_decorators_that_are_not_routes_are_ignored(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            "src/sdlc/board/api.py": BOARD_API.replace(
                '    @app.get("/projects")',
                NOT_A_ROUTE,
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == []


def test_m_a_file_that_holds_no_route(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            "src/sdlc/dashboard/read_routes.py": READ_ROUTES.replace(
                "    @router.get(", "    # @router.get("
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        ("src/sdlc/dashboard/read_routes.py", "declares no route; it moved or changed shape"),
    ]


def test_n1_a_source_file_that_is_missing(tmp_path: Path):
    root = make_root(tmp_path, {"src/sdlc/board/api.py": None})
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        ("src/sdlc/board/api.py", "cannot be read: FileNotFoundError"),
    ]


def test_n2_a_source_file_that_does_not_parse(tmp_path: Path):
    root = make_root(tmp_path, {"src/sdlc/board/api.py": "def broken(:\n"})
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        ("src/sdlc/board/api.py", "cannot be parsed as Python: line 1: invalid syntax"),
    ]


def test_o_two_routes_with_the_same_method_and(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            "src/sdlc/board/api.py": BOARD_API.replace(
                '    @app.post("/projects/{project}/tasks/{task_id}/claim")',
                TWICE,
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        (None, "today's routes share GET /projects: a parity value cannot tell them apart"),
    ]


def test_p1_the_operator_no_longer_names_its_route(tmp_path: Path):
    root = make_root(
        tmp_path, {"src/sdlc/operator/agent.py": OPERATOR_AGENT.replace('"/chat"', '"/turn"')}
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        ("src/sdlc/operator/agent.py", "no longer names the operator route /chat"),
    ]


def test_p2_the_operator_file_is_missing(tmp_path: Path):
    root = make_root(tmp_path, {"src/sdlc/operator/agent.py": None})
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        ("src/sdlc/operator/agent.py", "cannot be read: FileNotFoundError"),
    ]


def test_p3_the_operator_file_does_not_parse(tmp_path: Path):
    root = make_root(tmp_path, {"src/sdlc/operator/agent.py": "def broken(:\n"})
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        ("src/sdlc/operator/agent.py", "cannot be parsed as Python: line 1: invalid syntax"),
    ]


def test_q_no_documents_at_all(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(root, {})
    assert findings(result) == [
        (None, "today's route GET /runs (dashboard) is carried by no operation"),
        (None, "today's route POST /runs (dashboard) is carried by no operation"),
        (None, "today's route POST /runs/{run_id}/answer (dashboard) is carried by no operation"),
        (None, "today's route GET /fleet/summary (dashboard) is carried by no operation"),
        (None, "today's route GET /compare (dashboard) is carried by no operation"),
        (None, "today's route GET /projects (board) is carried by no operation"),
        (
            None,
            "today's route POST /projects/{project}/tasks/{task_id}/claim (board) is carried by "
            "no operation",
        ),
        (None, "today's route POST /chat (operator) is carried by no operation"),
    ]


def test_r_documents_without_a_paths_mapping(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(root, {"control-plane": {}, "data-plane": [], "ingest": "x"})
    assert findings(result) == [
        (
            "build/contracts/control-plane.yaml",
            "expected a mapping with a `paths` mapping (an OpenAPI document)",
        ),
        (
            "build/contracts/data-plane.yaml",
            "expected a mapping with a `paths` mapping (an OpenAPI document)",
        ),
        (
            "build/contracts/ingest.yaml",
            "expected a mapping with a `paths` mapping (an OpenAPI document)",
        ),
    ]


def test_s_a_path_item_that_is_not_a(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(
        root, {"control-plane": {"paths": {"/v1/runs": "a string", "/v1/other": None}}}
    )
    assert findings(result) == [
        (None, "today's route GET /runs (dashboard) is carried by no operation"),
        (None, "today's route POST /runs (dashboard) is carried by no operation"),
        (None, "today's route POST /runs/{run_id}/answer (dashboard) is carried by no operation"),
        (None, "today's route GET /fleet/summary (dashboard) is carried by no operation"),
        (None, "today's route GET /compare (dashboard) is carried by no operation"),
        (None, "today's route GET /projects (board) is carried by no operation"),
        (
            None,
            "today's route POST /projects/{project}/tasks/{task_id}/claim (board) is carried by "
            "no operation",
        ),
        (None, "today's route POST /chat (operator) is carried by no operation"),
    ]


def test_t_parity_at_the_path_item_level_is(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(
        root,
        {
            "control-plane": {
                "paths": {
                    "/v1/runs": {"x-kroker-parity": "/runs", "get": {"operationId": "runs_list"}}
                }
            }
        },
    )
    assert findings(result) == [
        (None, "today's route GET /runs (dashboard) is carried by no operation"),
        (None, "today's route POST /runs (dashboard) is carried by no operation"),
        (None, "today's route POST /runs/{run_id}/answer (dashboard) is carried by no operation"),
        (None, "today's route GET /fleet/summary (dashboard) is carried by no operation"),
        (None, "today's route GET /compare (dashboard) is carried by no operation"),
        (None, "today's route GET /projects (board) is carried by no operation"),
        (
            None,
            "today's route POST /projects/{project}/tasks/{task_id}/claim (board) is carried by "
            "no operation",
        ),
        (None, "today's route POST /chat (operator) is carried by no operation"),
    ]


def test_u_parity_on_every_http_method_is_read(tmp_path: Path):
    root = make_root(tmp_path, {})
    result = parity.check_parity(
        root,
        {
            "control-plane": {
                "paths": {
                    "/v1/runs": {
                        "put": {"operationId": "a", "x-kroker-parity": "/fleet/summary"},
                        "delete": {"operationId": "b", "x-kroker-parity": "/compare"},
                        "patch": {"operationId": "c", "x-kroker-parity": "/runs/{run_id}/answer"},
                        "head": {"operationId": "d", "x-kroker-parity": "/projects"},
                        "options": {"operationId": "e", "x-kroker-parity": CLAIM},
                        "trace": {"operationId": "f", "x-kroker-parity": "/chat"},
                        "parameters": [],
                    }
                }
            }
        },
    )
    assert findings(result) == [
        (None, "today's route GET /runs (dashboard) is carried by no operation"),
        (None, "today's route POST /runs (dashboard) is carried by no operation"),
    ]


@pytest.mark.parametrize(
    ("value", "kept", "shown"),
    [
        (42, [], "42"),
        (None, [], "None"),
        ({"path": "/runs"}, [], "{'path': '/runs'}"),
        (["/runs", 42], ["/runs"], "42"),
        ([["/runs"]], [], "['/runs']"),
        ("", [], "''"),
        ("   ", [], "'   '"),
        (True, [], "True"),
    ],
    ids=["V0", "V1", "V2", "V3", "V4", "V5", "V6", "V7"],
)
def test_v_a_parity_value_that_is_not_route_paths(
    tmp_path: Path, value: object, kept: list[str], shown: str
):
    make_root(tmp_path, {})
    got, problems = parity.parity_mentions(ctrl(("get", "/v1/other", "odd", value)))
    claim = "/projects/{project}/tasks/{task_id}/claim"
    assert mentions(got) + findings(problems) == [
        *[("control-plane", "GET /v1/other (odd)", p, None, p) for p in kept],
        ("data-plane", "GET /v1/projects (board_projects)", "/projects", None, "/projects"),
        ("data-plane", f"POST /v1{claim} (board_claim)", claim, None, claim),
        (
            "build/contracts/control-plane.yaml",
            "GET /v1/other (odd): x-kroker-parity must hold route paths (non-empty strings); "
            f"got {shown}",
        ),
    ]


def test_aa1_an_app_bound_with_a_type_annotation_is_found(tmp_path: Path):
    root = make_root(
        tmp_path,
        {
            API: DASHBOARD_API.replace(
                "    router = APIRouter()\n", "    router: APIRouter = APIRouter()\n"
            )
        },
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == []


def test_aa2_a_path_that_is_a_number_not_a_string(tmp_path: Path):
    root = make_root(tmp_path, {API: DASHBOARD_API.replace('"/runs"', "42")})
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == [
        (API, "@router.get(): the route path is not a plain string literal"),
        (API, "@router.post(): the route path is not a plain string literal"),
    ]


def test_aa3_mount_on_something_that_is_not_an_app_built_in_the_file_is_not_a_route(tmp_path: Path):
    root = make_root(
        tmp_path,
        {BOARD: BOARD_API.replace("    return app", '    other.mount("/x", sub)\n    return app')},
    )
    result = parity.check_parity(root, CLEAN)
    assert findings(result) == []


def test_aa4_load_documents_writes_into_the_directory_it_is_given(tmp_path: Path):
    documents, problems = parity.load_documents(["control-plane"], directory=tmp_path)
    assert problems == []
    assert list(documents) == ["control-plane"]
    assert (tmp_path / "control-plane.yaml").is_file()
    assert isinstance(documents["control-plane"]["paths"], dict)


def test_aa5_main_returns_0_and_says_so_when_nothing_is_wrong(monkeypatch, capsys):
    monkeypatch.setattr(parity, "load_documents", lambda planes: ({}, []))
    monkeypatch.setattr(parity, "check_parity", lambda root, documents: [])
    monkeypatch.setattr(
        parity,
        "todays_routes",
        lambda root=None: ([parity.Route("get", "/runs", "dashboard")], []),
    )
    assert parity.main([]) == 0
    assert capsys.readouterr().out == "parity ok: 1 of today's routes, each carried exactly once\n"


def test_aa6_the_entry_point_passes_its_arguments():
    run = subprocess.run(
        [sys.executable, "-m", "scripts.contracts.parity", "no-such-plane"],
        capture_output=True,
        text=True,
        check=False,
        cwd=REPO_ROOT,
    )
    assert run.returncode == 1
    lines = run.stdout.splitlines()
    assert lines[0] == (
        f"{output_for('no-such-plane')}: redocly bundle failed for {root_for('no-such-plane')}:"
    )
    # The detail lines are redocly's own error output and vary by environment;
    # the tool's contract is the header plus the missing-file diagnosis.
    assert len(lines) >= 2
    assert "does not exist" in "\n".join(lines)
