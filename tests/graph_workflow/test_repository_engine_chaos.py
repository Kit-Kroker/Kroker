"""CR-P3-05 chaos (fast tier): a chain start names its company and its repository.

Contract: .workspace/tmp/be4/cr05/contract.md, items 1, 2, 4 and 6. Rows:
- a: the contract models: `RepositoryRef` (url, base_branch: a git ref name), `company_id`
  required on GraphStart and SwarmStart, `repository` optional (None: greenfield), extra fields
  refused;
- b: the engine's `run_input_from`: a repository makes the run brownfield with the url and base
  branch; a hostile url is an invalid start (ValueError); a greenfield start is unchanged; the same
  start gives the same run input twice (replay);
- k: the search attribute KrokerCompanyId is the start's company, set at the start (`p7_start`).

A row that refuses a hostile input first checks that a benign input is accepted, so a row cannot
pass only because the field it names does not exist yet. Every row is RED until the contract is
implemented; the rows that pass today are the ones that pin the greenfield behaviour and the
refusals the engine already makes.
"""

from __future__ import annotations

import hashlib
import json

import pytest
from pydantic import ValidationError

PROJECT = "prj_alpha"
COMPANY = "acme"
BENIGN_URL = "https://github.com/kroker/demo.git"
BENIGN_BRANCH = "main"


def _sha(document) -> str:
    return hashlib.sha256(json.dumps(document, sort_keys=True).encode()).hexdigest()


def _start(*, company: str | None = COMPANY, repository: dict | None = None, **changes):
    """A complete GraphStart of the greenfield idea, the way a starter writes one (CR-P3-05)."""
    from sdlc.contracts.principals import Principal
    from sdlc.contracts.starts import GraphStart, PinnedDocument
    from sdlc.workflows.graph_catalog import build_run_input
    from tests.fakes.canned import e2e_config, greenfield_idea

    cfg = e2e_config()
    cfg.deploy.enabled = True
    idea = greenfield_idea()
    built = build_run_input(idea, cfg, None)
    graph = built.graph.model_dump(mode="json")
    agent_config = {
        "config": cfg.model_dump(mode="json"),
        "roles": {name: role.model_dump(mode="json") for name, role in built.roles.items()},
    }
    body = {
        "project_id": PROJECT,
        "principal": Principal(id="usr_cr05", kind="person"),
        "mode": "chain",
        "source": "api",
        "external_ref": None,
        "title": idea.title,
        "description": idea.description,
        "channel": "browser",
        "graph": PinnedDocument(value=graph, sha=built.graph.content_sha()),
        "agent_config": PinnedDocument(value=agent_config, sha=_sha(agent_config)),
        "agent_overrides": PinnedDocument(value={}, sha=_sha({})),
    }
    if company is not None:
        body["company_id"] = company
    if repository is not None:
        body["repository"] = repository
    body.update(changes)
    return GraphStart(**body)


def _brownfield(url: str, branch: str = BENIGN_BRANCH):
    from sdlc.workflows.models import run_input_from

    return run_input_from(_start(repository={"url": url, "base_branch": branch}))


def _repository_model():
    return pytest.importorskip("sdlc.contracts.starts").RepositoryRef


# --- a: the contract models ----------------------------------------------------------------------


def test_a01_repository_ref_has_exactly_url_and_base_branch_and_refuses_extra_fields():
    ref = _repository_model()
    assert set(ref.model_fields) == {"url", "base_branch"}, sorted(ref.model_fields)
    with pytest.raises(ValidationError):
        ref(url=BENIGN_URL, base_branch=BENIGN_BRANCH, password="x")


def test_a02_repository_ref_is_frozen():
    ref = _repository_model()
    value = ref(url=BENIGN_URL, base_branch=BENIGN_BRANCH)
    with pytest.raises(ValidationError):
        value.url = "https://elsewhere.example/x.git"


@pytest.mark.parametrize("branch", ["main", "release/1.2", "feat-x_y.z", "a/b/c"])
def test_a03_a_git_ref_name_is_accepted_as_base_branch(branch):
    ref = _repository_model()
    assert ref(url=BENIGN_URL, base_branch=branch).base_branch == branch


@pytest.mark.parametrize(
    "branch",
    [
        "-main",
        "--upload-pack=touch x",
        "ma in",
        "a..b",
        "a\x00b",
        "a\nb",
        "a\tb",
        "",
        "a/",
        "/a",
        "a//b",
        "a.lock",
        "a/b.lock",
        "@",
        "@{u}",
        "a@{1}",
        "a~1",
        "a^",
        "a:b",
        "a?b",
        "a*b",
        "a[b",
        "a\\b",
        "a\x7fb",
    ],  # fmt: skip
)
def test_a04_a_base_branch_that_is_no_ref_name_is_invalid(branch):
    ref = _repository_model()
    assert ref(url=BENIGN_URL, base_branch=BENIGN_BRANCH)  # precondition: the model exists
    with pytest.raises(ValidationError):
        ref(url=BENIGN_URL, base_branch=branch)


def test_a05_a_graph_start_takes_company_id_and_requires_it():
    from sdlc.contracts.starts import GraphStart

    assert "company_id" in GraphStart.model_fields, "GraphStart has no company_id"
    assert _start(company=COMPANY).company_id == COMPANY
    with pytest.raises(ValidationError):
        _start(company=None)


def _swarm(**changes):
    from sdlc.contracts.starts import SwarmStart

    agent = {"value": {"name": "builder"}, "sha": _sha({"name": "builder"})}
    body = {
        "project_id": PROJECT,
        "principal": {"id": "usr_cr05", "kind": "person"},
        "mode": "swarm",
        "source": "api",
        "title": "swarm",
        "channel": "browser",
        "goal": "ship it",
        "criteria": ["green"],
        "roster": [{"role": "builder", "agent": agent, "model_family": "anthropic"}],
        "bounds": {"budget_usd": 1, "max_claims": 1, "max_wall_clock_hours": 1},
        "join_policy": "internal_roles_only",
        "shadow": False,
    }
    body.update(changes)
    return SwarmStart(**body)


def test_a06_a_swarm_start_takes_company_id_and_requires_it():
    from sdlc.contracts.starts import SwarmStart

    assert "company_id" in SwarmStart.model_fields, "SwarmStart has no company_id"
    assert _swarm(company_id=COMPANY).company_id == COMPANY  # precondition: a complete swarm
    with pytest.raises(ValidationError):
        _swarm()


def test_a07_repository_defaults_to_none_and_a_start_takes_one():
    from sdlc.contracts.starts import GraphStart

    assert GraphStart.model_fields["repository"].default is None
    assert _start().repository is None
    with_repo = _start(repository={"url": BENIGN_URL, "base_branch": BENIGN_BRANCH})
    assert with_repo.repository.url == BENIGN_URL


# --- b: the engine's run input -------------------------------------------------------------------


def test_b01_a_greenfield_start_is_unchanged():
    from sdlc.core.models import ProjectMode
    from sdlc.workflows.models import run_input_from

    run = run_input_from(_start())
    assert run.idea.mode == ProjectMode.GREENFIELD, run.idea.mode
    assert run.idea.repo_url is None, run.idea.repo_url
    assert run.idea.base_branch == "main", run.idea.base_branch


def test_b02_a_repository_makes_the_run_brownfield_with_its_url_and_branch():
    from sdlc.core.models import ProjectMode

    run = _brownfield(BENIGN_URL, "release/1.2")
    assert run.idea.mode == ProjectMode.BROWNFIELD, run.idea.mode
    assert run.idea.repo_url == BENIGN_URL, run.idea.repo_url
    assert run.idea.base_branch == "release/1.2", run.idea.base_branch


def test_b03_the_same_start_gives_the_same_run_input_twice():
    from sdlc.workflows.models import run_input_from

    start = _start(repository={"url": BENIGN_URL, "base_branch": BENIGN_BRANCH})
    assert run_input_from(start).model_dump(mode="json") == run_input_from(start).model_dump(
        mode="json"
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/o/r.git",
        "http://git.example.test/o/r.git",
        "ssh://git@git.example.test/o/r.git",
        "ssh://git.example.test:2222/o/r.git",
        "git://git.example.test/o/r.git",
        "git@github.com:o/r.git",
    ],
)
def test_b04_the_accepted_url_forms_make_a_brownfield_run(url):
    assert _brownfield(url).idea.repo_url == url


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "/srv/repos/elsewhere",
        "./relative/repo",
        "../relative/repo",
        "ext::sh -c id",
        "fd::3",
        "-oProxyCommand=id",
        "--upload-pack=touch x",
        "https://user:pw-SECRET@git.example.test/o/r.git",
        "https://user@git.example.test/o/r.git",
        "http://u:p-SECRET@git.example.test/o/r.git",
        "ssh://user:pw-SECRET@git.example.test/o/r.git",
        "svn://git.example.test/o/r",
        "ftp://git.example.test/o/r",
        "javascript:alert(1)",
        "git@git.example.test/o/r.git",
        "https://git.example.test/o r.git",
        "https://git.example.test/o/r.git\n",
        "https://git.example.test/o/r\x00.git",
        "",
        "https://",
    ],
)
def test_b05_a_hostile_url_is_an_invalid_start_and_the_benign_one_is_accepted(url):
    assert _brownfield(BENIGN_URL).idea.repo_url == BENIGN_URL  # precondition
    with pytest.raises(ValueError) as caught:
        _brownfield(url)
    assert "pw-SECRET" not in str(caught.value), "the refusal names the password"


# --- k: the search attribute of the company ------------------------------------------------------


def test_k01_the_start_sets_kroker_company_id_to_the_start_company(monkeypatch):
    import sdlc.p7_start as p7_start

    seen: dict = {}

    async def capture(client, run, start, **kwargs):
        seen.update(kwargs)
        return None

    monkeypatch.setattr(p7_start, "start_run", capture)
    import asyncio

    asyncio.run(
        p7_start.start_p7_run(
            None, "GraphWorkflow", _start(), id="run-1", task_queue="q", self_hosted=False
        )
    )
    pairs = {pair.key.name: pair.value for pair in seen["search_attributes"]}
    assert pairs.get("KrokerCompanyId") == COMPANY, pairs


# --- reviewer notes (CR-P3-05) -------------------------------------------------------------------


def test_n01_a_url_whose_ssh_username_starts_with_a_dash_is_an_invalid_start():
    assert _brownfield("ssh://git@git.example.test/o/r.git").idea.repo_url  # precondition
    with pytest.raises(ValueError):
        _brownfield("ssh://-oProxyCommand=x@host/r.git")


def test_n02_a_base_branch_with_a_lock_segment_is_refused_on_any_segment():
    ref = _repository_model()
    assert ref(url=BENIGN_URL, base_branch="foo/bar.locked")  # precondition: not a .lock suffix
    with pytest.raises(ValidationError):
        ref(url=BENIGN_URL, base_branch="foo.lock/bar")
