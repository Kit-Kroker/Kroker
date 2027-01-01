"""027 T426 (CR-P3-13) chaos: the gateway's artifacts routes (api/data-plane/paths/artifacts.yaml).

Contract: .workspace/tmp/be4/t426/contract.md, gateway section. The world (artifacts_chaos_probes)
is seeded in a migrated data store (docker), its blobs written through sdlc's LocalFileStore, and
every case runs in one child interpreter on the gateway's own URLconf. Tokens are signed here with
the keys a local ingest stub publishes, as the board chaos rows do.

Each row checks its precondition first (the route answers 200 for the person who may read it), so
a refusal or a 404 is never a missing route passing as a refusal. A project the token has no role in
and an artifact of no such id answer the same 404 body.

Open decisions the rows do not settle: a blob that cannot be read has no declared 5xx in the
contract (`g08`-`g10` only require that nothing is served and nothing leaks); a codebase map is
listed but has no body renderer (`g07` takes the contract's "unservable" 404).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

pytestmark = pytest.mark.docker

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SRC = REPO / "src"
KIT = REPO / "tests" / "kroker_server"
ENV_BLOCK = ("DJANGO_", "KROKER_", "SDLC_", "PYTHONPATH", "T426_")
ISS, AUD = "kroker", "kroker-gateway"
INGEST = "i" * 32
BASE = "/data/v1"
LIST = f"{BASE}/artifacts"
BILLING, SEARCH, OTHER, NONE = "prj_billing_01", "prj_search_01", "prj_other_01", "prj_nope_01"
NAMES = {BILLING: "Billing", SEARCH: "Search", OTHER: "Other"}
UNKNOWN_ID = "art_999999999"

sys.path.insert(0, str(KIT))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO))
import artifacts_chaos_probes as probes  # noqa: E402
from control_db import control_database  # noqa: E402

# --- tokens and the ingest stub (as the board chaos rows build them) ------------------------------


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwk(key) -> dict[str, Any]:
    public = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    return {**public, "kid": "k-rsa", "alg": "RS256", "use": "sig"}


def _claims(sub: str, projects: list[tuple[str, str]], *, kind: str = "person") -> dict[str, Any]:
    now = int(time.time())
    return {
        "iss": ISS,
        "aud": AUD,
        "sub": sub,
        "iat": now,
        "exp": now + 600,
        "principal": {"id": sub, "kind": kind, "display_name": sub},
        "projects": [{"project_id": p, "role": r} for p, r in projects],
        "brain_space_grants": [],
        "company_owner": False,
    }


def _tokens(key) -> dict[str, str]:
    def sign(payload: dict[str, Any]) -> str:
        return jwt.encode(payload, key, algorithm="RS256", headers={"kid": "k-rsa"})

    return {
        "ann": sign(_claims("usr_ann_01", [(BILLING, "tech_lead"), (SEARCH, "developer")])),
        "bob": sign(_claims("usr_bob_01", [(BILLING, "developer")])),
        "cara": sign(_claims("usr_cara_01", [(SEARCH, "viewer")])),
        "agent": sign(_claims("ses_art_01", [(BILLING, "developer")], kind="agent_session")),
    }


class _IngestHandler(BaseHTTPRequestHandler):
    jwks: dict[str, Any] = {}

    def do_GET(self) -> None:  # noqa: N802 - http.server's name
        if self.headers.get("Authorization") != f"Bearer {INGEST}":
            self.send_response(401)
            self.end_headers()
            return
        path, _, query = self.path.partition("?")
        if path == "/ingest/v1/jwks":
            body: Any = self.jwks
        elif path == "/ingest/v1/projects":
            ids = [i for i in query.split("=", 1)[-1].split(",") if i]
            body = {"items": [{"id": i, "name": NAMES[i]} for i in ids if i in NAMES]}
        else:
            self.send_response(404)
            self.end_headers()
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: Any) -> None:
        return


# --- the world ------------------------------------------------------------------------------------


def _child(env: dict[str, str]) -> dict[str, Any]:
    command = "import artifacts_chaos_probes as p; p.run(); p.emit()"
    environment = {k: v for k, v in os.environ.items() if not k.startswith(ENV_BLOCK)}
    environment["PYTHONPATH"] = os.pathsep.join([str(REPO), str(SRC), str(HERE)])
    environment["DJANGO_SETTINGS_MODULE"] = "kroker_gateway.settings"
    environment.update(env)
    done = subprocess.run(
        [sys.executable, "-c", command],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
    return json.loads(lines[-1])


def _cases(ids: dict[str, int]) -> dict[str, dict[str, Any]]:
    def art(name: str) -> str:
        return f"art_{ids[name]}"

    listing = f"{LIST}?project={BILLING}&kind=All"
    cases: dict[str, dict[str, Any]] = {
        "list_all": {"path": listing, "token": "ann"},
        "list_plan": {"path": f"{LIST}?project={BILLING}&kind=Plan", "token": "ann"},
        "list_bogus": {"path": f"{LIST}?project={BILLING}&kind=Bogus", "token": "ann"},
        "list_no_kind": {"path": f"{LIST}?project={BILLING}", "token": "ann"},
        "list_no_project": {"path": f"{LIST}?kind=All", "token": "ann"},
        "list_single_space": {
            "path": f"{LIST}?project={BILLING}&kind=Codebase%20map",
            "token": "ann",
        },
        "list_three_space": {
            "path": f"{LIST}?project={BILLING}&kind=Codebase%20%20%20map",
            "token": "ann",
        },
        "list_other_company": {"path": f"{LIST}?project={OTHER}&kind=All", "token": "ann"},
        "list_unknown_project": {"path": f"{LIST}?project={NONE}&kind=All", "token": "ann"},
        "list_no_role": {"path": listing, "token": "cara"},
        "list_no_token": {"path": listing},
        "list_pat": {"path": listing, "raw_auth": "Bearer kpat_0123456789abcdef0123"},
        "list_cookie": {"path": listing, "cookie": True},
        "get_arch": {"path": f"{BASE}/artifacts/{art('arch1')}", "token": "ann"},
        "get_arch_no_token": {"path": f"{BASE}/artifacts/{art('arch1')}"},
        "get_unknown": {"path": f"{BASE}/artifacts/{UNKNOWN_ID}", "token": "ann"},
        "get_other_project": {"path": f"{BASE}/artifacts/{art('search1')}", "token": "bob"},
        "get_unservable": {"path": f"{BASE}/artifacts/{art('arch2')}", "token": "ann"},
        "get_pr": {"path": f"{BASE}/artifacts/{art('pr1')}", "token": "ann"},
        "get_map": {"path": f"{BASE}/artifacts/{art('map1')}", "token": "ann"},
        "get_corrupt": {"path": f"{BASE}/artifacts/{art('corrupt')}", "token": "ann"},
        "get_big": {"path": f"{BASE}/artifacts/{art('big')}", "token": "ann"},
        "get_pr_big": {"path": f"{BASE}/artifacts/{art('pr_big')}", "token": "ann"},
        "content_pr_big": {"path": f"{BASE}/artifacts/{art('pr_big')}/content", "token": "ann"},
        "get_blank": {"path": f"{BASE}/artifacts/{art('blank')}", "token": "ann"},
        "content_blank": {"path": f"{BASE}/artifacts/{art('blank')}/content", "token": "ann"},
        "get_missing": {"path": f"{BASE}/artifacts/{art('missing')}", "token": "ann"},
        "content_arch": {"path": f"{BASE}/artifacts/{art('arch1')}/content", "token": "ann"},
        "content_no_token": {"path": f"{BASE}/artifacts/{art('arch1')}/content"},
        "content_unknown": {"path": f"{BASE}/artifacts/{UNKNOWN_ID}/content", "token": "ann"},
        "content_unservable": {"path": f"{BASE}/artifacts/{art('arch2')}/content", "token": "ann"},
        "content_other_project": {
            "path": f"{BASE}/artifacts/{art('search1')}/content",
            "token": "bob",
        },
        "content_corrupt": {"path": f"{BASE}/artifacts/{art('corrupt')}/content", "token": "ann"},
    }  # fmt: skip
    for index, bad in enumerate(["art_", "art_abc", "art_-1", "art_1%20OR%201", "x_1"]):
        cases[f"get_malformed_{index}"] = {"path": f"{BASE}/artifacts/{bad}", "token": "ann"}
    return cases


@pytest.fixture(scope="module")
def world(signing_key, tmp_path_factory):
    jwks = {"keys": [_jwk(signing_key)]}
    _IngestHandler.jwks = jwks
    server = ThreadingHTTPServer(("127.0.0.1", 0), _IngestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with control_database() as info:
            base = f"127.0.0.1:{info['port']}/data"
            superuser = f"postgresql://postgres:{info['password']}@{base}"
            blob_root = str(tmp_path_factory.mktemp("artifact-blobs"))
            try:
                ids = probes.seed(superuser, blob_root)
            except Exception as error:  # noqa: BLE001 - the seed's failure is the row's reason
                pytest.fail(f"the artifacts world did not seed: {type(error).__name__}: {error}",
                            pytrace=False)  # fmt: skip
            result = _child(
                {
                    "KROKER_DATA_DSN_GATEWAY": f"postgresql://kroker_gateway_login:gw-chaos@{base}",
                    "KROKER_INGEST_URL": f"http://127.0.0.1:{server.server_port}/ingest/v1",
                    "KROKER_INGEST_TOKEN": INGEST,
                    "SDLC_ARTIFACT_BACKEND": "local",
                    "SDLC_ARTIFACT_ROOT": blob_root,
                    "T426_TOKENS": json.dumps(_tokens(signing_key)),
                    "T426_CASES": json.dumps(_cases(ids)),
                }
            )
            result["ids"] = ids
            result["dsn"] = f"postgresql://kroker_gateway_login:gw-chaos@{base}"
            assert "crash" not in result, result["crash"]
            # yielded INSIDE the container's block: the rows that read the store live while it runs
            yield result
    finally:
        server.shutdown()
        server.server_close()


# --- helpers --------------------------------------------------------------------------------------


def _got(world: dict, name: str) -> dict[str, Any]:
    return world[name]


def _require(world: dict, name: str, status: int = 200) -> dict[str, Any]:
    """The precondition: the named case answers `status` (so a refusal is never a missing route)."""
    outcome = _got(world, name)
    if outcome["status"] != status:
        pytest.fail(
            f"precondition {name}: {outcome['status']}, expected {status}: {outcome['text'][:200]}",
            pytrace=False,
        )
    return outcome


def _problem(outcome: dict) -> dict:
    return json.loads(outcome["text"])


def _art(world: dict, name: str) -> str:
    return f"art_{world['ids'][name]}"


def _leaks(text: str, world: dict) -> list[str]:
    """Words a refused or failed read must not show: the blob's path, its key, its uri."""
    found = []
    for needle in (
        "/tmp",
        "artifact-blobs",
        "wf-billing-",
        "sha256",
        "file:",
        "Traceback",
        "gone.json",
        "corrupt",
        "overview",
    ):
        if needle in text:
            found.append(needle)
    return found


# --- l: the list ----------------------------------------------------------------------------------


def test_l01_the_list_serves_one_row_per_run_and_key_at_its_latest_servable_version(world):
    body = json.loads(_require(world, "list_all")["text"])
    expected = [
        (
            "blank",
            "Spec",
            "wf-billing-8",
            "published · 2026-12-31T13:00:00Z",
            "Blank approval",
        ),
        (
            "pr1",
            "Pull request",
            "wf-billing-1",
            "approved by human · 2026-12-31T12:00:00Z",
            "Add billing",
        ),
        (
            "map1",
            "Codebase map",
            "wf-billing-2",
            "approved by human · 2026-12-31T09:00:00Z",
            "Codebase map of billing",
        ),
        ("plan1", "Plan", "wf-billing-1", "auto-approved · SOFT 0.88", "Billing plan"),
        ("arch1", "Spec", "wf-billing-1", "approved by ann · 2026-12-30T10:00:00Z", "Billing rewrite"),  # noqa: E501
        ("rep1", "Report", "wf-billing-2", "auto-approved · SOFT 0.50", "Run summary"),
        ("rb1", "Research brief", "wf-billing-2", "published · 2026-12-29T00:00:00Z", "Research"),
        ("pr_big", "Pull request", "wf-billing-7", "approved by human · 2026-12-28T09:00:00Z", "Oversize pull request"),  # noqa: E501
        ("missing", "Requirements", "wf-billing-4", "approved by ann · 2026-12-28T00:00:00Z", "Missing body"),  # noqa: E501
        ("corrupt", "Spec", "wf-billing-5", "approved by ann · 2026-12-27T00:00:00Z", "Corrupt body"),  # noqa: E501
        ("big", "Requirements", "wf-billing-6", "approved by ann · 2026-12-26T00:00:00Z", "Oversize body"),  # noqa: E501
    ]  # fmt: skip
    assert body["items"] == [
        {"id": _art(world, n), "kind": k, "run": r, "status": s, "title": t}
        for n, k, r, s, t in expected
    ]


def test_l02_every_status_line_is_one_of_the_three_forms_with_a_two_decimal_score(world):
    items = json.loads(_require(world, "list_all")["text"])["items"]
    form = re.compile(
        r"^(approved by \S+ · \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z"
        r"|auto-approved · SOFT \d\.\d{2}"
        r"|published · \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)$"
    )
    assert items and all(form.match(item["status"]) for item in items), [i["status"] for i in items]
    assert any(item["status"].startswith("published · ") for item in items), (
        "no published-form line is served, so the third form is not exercised"
    )


def test_l03_the_list_is_newest_decision_first(world):
    items = json.loads(_require(world, "list_all")["text"])["items"]
    stamps = [
        item["status"].rsplit(" · ", 1)[-1] for item in items if "approved by" in item["status"]
    ]
    assert len(stamps) >= 3, stamps  # precondition: enough decisions to order
    assert stamps == sorted(stamps, reverse=True), stamps


def test_l04_a_newer_unservable_version_does_not_hide_the_servable_one(world):
    items = json.loads(_require(world, "list_all")["text"])["items"]
    ids = [item["id"] for item in items]
    assert _art(world, "arch1") in ids, ids
    assert _art(world, "arch2") not in ids, "the unapproved newest version is listed"


def test_l05_versions_with_no_decision_are_not_listed(world):
    """CR-P3-15: the rule is the decision time. A version with a decision but no approval
    (rb1) is listed with the published form (l01); one with no decision is not, approval or
    not."""
    ids = {item["id"] for item in json.loads(_require(world, "list_all")["text"])["items"]}
    for name in ("req1", "orphan", "arch2"):
        assert _art(world, name) not in ids, f"{name} is listed though it has no decision"


def test_l15_a_blank_approver_with_a_decision_serves_as_published_never_as_an_approval(world):
    _require(world, "get_arch")  # precondition: the world serves
    outcome = _got(world, "get_blank")
    assert outcome["status"] == 200, (outcome["status"], outcome["text"][:200])
    body = json.loads(outcome["text"])
    assert body["status"].startswith("published · "), body["status"]
    assert not body["status"].startswith("approved by"), body["status"]
    listed = _got(world, "list_all")
    assert listed["status"] == 200, f"the list fails on a blank approver: {listed['status']}"
    items = {item["id"]: item for item in json.loads(listed["text"])["items"]}
    assert items[_art(world, "blank")]["status"] == body["status"], "the list disagrees with get"
    assert _got(world, "content_blank")["status"] == 200, _got(world, "content_blank")["status"]


def test_l06_the_page_is_one_page_with_no_cursor(world):
    body = json.loads(_require(world, "list_all")["text"])
    assert body["page"] == {"next_cursor": None}, body["page"]


def test_l07_the_recorded_three_space_name_serves_the_one_space_chip_and_a_three_space_query_is_422(
    world,
):
    body = json.loads(_require(world, "list_single_space")["text"])
    assert [item["id"] for item in body["items"]] == [_art(world, "map1")], body
    assert body["items"][0]["kind"] == "Codebase map"
    assert _got(world, "list_three_space")["status"] == 422, _got(world, "list_three_space")


def test_l08_a_plan_filter_lists_only_plans(world):
    body = json.loads(_require(world, "list_plan")["text"])
    assert [item["kind"] for item in body["items"]] == ["Plan"], body


@pytest.mark.parametrize("case", ["list_bogus", "list_no_kind"])
def test_l09_a_kind_outside_the_chips_or_none_is_422(world, case):
    _require(world, "list_all")
    problem = _problem(_got(world, case))
    assert _got(world, case)["status"] == 422 and problem["code"] == "validation_failed", problem


def test_l10_the_project_query_is_required(world):
    _require(world, "list_all")
    assert _got(world, "list_no_project")["status"] == 422, _got(world, "list_no_project")


def test_l11_another_companys_project_is_404_the_same_as_an_unknown_one(world):
    _require(world, "list_all")
    other, none = _got(world, "list_other_company"), _got(world, "list_unknown_project")
    assert other["status"] == none["status"] == 404
    assert _problem(other)["code"] == "not_found"
    assert other["text"] == none["text"], (other["text"], none["text"])


def test_l12_a_project_the_token_has_no_role_in_is_404(world):
    _require(world, "list_all")
    outcome = _got(world, "list_no_role")
    assert outcome["status"] == 404, outcome


@pytest.mark.parametrize("case", ["list_no_token", "list_pat", "list_cookie"])
def test_l13_no_gateway_credential_is_401_and_a_pat_or_a_cookie_is_no_credential(world, case):
    _require(world, "list_all")
    outcome = _got(world, case)
    assert outcome["status"] == 401, outcome
    assert _problem(outcome)["code"] == "unauthenticated"


def test_l14_the_gateway_login_reads_the_five_new_columns_and_writes_none(world):
    import psycopg

    with psycopg.connect(world["dsn"]) as conn:
        found = conn.execute(
            "SELECT title, kind, approved_by, soft_score, decided_at"
            " FROM system.board_artifact_version ORDER BY id LIMIT 1"
        ).fetchall()
        assert found, "precondition: the gateway login reads no version row"
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "INSERT INTO system.board_artifact_version"
                " (project, key, n, run_id, sha256, uri, created_at)"
                " VALUES ('x', 'y', 99, 'r', '0', 'u', now())"
            )


# --- g: getArtifact -------------------------------------------------------------------------------


def test_g01_get_returns_the_summary_and_the_rendered_body(world):
    outcome = _require(world, "get_arch")
    body = json.loads(outcome["text"])
    assert set(body) == {"id", "kind", "run", "status", "title", "body"}, body
    assert body["id"] == _art(world, "arch1") and body["kind"] == "Spec"
    assert "Single FastAPI service" in body["body"], body["body"][:200]


def test_g02_an_unknown_id_is_404_not_found(world):
    _require(world, "get_arch")
    outcome = _got(world, "get_unknown")
    assert outcome["status"] == 404 and _problem(outcome)["code"] == "not_found", outcome


@pytest.mark.parametrize("index", range(5))
def test_g03_a_malformed_id_is_404_the_same_as_an_unknown_one(world, index):
    _require(world, "get_arch")
    outcome, unknown = _got(world, f"get_malformed_{index}"), _got(world, "get_unknown")
    assert outcome["status"] == 404, outcome
    assert outcome["text"] == unknown["text"], (outcome["text"], unknown["text"])


def test_g04_another_projects_artifact_is_404_the_same_as_an_unknown_one(world):
    _require(world, "get_arch")
    outcome, unknown = _got(world, "get_other_project"), _got(world, "get_unknown")
    assert outcome["status"] == 404 and outcome["text"] == unknown["text"], outcome


def test_g05_an_unservable_version_is_404(world):
    _require(world, "get_arch")
    assert _got(world, "get_unservable")["status"] == 404, _got(world, "get_unservable")


def test_g06_a_pull_request_body_renders_its_url_and_its_title(world):
    outcome = _require(world, "get_pr")
    body = json.loads(outcome["text"])["body"]
    assert "https://git.example.test/o/r/pull/7" in body and "Add billing" in body, body


def test_g07_a_published_body_that_is_not_map_json_is_a_500_problem_not_a_404(world):
    """CR-P3-15: the codebase map has a renderer now, so map1's junk bytes reach the parse:
    the refusal moves from 404 (no renderer) to 500 internal_error (unreadable body)."""
    _require(world, "get_arch")
    outcome = _got(world, "get_map")
    assert outcome["status"] == 500, (outcome["status"], outcome["text"][:200])
    assert _problem(outcome)["code"] == "internal_error", outcome


def test_g10_an_oversize_pull_request_is_a_500_problem_and_is_not_served(world):
    _require(world, "get_arch")
    for case in ("get_pr_big", "content_pr_big"):
        outcome = _got(world, case)
        assert outcome["status"] == 500, (case, outcome["status"], outcome["text"][:200])
        problem = json.loads(outcome["text"])  # a problem body, not a rendered one
        assert isinstance(problem.get("code"), str), (case, problem)
        assert len(outcome["text"]) < 10_000, f"{case} rendered the oversize body"
        assert not _leaks(outcome["text"], world), (case, _leaks(outcome["text"], world))


@pytest.mark.parametrize("case", ["get_corrupt", "get_big", "get_missing"])
def test_g08_a_blob_that_cannot_be_read_is_not_served_and_leaks_nothing(world, case):
    _require(world, "get_arch")
    outcome = _got(world, case)
    assert outcome["status"] != 200, f"{case} served a body: {outcome['text'][:200]}"
    assert not _leaks(outcome["text"], world), (case, _leaks(outcome["text"], world))


def test_g09_get_with_no_credential_is_401(world):
    _require(world, "get_arch")
    assert _got(world, "get_arch_no_token")["status"] == 401


# --- c: the content route -----------------------------------------------------------------------


def test_c01_content_is_markdown_and_equals_the_get_body(world):
    get = json.loads(_require(world, "get_arch")["text"])["body"]
    outcome = _require(world, "content_arch")
    assert outcome["content_type"].startswith("text/markdown"), outcome["content_type"]
    assert outcome["text"] == get, "the content differs from the body"


def test_c02_content_of_an_unservable_version_is_404(world):
    _require(world, "content_arch")
    assert _got(world, "content_unservable")["status"] == 404


def test_c03_content_of_another_projects_artifact_is_404_the_same_as_unknown(world):
    _require(world, "content_arch")
    outcome, unknown = _got(world, "content_other_project"), _got(world, "content_unknown")
    assert outcome["status"] == 404 and outcome["text"] == unknown["text"], outcome


def test_c04_content_with_no_credential_is_401(world):
    _require(world, "content_arch")
    assert _got(world, "content_no_token")["status"] == 401


def test_c05_corrupt_content_is_not_served_and_leaks_nothing(world):
    _require(world, "content_arch")
    outcome = _got(world, "content_corrupt")
    assert outcome["status"] != 200, outcome["text"][:200]
    assert not _leaks(outcome["text"], world), _leaks(outcome["text"], world)
