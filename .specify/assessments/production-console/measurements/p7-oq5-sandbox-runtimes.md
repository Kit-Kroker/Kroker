# P7-OQ-5 — Community sandbox default (measurement)

*Run 2026-11-24, P7 phase 1. No model calls, $0. **Result: `runsc` (gVisor)
meets the rule and becomes the Community default for the `container`
tier.***

## Setup

- Host: Ubuntu 26.04.1, kernel 7.0.0-44, 8 CPUs, `/dev/kvm` present, Docker
  rootful.
- Runtimes:
  - `runc` 1.5.3;
  - `runsc` 20261116.0 (gVisor, apt package, registered with `runsc install`);
  - Kata Containers 4.4.0 static release, Rust shim `io.containerd.kata.v2`.
    The runtime-rs default configuration selects **QEMU**, so these numbers
    are Kata on QEMU, not Cloud Hypervisor.
- Corpus: the five surviving integration branches of round 026
  (`../scratch-repos-026`): cat-cafe-monitoring, deveval-geotext,
  deveval-lice, deveval-readtime, todo-api-greenfield. All Python.
- Image: `ghcr.io/kit-kroker/kroker-worker:latest` (Python 3.13, git, pip).
- Per run (`p7-oq5/inside.sh`):
  1. clone the integration branch from a read-only mount;
  2. create a venv;
  3. `pip install --no-cache-dir` the requirements, the package itself and
     pytest;
  4. run `pytest -q`.

  The host times the whole run, container start included
  (`p7-oq5/run.sh`). `p7-oq5/summarize.py` prints medians and ratios
  against `runc`.
- **Interleaved:** runc, runsc and Kata run back to back for each
  repository in each of 3 repetitions (`p7-oq5/interleaved.jsonl`), so
  drift in network or PyPI speed falls on all three equally.

### A discarded first batch

A first batch ran every runtime in its own block, runc first and runsc
about ten minutes later (`p7-oq5/seq/`). It showed runsc *faster* than runc
(wall ratio 0.90, test ratio 0.79). That is not plausible for gVisor; it
was drift between the blocks. The batch is kept as a record but not used,
and the method above replaced it.

## Results (interleaved)

Medians of 3 repetitions, in seconds:

| repo | runtime | wall | clone | install | test | test result |
|---|---|---|---|---|---|---|
| cat-cafe-monitoring | runc | 18.2 | 0.05 | 13.4 | 4.12 | 106 passed, 1 warning |
| | runsc | 21.3 | 0.14 | 15.8 | 5.05 | same |
| | Kata (QEMU) | 27.6 | 0.28 | 17.0 | 5.04 | same |
| deveval-geotext | runc | 15.9 | 0.15 | 10.9 | 3.40 | 48 passed |
| | runsc | 17.6 | 0.20 | 12.6 | 4.33 | same |
| | Kata (QEMU) | 22.5 | 0.37 | 14.9 | 3.89 | same |
| deveval-lice | runc | 13.6 | 0.05 | 11.7 | 1.02 | 140 passed, 538 subtests passed |
| | runsc | 14.9 | 0.14 | 12.9 | 1.32 | same |
| | Kata (QEMU) | 21.0 | 0.29 | 14.8 | 1.55 | same |
| deveval-readtime | runc | 13.4 | 0.10 | 11.8 | 0.77 | 1 failed, 53 passed |
| | runsc | 14.6 | 0.27 | 12.9 | 0.97 | same |
| | Kata (QEMU) | 21.0 | 0.58 | 14.9 | 0.99 | same |
| todo-api-greenfield | runc | 14.1 | 0.04 | 11.7 | 1.60 | 50 passed |
| | runsc | 16.5 | 0.12 | 13.2 | 2.06 | same |
| | Kata (QEMU) | 28.8 | 0.23 | 22.1 | 2.06 | same |

Ratios against runc (median over repositories, per-repository range):

| | install + test (the rule's measure) | wall | install | test |
|---|---|---|---|---|
| runsc | **1.15** (1.11–1.19) | 1.10 | 1.13 | 1.27 |
| Kata (QEMU) | 1.28 (1.26–1.83) | 1.54 | 1.27 | 1.29 |

No repository changed its test result under any runtime;
`deveval-readtime`'s one failure belongs to the branch.

## Decision against the accepted rule

Rule: `runsc` becomes the Community default if its median slowdown on
install + build + test is under 1.5× `runc` and no repository changes its
test result.

- Median slowdown 1.15×, worst repository 1.19×: **under 1.5×.**
- Test results: **identical** on all five repositories.

**`runsc` is the Community default for the `container` tier.** Rootless +
seccomp stays as the fallback where gVisor is unavailable (no `runsc` on
the host, or a toolchain it breaks). Kata stays the `microvm` tier (Lab
evaluation, hardened profile where KVM exists): its fixed cost is the VM
start, about 4–8 s per run on QEMU, which matters for many short runs and
little for a Lab evaluation.

## Limits

- **Corpus.** Five small Python repositories; installs are network- and
  unpack-bound. Heavier builds (C extensions, Node, Rust), large test
  suites and Docker-in-Docker (`container-nested`, Sysbox) are not
  covered. gVisor's known costs are syscall- and I/O-heavy workloads, so
  re-measure on the first heavy corpus.
- **Docker is rootful here.** The `container` tier specifies rootless
  Docker or Podman; rootless + runsc was not measured.
- **Kata ran on QEMU.** The `microvm` tier names Firecracker or Cloud
  Hypervisor; Cloud Hypervisor is shipped in the release but not selected
  by the runtime-rs default configuration
  (`/opt/kata/share/defaults/kata-containers/runtime-rs/configuration.toml`
  → `configuration-qemu-runtime-rs.toml`). Measure it when M3 picks the
  `microvm` default.
- **Three repetitions.** Per-repository spread is small (runsc 1.11–1.19)
  next to the margin to the 1.5× line.
