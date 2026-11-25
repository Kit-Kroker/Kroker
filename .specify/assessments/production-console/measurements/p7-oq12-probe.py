"""P7-OQ-12 probe: Temporal task-queue priority and fairness keys.

Runs against a throwaway dev server (address in argv[1]). Builds a backlog with
no worker running, then starts one worker with a single activity slot and
records the order in which activities are dispatched.
Scenarios:
  fairness: project A starts 60 workflows (fairness_key=A), then B starts 12
            (fairness_key=B). Fair dispatch interleaves B with A instead of
            leaving B behind all of A.
  priority: 30 workflows at priority_key=5, then 10 at priority_key=1. The
            priority-1 activities should all run before the remaining 5s.
"""

import asyncio
import json
import sys
import time
import uuid
from datetime import timedelta

from temporalio import activity, workflow
from temporalio.client import Client
from temporalio.common import Priority
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

ORDER: list[str] = []


@activity.defn
async def work(tag: str) -> None:
    ORDER.append(tag)
    await asyncio.sleep(0.02)


@workflow.defn
class OneActivity:
    @workflow.run
    async def run(self, tag: str) -> None:
        await workflow.execute_activity(work, tag, start_to_close_timeout=timedelta(seconds=30))


async def scenario(client, name, batches):
    tq = f"oq12-{name}-{uuid.uuid4().hex[:6]}"
    ORDER.clear()
    # workflow tasks are dispatched by a worker with plenty of slots; activities by one slot
    for tag, n, prio in batches:
        for i in range(n):
            await client.start_workflow(
                OneActivity.run, tag, id=f"{tq}-{tag}-{i}", task_queue=tq, priority=prio
            )
    total = sum(n for _, n, _ in batches)
    # 1. workflows only: every workflow schedules its activity -> pure activity backlog
    async with Worker(
        client,
        task_queue=tq,
        workflows=[OneActivity],
        workflow_runner=UnsandboxedWorkflowRunner(),
        max_concurrent_workflow_tasks=50,
    ):
        await asyncio.sleep(5)
    # 2. activities only, one slot: record dispatch order of the backlog
    async with Worker(client, task_queue=tq, activities=[work], max_concurrent_activities=1):
        t0 = time.time()
        while len(ORDER) < total and time.time() - t0 < 120:
            await asyncio.sleep(0.1)
    # 3. let workflows finish
    async with Worker(
        client, task_queue=tq, workflows=[OneActivity], workflow_runner=UnsandboxedWorkflowRunner()
    ):
        await asyncio.sleep(2)
    return list(ORDER)


def describe(order, first_tag, second_tag):
    pos = [i for i, t in enumerate(order) if t == second_tag]
    return {
        "n": len(order),
        f"{second_tag}_positions_first5": pos[:5],
        f"{second_tag}_last_position": pos[-1] if pos else None,
        f"{second_tag}_in_first_24": sum(1 for t in order[:24] if t == second_tag),
    }


async def main():
    client = await Client.connect(sys.argv[1])
    label = sys.argv[2]
    fair = await scenario(
        client,
        "fair",
        [
            ("A", 60, Priority(fairness_key="A")),
            ("B", 12, Priority(fairness_key="B")),
        ],
    )
    prio = await scenario(
        client,
        "prio",
        [
            ("low", 30, Priority(priority_key=5)),
            ("high", 10, Priority(priority_key=1)),
        ],
    )
    out = {
        "server": label,
        "fairness": describe(fair, "A", "B"),
        "fairness_order": "".join(t[0] for t in fair),
        "priority": describe(prio, "low", "high"),
        "priority_order": "".join(t[0] for t in prio),
    }
    print(json.dumps(out, indent=1))


asyncio.run(main())
