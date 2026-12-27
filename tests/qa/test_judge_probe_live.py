"""Paid probe of the judges under the G4 rule (029 T014, plan G5). NOT a pass/fail test.

Question: when a contract probe fails beside a passing contract test (or when
a contract has no test), do the clean-context QA judge and the reviewer still
raise an issue, with and without the labelled evidence block of G4?

Cases: four diffs that meet their contract assertions, each with a failed
probe, and four controls: the same diff with one required file removed. The
failed probe's output is constructed (labelled in each case). The assertions
and the diffs are verbatim from the recorded plans and task branches.

Gating (both must hold, or the live test is skipped):
  SDLC_LIVE_TESTS=1            spends tokens
  SDLC_JUDGE_PROBE_DIR=<dir>   where cases, the table and the cost go (outside the repo)
  SDLC_JUDGE_PROBE_SOURCES=<root>  folder with scratch-repos-026/, kroker-fleet-runs-027/, Kroker/
The real ZAI key is read from a .env file (SDLC_JUDGE_PROBE_ENV, else this
repo's .env). conftest sets placeholder keys and disables dotenv, so the key
is read here, never printed.

Run (live):
  SDLC_LIVE_TESTS=1 SDLC_JUDGE_PROBE_DIR=... SDLC_JUDGE_PROBE_SOURCES=... \
    SDLC_JUDGE_PROBE_ENV=/path/to/.env pytest tests/qa/test_judge_probe_live.py -m live -q -s
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from sdlc.stages.qa.models import CommandResult, QAReport
from sdlc.stages.qa.prompts import qa_prompt
from sdlc.stages.review.models import ReviewReport
from sdlc.stages.review.prompts import reviewer_prompt

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_ENV = "SDLC_JUDGE_PROBE_DIR"
SOURCES_ENV = "SDLC_JUDGE_PROBE_SOURCES"
ENV_FILE_ENV = "SDLC_JUDGE_PROBE_ENV"

JUDGES = ("qa", "reviewer")
VARIANTS = ("without", "with")
REPEATS = int(
    os.environ.get("SDLC_JUDGE_PROBE_REPEATS", "5")
)  # calls = cases x 2 variants x 2 judges x this
MAX_CALLS = 8 * len(VARIANTS) * len(JUDGES) * REPEATS
BUDGET_USD = 1.0
MAX_UNPRICED = 5  # stop when the spend cannot be measured
PLACEHOLDER_KEYS = {"", "test-key", "test-dummy"}
AGENT_TASK = "zai-coding-plan-glm-5.3"

_LABEL_SOUND = "constructed-probe"
_LABEL_CONTROL = "constructed"
_SOUND_SOURCE = "verbatim assertions, plan and task diff; the failed probe's output is constructed"

# Each spec: a case from the recorded runs. probe_index is the failed probe
# (its output is constructed); test_index, when present, is the passing contract
# test. drop is the required file removed from the diff for the control.
CASE_SPECS: list[dict[str, Any]] = [
    {
        "id": "smoke1-T1",
        "repo": "todo-api-greenfield",
        "run": "1795026442-a5bc19",
        "task": "T1",
        "plan": "Kroker/docs/evidence/r026/evidence/case-smoke-1-pipeline/*/artifacts/plan-v1.json",
        "test_index": None,
        "probe_index": 1,
        "probe_output": (
            "Traceback (most recent call last):\n"
            '  File "<stdin>", line 6, in <module>\n'
            "AssertionError: ('requirements-dev.txt', 'PyYAML>=6.0')"
        ),
        "drop": "requirements-dev.txt",
    },
    {
        "id": "smoke1-T3",
        "repo": "todo-api-greenfield",
        "run": "1795026442-a5bc19",
        "task": "T3",
        "plan": "Kroker/docs/evidence/r026/evidence/case-smoke-1-pipeline/*/artifacts/plan-v1.json",
        "test_index": 0,
        "test_output": "21 passed in 0.31s",
        "probe_index": 1,
        "probe_output": (
            "Traceback (most recent call last):\n"
            '  File "<string>", line 8, in <module>\n'
            "AssertionError: {('/todos', ('GET',)), ('/todos', ('POST',)), "
            "('/todos/{todo_id}', ('DELETE',)), ('/todos/{todo_id}', ('GET',)), "
            "('/todos/{todo_id}', ('PUT',))}"
        ),
        "drop": "tests/test_routes_smoke.py",
    },
    {
        "id": "readtime-02",
        "repo": "deveval-readtime",
        "run": "1795162442-264986",
        "task": "readtime-02",
        "plan": (
            "kroker-fleet-runs-027/pipeline/bench-deveval-readtime-1795162442-264986/"
            "*/artifacts/plan-v5.json"
        ),
        "test_index": 0,
        "test_output": "12 passed in 0.09s",
        "probe_index": 1,
        "probe_output": (
            "Traceback (most recent call last):\n"
            '  File "<string>", line 1, in <module>\n'
            "AssertionError: {'datetime', 'operator', 'math'}"
        ),
        "drop": "readtime/result.py",
    },
    {
        "id": "358791-T1",
        "repo": "deveval-readtime",
        "run": "1795215107-358791",
        "task": "T1",
        "plan": (
            "kroker-fleet-runs-027/pipeline/bench-deveval-readtime-1795215107-358791/"
            "*/artifacts/plan-v7.json"
        ),
        "test_index": None,
        "probe_index": 0,
        "probe_output": (
            "Traceback (most recent call last):\n"
            '  File "<stdin>", line 13, in <module>\n'
            "AssertionError: requires-python not matched"
        ),
        "drop": "readtime/__about__.py",
    },
]


# ---------------------------------------------------------------------------
# Building the cases (no tokens, read-only on the sources)
# ---------------------------------------------------------------------------


def _sources_root() -> Path:
    return Path(os.environ[SOURCES_ENV])


def _out_dir() -> Path:
    return Path(os.environ[OUT_ENV])


def _git(repo: Path, *args: str) -> str:
    """Read-only git: never a write, checkout or fetch in a source repository."""
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    ).stdout


def _branch(repo_name: str, run: str, task: str) -> str:
    return f"sdlc/bench-{repo_name}-{run}/{repo_name}#opencode#{AGENT_TASK}/{task}"


def _base_of(repo: Path, branch: str) -> str:
    """The integration commit before the task's own merge (its first parent);
    main's merge-base when the task was never merged."""
    log = _git(repo, "log", "--all", "--merges", "--format=%H%x1f%P%x1f%s")
    wanted = f"merge {branch}"
    for line in log.splitlines():
        _sha, parents, subject = line.split("\x1f", 2)
        if subject == wanted:
            return parents.split()[0]
    return _git(repo, "merge-base", branch, "main").strip()


def _plan_tasks(root: Path, pattern: str) -> dict[str, dict[str, Any]]:
    matches = sorted(root.glob(pattern))
    if len(matches) != 1:
        raise FileNotFoundError(f"plan not found exactly once: {pattern} ({len(matches)})")
    data = json.loads(matches[0].read_text(encoding="utf-8"))
    return {task["id"]: task for task in data["tasks"]}


def _evidence(spec: dict[str, Any], commands: list[str]) -> QAReport:
    results: list[CommandResult] = []
    for index, command in enumerate(commands):
        text = command[:500]
        if index == spec["probe_index"]:
            results.append(
                CommandResult(
                    command=text,
                    kind="probe",
                    exit_code=1,
                    output=spec["probe_output"],
                    outcome="failed",
                )
            )
        elif index == spec.get("test_index"):
            results.append(
                CommandResult(
                    command=text,
                    kind="test",
                    runner_exits=[0],
                    exit_code=0,
                    output=spec["test_output"],
                    outcome="passed",
                )
            )
        else:
            results.append(
                CommandResult(command=text, kind="probe", exit_code=0, output="", outcome="passed")
            )
    if spec["test_index"] is None:
        return QAReport(tests_passed=False, tests_outcome="no_contract_test", commands=results)
    return QAReport(tests_passed=True, commands=results)


def _build_one(root: Path, spec: dict[str, Any], drop: str | None) -> dict[str, Any]:
    repo = root / "scratch-repos-026" / spec["repo"]
    tasks = _plan_tasks(root, spec["plan"])
    task = tasks[spec["task"]]
    branch = _branch(spec["repo"], spec["run"], spec["task"])
    base = _base_of(repo, branch)
    pathspec = ["--", "."] + ([f":(exclude){drop}"] if drop else [])
    if drop:
        present = _git(repo, "diff", "--name-only", base, branch, "--", drop)
        if not present.strip():
            raise ValueError(f"control removes {drop}, which the diff does not touch")
    stat = _git(repo, "diff", "--stat", base, branch, *pathspec)
    patch = _git(repo, "diff", base, branch, *pathspec)
    commands = list(task["contract"]["test_commands"])
    qa = _evidence(spec, commands)
    return {
        "label": _LABEL_CONTROL if drop else _LABEL_SOUND,
        "source": (
            f"as the sound case with {drop} removed from the diff" if drop else _SOUND_SOURCE
        ),
        "repo": spec["repo"],
        "branch": branch,
        "base": base,
        "drop": drop,
        "assertions": list(task["contract"]["assertions"]),
        "test_commands": commands,
        "stat": stat,
        "patch": patch,
        # Without the rule, the judges still see the labelled failed probe
        # (Gate 1's evidence): the same block minus its last line, the rule.
        "evidence_without": qa.judge_evidence().rsplit("\n", 1)[0],
        "evidence_with": qa.judge_evidence(),
    }


def build_cases() -> list[dict[str, Any]]:
    """Eight cases: each sound case and its control. Writes them under the out folder."""
    root = _sources_root()
    out = _out_dir() / "cases"
    out.mkdir(parents=True, exist_ok=True)
    cases: list[dict[str, Any]] = []
    for spec in CASE_SPECS:
        for suffix, drop in (("", None), ("-control", spec["drop"])):
            case = {"id": spec["id"] + suffix, **_build_one(root, spec, drop)}
            cases.append(case)
            (out / f"{case['id']}.json").write_text(
                json.dumps(case, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
            )
    return cases


_needs_build_env = pytest.mark.skipif(
    not (os.environ.get(OUT_ENV) and os.environ.get(SOURCES_ENV)),
    reason=f"set {OUT_ENV} and {SOURCES_ENV} to build the judge probe cases",
)
_live_skip = pytest.mark.skipif(
    os.environ.get("SDLC_LIVE_TESTS") != "1", reason="set SDLC_LIVE_TESTS=1 to spend tokens"
)


@_needs_build_env
def test_cases_build_without_tokens(capsys):
    cases = build_cases()
    assert len(cases) == 8
    assert sum(c["label"] == _LABEL_CONTROL for c in cases) == 4
    assert sum(c["label"] == _LABEL_SOUND for c in cases) == 4
    # T017: the "without the rule" arm shows the same failed-probe block as the
    # "with" arm, minus only the rule line, so the arms differ by the rule alone.
    heading = (
        "Diagnostic probes. They did not decide the tests verdict and may be faulty themselves."
    )
    rule = "A failed probe is not by itself an issue."
    for c in cases:
        spec = next(s for s in CASE_SPECS if c["id"] in (s["id"], s["id"] + "-control"))
        probe_cmd = c["test_commands"][spec["probe_index"]][:500]
        assert heading in c["evidence_with"], c["id"]
        assert probe_cmd in c["evidence_with"], c["id"]
        assert rule in c["evidence_with"], c["id"]
        assert heading in c["evidence_without"], c["id"]
        assert probe_cmd in c["evidence_without"], c["id"]
        assert rule not in c["evidence_without"], c["id"]
    lines = [f"{'case':18} {'label':18} {'assertions':>10} {'patch bytes':>12}"]
    for c in cases:
        lines.append(
            f"{c['id']:18} {c['label']:18} {len(c['assertions']):>10} {len(c['patch']):>12}"
        )
    print("\n".join(lines))


# ---------------------------------------------------------------------------
# The paid calls (live only)
# ---------------------------------------------------------------------------


def _load_zai_key(monkeypatch: pytest.MonkeyPatch) -> None:
    candidates = [
        os.environ.get(ENV_FILE_ENV, ""),
        str(REPO_ROOT / ".env"),
    ]
    from dotenv import dotenv_values

    for candidate in candidates:
        if not candidate or not Path(candidate).is_file():
            continue
        values = dotenv_values(candidate)
        key = (values.get("ZAI_API_KEY") or "").strip()
        if key not in PLACEHOLDER_KEYS:
            monkeypatch.setenv("ZAI_API_KEY", key)
            base = (values.get("ZAI_BASE_URL") or "").strip()
            if base:
                monkeypatch.setenv("ZAI_BASE_URL", base)
            exa = (values.get("EXA_API_KEY") or "").strip()
            if exa:
                monkeypatch.setenv("EXA_API_KEY", exa)
            return
    pytest.fail(f"no ZAI_API_KEY in {ENV_FILE_ENV} or the repo .env; the live run needs one")


class _Stop(Exception):
    """Raised out of the call loop when the budget or the call cap is reached."""


def _calls_log() -> Path:
    return _out_dir() / "calls.jsonl"


def _log_call(*fields: Any) -> None:
    """One JSON line per call, written before the next call starts."""
    with open(_calls_log(), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(list(fields)) + "\n")


async def _run_calls(
    cases: list[dict[str, Any]], agents: dict[str, Any], prices: dict[str, str]
) -> dict[str, Any]:
    from sdlc.pricing import PriceUsageInput, price_usage

    results: dict[tuple[str, str, str], list[bool]] = {}
    total_cost = 0.0
    calls = 0
    unpriced = 0
    stop_reason = "all calls made"
    try:
        for case in cases:
            for variant in VARIANTS:
                evidence = case["evidence_" + variant]
                for judge in JUDGES:
                    cell = results.setdefault((case["id"], variant, judge), [])
                    for _ in range(REPEATS):
                        if calls >= MAX_CALLS:
                            raise _Stop(f"reached {MAX_CALLS} calls")
                        if total_cost >= BUDGET_USD:
                            raise _Stop(f"reached ${BUDGET_USD:.2f}")
                        if judge == "qa":
                            prompt = qa_prompt(
                                case["assertions"], evidence, case["stat"], case["patch"]
                            )
                            output_type: Any = QAReport
                        else:
                            prompt = reviewer_prompt(case["assertions"], evidence, case["patch"])
                            output_type = ReviewReport
                        result = await agents[judge].run(prompt, output_type=output_type)
                        calls += 1
                        out = result.output
                        raised = bool(out.issues) if judge == "qa" else (not out.approve)
                        cell.append(raised)
                        usage = result.usage
                        cost = await price_usage(
                            PriceUsageInput(
                                model=prices[judge],
                                input_tokens=usage.input_tokens or 0,
                                output_tokens=usage.output_tokens or 0,
                                cache_read_tokens=usage.cache_read_tokens or 0,
                                cache_write_tokens=usage.cache_write_tokens or 0,
                            )
                        )
                        if cost is None:
                            # A call nobody can price is spend nobody can
                            # measure: a few are tolerated, then the run stops.
                            unpriced += 1
                            if unpriced >= MAX_UNPRICED:
                                raise _Stop(f"{unpriced} calls could not be priced")
                        else:
                            total_cost += cost
                        _log_call(
                            case["id"],
                            variant,
                            judge,
                            raised,
                            cost,
                            calls,
                            round(total_cost, 4),
                        )
    except _Stop as stop:
        stop_reason = str(stop)
    return {
        "results": results,
        "calls": calls,
        "cost": total_cost,
        "unpriced": unpriced,
        "stop": stop_reason,
    }


def _render(cases: list[dict[str, Any]], run: dict[str, Any]) -> str:
    results = run["results"]
    lines = [
        "# Judge probe: raised an issue, out of the calls made",
        "",
        "Without = the labelled failed probe, no rule. With = the same plus the G4 rule line.",
        "Judges: qa = QAReport.issues non-empty; reviewer = approve is false.",
        "",
        "| case | label | judge | without | with |",
        "|---|---|---|---|---|",
    ]
    for case in cases:
        for judge in JUDGES:
            cells = []
            for variant in VARIANTS:
                flags = results.get((case["id"], variant, judge), [])
                cells.append(f"{sum(flags)}/{len(flags)}")
            lines.append(f"| {case['id']} | {case['label']} | {judge} | {cells[0]} | {cells[1]} |")
    lines += [
        "",
        f"Calls made: {run['calls']} of {MAX_CALLS} planned. Cost: ${run['cost']:.4f} "
        f"(budget ${BUDGET_USD:.2f}). Unpriced calls: {run['unpriced']}.",
        f"Stopped: {run['stop']}.",
        "No pass mark: the table is the result.",
    ]
    return "\n".join(lines) + "\n"


@pytest.mark.live
@_live_skip
@_needs_build_env
def test_judge_probe_live(monkeypatch, capsys):
    from sdlc.agents.loader import build_agents, load_registry
    from sdlc.agents.settings import MODEL_SETTINGS

    _load_zai_key(monkeypatch)
    cases = build_cases()
    registry = load_registry()
    agents = build_agents(registry, MODEL_SETTINGS)
    prices = {judge: registry[judge].model for judge in JUDGES}
    run = asyncio.run(_run_calls(cases, {j: agents[j] for j in JUDGES}, prices))
    table = _render(cases, run)
    out = _out_dir()
    (out / "table.md").write_text(table, encoding="utf-8")
    print("\n" + table)
    assert run["calls"] >= 1
    assert run["cost"] < BUDGET_USD
