# Worker pools — operations

A worker process polls task queues; which queues is its **topology**. Since 027 T220 there is
one: eight queue classes (`docs/data-model/queues.md`), five worker processes to poll them, and a
boot with nothing named that runs every class in one process. The old queues stay served until
their last run closes (the **drain**).

`src/sdlc/pools.py` is the class authority: it maps every activity to exactly one queue class,
and every call site schedules on that class — when unsure, route to the sandbox class.

## Routing by class (027 T220)

- **Every call site schedules on its activity's class** with one helper,
  `**pools.on_class(opts, activity)`; `tests/test_pools_call_sites.py` walks the tree and refuses
  a site that does not.
- **New runs start on `kroker-orchestrator`.** A run started there routes every activity to its
  class. A run started on `ai-sdlc`, the old core queue, routes the same way — it is a run left
  from before the rename, served until it closes.
- **A run started on any other queue keeps its activities.** A demo's `kroker-demo-<id>` and a
  test's private queue drive their own worker with their own fakes; routing their work away
  killed the demo at its first harness activity (027 T117, measured).
- **The roles' own activities ride the run's queue.** pydantic-ai schedules
  `agent__<agent>__<kind>` from an activity config fixed on the host, so no call site can route
  them. The orchestrator's Worker therefore registers them for the classes its process polls
  (today all 19 roles are `kroker-llm`), and `kroker-llm` keeps its six tool-less calls. The
  orchestrator's queue holds no activity definition of its own.
- **`harness_queue` and `light_queue` are read by nothing.** The two fields stay on the eight
  input families as a wire contract (validated, omitted when `None`); no start path stamps them,
  and the walk refuses a reader.
- **`sdlc doctor` owns the poller check.** No start path resolves a queue or refuses a fleet: a
  missing poller is the `worker pools` row to report, not a start's to fail on.

## The variables

| Variable                | Values                                                            | Default                   |
| ----------------------- | ----------------------------------------------------------------- | ------------------------- |
| `KROKER_WORKER_PROCESS` | `all` \| `core` \| `repo-read` \| `sandbox` \| `eval` \| `hidden` | unset or blank = `all`    |
| `KROKER_WORKER_POOL`    | `all` \| `core` \| `harness` (round 024's names, kept)            | unset                     |
| `KROKER_HARNESS_QUEUE`  | a queue name; `default` means `ai-sdlc-harness`                   | unset = `ai-sdlc-harness` |
| `KROKER_HARNESS_CAP`    | integer ≥ 1                                                       | unset = SDK default       |
| `KROKER_LIGHT_QUEUE`    | blank or `default` only                                           | unset                     |

| Variable                | Read by                      | Meaning                                                                                                                                                                                                 |
| ----------------------- | ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `KROKER_WORKER_PROCESS` | `worker.main`, `sdlc doctor` | the process to boot                                                                                                                                                                                     |
| `KROKER_WORKER_POOL`    | the same                     | a name is the process it always was: `core` the core process, `harness` the sandbox process, `all` every class in one process; named beside `KROKER_WORKER_PROCESS` is refused (two names for one boot) |
| `KROKER_HARNESS_QUEUE`  | `worker.main`, `sdlc doctor` | the old harness queue this install routed to, kept served by the drain; never a queue to route to                                                                                                       |
| `KROKER_HARNESS_CAP`    | `worker.main`                | `max_concurrent_activities` of the Worker that runs sandbox-class work alone                                                                                                                            |
| `KROKER_LIGHT_QUEUE`    | `worker.main`, `sdlc doctor` | blank or `default` only: light activities go to `kroker-light`, the class                                                                                                                               |

Refusals exit non-zero before connecting to Temporal, naming the variable and the fix
(worker-boot G-2): a process or pool name that is none of the above; the two named together; a
`KROKER_LIGHT_QUEUE` other than blank or `default`; a `KROKER_HARNESS_QUEUE` naming a queue
another process polls or drains, `ai-sdlc` included (two pollers with different activities on one
queue hand tasks to a worker that cannot run them); a cap below 1 or not a number. The sandbox
tier's own refusal at boot (`process` under `prod`) is in [`sandbox.md`](sandbox.md).

## The worker processes

| `KROKER_WORKER_PROCESS` | Polls                                                                                                               | Keeps served (the drain)         | Cap                                                     | Janitor |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------- | -------------------------------- | ------------------------------------------------------- | ------- |
| `all`                   | every class: the orchestrator's queue, and a Worker per class with an activity                                      | `ai-sdlc`, the old harness queue | on the sandbox class's Worker and the old harness drain | yes     |
| `core`                  | `kroker-orchestrator` (the workflows, and the roles' own activities), `kroker-light`, `kroker-llm`, `kroker-memory` | `ai-sdlc`                        | —                                                       | —       |
| `repo-read`             | `kroker-repo-read`                                                                                                  | —                                | —                                                       | —       |
| `sandbox`               | `kroker-sandbox`                                                                                                    | the old harness queue            | `KROKER_HARNESS_CAP`                                    | yes     |
| `eval`                  | `kroker-eval`                                                                                                       | —                                | —                                                       | —       |
| `hidden`                | `kroker-hidden`                                                                                                     | —                                | —                                                       | —       |

A queue is not a process: one process may poll several queues, and `core` is the one-node shape
of a split install — splitting it into its four queues' own deployments is a scaling step, not a
design change. `all` is the one-node shape itself: what the dev stack's single `worker` runs, with
nothing named. `eval` and `hidden` are the Lab's system zone and run as separate processes;
nothing in the agent zone may schedule on their queues (see [Who may poll and
schedule](#who-may-poll-and-schedule-027-t216-fr-plt-012-fr-plt-034)). The dev overlay below hands
all five the same `.env`.

## Who may poll and schedule (027 T216; FR-PLT-012, FR-PLT-034)

The `prod` stack's Temporal is the pinned server built with an authorizer
([`deploy/temporal/authorizer/`](../../deploy/temporal/authorizer/policy.go)). The principal is
the client certificate's common name, and the default is deny: an unknown name gets nothing, the
health check aside. A refusal is `PermissionDenied`, and the server logs the name, call and queue.
The `dev` profile has no authorizer.

| Certificate                  | May                                                                                                                          |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `temporal`, `admin`          | everything; `admin` may not start work naming `kroker-eval` or `kroker-hidden`                                               |
| `worker-core`                | every workflow-service call in `TEMPORAL_NAMESPACE`, and listing the search attributes                                       |
| `temporal-namespace`         | describe, register and update that namespace; list search attributes                                                         |
| `temporal-setup`             | describe that namespace; list and add search attributes                                                                      |
| `worker-harness`             | poll activity tasks on `kroker-sandbox` and `KROKER_HARNESS_QUEUE`, answer them by task token, count runs (the drain)        |
| `worker-eval`, `worker-hidden` | the same for `kroker-eval` / `kroker-hidden` alone, without the count; no pair is issued for them until the Lab (BE-7)     |

So the sandbox zone can poll no workflow queue and can start, signal or schedule nothing. The
server refuses to start when `KROKER_HARNESS_QUEUE` names a system queue.

One limit: Temporal does not sign task tokens. The authorizer refuses the `...ById` calls and a
token without a run or a scheduled event, but a holder of the `worker-harness` certificate who
knows another run's id and event numbers could still answer that run's activity. No sandbox holds
the certificate or reaches the server.

## Fairness and priority (FR-PLT-032)

Every workflow start is stamped from one module, `src/sdlc/fairness.py`: the fairness key is the
project id, and system work (triage, tidy-up, assessment, maintenance, reflect, benchmark) runs at
priority 1, ahead of agent work at 3 — the server's own default, so an unstamped start behaves as
before. Neither value is part of any contract; the stamp rides the start call. The pinned server is
first in, first out until the three `matching.*` flags are on (`deploy/temporal/dynamicconfig.yaml`,
prod); with them on, ordering is per partition and approximate at low volume (ADR-9 amendment). The
docker rows of `tests/platform/test_fairness.py` measure it: two projects on one queue dispatch
interleaved, and the recorded order ships in the log.

- **Empty classes.** `kroker-repo-read`, `kroker-eval` and `kroker-hidden` hold no activity yet
  (BE-6's roles and BE-7's Lab bring them). The process boots and says so:

  ```
  worker on task queue 'kroker-eval' (process=eval): the class holds no activity yet, nothing to poll
  ```

  It builds no Worker for the class — the SDK refuses one with nothing registered — and holds it
  until the process ends; the same boot polls the moment the class has an activity, with nothing
  to reconfigure.

- **The cap** limits a Worker that runs sandbox-class work alone: the sandbox class's Worker, and
  the drain on an old harness queue. It is ignored, with a warning, in a process without the
  sandbox class, and it never reaches `ai-sdlc`'s drain, whose Worker hosts every class, the
  pipeline's own bookkeeping included. A draining `sandbox` process holds up to the cap on each of
  its two queues, for as long as the drain lasts — the same as running the old harness worker
  beside the new one.

## The drain (FR-PLT-031)

Renaming `ai-sdlc` drains, it does not cut over. Running workflows are bound to their queue, so a
process with an old queue to serve builds **today's worker on it**: the whole registration —
every workflow and every activity — on `ai-sdlc`, since a run started before the rename may
schedule anything unrouted there; the harness activities on the old harness queue.

- **Served from boot.** The drain workers start before the first count; the count only ends them.
- **The count.** Every minute (`pools.DRAIN_INTERVAL_S`) the process asks Temporal for the open
  runs started on its old queues: `ExecutionStatus = "Running" AND TaskQueue = "<queue>"`. No run
  is ever started on an activity queue, so the runs left on `ai-sdlc-harness` are the open runs
  started on `ai-sdlc`. When the last of them closes, both old queues lose their poller.
- **What that rests on.** "A run that can schedule on an old queue is a run started on `ai-sdlc`"
  holds by construction since 027 T220: new runs start on `kroker-orchestrator`; a run routes by
  class from `kroker-orchestrator` and `ai-sdlc` alone and from any other queue keeps its
  activities; call sites read no queue name a run carries, and the start paths stamp none. So no
  run started elsewhere can reach an old queue.
- **A late run is served again.** A schedule baked before 027 T220, or an old client, can start a
  run on `ai-sdlc` after the drain ended. The next count sees it and the drain worker is rebuilt
  (a Temporal `Worker` runs once); the run waits in the queue until then — at most one interval.
  Such a run routes by class like any other, so it costs a drain on `ai-sdlc` alone: its harness
  work goes to `kroker-sandbox`.
- **An unknown count changes nothing.** When Temporal does not answer, a serving drain stays and
  a stopped one stays stopped; the problem is logged once per distinct error. In doubt, the last
  answer stands.
- **A dead drain ends the process.** A drain worker that returns on its own is a lost poller
  nobody is counting on; the process ends with it, as it does when any worker dies, and its
  restart policy rebuilds everything. A worker that will not stop once its queue is empty is
  cancelled after 30 s, and that is logged as an error.

### The doctor's row

The `worker pools` row of `python -m sdlc.cli doctor` is the fleet's: it needs Temporal, and it
reads the workers' variables where they differ from the machine's — so run it where the workers
run, with their environment. It requires a fresh poller on every queue class that holds an
activity, then reports the drain:

```
PASS  classes: 'kroker-light' polled by 2 worker(s), 'kroker-llm' polled by 2 worker(s), 'kroker-sandbox' polled by 1 worker(s), 'kroker-memory' polled by 2 worker(s); drain: 'ai-sdlc' 3 run(s) left, polled by 2 worker(s); 'ai-sdlc-harness' 3 run(s) left, polled by 1 worker(s)
PASS  classes: 'kroker-light' polled by 2 worker(s), ...; drain complete: no run left on 'ai-sdlc' or 'ai-sdlc-harness'
FAIL  classes: 'kroker-light' polled by 2 worker(s), ...; 'kroker-sandbox' has no poller fresher than 90s — start one with KROKER_WORKER_PROCESS=sandbox|all; drain complete: no run left on 'ai-sdlc' or 'ai-sdlc-harness'
FAIL  classes: ...; drain: 'ai-sdlc-harness' has 3 run(s) left and no worker — start one with KROKER_WORKER_PROCESS=sandbox
FAIL  classes: cannot check the pollers of 'kroker-light' within 3s; drain: cannot count the runs left on 'ai-sdlc' (ai-sdlc: RPCError: ...)
FAIL  cannot reach temporal:7233 to check the workers
```

A class without a poller names the processes that poll it, with `all`. A run left with no poller
is the failure the drain exists to prevent, so it is a FAIL naming the process to start (`core`
serves `ai-sdlc`, `sandbox` the old harness queue). A count Temporal did not answer is a FAIL too,
never a zero, and a queue it did not describe is "cannot check", not "no worker". For up to one
drain interval after a late run starts, the row may rightly report that run as unpolled. The row
fails, naming the variable, on an environment the worker itself refuses.

## The compose overlay

```bash
docker compose -f docker-compose.yml -f docker-compose.pools.yml up
```

The overlay turns the `worker` service into the `core` process and adds, from the same image,
`worker-sandbox` (the sandbox class, the old harness queue's drain, `KROKER_HARNESS_CAP`, default
2, and the janitor) and `worker-repo-read`, `worker-eval` and `worker-hidden` on their classes.
`docker-compose.yml` itself is unchanged — without the overlay nothing changes: `worker` runs
every class in one process (`all`).

All five services read the same `.env`. A `KROKER_WORKER_POOL` or a `KROKER_LIGHT_QUEUE=off` left
there from before 027 T203 refuses every one of them at boot, naming the variable — see the order
below before bringing the overlay up on an install that used the pools.

The `prod` stack does not use the overlay and needs no change: its `worker-core` boots with
`KROKER_WORKER_POOL=core`, which is the core process since 027 T220, and its `worker-harness`
with `KROKER_WORKER_POOL=harness`, which is the sandbox process. The cleaner retirement of those
two names is a follow-up.

## Upgrading an install to routing by class (027 T220)

A worker from before T220 polls `ai-sdlc` and not `kroker-orchestrator`; one from after polls both
and routes every activity by class.

**Runs open at the upgrade need nothing done for them.** A run already under way when the new
workers arrive keeps its history, whose activities sit on the old queues: the drains finish
what is pending there, and every activity the run schedules afterwards goes to its class. A
changed queue is not a non-determinism on this SDK (024 T025's research, R7;
`tests/replay/test_pools_replay.py` forces every stored history onto one foreign queue and
replays it), and it was measured again at T220's review with a run mid-flight and the worker
replaced: the run completed under the new code.

The order, for any stack:

1. Take `KROKER_LIGHT_QUEUE` out of `.env`, and do not name `KROKER_WORKER_POOL` beside
   `KROKER_WORKER_PROCESS`: either is a refusal at boot, not a default. `KROKER_HARNESS_QUEUE`
   may stay: it names the old harness queue to drain.
2. Replace `worker-core` stop-then-start, never both at once. The pool's `core` worker registers a
   subset of what the process's `ai-sdlc` drain registers, and two pollers with different
   activities on one queue hand tasks to a worker that cannot run them.
3. Replace `worker-harness` the same way, or start the `sandbox` process beside it: both poll the
   old harness queue with the same activities, so either may take a task. Retire
   `worker-harness` once `sandbox` polls.
4. **Re-apply the schedules** (`python -m sdlc.cli schedules apply`): one baked before T220 still
   names `ai-sdlc`, and a run it starts is served by the drain rather than where new runs start.
5. Run `doctor` with the workers' environment: a poller on every class, runs left per old queue,
   and a FAIL for anything missing.

## Rolling a worker back past T220 (R1)

The two queue fields are stamped by no start path since T220, so every input family's payload is
the shape a pre-024 worker reads: it drops the unknown keys and runs. Two things do not roll back
so quietly:

- **Runs started since the upgrade do not complete on an older worker.** One from before 027
  T203 does not poll `kroker-orchestrator` at all; one from T203 polls it without the roles' own
  activities, so a run's agent calls wait for a poller that is not there. Either way nothing
  moves until a T220 worker is back.
- **The maintenance family is `extra="forbid"`**: a payload that carries a queue field — a
  maintenance loop enabled by an old client — fails validation on a pre-024 worker, loudly, and
  the workflow task retries without progressing.

**Remedy:** for a rollback, re-apply the schedules so they bake `ai-sdlc` for its duration, let
in-flight runs drain or terminate them, and bring a T220 worker back before expecting the runs
started on `kroker-orchestrator` to move.

## The cap is per process

`KROKER_HARNESS_CAP` sets `max_concurrent_activities` on **one sandbox worker process**. Two
sandbox replicas each get the full cap; the fleet total is cap × replicas. `core` is never capped
by it.

### Sizing (Q3)

Crew wall-clock semantics are unchanged from single-pool: a crew turn waits for a free harness
slot rather than failing. Two safe shapes:

- **cap ≥ concurrent crew runs** — every crew turn starts immediately;
- **or accept headroom in `wall_clock_s`** — the crew default is 5400 s
  (`crew/layouts/code.yaml`), chosen with slow-proxy latency in mind; a cap below the concurrency
  simply spends some of that headroom queueing.

The cap bounds every sandbox-class activity of a routed run, which is every run started on
`kroker-orchestrator`.

## The janitor

The worktree janitor (the A-terminal backstop sweep) runs in the `sandbox` process and in `all` —
never in `core`, which never mutates worktrees. Each sweep holds a non-blocking flock on
`<worktrees root>/.janitor.lock`, so two worker processes sharing a root never sweep concurrently;
a held lock skips that pass with an INFO log.

## Session resume — one host only (R9)

`worker-sandbox` shares one named volume (`harness-sessions`) across every sandbox replica on the
host, mounted at the two CLI store subpaths (`/root/.claude`,
`/root/.local/share/opencode/storage`) so the operator's `auth.json` read-only bind keeps
working. **Session resume is safe only when every replica mounts that same volume on one host.**
It is not safe across hosts: two hosts' replicas would hold divergent stores with no sync.
Worker-specific task queues (per replica) remain future work (AP-2.6).

Since 027 T209 a coding task's harness runs in the task's sandbox, whose HOME is the sandbox's
own: in a tier through an engine, session resume across attempts works only while the same
sandbox lives (a failed attempt leaves it for the next one; a success, a timeout or a cancellation
ends it). This volume is what the CLI reads in the `process` tier (the dev stack's) and what the
crew's turns read. [`sandbox.md`](sandbox.md), "Session resume".

## Notes for R025 (R12)

Not fixed in 024; the fleet round owns them:

- Postgres-backed Temporal, not `start-dev`'s SQLite, for five or more paid concurrent runs;
- staggering starts and provider RPM limits;
- one Hindsight instance shared by the fleet;
- fixed-port collisions in case test suites;
- the board SQLite WAL under fleet load.

The protocol that consumes these pools — pre-flight, freeze, announce, stop rules, scoring — is
[fleet-runs.md](fleet-runs.md).

## More than one sandbox host (027 T221)

No activity needs a particular sandbox host. What that asks of each host:

- **Its own base clone** of every repository a run uses, at the same path as the run's
  `repo_path`, on a volume of its own. A host that has never seen a run has only that path at
  setup, so it cannot clone from nothing. (A clone missing later is re-made from the `origin`
  recorded at setup.) A run started with a `repository` (CR-P3-05) needs no seeded clone: every
  host clones the URL under `/srv/repos/p7/`, so `/srv/repos` must be writable there, and takes
  the base branch forward from origin before the run starts.
- **Fetch and push rights** (push rights above all) to that `origin`, from the host's own git configuration or credential
  helper: the recorded URL carries no credential. Run branches (`sdlc/<run>/…`) and the marker
  `refs/sdlc/attempts/<run>` are pushed there; a run branch is never force-pushed.
- Under `prod` and `idp` a repository without an `origin` fails the run at setup (`NoOrigin`).

A second host on the prod stack (027 T217):

```
docker compose -f docker-compose.prod.yml -f docker-compose.hosts.yml --env-file .env.prod up -d
```

`worker-harness-2` is the first host with its own cap (`KROKER_HARNESS_CAP_2`, default 2; the
first host's is `KROKER_HARNESS_CAP`, default 2) and its own volumes. Seed its base clones as you
did the first one's. Stopping a host loses no run: what it was doing is retried on the other.

What does not travel: files a test run leaves in a worktree, such as `coverage.xml`. Coverage
measured on another host than the tests reads NOT_COLLECTED. Crew turns, assessment, triage and
deploy activities are not yet re-made this way.
