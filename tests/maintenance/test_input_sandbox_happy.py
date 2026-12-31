"""M1 (bug card 2026-12-30-maintenance-input-decode-hits-the-sandbox): a valid input decodes inside
the workflow sandbox.

`MaintenanceConfig._absolute_repo_dir` calls `os.path`, which the temporalio sandbox refuses while
it decodes a workflow's argument: the first activation fails with "Failed decoding arguments" and
the workflow task retries for ever. These rows run no Temporal server (fast tier, no marker). They
drive the real sandboxed runner the worker builds (SdlcPydanticAIPlugin over the default sandbox)
with the production wire converter, through one initialize-workflow activation:

- h01: the real MaintenanceWorkflow started with a valid MaintenanceState is not failed;
- h02: a probe workflow of the same input type returns the decoded repo_dir, and it is the
  absolute path the caller gave.
"""

from __future__ import annotations

import asyncio
import datetime as dt

from temporalio import workflow
from temporalio.api.common.v1 import Payloads
from temporalio.bridge.proto.workflow_activation import workflow_activation_pb2 as wa
from temporalio.common import Priority, TypedSearchAttributes
from temporalio.worker import WorkflowInstanceDetails
from temporalio.worker.workflow_sandbox import SandboxedWorkflowRunner
from temporalio.workflow import _Definition

from sdlc.agents.runner import SdlcPydanticAIPlugin
from sdlc.converter import sdlc_data_converter
from sdlc.maintenance.models import MaintenanceConfig, MaintenanceState

with workflow.unsafe.imports_passed_through():
    from sdlc.workflows.maintenance import MaintenanceWorkflow

REPO_DIR = "/home/kroker/repos/acme"
WORKFLOW_ID = "maint-acme"
EPOCH = dt.datetime(2026, 12, 31, tzinfo=dt.UTC)


@workflow.defn
class RepoDirProbe:
    """Takes the same input type as MaintenanceWorkflow and returns what it decoded."""

    @workflow.run
    async def run(self, state: MaintenanceState) -> str:
        return state.config.repo_dir


def _state() -> MaintenanceState:
    config = MaintenanceConfig(project="acme", repo_dir=REPO_DIR, build_probe=False)
    return MaintenanceState(config=config)


def _info(workflow_type: str) -> workflow.Info:
    return workflow.Info(
        attempt=1,
        continued_run_id=None,
        cron_schedule=None,
        execution_timeout=None,
        first_execution_run_id="m1-run",
        headers={},
        namespace="default",
        parent=None,
        root=None,
        raw_memo={},
        retry_policy=None,
        run_id="m1-run",
        run_timeout=None,
        search_attributes={},
        start_time=EPOCH,
        workflow_start_time=EPOCH,
        task_queue="m1-queue",
        task_timeout=dt.timedelta(seconds=10),
        typed_search_attributes=TypedSearchAttributes.empty,
        workflow_id=WORKFLOW_ID,
        workflow_type=workflow_type,
        priority=Priority.default,
    )


async def _initialize(
    workflow_class: type, state: MaintenanceState
) -> wa.WorkflowActivationCompletion:
    """One initialize-workflow activation of `workflow_class`, decoded in the worker's sandbox."""
    runner = SdlcPydanticAIPlugin().workflow_runner(SandboxedWorkflowRunner())
    payload = sdlc_data_converter.payload_converter.to_payloads([state])[0]
    details = WorkflowInstanceDetails(
        payload_converter_factory=sdlc_data_converter._new_payload_converter,
        failure_converter_class=sdlc_data_converter.failure_converter_class,
        interceptor_classes=[],
        defn=_Definition.must_from_class(workflow_class),
        info=_info(workflow_class.__name__),
        randomness_seed=1,
        extern_functions={},
        disable_eager_activity_execution=False,
        worker_level_failure_exception_types=[],
        patch_activation_callback=None,
        last_completion_result=Payloads(),
        last_failure=None,
    )
    instance = runner.create_instance(details)
    activation = wa.WorkflowActivation(
        run_id="m1-run",
        jobs=[
            wa.WorkflowActivationJob(
                initialize_workflow=wa.InitializeWorkflow(
                    workflow_type=workflow_class.__name__,
                    workflow_id=WORKFLOW_ID,
                    arguments=[payload],
                    randomness_seed=1,
                )
            )
        ],
    )
    activation.timestamp.FromDatetime(EPOCH)
    return instance.activate(activation)


def _failure(completion: wa.WorkflowActivationCompletion) -> str:
    failure = completion.failed.failure
    cause = failure.cause.message if failure.HasField("cause") else ""
    return f"{failure.message} | cause: {cause}"


def test_h01_a_valid_maintenance_input_starts_the_workflow_in_the_sandbox():
    completion = asyncio.run(_initialize(MaintenanceWorkflow, _state()))
    assert not completion.HasField("failed"), _failure(completion)


def test_h02_the_absolute_repo_dir_decodes_inside_the_sandbox_unchanged():
    completion = asyncio.run(_initialize(RepoDirProbe, _state()))
    assert completion.HasField("successful"), _failure(completion)
    (command,) = completion.successful.commands
    assert command.WhichOneof("variant") == "complete_workflow_execution", command
    result = command.complete_workflow_execution.result
    (decoded,) = sdlc_data_converter.payload_converter.from_payloads([result], type_hints=[str])
    assert decoded == REPO_DIR, decoded
