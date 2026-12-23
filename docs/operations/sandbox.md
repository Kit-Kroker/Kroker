# Sandboxes: the tiers, and what a sandbox is

A code task's work runs in a sandbox of one of the five tiers of FR-PLT-022 (ADR-29, concept §14.5).
This page is about the tiers that exist in the tree: which one a worker uses, how the `container` tier
is delivered on a host, what every sandbox of it is made to be, and what is not built yet.

## What is built

| Piece                                                                                   | Where                           | Since    |
| --------------------------------------------------------------------------------------- | ------------------------------- | -------- |
| The one `SandboxRuntime` protocol, the spec, the sandbox, the errors                    | `src/sdlc/sandbox/runtime.py`   | 027 T205 |
| The `container` tier: gVisor, else rootless with a syscall filter, else a named refusal | `src/sdlc/sandbox/container.py` | 027 T205 |
| The `process` tier, for development and tests only                                      | `src/sdlc/sandbox/process.py`   | 027 T205 |
| Which tier a worker may use, and the refusals at boot                                   | `src/sdlc/sandbox/policy.py`    | 027 T205 |
| The syscall filter of the fallback                                                      | `deploy/sandbox/seccomp.json`   | 027 T205 |
| The image a sandbox is made from                                                        | `Dockerfile`, target `sandbox`  | 027 T205 |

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

## Which tier a worker uses

One variable names it, `KROKER_SANDBOX_TIER`; unset or blank is `container`, the Community default.
A worker reads it once, at boot, beside the store checks, and refuses before anything connects when:

- the value is not one of the five names (`script`, `container`, `container-nested`, `microvm`,
  `process`);
- the value is a tier this tree does not build yet: `script` is 027 T206, `container-nested` and
  `microvm` are T207;
- the value is `process` under the `prod` profile. There every connected repository is hostile input,
  and its code runs only in a sandbox tier (NFR-P7-08). Unset the variable for `container`, or name
  another tier.

Each refusal names the variable, the value it met, and what to do instead.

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

| Property                                                 | How                                                                           |
| -------------------------------------------------------- | ----------------------------------------------------------------------------- |
| read-only root filesystem                                | `--read-only`                                                                 |
| no capabilities, none to gain                            | `--cap-drop ALL`, `--security-opt no-new-privileges`                          |
| one unprivileged user                                    | `--user 65532:65532`                                                          |
| no network, until the egress allowlist exists (027 T208) | `--network none`                                                              |
| bounded on CPU                                           | `--cpus <n>`                                                                  |
| bounded on memory, with no swap beyond it                | `--memory <n>m --memory-swap <n>m`                                            |
| bounded on processes                                     | `--pids-limit <n>`                                                            |
| bounded on disk                                          | one sized tmpfs at `/tmp`: `--tmpfs /tmp:rw,nosuid,nodev,size=<n>m,mode=1777` |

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
sandbox and the cause, never the command's own exit code.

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
128 leaves the task 48 processes. The tier therefore takes 128 at least and refuses less, saying so.

The four are not independent. `/tmp` is memory: the files a task writes there and its heap share
`memory_mb`, and a disk limit at or above the memory limit is refused, since it cannot be reached
without the sandbox being killed for memory first. Exceeding memory ends the whole sandbox (the
engine kills it; 027 T205 measured it three times of three), and the next command is told so by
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
write to it. The keeper the runtime starts makes home and the workspace as that user. 027 T209 adds
the containment hook to the image.

The worker image (the `runtime` target) copies the syscall filter to
`/app/deploy/sandbox/seccomp.json` and names it by `SDLC_SECCOMP_PROFILE`. The package is installed
under `/app/.venv` there, so the runtime does not look for the file beside itself: with the variable
unset it takes the checkout's copy. The engine row of the worker image builds the `runtime` target
and checks that the variable names a file that is there.

## What is not built

| Piece                                                                                  | Task     |
| -------------------------------------------------------------------------------------- | -------- |
| the `script` tier (Monty)                                                              | 027 T206 |
| `container-nested` (Sysbox) and `microvm` (Kata); a missing runtime is a named refusal | 027 T207 |
| egress through an allowlisting proxy; no network at all for evaluation                 | 027 T208 |
| a sandbox per code task: the deterministic id, create, attach, re-create               | 027 T209 |
| checkpoints and session snapshots                                                      | 027 T210 |
| a sandbox gets exactly its task's secrets                                              | 027 T215 |

Until T209 nothing makes a sandbox for a task: the tiers exist and are tested, and the harness still
runs as it did.

## Verifying

```bash
pytest tests/sandbox                                  # the rows that need no engine
pytest -m docker tests/sandbox/test_container_tier.py # the rows that ask a real sandbox
```

The engine rows build the `sandbox` target and skip, by name, where there is no daemon or no `runsc`.
The row of the rootless path runs only on a rootless engine; on a rootful one it checks the refusal
and says that the path was not exercised. A continuous-integration runner that has neither `runsc`
nor a rootless engine does not exercise the gVisor delivery either: the tier would refuse there, and
so would a worker that needed it.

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
