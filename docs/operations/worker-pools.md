# Worker pools — operations

A worker process polls task queues; which queues is its **topology**. There are two, and a boot
names one of them, never both:

- the **pool topology** of round 024: two capability pools on today's queues, `ai-sdlc` and
  `KROKER_HARNESS_QUEUE`. It is the default, and what the `prod` stack runs.
- the **process topology** of ADR-9's amendment (027 T203): five worker processes on the eight
  queue classes of `docs/data-model/queues.md`, which also keep the old queues served until
  their last run closes (the **drain**). `KROKER_WORKER_PROCESS` selects it.

`src/sdlc/pools.py` is the class authority — when unsure, route to the harness class. In the
process topology a class's activities are the ones `pools.py` tables to it, the roles' own
activities included. That holds for a run whose activities are routed by class, which is not on
yet (T220): see _Not on yet_ below.

## Pool topology (024): modes and variables

| Variable               | Values                                          | Default             |
| ---------------------- | ----------------------------------------------- | ------------------- |
| `KROKER_WORKER_POOL`   | `all` \| `core` \| `harness`                    | `all`               |
| `KROKER_HARNESS_QUEUE` | a queue name; `default` means `ai-sdlc-harness` | unset = single pool |
| `KROKER_HARNESS_CAP`   | integer ≥ 1                                     | unset = SDK default |

The boot behaviour of every combination — including every refusal
(`core`/`harness` without a queue; a cap without a queue; a cap < 1) — is the **truth table in
[the feature's data model](../../.specify/specs/024-two-worker-pools/data-model.md)**, which is
normative; it is not copied here. Refusals exit non-zero before connecting to Temporal, naming
the variable and the fix. The sandbox tier's own refusal at boot (`process` under `prod`) is in
[`sandbox.md`](sandbox.md).

With none of the three variables set, the worker is exactly the pre-024 single pool (same queue,
same registration, same startup line) with one addition: `check_test_drift` is newly registered
(round 024 fixed a latent defect where it was scheduled but never served).

## Process topology (027 T203): the five processes

| `KROKER_WORKER_PROCESS` | Polls                                                                                 | Keeps served (the drain) | Cap                  | Janitor |
| ----------------------- | ------------------------------------------------------------------------------------- | ------------------------ | -------------------- | ------- |
| `core`                  | `kroker-orchestrator` (workflows only), `kroker-light`, `kroker-llm`, `kroker-memory` | `ai-sdlc`                | —                    | —       |
| `repo-read`             | `kroker-repo-read`                                                                    | —                        | —                    | —       |
| `sandbox`               | `kroker-sandbox`                                                                      | the old harness queue    | `KROKER_HARNESS_CAP` | yes     |
| `eval`                  | `kroker-eval`                                                                         | —                        | —                    | —       |
| `hidden`                | `kroker-hidden`                                                                       | —                        | —                    | —       |

A queue is not a process: one process may poll several queues, and `core` is the one-node
shape — splitting it into its four queues' own deployments is a scaling step, not a design
change. `eval` and `hidden` are the Lab's system zone and run as separate processes; nothing in
the agent zone may schedule on their queues. Their own credentials, even on one node, are what
the `prod` stack's authorizer brings (T216): the dev overlay below hands all five the same `.env`.

- **Empty classes.** `kroker-repo-read`, `kroker-eval` and `kroker-hidden` hold no activity yet
  (BE-6's roles and BE-7's Lab bring them). The process boots and says so:

  ```
  worker on task queue 'kroker-eval' (process=eval): the class holds no activity yet, nothing to poll
  ```

  It builds no Worker for the class — the SDK refuses one with nothing registered — and holds it
  until the process ends; the same boot polls the moment the class has an activity, with nothing
  to reconfigure.

- **Refusals**, before connecting (worker-boot G-2): `KROKER_WORKER_POOL` beside
  `KROKER_WORKER_PROCESS` (two topologies named); a `KROKER_LIGHT_QUEUE` other than blank or
  `default` (a process polls `kroker-light`, the class); a `KROKER_HARNESS_QUEUE` naming a queue
  another process polls (two pollers with different activities on one queue hand tasks to a
  worker that cannot run them); a cap below 1 or not a number.
- **The cap** limits the `sandbox` process alone and is ignored, with a warning, elsewhere. It
  does not reach `core`'s drain worker on `ai-sdlc`: that Worker hosts every class, the
  pipeline's own bookkeeping included. A draining `sandbox` process holds up to the cap on each
  of its two queues, for as long as the drain lasts — the same as running the old harness worker
  beside the new one.

| Variable                | Read by                      | Meaning in the process topology                                            |
| ----------------------- | ---------------------------- | -------------------------------------------------------------------------- |
| `KROKER_WORKER_PROCESS` | `worker.main`, `sdlc doctor` | the process to boot; unset or blank = the pool topology                    |
| `KROKER_HARNESS_QUEUE`  | `worker.main`                | the old harness queue this install routed to, which `sandbox` keeps served |
| `KROKER_HARNESS_CAP`    | `worker.main`                | `max_concurrent_activities` of the `sandbox` process                       |
| `KROKER_LIGHT_QUEUE`    | `worker.main`                | blank or `default` only                                                    |

### Not on yet

Nothing routes by class: call sites still schedule by `cfg.harness_queue` and `cfg.light_queue`,
and new runs still start on `ai-sdlc` until routing is on by default (T220). Until then the
process topology only adds pollers, with one consequence an operator must know:

- **A run started today lands on `ai-sdlc`, and `core`'s drain worker serves it** — with every
  activity registered, so its sandbox-class activities (a coding CLI, repo code, tests) run in
  the `core` process. The dev stack's single pool always ran them in one process, so nothing is
  lost there; the `core` process warns at boot while this is so.
- **Under `prod` the `core` process refuses to boot** until routing is on. There the harness pool
  is kept apart precisely because it holds no database login (027 T113), and `core` holds the
  system one: sandbox-class work must not run with it. The other four processes boot.
- The drain worker is rebuilt at the next count when no run is open, so such a run may wait up to
  one interval (`pools.DRAIN_INTERVAL_S`) before it starts.

## The drain (FR-PLT-031)

Renaming `ai-sdlc` drains, it does not cut over. Running workflows are bound to their queue, so a
process with an old queue to serve builds **today's worker on it**: the whole registration —
every workflow and every activity — on `ai-sdlc`, since a run started before the rename may
schedule anything unrouted there; the 28 harness activities on the old harness queue.

- **Served from boot.** The drain workers start before the first count; the count only ends them.
- **The count.** Every minute (`pools.DRAIN_INTERVAL_S`) the process asks Temporal for the open
  runs started on its old queues: `ExecutionStatus = "Running" AND TaskQueue = "<queue>"`. No run
  is ever started on an activity queue, so the runs left on `ai-sdlc-harness` are the open runs
  started on `ai-sdlc` — the only runs that can still schedule on it. When the last of them
  closes, both old queues lose their poller.
- **What that rests on.** "A run that can schedule on an old queue is a run started on `ai-sdlc`"
  holds while new runs start there. Routing by class (T220) must keep it true — call sites stop
  honouring a run's `harness_queue` and `light_queue`, start paths stop stamping them with old
  names — or widen the count; otherwise a new run carrying an old name strands once the `ai-sdlc`
  count reaches zero.
- **A late run is served again.** A schedule that still names `ai-sdlc`, or an old client, can
  start a run there after the drain ended. The next count sees it and the drain worker is rebuilt
  (a Temporal `Worker` runs once); the run waits in the queue until then — at most one interval.
- **An unknown count changes nothing.** When Temporal does not answer, a serving drain stays and
  a stopped one stays stopped; the problem is logged once per distinct error. In doubt, the last
  answer stands.
- **A dead drain ends the process.** A drain worker that returns on its own is a lost poller
  nobody is counting on; the process ends with it, as it does when any worker dies, and its
  restart policy rebuilds everything. A worker that will not stop once its queue is empty is
  cancelled after 30 s, and that is logged as an error.

### The doctor's row

With `KROKER_WORKER_PROCESS` set in its environment, the `worker pools` row of
`python -m sdlc.cli doctor` reports runs left per old queue. Run it where the workers run, with
their environment:

```
PASS  process core; drain: 'ai-sdlc' 3 run(s) left, polled by 2 worker(s); 'ai-sdlc-harness' 3 run(s) left, polled by 1 worker(s)
PASS  process core; drain complete: no run left on 'ai-sdlc' or 'ai-sdlc-harness'
FAIL  process core; drain: 'ai-sdlc-harness' has 3 run(s) left and no worker — start one with KROKER_WORKER_PROCESS=sandbox
FAIL  process core; drain: cannot count the runs left on 'ai-sdlc' (ai-sdlc: RPCError: ...)
FAIL  process core; drain: cannot check the pollers of 'ai-sdlc' within 3s
```

A run left with no poller is the failure the drain exists to prevent, so it is a FAIL naming the
process to start (`core` serves `ai-sdlc`, `sandbox` the old harness queue). A count Temporal did
not answer is a FAIL too, never a zero, and a queue it did not describe is "cannot check", not
"no worker". For up to one drain interval after a late run starts, the row may rightly report
that run as unpolled.

Without `KROKER_WORKER_PROCESS` the row is the pool topology's: with routing off it reports
`single pool (ai-sdlc)`; with routing on it requires a fresh harness poller on the queue (the
same R6 signal the start paths fail-fast on) and names the remedy when there is none — start one
with `KROKER_WORKER_POOL=harness`. Since 027 T203 it also fails, naming the variable, on an
environment the worker itself refuses (a pool mode without its queue, a bad cap or queue name).

## The compose overlay

```bash
docker compose -f docker-compose.yml -f docker-compose.pools.yml up
```

The overlay turns the `worker` service into the `core` process and adds, from the same image,
`worker-sandbox` (the sandbox class, the old harness queue's drain, `KROKER_HARNESS_CAP`,
default 2, and the janitor) and `worker-repo-read`, `worker-eval` and `worker-hidden` on their
classes. `docker-compose.yml` itself is unchanged — without the overlay nothing changes: `worker`
is the single pool. The `prod` stack does not use the overlay: it runs the pool topology's
`worker-core` and `worker-harness` until routing is on by default.

All five services read the same `.env`. A `KROKER_WORKER_POOL` or a `KROKER_LIGHT_QUEUE=off` left
there from the pool topology refuses every one of them at boot, naming the variable — see the
order below before bringing the overlay up on an install that used the pools.

## Moving an install from the pools to the processes

On the `prod` stack this waits for routing to be on by default (T220): until then a `core`
process refuses under `prod`. The order, for any stack:

1. Take `KROKER_WORKER_POOL` and `KROKER_LIGHT_QUEUE` out of `.env`: beside a process they are
   refusals, not defaults.
2. Start the `sandbox` process beside the old `worker-harness`. Both poll the old harness queue
   with the same 28 activities, so either may take a task.
3. Replace `core` stop-then-start, never both at once. The pool's `core` worker registers a
   subset of what the process's `ai-sdlc` drain registers, and two pollers with different
   activities on one queue hand tasks to a worker that cannot run them.
4. Retire `worker-harness` once `sandbox` polls.
5. Run `doctor` with the workers' environment: runs left per old queue, and a FAIL for any run
   left with no poller.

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

The cap bounds work routed to `kroker-sandbox`: a run started while routing is not on by default
reaches it only from a client that sets `KROKER_HARNESS_QUEUE=kroker-sandbox`.

## The janitor

The worktree janitor (the A-terminal backstop sweep) runs in `all` and `harness` pool modes and
in the `sandbox` process — never in a core worker, which never mutates worktrees. Each sweep
holds a non-blocking flock on `<worktrees root>/.janitor.lock`, so two worker processes sharing a
root never sweep concurrently; a held lock skips that pass with an INFO log.

## Session resume — one host only (R9)

`worker-sandbox` shares one named volume (`harness-sessions`) across every sandbox replica on the
host, mounted at the two CLI store subpaths (`/root/.claude`,
`/root/.local/share/opencode/storage`) so the operator's `auth.json` read-only bind keeps
working. **Session resume is safe only when every replica mounts that same volume on one host.**
It is not safe across hosts: two hosts' replicas would hold divergent stores with no sync.
Worker-specific task queues (per replica) remain future work (AP-2.6).

## Rolling back a worker past 024 (R1)

Routing-off payloads carry no `harness_queue` key at all, so rolling back with routing off is
safe for every input family. Routing-on payloads differ:

- seven of the eight input families tolerate a pre-024 worker — it drops the unknown key and runs
  harness work on core (benign);
- the **maintenance family is `extra="forbid"`**: a pre-024 worker given a routing-on maintenance
  input — including one baked into a schedule — fails validation loudly and the workflow task
  retries without progressing.

**Remedy:** before rolling a worker back past 024, re-apply maintenance schedules with
`KROKER_HARNESS_QUEUE` unset, and let in-flight routing-on maintenance loops drain or terminate
them.

## Notes for R025 (R12)

Not fixed in 024; the fleet round owns them:

- Postgres-backed Temporal, not `start-dev`'s SQLite, for five or more paid concurrent runs;
- staggering starts and provider RPM limits;
- one Hindsight instance shared by the fleet;
- fixed-port collisions in case test suites;
- the board SQLite WAL under fleet load.

The protocol that consumes these pools — pre-flight, freeze, announce, stop rules, scoring — is
[fleet-runs.md](fleet-runs.md).
