# Sandboxes: the tiers, and what a sandbox is

A code task's work runs in a sandbox of one of the five tiers of FR-PLT-022 (ADR-29, concept §14.5).
This page is about the tiers that exist in the tree: which one a worker uses, how the `container` tier
is delivered on a host, what every sandbox of it is made to be and what it may reach, what the
`script` tier hands a script and what it holds, the two strong tiers that are the `container` tier
under another runtime, a code task's sandbox and what it asks for, and what is not built yet.

## What is built

| Piece                                                                                   | Where                           | Since    |
| --------------------------------------------------------------------------------------- | ------------------------------- | -------- |
| The one `SandboxRuntime` protocol, the spec, the sandbox, the errors                    | `src/sdlc/sandbox/runtime.py`   | 027 T205 |
| The `container` tier: gVisor, else rootless with a syscall filter, else a named refusal | `src/sdlc/sandbox/container.py` | 027 T205 |
| The `process` tier, for development and tests only                                      | `src/sdlc/sandbox/process.py`   | 027 T205 |
| The `script` tier: agent-written Python in Monty                                        | `src/sdlc/sandbox/script.py`    | 027 T206 |
| The `container-nested` tier: the container tier under Sysbox where the engine offers it | `src/sdlc/sandbox/nested.py`    | 027 T207 |
| The `microvm` tier: the container tier under Kata, where the host offers it             | `src/sdlc/sandbox/microvm.py`   | 027 T207 |
| Which tier a worker may use, and the refusals at boot                                   | `src/sdlc/sandbox/policy.py`    | 027 T205 |
| The syscall filter of the fallback                                                      | `deploy/sandbox/seccomp.json`   | 027 T205 |
| The image a sandbox is made from                                                        | `Dockerfile`, target `sandbox`  | 027 T205 |
| The engine's errors, the layout inside a sandbox, and the calls that answer or stream | `src/sdlc/sandbox/engine.py` | 027 T209 |
| A code task's sandbox: its id, create, attach, stop, and a tree in and out | `src/sdlc/sandbox/{activities,task,tree}.py` | 027 T209 |

An activity asks for a tier and a runtime decides how: `ensure` makes a sandbox if it is absent,
`exec` runs a command in it, `stop` ends it. Before `ensure` attaches to a running container of the
sandbox's name it compares the engine's whole record of that container with the engine's record of a
container made by the same words: one it makes now under another name, never starts and removes
again. Anything else (a plain container of that name, a sandbox made with other words, one without
`no-new-privileges` or with swap, with a mount or a secret added, one made before the engine offered
gVisor) is removed and made again; it is never trusted and never reported as the tier. The sandbox a
task gets back says which tier it is in and how the tier was delivered to it, read from the sandbox's
own record.

The `process` tier is the worker's own process under the worker's user. A task's command runs in a
private workspace with exactly the environment its spec names over a fixed path; a timeout kills the
process group the command started (a process that leaves the group by its own `setsid` outlives it,
until the worker ends); the tier enforces none of the limits and refuses to run as root.

The `script` tier is the other way round: it is for Python that an agent wrote, and it holds a
script to what its spec hands in. A script can read no file, reach no network and start no
process; it ends as `python -c` would end it, inside bounds on time, memory and output. The
section below says which.

The two strong tiers are the `container` tier under another runtime. `container-nested` asks the
engine for Sysbox, for work that starts containers of its own; `microvm` asks it for Kata, a
microVM of its own for each sandbox. Each is taken only where the host offers that runtime, and a
host that does not is a named refusal, never the `container` tier quietly in its place. The
section below says what each changes.

## Which tier a worker uses

One variable names it, `KROKER_SANDBOX_TIER`; unset or blank is `container`, the Community default.
It is the tier of a worker's code tasks: the `script` tier is asked for by name instead. A worker
reads it once, at boot, beside the store checks, and refuses before anything connects when:

- the value is not one of the five names (`script`, `container`, `container-nested`, `microvm`,
  `process`);
- the value is `script`. The tier is built, but it is asked for by name (the `sandbox.run` tool, the
  builder's dry run) and is no tier for a code task, whose harness CLI needs an OS tier. Name
  `container`, `container-nested` or `microvm`;
- the value is `process` under the `prod` profile. There every connected repository is hostile input,
  and its code runs only in a sandbox tier (NFR-P7-08). Unset the variable for `container`, or name
  another tier.

Each refusal names the variable, the value it met, and what to do instead.

Every tier of the contract is built since 027 T207, so boot refuses no tier as unbuilt. Whether the
host can deliver `container-nested` or `microvm` is the tier's own to say, at the first sandbox it
is asked for: a named refusal (`SandboxUnavailable`) that names the install, never a quieter tier.
`container-nested` runs a task's commands as root inside the sandbox; the section on the strong
tiers says why.
`kroker doctor` says beforehand, in its row "sandbox runtimes": it reads what the engine offers
without starting a sandbox, passes when the configured tier can be delivered here, warns when Kata
rests on a shim the engine's list does not show, fails when the tier cannot be delivered here,
fails where no engine answers a tier that needs one, and fails on a configuration the boot would
refuse (`script`, or `process` under `prod`), since it reads the tier as a worker does. Only the
`process` tier skips it, on a host without an engine.

## A sandbox per code task (027 T209)

Every coding task of a run runs in a sandbox of its own, addressed by a deterministic id
(`sandbox_id_for` in `src/sdlc/sandbox/runtime.py`): the run's workflow id and the task's id, each
folded to what an engine takes in a name and kept to 48 characters, then eight hex digits of their
hash. A retry and a restart of the run under the same id address one sandbox, and two tasks never
share one. The container is `kroker-sandbox-<id>`.

The harness activity (`run_coding_task`) owns the sandbox's life for one attempt at a time, under a
per-sandbox lock (a file lock; `SDLC_SANDBOX_LOCKS` says where, under the temp directory by
default). The lock arbitrates among the workers that share that directory: worker containers of one
host each hold their own `/tmp`, so they do not arbitrate each other — a prod install that runs more
than one worker container against an engine must mount the lock directory shared (the wiring card
says so):

1. It ensures the sandbox: `sandbox_create` on a first attempt, `sandbox_attach` on a later one.
   Both are one ensure, which makes the sandbox if it is absent, attaches to it if it is the one
   the spec asks for, and makes it again if it is not. The sandbox activities are registered on the
   sandbox class and called in-process; no workflow schedules them.
2. In a tier through an engine the task's tree goes in: the worker's worktree as a tar, unpacked
   by the sandbox's own user (a tree copied in root-owned would be one that user could not write),
   then made a git repository with one commit inside, so the CLIs' git context and the hook's rules
   behave. The workspace is cleared first: an attached sandbox carries nothing of the attempt
   before.
3. The harness CLI runs inside, and the containment hook with it: on the image's own interpreter,
   over the settings, grants and policy files staged into the sandbox's HOME. The command is
   bounded by the attempt's timeout inside.
4. What the CLI left inside comes back out over the worker's worktree: every file the sandbox has,
   and none it has not. The worktree's own `.git` stays, and the checkpoint commit is made there
   as before.
5. When the attempt succeeded, the sandbox ends. A failed attempt leaves it for the next one, which
   attaches to it; the run's cleanup and the janitor end the rest.

The worker's worktree stays what everything else reads: git, lint, the diff, merge and the crew.
The `process` tier runs the CLI in the worktree itself and copies nothing. A run that times out or
is cancelled ends its sandbox at once; nothing of that attempt comes back, and the next attempt
makes the sandbox again from the worktree.

**What a code task may ask for.** Today: the worker's tier and the default limits. The `script`
tier is refused by name. A tier through an engine is refused by name while `KROKER_SANDBOX_IMAGE`
is unset: it names the image a sandbox is made from, the Dockerfile's `sandbox` target. The
`process` tier needs no image.

**Session resume (FR-802).** A harness CLI keeps its session in its HOME. In the `process` tier
that is the worker's, and an attempt resumes the session of the one before it as it always did. In
a tier through an engine the HOME is the sandbox's own and lives as long as the container. A
sandbox made anew for a later attempt gets the session files of the last checkpoint back (see
"Checkpoints and session snapshots"); an attempt that was cancelled or timed out made no
checkpoint, so it resumes from the one before it, if there is one.

**One network, still.** A sandbox per task changes nothing here yet: every sandbox sits on the one
network (see Egress below). A network per sandbox needs an address pool in the engine's
`daemon.json` and the proxy attached to each; the card from 027 T208 keeps both options, and until
it is ruled the side stays open and this page says so.

**Not wired in `prod`.** No worker of the prod stack reaches an engine yet, nothing builds the
`sandbox` image there, and `KROKER_SANDBOX_IMAGE` is unset. A coding task under `prod` is refused
by name at its sandbox until the owner's card lands (the engine's reach, the image's build, the
install scripts), sequenced with 027 T217. The dev stack names the `process` tier.

## Checkpoints and session snapshots (027 T210)

After an attempt's checkpoint commit, and after a crew round's, the worker makes a checkpoint
(`sandbox_checkpoint`, called in-process; `src/sdlc/sandbox/checkpoint.py`):

- **The branch.** HEAD is force-pushed to `origin` as `sdlc-checkpoint/<run>/<task>`. The worker
  pushes from its own worktree, with its own git credentials; the sandbox gets none.
- **The snapshot.** One gzip tar per task in the `sessions` bucket, overwritten at each checkpoint:
  a manifest, the transcript compacted, and, in a tier through an engine, the files the harness CLI
  keeps of its session under HOME (`.claude/projects`, `.local/share/opencode/storage`,
  `.cursor/chats`). Credential files and files that are not text are left out, what is kept is
  scrubbed, and at most 50 MB of them are kept.

**A failed checkpoint push fails the run** (FR-PLT-021): three tries, then `CheckpointPushFailed`.

**A repository without an `origin`** depends on the profile (`KROKER_PROFILE`):

| Profile      | What happens                                                                            |
| ------------ | --------------------------------------------------------------------------------------- |
| `dev`        | A warning; the snapshot is stored, no branch is pushed, and the record says why         |
| `prod`, `idp` | The run fails with `CheckpointNoOrigin`: a lost host's work could not be made again    |

So a tidy-up of a repository without an `origin`, whose fix runs skip the pull request
(`pr_without_github`, FR-PLT-028), completes under `dev` only.

**The way back** (`sandbox_restore`). Where the worktree path is gone, the checkpoint branch is
cloned there; where the sandbox was made anew for a later attempt, the session files go back into
its HOME. A crew round's checkpoint carries no harness session.

## Restarting a run under the same id (027 T211)

A restart supersedes the earlier attempt (FR-PLT-026). Before the integration branch is cut,
`cleanup_stale_branches` (called in-process by `setup_integration_branch`; a retry of the same
execution does nothing) moves the attempt's branches out of the way:

- local `sdlc/<run>/*`: the tip is kept as `refs/sdlc-archive/<run>/<sha>/<name>` and the branch and
  its worktree are removed. Uncommitted work is committed first, so it is kept too.
- `origin`'s `sdlc/<run>/*` and `sdlc-checkpoint/<run>/*`: fetched under
  `refs/sdlc-archive/<run>/origin/`, then deleted. **An open pull request from such a branch is
  closed.** The warning in the worker's log names each branch and its old SHA.

To bring work back: `git branch <name> <archive ref>`. A stale branch that is checked out outside
the worktrees root stops the restart (`StaleBranchCheckedOut`): switch that checkout, then restart.

## What of the secrets a sandbox gets (027 T215)

`task_environment` (`src/sdlc/sandbox/environment.py`) builds it from the project's agent-access
matrix (FR-CON-006): for each tool granted to the task's role at `read`, `write`, `test` or
`comment`, the secret `project/<id>/<tool>`, else `company/<tool>` where it is bound to the project.
The result holds those variables and no other; a lookup that fails fails the task.

**Not wired yet.** A code task carries no project id, so `run_coding_task` does not call it, and the
provider credential a harness needs still comes from the worker's `ANTHROPIC_*` variables.

Apart from that, a process the worker spawns sees only `BASE_ENV` (`src/sdlc/process.py`): no
credential of the worker's and no SSH agent socket, unless a caller passes an environment of its own.

## How the `container` tier is delivered

The engine is whatever CLI answers to the engine's name, Docker's by default; Podman takes the same
words. The tier asks the engine what it offers and takes the first of these that holds:

| The host                          | The delivery                                  | What every sandbox asks for            |
| --------------------------------- | --------------------------------------------- | -------------------------------------- |
| a runtime named `runsc`           | gVisor: a user-space kernel, no KVM           | `--runtime runsc`                      |
| no `runsc`, and a rootless engine | rootless with the syscall filter              | `--security-opt seccomp=<the profile>` |
| neither                           | a refusal; a plain container is not this tier | nothing is created                     |

The refusal names both ways out. To take gVisor, install it and register it with the engine, so that
`docker run --runtime runsc hello-world` works. To take the fallback, run the engine rootless
(rootless Docker or Podman). Outside `prod`, `KROKER_SANDBOX_TIER=process` takes the development tier.

ADR-29 names the gVisor delivery "rootless with gVisor". Where the engine is not rootless (the usual
rootful Docker) the sandbox is still gVisor, and says so: its `isolation` reads
`gVisor (runsc) on a rootful engine`. Podman's `info` has another shape than Docker's; the tier reads
both, and was not exercised on Podman.

A host that offers neither is not a failure of the tier: it is a host that cannot have it, and the
worker says so at the first sandbox it is asked for.

## What a sandbox of the tier is

Every sandbox is one named container, `kroker-sandbox-<id>`, labelled `kroker.sandbox=<id>`, and:

| Property                                                    | How                                                                                              |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| read-only root filesystem                                   | `--read-only`                                                                                    |
| no capabilities, none to gain                               | `--cap-drop ALL`, `--security-opt no-new-privileges`                                             |
| one unprivileged user                                       | `--user 65532:65532`                                                                             |
| egress only through the allowlist proxy (027 T208), or none | `--network kroker-sandbox` and the proxy's variables; `--network none` for an evaluation sandbox |
| bounded on CPU                                              | `--cpus <n>`                                                                                     |
| bounded on memory, with no swap beyond it                   | `--memory <n>m --memory-swap <n>m`                                                               |
| bounded on processes                                        | `--pids-limit <n>`                                                                               |
| bounded on disk                                             | one sized tmpfs at `/tmp`: `--tmpfs /tmp:rw,nosuid,nodev,exec,size=<n>m,mode=1777`                 |

`/tmp` is the one writable place: home (`/tmp/home`), the workspace (`/tmp/workspace`) and
everything a tool writes under `TMPDIR` live inside it, under the one limit. A sandbox that is not
running holds nothing, since its writable place was memory, and keeps only its configuration:
`ensure` makes it again with today's flags, and never merely restarts it.

The task's environment is handed to each command through a private file (`--env-file`), for the length
of that command alone: it is never written into the container's configuration and never placed on a
command line. With a timeout, `timeout` bounds the command inside the sandbox, so the command ends
with the sandbox's own processes, not only with the client that asked. A command's output is kept up
to 8 MiB a stream and the rest is counted (`ExecResult.truncated`): a sandbox can produce output
faster than a worker can hold it. A sandbox that ends while a command runs is an error naming the
sandbox and the cause, never the command's own exit code. Under gVisor exceeding memory ends the
sandbox; under Kata and `runc` it ends the command (exit 137) and the sandbox runs on.

### Limits

| Limit       | Default | Notes                              |
| ----------- | ------- | ---------------------------------- |
| `cpus`      | 2.0     |                                    |
| `memory_mb` | 4096    |                                    |
| `pids`      | 1024    | counts threads; see below          |
| `disk_mb`   | 2048    | the size of the one writable mount |

A task's spec narrows them; a value that is not a positive number is refused.

`pids` counts threads, and under gVisor the sandbox's own threads count too. Measured 2026-12-23
(gVisor release-20261222): a limit of 16 ends the sandbox before its container starts, and a limit of
128 leaves the task 48 processes. Every tier through an engine takes 128 at least and refuses less,
saying so: a floor by one measurement, since under Kata a limit of 16 starts (the guest reads 152
whatever the limit), and there it is a convention.

The four are not independent. `/tmp` is memory: the files a task writes there and its heap share
`memory_mb`, and a disk limit at or above the memory limit is refused, since it cannot be reached
without the sandbox being killed for memory first. In `container-nested` the second writable mount
(`/run`, 16 MiB) is counted with `/tmp`. Exceeding memory ends the whole sandbox (the
engine kills it; 027 T205 measured it three times of three), and the next command is told so by
**`exec` on the workspace.** The tmpfs says `exec` on purpose (027 T209, ruled 2026-12-26): gVisor
mounts a tmpfs `noexec` unless the words say otherwise, and a coding task runs what it builds — its
scripts, a venv, a test binary. Measured: `./x.sh`, its mode 755 intact, was "Permission denied"
without the word and runs with it; `sh x.sh` ran either way, so the word stood only in the way of a
direct `./`. What it gives up is a second line against dropping a binary and running it. The first
lines stay: gVisor, or rootless with the syscall filter; a read-only root; no capabilities; the
egress allowlist. Not measured: the rootless+seccomp fallback (no host of this project ran a rootless
engine when T209 landed); the engine's own default for a tmpfs allows exec there, so the word is
expected to change nothing on that path.

name. Exceeding pids is the task's own fork failing. What no row shows is that the CPU, memory and
pids bounds refuse: the rows check that the engine recorded them, and only the disk bound is
observed from the inside.

### The fallback's syscall filter

`deploy/sandbox/seccomp.json` is Docker's own default profile with four syscalls taken out and
nothing added: `perf_event_open`, `ptrace`, `process_vm_readv`, `process_vm_writev`. A filter handed to
the engine replaces the built-in one, so a weaker file would weaken every sandbox; the file is made
only by subtraction, by `scripts/contracts/make_seccomp_profile.py`, from a pinned revision of
`moby/profiles`. Its provenance is in [`deploy/sandbox/README.md`](../../deploy/sandbox/README.md).

### The image

The Dockerfile's `sandbox` target is what a sandbox is made from: the base stage's Python, git, node
and the pinned harness CLIs, and one unprivileged user (uid 65532). It carries no working directory of
its own: the engine would make one as root inside the writable mount, and the sandbox user could not
write to it. The keeper the runtime starts makes home and the workspace as that user. The hook module is in it already, from the base stage's `sdlc` wheel: inside a sandbox it runs on
the image's own interpreter, `/app/.venv/bin/python` (027 T209).

The `container-nested` tier needs an image with a container engine in it; the `sandbox` target has
none, since it is the `container` tier's. The tier does not check: in an image without one, the
task's first `docker` command fails in the shell's own words.

The worker image (the `runtime` target) copies the syscall filter to
`/app/deploy/sandbox/seccomp.json` and names it by `SDLC_SECCOMP_PROFILE`. The package is installed
under `/app/.venv` there, so the runtime does not look for the file beside itself: with the variable
unset it takes the checkout's copy. The engine row of the worker image builds the `runtime` target
and checks that the variable names a file that is there.

## Egress: what a sandbox may reach

Every OS-level tier's sandbox sits on one engine network, the compose's `kroker-sandbox`
(`kroker-prod_kroker-sandbox` on the engine, which names a network after the compose project),
and it is marked internal: it has no route to anywhere, and the engine's own DNS does not answer for the outside on
it (measured: a direct connection is `Network is unreachable` at once, and a name does not
resolve). The only other member of that network is the egress proxy, the compose service
`sandbox-egress`: Squid, built from this tree, with the configuration and the allowlist under
`deploy/sandbox/egress/`, on that network and on `kroker-egress`, the door to the internet, and on
no network of the system zone. A sandbox reaches a destination only by asking the proxy, and only
when its name is on the allowlist, over TLS to 443. Every decision is on the proxy's access log.
An evaluation sandbox has no network at all (`SandboxSpec(egress=False)`, FR-PLT-024).

**Why the image is built here.** A `CONNECT` tunnel is let by the name that was asked for and is
then opaque: through a listed name that sits behind a shared edge (`api.openai.com` is
Cloudflare's) a sandbox otherwise reaches any host of that edge, on no list (measured). So the
proxy reads the server name of the sandbox's first TLS message and holds it to the same list, and
only Squid's build with OpenSSL can do that. The image is `deploy/sandbox/egress/Dockerfile`
(Ubuntu 24.04 by digest, Squid by the version of its package); `install.sh` and `upgrade.sh` build
it, and no registry has it yet.

**What the proxy answers.** Every `CONNECT` is answered `200`: the proxy cannot refuse a tunnel
until it has read that first TLS message, and one refused earlier would kill Squid (measured;
`deploy/sandbox/egress/README.md`). So the sandbox sees `200`, and then the tunnel lives or ends
at that message. The status line proves nothing; the log says which (AS-PLT-07: an attempt that
is not allowed fails and is logged). A tunnel is made only when each of these says yes, and to no
host it refuses does the proxy connect (measured):

| Asked for by a sandbox                                                        | What happens                                                                 |
| ----------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| a listed name, over TLS to 443, the first TLS message naming that same name   | the tunnel is made; nothing is cached                                        |
| a name that is not on the list                                                | `200`, then the tunnel ends: `NONE_NONE/200` with `bump=[terminate]` on the log |
| a listed name, the first TLS message naming another host of its edge          | `200`, then the tunnel ends: the same line, with `sni=[` that name `]`        |
| an address, whatever its reverse name is                                      | `200`, then the tunnel ends, and a line on the log                           |
| a listed name on another port than 443                                        | `200`, then the tunnel ends, and a line on the log                           |
| plain HTTP of any kind, to any port                                           | `403` there and then, and a `TCP_DENIED/403` line on the log                 |
| a `CONNECT`, then bytes that are not TLS                                     | `200`, then the proxy closes it: `bump=[peek]` on the log                    |
| a `CONNECT`, and then silence                                                | `200`, and the connection is held until the sandbox closes it              |
| anything, without the proxy                                                   | no route: `Network is unreachable`                                           |

**Two things the proxy cannot hold.** The first: a first TLS message that names no server is
let to the host that was asked for, and to nothing else. The name of the `CONNECT` stands in for
the missing one (measured). Such a tunnel reaches a listed name on 443, and no other host, port or
name; a client that sends no server name gives up nothing more than that.

The second: inside a tunnel that carries a listed server name, the `Host` header of the request
picks another tenant of the same edge, because a spliced tunnel is not read. Two of the shipped
names' edges answer another tenant's `Host`. Fastly's: through the allowance for `pypi.org` (and
`files.pythonhosted.org`) a sandbox reaches any Fastly-fronted site (measured by the review's
round 2: `200` for `Host: www.fastly.com` and `docs.fastly.com`). GitHub's: `raw.githubusercontent.com`
and `objects.githubusercontent.com` are on the front door that serves GitHub Pages, and through
them a sandbox reaches every `*.github.io` site (measured by the review's round 3: `200` for
`octocat.github.io`). Cloudflare's edge refuses it (`403`) for the model APIs and the npm
registry. The shipped list names the GitHub hosts one by one instead of a dot-form: that took the
Pages hostnames (`pages.github.com`, `raw.github.com`) off it, and `gist.github.com` and
`uploads.github.com` with them, and does not close this residual, for raw files and release
assets come from that front door too. Both halves are the owner's to rule on alike, and the owner
took them as a documented residual on 2026-12-24, overridable: a package mirror of this project's
own in front of PyPI, a qualification of AS-PLT-07 to the server name, or doing without those two
GitHub hosts (card filed).

**What no time limit ends.** A `CONNECT` that is answered `200` and then says nothing is held
until the sandbox closes it: no limit of the proxy's configuration ends one (measured), and the
4,096-connection ceiling does not count it, for the ceiling is looked at when a TLS message
comes. A sandbox can take the proxy's descriptors that way (measured by the review of round 2:
20,371 accepted in 24 seconds); a limit per task, or on a sandbox's own descriptors, is what
bounds it (card filed). A tunnel on which nothing passes for 30 minutes is closed
(`read_timeout`: measured).

The allowlist is the deployment's (`deploy/sandbox/egress/allowlist.txt`): the model API, the git
host and the package mirror, one destination name a line. A sandbox is given the proxy in its own
environment, both spellings: `HTTPS_PROXY`, `HTTP_PROXY` and `NO_PROXY`, pointing at the proxy's
fixed address, `http://10.208.0.2:3128` by default. The address is fixed because a sandbox resolves
no name: measured under gVisor and Kata, the engine's embedded DNS answers for no container name. A
tool that ignores the proxy variables reaches nothing; there is no other way out, and the task's
own environment can open none: without the proxy there is no route.

A deployment says its sandboxes have no network at all with `KROKER_SANDBOX_EGRESS=none`; then
every sandbox is made with `--network none`, as an evaluation sandbox always is. Where the engine
has not the network a worker was told of (`KROKER_SANDBOX_EGRESS_NETWORK`; the engine names a
network after the compose project, `<project>_kroker-sandbox`), the tier refuses by name before
anything is made, naming the network the stack did make if there is one, and saying to start the
proxy otherwise (`docker compose --env-file .env.prod -f docker-compose.prod.yml up -d
sandbox-egress`); the doctor's row "sandbox runtimes" says the same
beforehand, asking the engine the same three things of the network. A runtime made directly
(`ContainerRuntime()`) asks for no network; only `policy.runtime_for()` reads the three variables,
so the rows of `tests/sandbox` that are not about egress need no proxy.

**Reading a refusal.** Every line of the access log names the time, the sandbox's address on the
network, what it asked for, and `sni=[…] bump=[…]`: the server name it sent and what the proxy did.
`policy.decisions()` and `policy.refusals()` read them, with or without the prefix `docker compose
logs` puts on them. A line names a sandbox by an address the engine hands out again: reading a
refusal per task is 027 T216's: a line names an address, and a sandbox's id is not on it.

**One sandbox can reach another.** Every sandbox shares the one network, and on a bridge network
a container reaches the others (measured: a second sandbox connected to a first one's port). The
bridge's own switch for that, `enable_icc=false`, cuts the proxy off with them (measured: the
proxy timed out). So the egress is closed and the side is open: one task's sandbox is a host
another task's sandbox can reach, and AS-PLT-07 would have that fail and be logged. The rules are
one runtime's (`Egress(network=…, proxy=…)`), so a sandbox can be given a network of its own with
the proxy on it; ruled for 027 T209: the one network stays (a network per sandbox needs an address
pool in the engine's `daemon.json` and multiplies the proxy's attachments), the card keeps both
options, and "A sandbox per code task" above states the posture.

**Not measured:** the Sysbox tier's inner containers (no host of this project had Sysbox). They
leave through the outer sandbox's network, but an inner container is given no proxy variables of
its own. And one rule is written against a measurement of the hole it closes: a destination given
as an address was let through by its reverse name, so addresses are refused by the shape of the
request, whatever the name resolves to.

## The strong tiers: `container-nested` (Sysbox) and `microvm` (Kata)

Both are `ContainerRuntime` under another runtime (`src/sdlc/sandbox/nested.py`,
`src/sdlc/sandbox/microvm.py`): the limits, the attach rule and the life of a command are the
`container` tier's, and each changes what it asks the engine for and how it decides that the host
has it.

| Tier               | Asks the engine for                                                                  | Root inside                                 |
| ------------------ | ------------------------------------------------------------------------------------ | ------------------------------------------- |
| `container`        | `--runtime runsc`, or the fallback's `seccomp=`                                      | no: `--user 65532:65532`, `--cap-drop ALL`  |
| `container-nested` | `--runtime sysbox-runc`                                                              | yes: `--user 0:0`, no `--cap-drop`          |
| `microvm`          | `--runtime kata-runtime`, a listed `kata-<hypervisor>`, else `io.containerd.kata.v2` | no: the container tier's words, all of them |

**`microvm` sends every word of the gVisor delivery, and only the runtime differs.** Measured on
Kata Containers 4.4.0 under Docker 29: inside the microVM the root is read-only, the capabilities
are none, the user is the sandbox's, the network is unreachable, the scratch mount has its size,
and the kernel is the guest's, not the host's. A host says it has Kata in one of two ways, and the
engine's list shows only the first: a listed runtime named `kata-runtime` or `kata-<hypervisor>`
(the tier takes `kata-runtime` first, then the alphabetically first); or the containerd shim of
second kind, `io.containerd.kata.v2`, which Docker 22.06 and later start without listing it. The
tier takes a listed name first and the shim's name otherwise, and takes the shim for offered when
`containerd-shim-kata-v2` is on the path. That is a reading of the host, not a proof: an engine
that then finds no runtime says so in its own words (at `create` for a registered name; at
`start` for a shim's, after it created the container), the tier removes what was created and
refuses by name. Kata does not support Podman, so on any other engine the tier is a refusal.

A sandbox the engine made but could not start, for any reason of the host's own, is removed before
the failure is raised, and what is raised names the tier and the runtime with the engine's words
(measured: a VM with too little memory is created, and its start fails after ten seconds). Kata
waits ten seconds for the VM's agent. A VM of 32 MiB never answered and one of 64 MiB did (nothing
between was measured), so the tier refuses below the smallest that booted, by name. Measured in the
guest, for whoever chooses this tier: a new user namespace can be created inside (`unshare -Ur`
answers root, confined to the VM); no syscall filter is
applied there (`Seccomp: 0`; the boundary is the VM); and on the host measured the root
filesystem is shared from the host (`df /` shows the host's disk), so the boundary there includes
the host-side filesystem server.

**`container-nested` leaves root and capabilities to Sysbox.** A Sysbox system container's init
owned by root starts with every capability, and they reach only what the system container owns:
on the host the process is unprivileged. An init owned by another user starts with none, and then
the inner Docker cannot run; `--cap-drop` has no effect unless the host's `sysbox-mgr` is told to
honor it; a seccomp profile is not supported. So the tier sends neither, and starts the sandbox as
root whatever user the image names (`--user 0:0`): the project's sandbox image names an
unprivileged user, which under Sysbox would be a sandbox with no capability at all. A command in
this tier runs as root inside. What it keeps is the read-only root, `no-new-privileges` (which
holds the processes of lesser privilege inside), egress through the proxy (above), the four limits
and `/tmp`; what it adds is a second writable mount, `/run` (16 MiB), for the inner Docker's
socket, counted with
`/tmp` against memory. Sysbox does not work with `--privileged`, `--userns=host`, `--pid=host` or
`--net=host`, none of which the tier sends, and it must run as root on the host, so a rootless
engine is a refusal. The inner Docker keeps its images on the host's disk under `/var/lib/sysbox`,
not in the writable mounts: they are destroyed with the sandbox, and the task's disk limit does
not reach them. An image that declares a `VOLUME` gets an anonymous volume on the host's disk at
every create; removal takes it, and nothing sizes it while the sandbox lives. An inner container
is given no proxy variables of its own: nothing hands them over yet (unmeasured, with all of this
tier).

**A decision for the owner.** FR-PLT-023 asks of every OS-level tier "no capabilities". In
`container-nested` a command has every capability inside the sandbox's user namespace and none
beyond it, and runs as root inside. That is Sysbox's model, and the price of containers inside a
sandbox.

**None of the Sysbox tier was measured.** No host of this project had Sysbox on 2026-12-23; its
engine rows skip by name. What Sysbox does with capabilities, the syscall filter, the four options
above and root on the host is from its user guide (`security.md`, `dind.md`, `limitations.md`,
`configuration.md`). Its source says that a spec's own `/run` and `/tmp` mounts stand over the ones
Sysbox adds, and stay read-write unless the spec marks them (`spec.go:719–736`), which is what the
tier's two tmpfs mounts rest on; what it does with the sandbox network and with `--pids-limit` on
a system container is in neither, and those words rest on the engine's own meaning.

**A read-only root and containers inside do not meet in these words.** Sysbox's source does say
what a read-only root does in a system container (`sysbox-runc`, `libsysbox/syscont/spec.go` at
`583e8008fcf5`; `sysbox-mgr`, `main.go` at `a14866548fcb`): the mounts Sysbox adds are made
read-only with the root, the inner Docker's data-root among them, unless `sysbox-mgr` runs with
`--relaxed-read-only` (off by default); and the paths Sysbox emulates, `/proc/sys` among them, are
made read-only with no such exception. The inner Docker writes to both. So the tier's words are
expected to keep an inner Docker from running on a host whose Sysbox runs as installed (the
review of round 2 made both conditions by hand under plain `runc`: `dockerd` exited at once on a
read-only data-root, and with a writable one the inner `docker run` failed on a read-only
`/proc/sys`). FR-PLT-023 asks a read-only root and FR-PLT-022 containers inside; which gives way
is the owner's decision, on the card about this tier running as root inside: a host run with
`--relaxed-read-only` (which by the source opens the data-root and not `/proc/sys`), a tier that
sends no `--read-only` and so owns a writable root layer the disk limit does not reach, or a third
design. The first host with Sysbox is to run `pytest -m docker
tests/sandbox/test_strong_tiers_engine.py`: one row checks from the inside that the root is
read-only and `/run` writable, another starts an inner container, and they are to report what
they show.

## The `script` tier

The `script` tier is for Python that an agent wrote and nobody reviewed: the orchestration code of
code mode, the small checks and scripts of a swarm, and the builder's dry run (027 T708). It runs
in Monty 1.0.0, a Python 3.14 subset implemented in Rust, in a worker subprocess of the worker's own
process. There is no container, no syscall filter and no virtual machine: the interpreter itself
implements no operation that touches the host.

| A script                                                | What happens                                                     |
| ------------------------------------------------------- | ---------------------------------------------------------------- |
| reads or writes a file, lists a directory               | `PermissionError`                                                |
| asks for the environment (`os.environ`, `os.getenv`)    | exactly the names its spec gives; none, when the spec gives none |
| imports `socket`, `subprocess`, `ctypes`, `threading`   | `ModuleNotFoundError`: the modules do not exist                  |
| imports a third-party package, or the worker's own code | `ModuleNotFoundError`                                            |
| names `__import__`, `compile`, `globals`, `dir`         | `NameError`: the names do not exist                              |
| asks for the clock, or for entropy                      | answered: the two exceptions every Monty session reads           |
| sleeps (`time.sleep`, `asyncio.sleep`)                  | returns at once: a script cannot wait                            |

The environment is the one thing the tier hands in. The spec's `env` answers `os.getenv` and
`os.environ` inside the sandbox, and nothing else; a script cannot change what the next one is
given. The worker process starts with an empty environment, so nothing of the worker's own is in its
memory to begin with.

A spec of this tier names the one image it has, `monty`; any other is refused.

### A command

A command is `python -c <code>`, and nothing else: a shell, a harness CLI or a package install is
refused by name, and so is a working directory. Each command runs in a worker made for it and ended
with it, in a few milliseconds; nothing of one command's state reaches the next. A command ends as
`python -c` would end it: exit 0 when the script finished, exit 1 with the traceback on stderr when
it raised, a bare `SystemExit` as success, `SystemExit('message')` as exit 1 with the message on
stderr. The value of the script's last expression is not converted for the host, as `python -c`
prints nothing: an expression with nothing for a value stands after the code. It completes no
header that has no body, so incomplete code stays a syntax error; where the last line ends in a
line continuation nothing stands after the code, which is a syntax error as it stands. An error
reported at the end of the code is reported a line or two later.

Where Monty 1.0.0 is not CPython, the tier does not hide it. An exception takes no argument or one
string: `raise SystemExit(0)` and `raise ValueError(404)` are an internal error, exit 1. There is
no `sys.exit`, so `raise SystemExit(0)` is how an agent writes "stop here, successfully"; on
1.0.0 it fails, and the script's last line has to be reached instead. `SystemExit('')` reads as
the bare form, success, where CPython exits 1.

### Bounds

| Bound       | How                                                                                                                                                                                                                               |
| ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| time        | `timeout_s` on the sandbox's execution clock, and one second later on the pool's wall clock                                                                                                                                       |
| memory      | `memory_mb`; over it is a `MemoryError` the script cannot catch                                                                                                                                                                   |
| output      | 8 MiB a stream, the rest counted (`ExecResult.truncated`), as in the other tiers; a traceback is output too, and keeps its last line after a note when it will not fit, unless under a hundred characters of the stream were left |
| concurrency | the host's CPU count of commands at once; a further one waits for its turn                                                                                                                                                        |

A timeout above 3600 s is refused, with the same number.

A script may make 20 000 calls to the host, twenty times Monty's own count (each read of the
environment is one). A command that spends the count ends as exit 1, with Monty's own words
(`RuntimeError: suspension limit 20000 exceeded`), as a memory limit does: it is not a timeout.

The count is also the bound on a loop made only of such calls, and the sandbox's clock is not:
it looks at the time only after some instructions, and a call to the host is about a thousand
times slower than one; under it alone such a loop ran 29 times its limit. In time the count is
20 000 times what one call carries. For one command over a small environment a call is about
45 µs, so the loop ends within about two seconds, whatever the timeout. A call carries what it
reads: measured, eight such loops at once took 11 s each, a loop reading one value of 1 MiB
76 s, a loop reading the whole of a 500 KiB environment 41 s. The size of a spec's `env` is the
caller's. A loop with a few thousand simple operations between the calls is ended by the clock,
at one to two times its limit; with less work between them, by the count, within the same.
What a script prints is bounded in the result, not on the way to it: the client decodes a whole
traceback before the tier cuts it, so a command that raises with a message of 200 MiB costs the
host about a gigabyte for a moment.

`pids` and `disk_mb` cannot be exceeded, since the sandbox starts no process and has no disk. `cpus`
below 1 is refused: the sandbox runs one thread (99 per cent of one core in a busy loop, measured)
and cannot be throttled.

With no timeout given, a command is bounded at 3600 s, the most the `sandbox.run` contract takes
for `timeout_seconds`. The other tiers wait for ever; this one never does, since every script in it
is untrusted.

The cap on concurrency is one runtime's. Hold one runtime per worker process: `runtime_for()` makes
a new one on each call, and each has its own cap.

### The worker

The worker is the `monty` binary that `pydantic-monty-runtime==1.0.0` installs beside the
interpreter's scripts. The tier finds it by the distribution's own record and names it to the pool
by its path: neither `MONTY_BIN` nor `PATH` decides which binary is the sandbox. A new sandbox is
asked what it is (`sys.version` says `3.14.0 (Monty)`), and that is what a sandbox of the tier
reports as its `isolation`. A worker that is missing, that never answers within 30 s, or that says
something else, is a named refusal (`SandboxUnavailable`).

A worker process that a signal ends (`SIGKILL`, `SIGTERM`) while a command runs leaves that command's
worker running, since the wall clock lived in the parent. The sandbox's own clock still ends a
command it can reach, at the timeout or at the ceiling; one long instruction it cannot reach runs
until something ends it. A container's PID namespace ends it with the container, which is the case
on the `prod` stack. Elsewhere, a `monty` process at a full core after a worker was killed is that
worker, and can be killed.

### The subset

The subset is smaller than Python, and Monty's own limitations pages describe a later version than
1.0.0. Measured on 1.0.0: no `sys.exit`, `sys.stdout.write` or `flush` (a script prints with
`print`); no class inheritance, so no exception class of a script's own; no `yield`, `match`, or
decorator on a method; about 197 levels of nesting; `return` at module level exits 0 silently,
skipping what follows; nineteen standard modules are present (`asyncio`, `base64`, `binascii`,
`collections`, `copy`, `dataclasses`, `datetime`, `functools`, `itertools`, `json`, `math`, `os`,
`pathlib`, `random`, `re`, `sys`, `time`, `typing`, `unicodedata`), and no third-party package.
The rows of `tests/sandbox/test_script_tier.py` name the modules and hold each of these.

## What is not built

| Piece                                                                    | Task     |
| ------------------------------------------------------------------------ | -------- |
| the wiring of `prod`: an engine the sandbox process reaches, the `sandbox` image's build, `KROKER_SANDBOX_IMAGE` in the install | the owner's card, with 027 T217 |
| a sandbox gets exactly its task's secrets                                | 027 T215 |

A sandbox per code task is built (027 T209) and runs wherever a worker has its tier: the `process`
tier on a developer's machine and in tests. In `prod` it waits on the wiring above.

## Verifying

```bash
pytest tests/sandbox                                  # the rows that need no engine
pytest tests/sandbox/test_script_tier*.py             # the script tier: no engine, the installed worker
pytest -m docker tests/sandbox/test_container_tier.py # the rows that ask a real sandbox
pytest -m docker tests/sandbox/test_strong_tiers_engine.py # Kata where it starts; Sysbox skips by name
pytest -m docker tests/sandbox/test_egress.py # the proxy through the compose file, on a project of its own
pytest -m docker tests/sandbox/test_task_sandbox.py # a code task's sandbox: its tree in and out, a command inside
```

The engine rows build the `sandbox` target and skip, by name, where there is no daemon or no `runsc`
(the script tier's one engine row builds the worker image instead).
The row of the rootless path runs only on a rootless engine; on a rootful one it checks the refusal
and says that the path was not exercised. A continuous-integration runner that has neither `runsc`
nor a rootless engine does not exercise the gVisor delivery either: the tier would refuse there, and
so would a worker that needed it.
The strong tiers' engine rows run where the host offers the runtime: the Kata rows where the engine
lists a Kata runtime or `containerd-shim-kata-v2` is on the path (on the host measured below, under
the shim's name), the Sysbox rows where the engine lists `sysbox-runc`; elsewhere each skips by
name, and the row that checks the refusal by name runs instead. They are in
`tests/sandbox/test_strong_tiers_engine.py`: each row that makes a sandbox uses an id of its own,
and the two refusal rows make nothing. The Kata rows build the `sandbox` target for their image;
two rows pull `docker:dind` instead (pinned by digest). The two Sysbox rows have not run anywhere
yet: one holds what the words ask of the engine and what holds from the inside, the other starts
a container inside.
The egress rows bring the proxy up through `docker-compose.prod.yml` on a project, a network name
and a subnet of the run's own, and take them down again; they need the engine's compose and a
daemon, and nothing else. They ask a real sandbox of the container tier and of the `microvm`
tier (where the host has Kata), read the proxy's log through the engine, and skip by name where
there is no gVisor.

## Measured on one host

These are facts of one machine (Docker 29.10.2, rootful, containerd image store; gVisor
release-20261222; kernel 7.0.0), written down because each one changed the design:

- `--pids-limit 16` under gVisor: the sandbox exits before its container starts; 32 starts; 128 leaves
  48 processes for the task.
- Under gVisor `uname -r` is `4.19.0-gvisor`; `/sys/fs/cgroup/pids.max` and `/sys/class/net` are not
  there. The limits are read from the engine's record of the container, the network from a refused
  route.
- A `/tmp` that is a link into another directory breaks every tmpfs mount under gVisor: `mount
submount "/tmp": ... file exists`. `/tmp` stays a plain directory.
- A working directory named to the engine (`--workdir`, or the image's `WORKDIR`) is made as root
  inside the writable mount. The keeper makes it instead.
- A sandbox that is not running keeps its configuration, not its state. It is made again.

And facts of Kata Containers 4.4.0 on the same host, which shaped the `microvm` tier. Kata runs
there only as `--runtime io.containerd.kata.v2`, a name `docker info` does not list:

- The container tier's words hold inside the microVM, with only the runtime swapped: read-only
  root (errno 30), no capability, `no_new_privs`, uid 65532, `ENETUNREACHABLE`, the 32 MiB scratch.
- A sandbox takes 8.6–12.75 s to start, against 0.7–0.85 s under `runc` and `runsc`; `exec` costs
  74 ms, stop 0.44 s, remove 0.27 s; no hypervisor is left behind. A VM of 64 MiB boots.
- Too much memory ends the command, not the sandbox: 96 MiB under a limit of 128 MiB is exit 137,
  the sandbox still runs, and the next command runs (under gVisor the whole sandbox dies).
- Inside, `memory.max` is the limit; `pids.max` reads 152 under `--pids-limit 128` and `nproc`
  reads 2 under `--cpus 1`. The limits are checked from the engine's record, as in the container
  tier.
- For a runtime it has not, the engine fails at `create` for a registered name (`unknown or
  invalid runtime name: kata-runtime`). A shim's name passes `create` and fails at `start`
  (`failed to start shim: failed to resolve runtime path: ... binary not installed
  "containerd-shim-kata2-v2": file does not exist`), leaving the container in state `created`.
  Hence the tier removes it, and refuses by name.
- Under a load of 5 one start in 13 failed for a reason of the host's own (not timed):
  `failed to create shim task: Others("... vsock: failed to connect ... within 10s")`, the
  container left in state `created`. Kata waits ten seconds for the VM's agent. Hence a start
  that fails removes the container, and names the tier and the runtime.
- A VM of 32 MiB never comes up, and says so after 10.6 s; one of 64 MiB does, in 9.5 s. Nothing
  between was measured. Hence the tier's floor, the smallest that booted.
- An image that declares a `VOLUME` (`docker:dind`) got an anonymous volume on the host's disk at
  every create, and `stop()` left it there. Hence removal takes the volumes.
- From the inside, for the owner of the hardened profile: `unshare -Ur id` is root in a new user
  namespace of the guest; `Seccomp: 0`; `df /` shows the host's disk (218G/137G/71G), the root
  being shared from the host on this engine. `--pids-limit 16` starts, and reads 152 inside.

And facts of Monty 1.0.0, measured the same day, which shaped the `script` tier:

- A wait costs nothing against the sandbox's execution clock, and the pool's wall clock does not
  count it either: 12 sleeps of 9.5 s ran 114 s under a limit of 1 s. Hence `sleep='zero'`.
- The sandbox's clock waits for the interpreter's next checkpoint. `10**10**8` took 56 s with no
  bound; `10**10**9` runs for ever under that clock alone, and the pool's wall clock ends it.
- Every call a script makes to the host starts the turn's clock and the wall clock again: work
  spread between such calls ran 19 times past its limit under the two. Only the clock of the whole
  command sees the sum, so the tier sets it.
- The client returns the value of a script's last expression statement, converted on the host
  outside the sandbox's memory limit and both clocks: 755 MiB of host memory and 3 s for a list the
  sandbox had already built. An expression with nothing for a value stands after the code.
- The memory limit and the time limit raise errors a script cannot catch. A limit's own error has
  no frame; one a script raises has a frame, whatever it says.
- A loop made only of calls to the host ran 29 times its limit under the sandbox's clock alone (58 s
  under 2 s); a call costs about 45 µs, so the count of calls is the bound that holds.
- A worker uses one core (99 per cent in a busy loop) and starts with an empty environment.
- A pool per command costs 2.6 ms. A pool that is dropped ends its workers; a session keeps its
  worker alive for as long as it lives.
- A binary that is not Monty answers nothing, and the pool reports a crashed worker. Hence the
  tier asks a new sandbox what it is.
