# deploy/sandbox

What the `container` sandbox tier ships with (027 T205). The tiers themselves are described in
[`docs/operations/sandbox.md`](../../docs/operations/sandbox.md).

## `seccomp.json`

The syscall filter of the tier's fallback: a rootless engine that offers no gVisor runs every sandbox
with it, in place of the engine's built-in filter. Because it replaces that filter, it is made only by
subtraction from Docker's own default profile, and nothing is ever added.

- **Derived from** `seccomp/default.json` of <https://github.com/moby/profiles>, revision
  `9ee3204f0d0cfa19ca2c6a7b0fcf5a2b353954ae` (2026-11-10), sha256
  `3320527d4568265ac97a077609b1bfd4cfd0d789eeb9239b7e094b1526675406`. The Moby Authors, Apache-2.0;
  see `NOTICE` at the root of the repository.
- **Taken out**, four syscalls, and nothing added: `ptrace`, `process_vm_readv`, `process_vm_writev`
  (attaching to another process of the sandbox, or reading or writing its memory, where the harness's
  tokens live; `/proc/<pid>/mem` is closed by Yama only where `ptrace_scope` is set), and
  `perf_event_open` (performance counters: a side channel, and a way to load the host; upstream
  already allowed it only with `CAP_PERFMON`, so under `--cap-drop ALL` its removal is documentary).
- **Made by** `python3 scripts/contracts/make_seccomp_profile.py <upstream default.json> --write`. The
  script refuses an upstream whose hash is not the pinned one, refuses to add a name, and writes the
  file in upstream's own formatting, so a `diff` against the upstream shows the removals and nothing
  else. To move to a newer upstream, change the pinned revision and hash in the script with a
  reviewed change, and re-read the removals.
- **Held by** `tests/sandbox/test_container_tier.py`: the four are named nowhere in the file, what the
  upstream already denies stays unnamed, the file names exactly the upstream's count minus four, and
  an engine row shows a process refused the four while it can still fork and exec.

## `egress/`

The one way out of a sandbox (027 T208): the proxy's image (`Dockerfile`, `entrypoint.sh`: Squid's
build against OpenSSL, which alone reads a server name inside a tunnel), its configuration and the
deployment's allowlist.
See [`egress/README.md`](egress/README.md).
