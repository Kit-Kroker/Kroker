"""027 CR-P3-05 (signed §2-§4): a chain start names its company and repository; the engine reads it.

The contract is .workspace/tmp/be4/cr05/contract.md. These are the pure rows: no Temporal server,
no git. `run_input_from` turns a GraphStart with a repository into a brownfield run (r10-r12); the
repository path is a function of the url alone (r13); intake's classify activity receives the url
as `origin_url` for a remote brownfield start and not for a local path or greenfield (r14-r15, with
the activity stubbed); the two activity inputs default `origin_url` to None, so histories recorded
before it still read (r16); `start_p7_run` sets the company search attribute (c05-c06).

Every row is RED until the contract's fields and functions exist. The rows that name a function
name it as the contract's own: `sdlc.vcs.checkout.p7_repo_path`.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import json

import pytest

from tests.fakes.canned import e2e_config

PROJECT = "prj_alpha"
COMPANY = "company_1"
URL = "https://git.example.test/acme/widgets.git"
BASE = "release/2026.1"


def _sha(document) -> str:
    return hashlib.sha256(json.dumps(document, sort_keys=True).encode()).hexdigest()


def _start(*, repository=None, company_id: str = COMPANY):
    """A complete GraphStart of the greenfield idea, with the company and the repository given."""
    from sdlc.contracts.principals import Principal
    from sdlc.contracts.starts import GraphStart, PinnedDocument, RepositoryRef
    from sdlc.workflows.graph_catalog import build_run_input
    from tests.fakes.canned import greenfield_idea

    cfg = e2e_config()
    idea = greenfield_idea()
    built = build_run_input(idea, cfg, None)
    agent_config = {
        "config": cfg.model_dump(mode="json"),
        "roles": {name: role.model_dump(mode="json") for name, role in built.roles.items()},
    }
    graph = built.graph.model_dump(mode="json")
    ref = None
    if repository is not None:
        ref = RepositoryRef(url=repository[0], base_branch=repository[1])
    return GraphStart(
        project_id=PROJECT,
        principal=Principal(id="usr_cr05", kind="person"),
        company_id=company_id,
        mode="chain",
        source="api",
        external_ref=None,
        title=idea.title,
        description=idea.description,
        channel="browser",
        repository=ref,
        graph=PinnedDocument(value=graph, sha=built.graph.content_sha()),
        agent_config=PinnedDocument(value=agent_config, sha=_sha(agent_config)),
        agent_overrides=PinnedDocument(value={}, sha=_sha({})),
    )


# --- r10-r12: run_input_from --------------------------------------------------------------------


def test_r10_a_start_with_a_repository_is_a_brownfield_run_on_that_url_and_branch():
    from sdlc.core.models import ProjectMode
    from sdlc.workflows.models import run_input_from

    run = run_input_from(_start(repository=(URL, BASE)))
    assert run.idea.mode == ProjectMode.BROWNFIELD
    assert run.idea.repo_url == URL
    assert run.idea.base_branch == BASE
    assert run.idea.title == _start().title, "the title and description are read as before"


def test_r11_a_start_without_a_repository_is_still_greenfield_on_main():
    from sdlc.core.models import ProjectMode
    from sdlc.workflows.models import run_input_from

    run = run_input_from(_start())
    assert run.idea.mode == ProjectMode.GREENFIELD
    assert run.idea.repo_url is None
    assert run.idea.base_branch == "main"


@pytest.mark.parametrize(
    "url",
    [
        "https://git.example.test/acme/widgets.git",
        "http://git.example.test/acme/widgets.git",
        "ssh://git@git.example.test/acme/widgets.git",
        "git://git.example.test/acme/widgets.git",
        "git@git.example.test:acme/widgets.git",
    ],
    ids=["https", "http", "ssh", "git", "scp"],
)
def test_r12_each_accepted_url_form_is_the_brownfield_run_url(url):
    from sdlc.workflows.models import run_input_from

    run = run_input_from(_start(repository=(url, "main")))
    assert run.idea.repo_url == url


# --- r13: the path is a function of the url ----------------------------------------------------


def test_r13_the_repository_path_is_the_first_sixteen_hex_of_the_url_hash_under_p7(monkeypatch):
    from sdlc.vcs.checkout import p7_repo_path

    expected = "/srv/repos/p7/" + hashlib.sha256(URL.encode("utf-8")).hexdigest()[:16]
    assert p7_repo_path(URL) == expected
    # no environment read: the same path whatever the environment holds
    monkeypatch.setenv("SDLC_WORKTREES_ROOT", "/elsewhere")
    monkeypatch.setenv("SDLC_REPO_ROOT", "/elsewhere")
    assert p7_repo_path(URL) == expected
    assert p7_repo_path(URL) == p7_repo_path(URL)
    assert p7_repo_path(URL + "x") != expected


# --- r14-r16: intake hands classify_repo the url --------------------------------------------------


class _Ctx:
    """The stage context intake needs: the stage mark and the events it emits."""

    def stage(self, name: str) -> None:
        self.stage_name = name

    def emit(self, *args, **kwargs) -> None:
        pass


def _observation():
    from sdlc.context.models import RepoObservation

    return RepoObservation(
        is_git_repo=True,
        base_branch_resolves=True,
        commit_sha="a" * 40,
        source_file_count=3,
    )


def _intake(monkeypatch, idea, repo_path, origin_url=None):
    """Run intake's step with classify_repo stubbed: the RepoProbeInput it sent, and the verdict."""
    import temporalio.workflow as temporal_workflow

    from sdlc.stages.context.activities import RepoProbeInput

    intake_step = importlib.import_module("sdlc.stages.intake.step")

    sent: list = []

    async def execute_activity(activity, arg, **kwargs):
        sent.append(arg)
        return _observation()

    monkeypatch.setattr(temporal_workflow, "execute_activity", execute_activity)
    verdict = asyncio.run(
        intake_step.step(
            _Ctx(), cfg=e2e_config(), idea=idea, repo_path=repo_path, origin_url=origin_url
        )
    )
    assert len(sent) == 1 and isinstance(sent[0], RepoProbeInput), sent
    return sent[0], verdict


def _brownfield_idea(url: str):
    from sdlc.core.models import IdeaBrief, ProjectMode

    return IdeaBrief(
        title="Add a widget",
        description="A widget on the front page.",
        mode=ProjectMode.BROWNFIELD,
        repo_url=url,
        base_branch=BASE,
    )


def test_r14_a_remote_brownfield_start_probes_its_path_with_its_origin_and_branch(monkeypatch):
    from sdlc.vcs.checkout import p7_repo_path

    path = p7_repo_path(URL)
    # the caller (precode) hands intake the origin its start named
    sent, verdict = _intake(monkeypatch, _brownfield_idea(URL), path, origin_url=URL)
    assert sent.repo_dir == path
    assert sent.origin_url == URL
    assert sent.base_branch == BASE
    assert verdict is None, "a usable clone with the branch is an intake pass"


def test_r15_a_local_path_brownfield_run_probes_as_before_with_no_origin(monkeypatch):
    local = "/var/sdlc/some-repo"
    sent, verdict = _intake(monkeypatch, _brownfield_idea(local), local)
    assert sent.repo_dir == local
    assert sent.origin_url is None
    assert verdict is None


def test_r16_a_greenfield_run_probes_with_no_origin(monkeypatch):
    from sdlc.core.models import IdeaBrief, ProjectMode

    idea = IdeaBrief(title="New", description="Brand new.", mode=ProjectMode.GREENFIELD)
    sent, _ = _intake(monkeypatch, idea, "/var/sdlc/repo")
    assert sent.origin_url is None


def test_r17_the_activity_inputs_default_origin_to_none_so_old_histories_read():
    from sdlc.stages.context.activities import RepoProbeInput
    from sdlc.vcs.integration import IntegrationInput

    assert RepoProbeInput(repo_dir="/x").origin_url is None
    assert IntegrationInput(repo_path="/x", run_id="run-1", base_branch="main").origin_url is None


# --- c05-c06: the company search attribute -----------------------------------------------


class _Client:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def start_workflow(self, run, arg, **kwargs):
        self.calls.append((run, arg, kwargs))
        return "handle"


def _start_p7(start, *, self_hosted: bool):
    from sdlc.graph.start import start_p7_run
    from sdlc.workflows.graph import GraphWorkflow

    client = _Client()
    asyncio.run(
        start_p7_run(
            client,
            GraphWorkflow.run,
            start,
            id="cr05-run-1",
            task_queue="cr05-client",
            self_hosted=self_hosted,
        )
    )
    ((_, _, kwargs),) = client.calls
    return {p.key.name: p.value for p in kwargs["search_attributes"]}


@pytest.mark.parametrize("self_hosted", [True, False], ids=["self_hosted", "hybrid"])
def test_c05_every_chain_start_sets_the_company_search_attribute(self_hosted):
    pairs = _start_p7(_start(), self_hosted=self_hosted)
    assert pairs.get("KrokerCompanyId") == COMPANY, pairs


def test_c06_a_brownfield_start_names_its_company_as_well():
    pairs = _start_p7(_start(repository=(URL, BASE)), self_hosted=True)
    assert pairs.get("KrokerCompanyId") == COMPANY, pairs
