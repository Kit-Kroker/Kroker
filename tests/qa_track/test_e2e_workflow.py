"""Q315: the browser-matrix workflow (.github/workflows/qa-e2e.yml) has the shape QA needs.

Fast tier, no network, no GitHub. The workflow is parsed with yaml.safe_load and checked against
the exact shape Q315 names: ten legs, one trigger set, one paths filter on both triggers, three run
lines and nothing else, and a file outside the verify.py gate inventory.

Every check is a function over a parsed document that returns its problems as a list. The named
tests assert the real file has none. The synthetic tests feed the same functions a mutated copy
(a dropped leg, an added run line, an `if:` that skips a step, a second matrix axis) and assert the
mutation is reported, so a variant that drops a leg or adds a run line cannot pass.

PyYAML reads the bare `on:` key as the boolean True (YAML 1.1), so the triggers are looked up under
both keys. The Playwright project names come from qa/e2e/playwright.config.ts, read as text.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

import yaml

from scripts.verify import GATES

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "qa-e2e.yml"
CI = REPO / ".github" / "workflows" / "ci.yml"
PLAYWRIGHT_CONFIG = REPO / "qa" / "e2e" / "playwright.config.ts"
NVMRC = REPO / "interfaces" / "dashboard" / "frontend" / ".nvmrc"

WORKFLOW_NAME = "qa-e2e"
EXPECTED_PATHS = ["qa/e2e/**", "api/**", "interfaces/dashboard/frontend/**"]
EXPECTED_LEGS = {
    ("ubuntu-latest", "chrome"),
    ("ubuntu-latest", "msedge"),
    ("ubuntu-latest", "firefox"),
    ("windows-latest", "chrome"),
    ("windows-latest", "msedge"),
    ("windows-latest", "firefox"),
    ("macos-latest", "chrome"),
    ("macos-latest", "msedge"),
    ("macos-latest", "firefox"),
    ("macos-latest", "webkit"),
}
EXPECTED_RUNS = [
    "npm ci",
    "npm exec --workspace qa/e2e -- playwright install ${{ matrix.browser }}",
    "npm run test --workspace qa/e2e -- --project=${{ matrix.browser }}",
]
ALLOWED_USES = {"actions/checkout@v7", "actions/setup-node@v7"}
OS_INSTALL_MARKERS = ("apt", "yum", "dnf", "brew ", "choco", "--with-deps", "apk ")
TOP_KEYS = {"name", "on", "permissions", "concurrency", "jobs"}
JOB_KEYS = {"name", "runs-on", "timeout-minutes", "strategy", "steps"}
STRATEGY_KEYS = {"fail-fast", "matrix"}
LEG_KEYS = {"os", "browser"}
STEP_KEYS = {"name", "uses", "run", "with"}


def load_document(text: str) -> dict[str, Any]:
    document = yaml.safe_load(text)
    assert isinstance(document, dict), f"{WORKFLOW.name} does not parse to a mapping"
    return document


def _workflow() -> dict[str, Any]:
    return load_document(WORKFLOW.read_text(encoding="utf-8"))


_ON: dict[bool, str] = {True: "on"}  # PyYAML 1.1 parses the bare key `on` as the boolean True


def _triggers(document: dict[str, Any]) -> dict[str, Any]:
    """The `on:` block. PyYAML parses the bare key `on` as True, so both spellings are tried."""
    for key in ("on", True):
        if key in document:
            block = document[key]
            return block if isinstance(block, dict) else {}
    return {}


def _triggers_of(document: dict[str, Any]) -> dict[str, Any]:
    """The live trigger block, under whichever key PyYAML produced for `on:`."""
    return _triggers(document)


def _only_job(document: dict[str, Any]) -> dict[str, Any] | None:
    jobs = document.get("jobs")
    if not isinstance(jobs, dict) or len(jobs) != 1:
        return None
    job = next(iter(jobs.values()))
    return job if isinstance(job, dict) else None


def _legs(job: dict[str, Any]) -> list[tuple[str, str]]:
    include = job.get("strategy", {}).get("matrix", {}).get("include")
    if not isinstance(include, list):
        return []
    return [(str(entry.get("os")), str(entry.get("browser"))) for entry in include]


def _steps(job: dict[str, Any]) -> list[dict[str, Any]]:
    steps = job.get("steps", [])
    return [step for step in steps if isinstance(step, dict)]


def _run_lines(job: dict[str, Any]) -> list[str]:
    return [step["run"] for step in _steps(job) if "run" in step]


def _uses(job: dict[str, Any]) -> list[str]:
    return [step["uses"] for step in _steps(job) if "uses" in step]


def _config_projects(config_text: str) -> set[str]:
    """The project names in playwright.config.ts: each `name: '<word>'` inside `projects:`."""
    block = config_text[config_text.index("projects:") :]
    return set(re.findall(r"name: '([a-z]+)'", block))


# --- the checks: each returns its problems; an empty list is a pass --------------------------


def check_name(document: dict[str, Any]) -> list[str]:
    if document.get("name") != WORKFLOW_NAME:
        return [f"the workflow is named {document.get('name')!r}, expected {WORKFLOW_NAME!r}"]
    return []


def check_triggers(document: dict[str, Any]) -> list[str]:
    triggers = _triggers(document)
    problems: list[str] = []
    if set(triggers) != {"workflow_dispatch", "pull_request", "push"}:
        problems.append(
            f"the triggers are {sorted(triggers)}; expected workflow_dispatch, pull_request, push"
        )
    for event in ("pull_request", "push"):
        block = triggers.get(event)
        if not isinstance(block, dict) or block.get("branches") != ["main"]:
            problems.append(f"{event} must run for main only, its branches are not [main]")
    return problems


def check_paths(document: dict[str, Any]) -> list[str]:
    triggers = _triggers(document)
    pr_block = triggers.get("pull_request") or {}
    push_block = triggers.get("push") or {}
    problems: list[str] = []
    if pr_block.get("paths") != EXPECTED_PATHS:
        problems.append(
            f"the pull_request paths filter is {pr_block.get('paths')}, expected {EXPECTED_PATHS}"
        )
    if push_block.get("paths") != EXPECTED_PATHS:
        problems.append(
            f"the push paths filter is {push_block.get('paths')}, expected {EXPECTED_PATHS}; it "
            "must match pull_request exactly"
        )
    return problems


def check_legs(document: dict[str, Any]) -> list[str]:
    job = _only_job(document)
    if job is None:
        return ["the workflow must have exactly one job (one matrix)"]
    legs = _legs(job)
    problems: list[str] = []
    if len(legs) != len(set(legs)):
        problems.append(f"the matrix repeats a leg: {legs}")
    extra = sorted(set(legs) - EXPECTED_LEGS)
    missing = sorted(EXPECTED_LEGS - set(legs))
    if extra or missing or len(legs) != 10:
        problems.append(
            f"the matrix legs differ from the ten Q315 names ({len(legs)} legs): extra {extra}, "
            f"missing {missing}"
        )
    return problems


def check_matrix_shape(document: dict[str, Any]) -> list[str]:
    """Nothing multiplies or thins the legs: the matrix is one `include` list of {os, browser}
    entries, with fail-fast off so one browser's failure does not cancel the rest."""
    job = _only_job(document)
    if job is None:
        return ["the workflow must have exactly one job (one matrix)"]
    strategy = job.get("strategy")
    problems: list[str] = []
    if not isinstance(strategy, dict) or set(strategy) != STRATEGY_KEYS:
        problems.append(f"strategy must have exactly {sorted(STRATEGY_KEYS)}, has {strategy!r}")
        return problems
    if strategy.get("fail-fast") is not False:
        problems.append(f"fail-fast is {strategy.get('fail-fast')!r}, must be false")
    matrix = strategy.get("matrix")
    if not isinstance(matrix, dict) or set(matrix) != {"include"}:
        problems.append(
            f"the matrix has axes {sorted(matrix) if isinstance(matrix, dict) else matrix!r}; "
            "it must be one `include` list, so no second axis multiplies the legs"
        )
    include = (matrix or {}).get("include") if isinstance(matrix, dict) else None
    for entry in include or []:
        if not isinstance(entry, dict) or set(entry) != LEG_KEYS:
            problems.append(
                f"a matrix entry has keys {sorted(entry or {})}, must be os and browser"
            )
    return problems


def check_webkit_and_projects(document: dict[str, Any], config_text: str) -> list[str]:
    job = _only_job(document)
    if job is None:
        return ["the workflow must have exactly one job (one matrix)"]
    legs = _legs(job)
    problems: list[str] = []
    webkit_runners = sorted({os for os, browser in legs if browser == "webkit"})
    if webkit_runners != ["macos-latest"]:
        problems.append(f"webkit (Safari) must run on macos-latest only, found on {webkit_runners}")
    projects = _config_projects(config_text)
    unknown = sorted({browser for _, browser in legs} - projects)
    if unknown:
        problems.append(
            f"the matrix names browsers that playwright.config.ts has no project for: {unknown} "
            f"(its projects are {sorted(projects)})"
        )
    return problems


def check_run_lines(document: dict[str, Any]) -> list[str]:
    job = _only_job(document)
    if job is None:
        return ["the workflow must have exactly one job (one matrix)"]
    runs = _run_lines(job)
    if runs != EXPECTED_RUNS:
        return [
            f"the run: lines are {runs}; Q315 allows exactly npm ci, the per-leg browser install, "
            "and the QA suite with --project, in that order"
        ]
    return []


def check_no_os_packages(document: dict[str, Any]) -> list[str]:
    job = _only_job(document)
    if job is None:
        return []
    problems: list[str] = []
    for line in _run_lines(job):
        hit = [marker for marker in OS_INSTALL_MARKERS if marker in line]
        if hit:
            problems.append(f"the run line {line!r} installs OS packages ({hit}); Q315 forbids it")
    return problems


def check_uses(document: dict[str, Any]) -> list[str]:
    job = _only_job(document)
    if job is None:
        return []
    used = set(_uses(job))
    problems: list[str] = []
    unknown = sorted(used - ALLOWED_USES)
    if unknown:
        problems.append(f"the workflow uses actions outside Q315's set: {unknown}")
    if used != ALLOWED_USES:
        problems.append(f"the workflow must use checkout and setup-node, found {sorted(used)}")
    return problems


def check_steps_are_plain(document: dict[str, Any]) -> list[str]:
    """No step carries `if:`, `continue-on-error`, `env`, `shell` or anything else that could skip
    or soften a leg. Each step has only name, uses, run and with."""
    job = _only_job(document)
    if job is None:
        return []
    problems: list[str] = []
    for index, step in enumerate(_steps(job)):
        extra = sorted(set(step) - STEP_KEYS)
        if extra:
            problems.append(f"step {index} ({step.get('name', '?')!r}) has keys {extra}")
    return problems


def check_job_is_plain(document: dict[str, Any]) -> list[str]:
    """The job carries no `if:` or `continue-on-error`, and the workflow carries no top-level key
    outside the set Q315 uses."""
    problems: list[str] = []
    extra_top = sorted(set(document) - TOP_KEYS - {True})
    if extra_top:
        problems.append(f"the workflow has top-level keys {extra_top} outside {sorted(TOP_KEYS)}")
    job = _only_job(document)
    if job is None:
        return problems
    extra_job = sorted(set(job) - JOB_KEYS)
    if extra_job:
        problems.append(f"the job has keys {extra_job} outside {sorted(JOB_KEYS)}")
    return problems


def check_node_version(document: dict[str, Any]) -> list[str]:
    job = _only_job(document)
    if job is None:
        return []
    node = [s for s in _steps(job) if s.get("uses") == "actions/setup-node@v7"]
    if not node:
        return ["no setup-node step"]
    if node[0].get("with") != {"node-version-file": "interfaces/dashboard/frontend/.nvmrc"}:
        return [
            "setup-node must read exactly the dashboard's .nvmrc, the node version ci.yml uses; "
            f"its `with` is {node[0].get('with')!r}"
        ]
    return []


def check_runner_and_timeout(document: dict[str, Any]) -> list[str]:
    job = _only_job(document)
    if job is None:
        return []
    problems: list[str] = []
    if job.get("runs-on") != "${{ matrix.os }}":
        problems.append(f"runs-on is {job.get('runs-on')!r}; each leg must run on its runner")
    timeout = job.get("timeout-minutes")
    if not isinstance(timeout, int) or timeout <= 0:
        problems.append("the job has no timeout-minutes; a hung browser would hold a runner")
    return problems


def check_permissions(document: dict[str, Any]) -> list[str]:
    if document.get("permissions") != {"contents": "read"}:
        return [
            f"the workflow's permissions are {document.get('permissions')}; "
            "Q315 needs read-only contents"
        ]
    return []


def check_concurrency(document: dict[str, Any]) -> list[str]:
    block = document.get("concurrency")
    if not isinstance(block, dict):
        return ["the workflow has no concurrency block"]
    problems: list[str] = []
    if "github.ref" not in str(block.get("group")):
        problems.append(f"the concurrency group {block.get('group')!r} does not key on the ref")
    if block.get("cancel-in-progress") != "${{ github.event_name == 'pull_request' }}":
        problems.append("cancel-in-progress must cancel superseded pull_request runs only")
    return problems


def check_outside_gates(gate_text: str, ci_text: str) -> list[str]:
    """No verify.py gate runs the QA suite or names this workflow, and ci.yml does not pair with
    it: the browser matrix is not a repository gate (tests/test_verify.py pairs ci.yml only)."""
    problems: list[str] = []
    for marker in (WORKFLOW_NAME, "qa-e2e", "qa/e2e", "playwright"):
        if marker in gate_text:
            problems.append(f"a verify.py gate mentions {marker!r}; the matrix must not be a gate")
    if "qa-e2e" in ci_text:
        problems.append("ci.yml mentions qa-e2e; the matrix must stay out of the ci.yml pairing")
    return problems


def all_problems(document: dict[str, Any], config_text: str) -> list[str]:
    """Every check over one document, for the synthetic variants."""
    problems: list[str] = []
    for check in (
        check_name,
        check_triggers,
        check_paths,
        check_legs,
        check_matrix_shape,
        check_run_lines,
        check_no_os_packages,
        check_uses,
        check_steps_are_plain,
        check_job_is_plain,
        check_node_version,
        check_runner_and_timeout,
        check_permissions,
        check_concurrency,
    ):
        problems.extend(check(document))
    problems.extend(check_webkit_and_projects(document, config_text))
    return problems


def _real() -> tuple[dict[str, Any], str]:
    return _workflow(), PLAYWRIGHT_CONFIG.read_text(encoding="utf-8")


# --- the named tests: the real file has no problem ---------------------------------------------


def test_qa_e2e_workflow_is_named_qa_e2e():  # clause: Q315-NAME-1
    assert check_name(_workflow()) == []


def test_qa_e2e_triggers_are_dispatch_plus_pull_request_and_push_to_main():  # clause: Q315-TRIG-1
    assert check_triggers(_workflow()) == []


def test_qa_e2e_paths_filter_is_identical_on_pull_request_and_push():  # clause: Q315-PATH-1
    assert check_paths(_workflow()) == []


def test_qa_e2e_matrix_is_exactly_the_ten_runner_browser_legs():  # clause: Q315-LEG-1
    assert check_legs(_workflow()) == []


def test_qa_e2e_matrix_has_one_include_list_and_fail_fast_off():  # clause: Q315-LEG-2
    assert check_matrix_shape(_workflow()) == []


def test_qa_e2e_webkit_is_macos_only_and_browsers_are_projects():  # clause: Q315-LEG-3
    document, config = _real()
    assert check_webkit_and_projects(document, config) == []


def test_qa_e2e_run_lines_are_exactly_the_three_sanctioned_commands():  # clause: Q315-RUN-1
    assert check_run_lines(_workflow()) == []


def test_qa_e2e_installs_no_operating_system_packages():  # clause: Q315-RUN-2
    assert check_no_os_packages(_workflow()) == []


def test_qa_e2e_uses_only_the_pinned_checkout_and_node_actions():  # clause: Q315-USES-1
    assert check_uses(_workflow()) == []


def test_qa_e2e_steps_and_job_carry_no_condition_that_could_skip_a_leg():  # clause: Q315-SHAPE-1
    document = _workflow()
    assert check_steps_are_plain(document) == []
    assert check_job_is_plain(document) == []


def test_qa_e2e_node_comes_from_the_dashboard_nvmrc_the_ci_workflow_uses():  # clause: Q315-NODE-1
    assert NVMRC.exists(), f"{NVMRC.relative_to(REPO)} is missing, so the node version is undefined"
    assert check_node_version(_workflow()) == []


def test_qa_e2e_each_leg_runs_on_its_own_runner_within_a_timeout():  # clause: Q315-RUN-3
    assert check_runner_and_timeout(_workflow()) == []


def test_qa_e2e_grants_read_only_contents():  # clause: Q315-PERM-1
    assert check_permissions(_workflow()) == []


def test_qa_e2e_cancels_superseded_pull_request_runs_only():  # clause: Q315-CONC-1
    assert check_concurrency(_workflow()) == []


def test_qa_e2e_sits_outside_the_verify_gates_and_the_ci_pairing():  # clause: Q315-GATE-1
    """No gate in scripts/verify.py runs the QA suite or names this workflow, and ci.yml does not
    pair with it: the browser matrix is not a repository gate (tests/test_verify.py pairs ci.yml
    only, so a reference here would leak into that pairing)."""
    gate_text = " ".join(" ".join(command) for _, command in GATES)
    ci_text = CI.read_text(encoding="utf-8")
    assert check_outside_gates(gate_text, ci_text) == []


# --- the synthetic variants: a variant that breaks the shape fails the parser -----------------


def _mutated(mutate) -> tuple[dict[str, Any], str]:  # type: ignore[no-untyped-def]
    document = copy.deepcopy(_workflow())
    mutate(document)
    return document, PLAYWRIGHT_CONFIG.read_text(encoding="utf-8")


def _job_of(document: dict[str, Any]) -> dict[str, Any]:
    job = _only_job(document)
    assert job is not None, "the real workflow must have one job"
    return job


def test_a_variant_that_drops_a_leg_fails_the_parser():  # clause: Q315-SYN-1
    def drop(document):
        include = _job_of(document)["strategy"]["matrix"]["include"]
        include[:] = [
            e for e in include if not (e["os"] == "macos-latest" and e["browser"] == "webkit")
        ]

    document, config = _mutated(drop)
    problems = all_problems(document, config)
    assert any("missing" in p and "webkit" in p for p in problems), problems


def test_a_variant_that_adds_a_run_line_fails_the_parser():  # clause: Q315-SYN-2
    def add_run(document):
        _job_of(document)["steps"].append({"name": "extra", "run": "echo hi"})

    document, config = _mutated(add_run)
    problems = all_problems(document, config)
    assert any("run: lines" in p for p in problems), problems


def test_a_variant_with_a_second_matrix_axis_fails_the_parser():  # clause: Q315-SYN-3
    def axis(document):
        _job_of(document)["strategy"]["matrix"]["node"] = [20, 22]

    document, config = _mutated(axis)
    assert any("axes" in p for p in all_problems(document, config))


def test_a_variant_whose_suite_step_can_be_skipped_fails_the_parser():  # clause: Q315-SYN-4
    def skip(document):
        steps = _job_of(document)["steps"]
        steps[-1]["if"] = "false"

    document, config = _mutated(skip)
    assert any("has keys" in p for p in all_problems(document, config))


def test_a_variant_that_softens_a_failure_fails_the_parser():  # clause: Q315-SYN-5
    def soften(document):
        _job_of(document)["continue-on-error"] = True

    document, config = _mutated(soften)
    assert any("outside" in p for p in all_problems(document, config))


def test_a_variant_with_fail_fast_on_fails_the_parser():  # clause: Q315-SYN-6
    def fast(document):
        _job_of(document)["strategy"]["fail-fast"] = True

    document, config = _mutated(fast)
    assert any("fail-fast" in p for p in all_problems(document, config))


def test_a_variant_with_a_pull_request_paths_drift_fails_the_parser():  # clause: Q315-SYN-7
    def drift(document):
        _triggers_of(document)["push"]["paths"] = EXPECTED_PATHS[:2]

    document, config = _mutated(drift)
    assert any("push paths" in p for p in all_problems(document, config))


def test_a_variant_without_workflow_dispatch_fails_the_parser():  # clause: Q315-SYN-8
    def no_dispatch(document):
        del _triggers_of(document)["workflow_dispatch"]

    document, config = _mutated(no_dispatch)
    assert any("triggers" in p for p in all_problems(document, config))


def test_a_variant_with_an_unpinned_action_fails_the_parser():  # clause: Q315-SYN-9
    def unpinned(document):
        _job_of(document)["steps"][0]["uses"] = "actions/checkout@main"

    document, config = _mutated(unpinned)
    assert any("outside" in p or "must use" in p for p in all_problems(document, config))


def test_a_variant_that_installs_os_packages_fails_the_parser():  # clause: Q315-SYN-10
    def apt(document):
        _job_of(document)["steps"].append({"name": "deps", "run": "sudo apt-get install -y libx"})

    document, config = _mutated(apt)
    problems = all_problems(document, config)
    assert any("OS packages" in p for p in problems), problems
