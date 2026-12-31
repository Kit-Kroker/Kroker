"""M1 (bug, 2026-12-30): the maintenance workflow cannot decode its input in the sandbox.

``MaintenanceConfig._absolute_repo_dir`` calls ``os.path`` while Temporal's workflow
sandbox decodes the workflow argument. The sandbox refuses ``os.path`` at runtime
(``RestrictedWorkflowAccessError``), so the decode fails and the workflow task retries
forever. The fast tier never runs the temporal tier, so nothing else catches it.

This file pins the contract without a Temporal server. ``Replayer`` runs a hand-built
one-event history through the real sandbox and the production data converter; a
recording converter captures what the decode raised, before the SDK wraps it.

Rows:

* ``outside`` rows: the validator refuses relative, empty, ``~`` and dot-relative
  paths, and accepts absolute ones, outside any sandbox.
* ``inside`` rows: the same refusals hold when the decode runs inside the sandbox, and
  the refusal is the validator's own ``ValidationError``, not a sandbox access error.
* the decode rows (MaintenanceWorkflow and MaintenanceKickWorkflow inputs, nested triage
  and incident models): no validator on the workflow input path touches a restricted call.
* ``test_validators_never_touch_a_sandbox_restricted_module`` is a static scan of every
  validator on the input path.
"""

import ast
import asyncio
import dataclasses
from datetime import UTC, datetime
from pathlib import Path

from temporalio import workflow

# The sandbox re-executes this module when it loads the probe workflows below, so every
# import (the project's, pytest's, temporalio's) goes through the passthrough block.
# Otherwise pydantic classes would be defined a second time inside the sandbox.
with workflow.unsafe.imports_passed_through():
    import pytest
    from google.protobuf.timestamp_pb2 import Timestamp
    from pydantic import ValidationError
    from temporalio.api.common.v1 import Payloads, WorkflowType
    from temporalio.api.enums.v1 import EventType
    from temporalio.api.history.v1 import (
        HistoryEvent,
        WorkflowExecutionStartedEventAttributes,
        WorkflowTaskScheduledEventAttributes,
        WorkflowTaskStartedEventAttributes,
    )
    from temporalio.api.taskqueue.v1 import TaskQueue
    from temporalio.client import WorkflowHistory
    from temporalio.converter import DataConverter
    from temporalio.worker import Replayer
    from temporalio.worker.workflow_sandbox import SandboxRestrictions

    from sdlc.agents.runner import SdlcPydanticAIPlugin
    from sdlc.converter import sdlc_data_converter
    from sdlc.core.models import GateDecision, GateOutcome
    from sdlc.maintenance.models import (
        Baseline,
        ExecutionRecord,
        Incident,
        IncidentState,
        MaintenanceConfig,
        MaintenanceKickInput,
        MaintenanceState,
        RepairAction,
        RepairPlan,
        VerificationResult,
    )
    from sdlc.triage.models import FixClass, RepoTriage, TriageFinding, finding_identity
    from sdlc.triage.signals import secrets
    from sdlc.workflows.maintenance import MaintenanceKickWorkflow, MaintenanceWorkflow
    from tests.maintenance.conftest import make_triage


@workflow.defn(name="m1_probe_triage")
class _ProbeTriageWorkflow:
    @workflow.run
    async def run(self, triage: RepoTriage) -> str:
        return "decoded"


@workflow.defn(name="m1_probe_incident")
class _ProbeIncidentWorkflow:
    @workflow.run
    async def run(self, incident: Incident) -> str:
        return "decoded"


# The refusals the task names: relative, empty, home-relative, dot-relative.
REFUSED = ["", "~", "~/repo", "./repo", "../repo", "repo", "relative/repo", ".", "~user/repo"]
ACCEPTED = ["/", "/srv/fixture-repo", "/home/ci/build tree/repo"]

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
_TS = Timestamp(seconds=int(NOW.timestamp()))


def _finding() -> TriageFinding:
    return TriageFinding(
        signal=secrets.SIGNAL_ID,
        rule="env-file",
        severity="high",
        detail="committed .env",
        path=".env",
        fix_class=FixClass.MECHANICAL,
        key=".env",
    )


def _populated_state(repo_dir: str = "/srv/fixture-repo") -> MaintenanceState:
    """A valid state that carries every nested model the workflow input can hold."""
    finding = _finding()
    triage = make_triage({secrets.SIGNAL_ID: [finding]}, repo_dir=repo_dir)
    key = finding_identity(finding)
    config = MaintenanceConfig(
        project="fixture-repo",
        repo_dir=repo_dir,
        build_probe=True,
        ack_unattended_build_probe=True,
        execute=True,
        harness_queue="harness.q-1",
        light_queue="light_q",
    )
    attempt = ExecutionRecord(
        attempt=1,
        child_id="maint-fixture-repo-3f2a9c1d-inc1-a1",
        base_sha="a" * 40,
        started_at=NOW,
        integration_branch="sdlc/maint-fixture-repo-3f2a9c1d-inc1-a1/integration",
        integration_head="b" * 40,
        outcome="awaiting_merge",
    )
    incident = Incident(
        no=1,
        key=key,
        kind="finding",
        finding=finding,
        commit_sha="f" * 40,
        first_seen_cycle=1,
        last_seen_cycle=2,
        seen_count=2,
        state=IncidentState.AWAITING_DECISION,
        plan=RepairPlan(
            analysis="delete the committed env file",
            actions=[RepairAction(kind="code_fix", summary="delete .env", target_paths=[".env"])],
            self_confidence=0.9,
            floor=0.85,
            effective=0.85,
            author_model="claude-haiku-5-5",
        ),
        plan_attempts=1,
        decision=GateDecision(
            gate="repair:1", outcome=GateOutcome.APPROVE, decided_by="human", decided_at=NOW
        ),
        consecutive_seen=2,
        attempt=1,
        execution=attempt,
        executions=[attempt],
        verification=VerificationResult(
            child_id=attempt.child_id,
            base_sha="a" * 40,
            verify_head="c" * 40,
            collected=True,
            verdict="resolved",
        ),
    )
    return MaintenanceState(
        config=config,
        cycle=3,
        baseline=Baseline(
            identities=frozenset({key}),
            signal_versions={secrets.SIGNAL_ID: secrets.VERSION},
            recorded_cycle=1,
            commit_sha="a" * 40,
        ),
        prev=triage,
        incidents=[incident],
        not_collected_streak={"build_probe": 1},
        next_incident_no=2,
        nudged=True,
        exec_starts=[NOW],
    )


def _with_repo_dir(state: MaintenanceState, raw: str) -> MaintenanceState:
    """The same state with a raw repo_dir, bypassing the validator on the way in."""
    return state.model_copy(update={"config": state.config.model_copy(update={"repo_dir": raw})})


def _recording_converter(sink: list[Exception]) -> DataConverter:
    """The production converter, recording every decode error it raises.

    The sandbox wraps a decode error as "Failed decoding arguments" and hides the cause
    inside a workflow-task failure. Recording at ``from_payloads`` keeps the real error.
    Subclassing the guarded payload converter keeps the pydantic plugin from replacing it.
    """
    base = sdlc_data_converter.payload_converter_class

    class _Recording(base):  # type: ignore[valid-type,misc]
        def from_payloads(self, payloads, type_hints=None):  # noqa: ANN001, ANN201
            try:
                return super().from_payloads(payloads, type_hints=type_hints)
            except Exception as err:
                sink.append(err)
                raise

    return dataclasses.replace(sdlc_data_converter, payload_converter_class=_Recording)


def _history(workflow_name: str, arg: object) -> WorkflowHistory:
    payloads = sdlc_data_converter.payload_converter.to_payloads([arg])
    events = [
        HistoryEvent(
            event_id=1,
            event_time=_TS,
            event_type=EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED,
            workflow_execution_started_event_attributes=WorkflowExecutionStartedEventAttributes(
                workflow_type=WorkflowType(name=workflow_name),
                task_queue=TaskQueue(name="m1-input"),
                input=Payloads(payloads=payloads),
                attempt=1,
            ),
        ),
        HistoryEvent(
            event_id=2,
            event_time=_TS,
            event_type=EventType.EVENT_TYPE_WORKFLOW_TASK_SCHEDULED,
            workflow_task_scheduled_event_attributes=WorkflowTaskScheduledEventAttributes(
                attempt=1
            ),
        ),
        HistoryEvent(
            event_id=3,
            event_time=_TS,
            event_type=EventType.EVENT_TYPE_WORKFLOW_TASK_STARTED,
            workflow_task_started_event_attributes=WorkflowTaskStartedEventAttributes(
                scheduled_event_id=2
            ),
        ),
    ]
    return WorkflowHistory("m1-input-decode", events)


async def _replay(workflow_cls: type, workflow_name: str, arg: object) -> list[Exception]:
    """Run the workflow's first activation in the sandbox; return what its decode raised."""
    sink: list[Exception] = []
    replayer = Replayer(
        workflows=[workflow_cls],
        data_converter=_recording_converter(sink),
        plugins=[SdlcPydanticAIPlugin()],
    )
    await replayer.replay_workflow(_history(workflow_name, arg), raise_on_replay_failure=False)
    return sink


def _decode(workflow_cls: type, workflow_name: str, arg: object) -> list[Exception]:
    """Synchronous wrapper: the rows are plain tests (no async plugin in this repo)."""
    return asyncio.run(_replay(workflow_cls, workflow_name, arg))


def _describe(errors: list[Exception]) -> str:
    return "; ".join(f"{type(e).__name__}: {str(e).splitlines()[0]}" for e in errors) or "none"


# ---------------------------------------------------------------- outside the sandbox


@pytest.mark.parametrize("raw", REFUSED)
def test_relative_repo_dir_is_refused_outside_the_sandbox(raw: str) -> None:
    with pytest.raises(ValidationError, match="absolute"):
        MaintenanceConfig(project="fixture-repo", repo_dir=raw, build_probe=False)


@pytest.mark.parametrize("raw", ACCEPTED)
def test_absolute_repo_dir_is_accepted_outside_the_sandbox(raw: str) -> None:
    config = MaintenanceConfig(project="fixture-repo", repo_dir=raw, build_probe=False)
    assert config.repo_dir == raw


# ---------------------------------------------------------------- inside the sandbox


@pytest.mark.parametrize("raw", REFUSED)
def test_relative_repo_dir_is_refused_inside_the_sandbox(raw: str) -> None:
    """Refused by the validator's own message, not by a sandbox access error."""
    errors = _decode(
        MaintenanceWorkflow, "MaintenanceWorkflow", _with_repo_dir(_populated_state(), raw)
    )
    assert errors, f"the decode of repo_dir={raw!r} inside the sandbox raised nothing"
    assert len(errors) == 1 and isinstance(errors[0], ValidationError), _describe(errors)
    assert "repo_dir" in str(errors[0]) and "absolute" in str(errors[0]), _describe(errors)


def test_absolute_repo_dir_decodes_inside_the_sandbox() -> None:
    """The workflow input with an absolute repo_dir decodes in the sandbox."""
    state = _populated_state()
    assert MaintenanceState.model_validate(state.model_dump(mode="json")) == state
    errors = _decode(MaintenanceWorkflow, "MaintenanceWorkflow", state)
    assert errors == [], f"the absolute-path input failed to decode: {_describe(errors)}"


def test_kick_input_decodes_inside_the_sandbox() -> None:
    """Control: the kicker's input has no os call on its path."""
    errors = _decode(
        MaintenanceKickWorkflow, "MaintenanceKickWorkflow", MaintenanceKickInput(project="p1")
    )
    assert errors == [], _describe(errors)


def test_kick_input_refusal_is_still_recorded_inside_the_sandbox() -> None:
    """Control for the recorder: a bad kick input must surface its ValidationError.

    Without this, the GREEN rows above could pass because nothing was decoded at all.
    """
    bad = MaintenanceKickInput.model_construct(project="Not A Slug")
    errors = _decode(MaintenanceKickWorkflow, "MaintenanceKickWorkflow", bad)
    assert len(errors) == 1 and isinstance(errors[0], ValidationError), _describe(errors)
    assert "project" in str(errors[0]), _describe(errors)


def test_nested_triage_and_incident_decode_inside_the_sandbox() -> None:
    """The other validators on the input path (triage, signal results, measurements, plan,
    gate decision) decode in the sandbox without a restricted call."""
    state = _populated_state()
    triage = state.prev
    incident = state.incidents[0]
    assert isinstance(triage, RepoTriage)
    assert isinstance(incident, Incident)
    triage_errors = _decode(_ProbeTriageWorkflow, "m1_probe_triage", triage)
    incident_errors = _decode(_ProbeIncidentWorkflow, "m1_probe_incident", incident)
    assert triage_errors == [], f"triage: {_describe(triage_errors)}"
    assert incident_errors == [], f"incident: {_describe(incident_errors)}"


# ---------------------------------------------------------------- static scan

_RESTRICTED = frozenset(SandboxRestrictions.default.invalid_module_members.children)
_VALIDATOR_DECORATORS = {"field_validator", "model_validator"}


def _scanned() -> list[Path]:
    """The modules whose validators sit on the workflow-input path (built lazily: the
    sandbox re-executes this module, and Path.resolve is restricted there)."""
    package = Path(__file__).resolve().parents[2] / "src" / "sdlc"
    return [
        package / "maintenance" / "models.py",
        package / "triage" / "models.py",
        package / "measurement.py",
        package / "pools.py",
    ]


def _imported_names(nodes: list[ast.AST]) -> dict[str, str]:
    """Local name -> top-level module, for every import statement among ``nodes``."""
    names: dict[str, str] = {}
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                names[alias.asname or alias.name.split(".")[0]] = alias.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for alias in node.names:
                names[alias.asname or alias.name] = node.module.split(".")[0]
    return names


def _is_validator(node: ast.FunctionDef, path: Path) -> bool:
    for dec in node.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Name) and target.id in _VALIDATOR_DECORATORS:
            return True
    return path.name == "pools.py" and node.name.startswith("validate_")


def _restricted_uses() -> list[str]:
    found: list[str] = []
    for path in _scanned():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module_level = _imported_names(list(tree.body))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.FunctionDef) and _is_validator(node, path)):
                continue
            local = _imported_names(list(ast.walk(node)))
            aliases = {**module_level, **local}
            used = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
            for name in sorted(used & aliases.keys()):
                if aliases[name] in _RESTRICTED:
                    found.append(f"{path.name}::{node.name} uses {name} ({aliases[name]})")
    return found


def test_validators_never_touch_a_sandbox_restricted_module() -> None:
    """Every validator on the workflow-input path avoids the sandbox's restricted modules.

    Static proxy for the decode rows: it reads the restricted set from Temporal's own
    default restrictions.
    """
    found = _restricted_uses()
    assert found == [], "validators that touch a sandbox-restricted module:\n" + "\n".join(found)
