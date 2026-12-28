"""Same-named fakes for every git/subprocess activity the pipeline
calls. Registered on the e2e worker INSTEAD of the production activities, so
the run touches no real git, subprocess, or network. Names must match the
production activity names for Temporal dispatch."""

from __future__ import annotations

from typing import Any

from temporalio import activity

from sdlc.artifacts.store import LocalFileStore
from sdlc.board.activities import (
    AttachEvidenceInput,
    PublishArtifactInput,
    PublishArtifactResult,
    SetTaskStatusInput,
    SyncPlanTasksInput,
)
from sdlc.calibration.activities import RecordSamplesInput
from sdlc.calibration.models import CalibrationSample
from sdlc.context.delta import DELTA_CHECK
from sdlc.context.models import RepoObservation
from sdlc.core.models import (
    ArtifactRef,
)
from sdlc.gate import CheckClass, CheckResult, build_check
from sdlc.harness.models import HarnessRunResult
from sdlc.measurement import CollectionState, Measurement
from sdlc.observability.activities import RunExportInput
from sdlc.pricing import price_usage
from sdlc.stages.analyze.activities import InventoryInput
from sdlc.stages.analyze.models import TraceInventory
from sdlc.stages.code.activities import CodingTaskInput
from sdlc.stages.context.activities import DeltaCheckInput, RepoProbeInput
from sdlc.stages.merge.activities import (
    CoverageInput,
    IntegrationChecks,
    IntegrationChecksInput,
    PROpenInput,
)
from sdlc.stages.merge.models import CoverageReport
from sdlc.stages.qa.activities import (
    LintInput,
    QAInput,
    ScopedSecurityScanInput,
)
from sdlc.stages.qa.models import (
    QAReport,
    ScopedSecurityReport,
)
from sdlc.vcs import (
    BaseWorktree,
    BaseWorktreeInput,
    CodeArtifact,
    DiffInput,
    IntegrationHandle,
    IntegrationInput,
    MergeInput,
    MergeResult,
    WorktreeHandle,
    WorktreeInput,
    cleanup_run_worktrees,
)
from sdlc.vcs.git import _run_id, _safe


@activity.defn(name="setup_integration_branch")
async def fake_setup_integration_branch(inp: IntegrationInput) -> IntegrationHandle:
    return IntegrationHandle(head_sha="deadbeef", worktree_path="/fake/integ")


@activity.defn(name="create_worktree")
async def fake_create_worktree(inp: WorktreeInput) -> WorktreeHandle:
    return WorktreeHandle(
        path=f"/fake/wt/{inp.task_id}",
        branch=f"sdlc/{inp.run_id}/{inp.task_id}",
        branch_point="deadbeef",
    )


@activity.defn(name="run_coding_task")
async def fake_run_coding_task(inp: CodingTaskInput) -> HarnessRunResult:
    return HarnessRunResult(
        harness=inp.harness,
        session_id="s1",
        exit_code=0,
        summary="implemented",
        commit_sha="cafe1234",
        input_tokens=1000,
        output_tokens=200,
        context_window=200000,
    )


@activity.defn(name="get_task_diff")
async def fake_get_task_diff(inp: DiffInput) -> CodeArtifact:
    patch = "diff --git a/app/main.py b/app/main.py\n+ok\n"
    label = inp.label if inp.label is not None else inp.branch_point[:12]
    ref = LocalFileStore().put("diff", _run_id(), f"{_safe(label)}.patch", patch.encode("utf-8"))
    return CodeArtifact(
        files=["app/main.py"],
        renames=[],
        stat=" app/main.py | 3 +++",
        patch_ref=ref,
    )


@activity.defn(name="run_test_suite")
async def fake_run_test_suite(inp: QAInput) -> QAReport:
    return QAReport(tests_passed=True)


@activity.defn(name="run_lint")
async def fake_run_lint(inp: LintInput) -> tuple[bool, str]:
    return True, "clean"


@activity.defn(name="merge_into_integration")
async def fake_merge_into_integration(inp: MergeInput) -> MergeResult:
    return MergeResult(merged=True, conflict=False, integration_head="feed0001")


@activity.defn(name="open_pull_request")
async def fake_open_pull_request(inp: PROpenInput) -> str:
    return "https://example.test/pr/1"


@activity.defn(name="scoped_security_scan")
async def fake_scoped_security_scan(inp: ScopedSecurityScanInput) -> ScopedSecurityReport:
    return ScopedSecurityReport(state=CollectionState.MEASURED)


@activity.defn(name="prepare_base_worktree")
async def fake_prepare_base_worktree(inp: BaseWorktreeInput) -> BaseWorktree:
    return BaseWorktree(path="/fake/base")


@activity.defn(name="measure_coverage")
async def fake_measure_coverage(inp: CoverageInput) -> CoverageReport:
    # No coverage artifact in this offline run -> not collected, check passes.
    return CoverageReport(coverage=Measurement.not_collected("fake: unmeasured"))


@activity.defn(name="run_integration_checks")
async def fake_run_integration_checks(inp: IntegrationChecksInput) -> IntegrationChecks:
    # Offline orchestration proof: no real toolchain is detected in the fake
    # worktree, so the workflow takes the no-adapter fallback (per-task
    # aggregate green + fake run_lint) — identical to the pre-E-30 path the
    # e2e suite was built around. Never touches a real subprocess.
    return IntegrationChecks(toolchain=None)


@activity.defn(name="publish_artifact_version")
async def fake_publish_artifact_version(inp: PublishArtifactInput) -> PublishArtifactResult:
    # version_id must be a non-None int so the plan-version counter is
    # set (the task-loop board writes early-return when it is None). The
    # value itself is irrelevant — the fakes never touch a real DB.
    return PublishArtifactResult(
        ref=ArtifactRef(kind="board_artifact", uri="file:///fake/board", sha256="0" * 64),
        version_id=1,
    )


@activity.defn(name="sync_plan_tasks")
async def fake_sync_plan_tasks(inp: SyncPlanTasksInput) -> int:
    return len(inp.tasks)


@activity.defn(name="set_task_authoritative")
async def fake_set_task_authoritative(inp: SetTaskStatusInput) -> None:
    return None


@activity.defn(name="attach_task_evidence")
async def fake_attach_task_evidence(inp: AttachEvidenceInput) -> ArtifactRef:
    return ArtifactRef(kind="board_evidence", uri="file:///fake/evidence", sha256="0" * 64)


@activity.defn(name="classify_repo")
async def fake_classify_repo(inp: RepoProbeInput) -> RepoObservation:
    return RepoObservation(
        is_git_repo=True, base_branch_resolves=True, commit_sha="deadbeef" * 5, source_file_count=10
    )


@activity.defn(name="check_brownfield_delta")
async def fake_check_brownfield_delta(inp: DeltaCheckInput) -> CheckResult:
    return build_check(DELTA_CHECK, True, CheckClass.ABSOLUTE, "all resolve (fake)")


from sdlc.artifacts.read import load_diff  # real activity: pure local store read
from sdlc.artifacts.retention import RetentionInput


@activity.defn(name="apply_session_retention")
async def fake_apply_session_retention(inp: RetentionInput) -> str:
    return "kept:0"


@activity.defn(name="build_trace_inventory")
async def fake_build_trace_inventory(inp: InventoryInput) -> TraceInventory:
    t = [f"tests/test_{x}.py::test_{x}_returns_200" for x in ("hello", "t1", "t2")]
    return TraceInventory(
        changed_files=["src/app.py"],
        tests=t,
        tree=["src/app.py", *t],
        task_changed={x.task_id: 1 for x in inp.tasks},
        task_files={x.task_id: ["src/app.py"] for x in inp.tasks},
        truncated=dict.fromkeys(["changed_files", "tests", "tree", "task_changed"], False),
    )


@activity.defn(name="read_dead_attempt_usage")
async def fake_read_dead_attempt_usage(run_id: str) -> list[Any]:
    return []


# E-78: same-named no-op fakes for the board activities. The workflow now
# issues board writes at clarify/architecture/plan/task; the e2e worker
# registers these so dispatch resolves without touching a real SQLite DB
# (the store's behaviour is unit-tested in test_board_*.py). Exported
# separately as BOARD_FAKES so a temporal test can swap them out for the real
# activities and exercise the board end-to-end (test_board_workflow.py).
BOARD_FAKES = [
    fake_publish_artifact_version,
    fake_sync_plan_tasks,
    fake_set_task_authoritative,
    fake_attach_task_evidence,
]

# T003 (028, R3): same-named fake for the calibration ledger write. Retro calls
# record_calibration_samples after a run; without this fake the "not
# registered" error is swallowed by retro and the test stays green while
# testing nothing. Every batch received is kept, so a test can read what was
# recorded; no ledger DB is touched.
RECORDED_CALIBRATION_BATCHES: list[list[CalibrationSample]] = []


def reset_recorded_calibration_batches() -> None:
    RECORDED_CALIBRATION_BATCHES.clear()


@activity.defn(name="record_calibration_samples")
async def fake_record_calibration_samples(inp: RecordSamplesInput) -> None:
    RECORDED_CALIBRATION_BATCHES.append(list(inp.samples))


# O3 (027 T225): the run's export is a required step. A worker that does not
# register `export_run_artifacts` fails its run with RunExportLost, where the
# old best-effort export swallowed the not-found activity. The e2e workers
# that run GraphWorkflow to its end therefore carry this fake: it writes
# nothing (the real one writes the run's export directory, or uploads it when
# a store backend is configured) and answers with a path-shaped string, which
# the workflow discards. Exported on its own, and it must stay out of
# GIT_FAKES: lists that already carry the real activity (scenarios.py, the
# demo) would register the name twice, and Worker() refuses that.
@activity.defn(name="export_run_artifacts")
async def fake_export_run_artifacts(inp: RunExportInput) -> str:
    return f"fake-export://{inp.run_id}"


EXPORT_FAKES = [fake_export_run_artifacts]

GIT_FAKES = [
    fake_setup_integration_branch,
    fake_create_worktree,
    fake_run_coding_task,
    fake_get_task_diff,
    fake_run_test_suite,
    fake_run_lint,
    fake_merge_into_integration,
    fake_open_pull_request,
    fake_scoped_security_scan,
    fake_prepare_base_worktree,
    fake_measure_coverage,
    fake_run_integration_checks,
    fake_classify_repo,
    fake_check_brownfield_delta,
    fake_apply_session_retention,
    fake_build_trace_inventory,
    fake_read_dead_attempt_usage,
    fake_record_calibration_samples,
    price_usage,  # E-33: real activity — pure local table lookup, no network
    load_diff,  # FR-702: real activity — reads what fake_get_task_diff stored
    # A-terminal: real activity — in a capture environment the run's worktree
    # directory never exists, so it returns the deterministic missing=True
    # report and touches nothing (the same no-network shape as price_usage).
    cleanup_run_worktrees,
    *BOARD_FAKES,
]


def git_fakes_except(*names: str) -> list:
    """GIT_FAKES minus the named activities, for a test that registers its
    own version of one (a recorder, or a scripted failure).

    Registering both raises "More than one activity named ..." inside
    Worker(), which is *construction* — it happens before any workflow code
    runs, so the test fails on an error that names neither the test nor the
    behaviour under test. Three modules broke exactly this way and stayed
    broken, because `temporal` is an opt-in marker the default run skips.
    """
    return [f for f in GIT_FAKES if f.__temporal_activity_definition.name not in names]
