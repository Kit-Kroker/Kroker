"""The ``container-nested`` tier (FR-PLT-022, "tasks that need containers inside"; ADR-29; concept
§14.5): a Sysbox system container.

For Docker-in-Docker, testcontainers, a browser stack: work that starts containers of its own. The
tier is the container tier (:mod:`sdlc.sandbox.container`) under Sysbox, and it is chosen only
where the engine offers a runtime named ``sysbox-runc``; anywhere else it is a named refusal, never
the container tier in its place.

What Sysbox changes, by its own words (the Sysbox user guide: ``security.md``, ``dind.md``,
``limitations.md`` and ``configuration.md``, read for 027 T207 on 2026-12-23):

- **Capabilities.** By default a system container's init owned by root starts with every
  capability, and by the user namespace Sysbox gives every container they reach only what the
  system container owns: on the host the process is unprivileged. An init owned by another user-ID
  starts with none. ``--cap-add`` and ``--cap-drop`` have no effect, unless the host's
  ``sysbox-mgr`` is told to honor them (v0.5.0 and later). So the tier sends no ``--cap-drop``, and
  it starts the sandbox as root whatever user the image names (``--user 0:0``): the inner Docker
  needs root, and an image that names an unprivileged user, as this project's sandbox image does,
  would give it a sandbox with no capability at all. A command in this tier runs as root inside;
  unprivileged on the host is Sysbox's promise, not this tier's. FR-PLT-023 asks "no capabilities"
  of every OS-level tier: here they are every capability inside the sandbox's user namespace and
  none beyond it, which is a reading for the owner to confirm.
- **The syscall filter.** Sysbox allows some three hundred syscalls by a filter of its own and
  takes no other: ``--security-opt seccomp=<profile>`` is not supported.
- **``no-new-privileges``** limits nothing the init may get (it has everything inside) and holds
  the processes of lesser privilege in the sandbox, so the tier sets it.
- **What does not work with Sysbox:** ``--privileged``, ``--userns=host``, ``--pid=host`` and
  ``--net=host``. This tier sends none of them. ``--cpu*`` and ``--memory*`` are honored.
- **Root on the host.** Sysbox must run as root on the host, so on a rootless engine the tier is a
  refusal.
- **The inner Docker's disk.** The inner Docker keeps its images at ``/var/lib/docker`` inside the
  sandbox, which Sysbox keeps on the host's disk (under ``/var/lib/sysbox``), not in the writable
  mounts; images pulled while the sandbox lives are destroyed with it. The task's disk limit does
  not reach them, and with these words the inner Docker is not expected to run at all (below). An
  image that declares a ``VOLUME`` gets an anonymous volume on the host's disk at every create;
  removal takes it (``--volumes``), and nothing sizes it while the sandbox lives.

What the tier adds is one writable mount, ``/run``, for the inner Docker's socket. Everything else
is the container tier's: the read-only root, ``/tmp``, no network until the egress allowlist exists
(027 T208), the limits, the attach rule and the life of a command. With no network the inner Docker
pulls nothing and its containers reach nothing outside, as in the other tiers until T208.

**None of this was measured.** No host of this project had Sysbox when the tier was written
(2026-12-23): its engine rows skip by name where the engine offers no ``sysbox-runc``. The
documents say what Sysbox does with capabilities, the syscall filter, the four options above and
root on the host. Its source says that a spec's own ``/run`` and ``/tmp`` mounts stand over the
ones Sysbox adds, and stay read-write unless the spec marks them (``spec.go:719–736``), which is
what this tier's two tmpfs mounts rest on; what it does with ``--network none`` or ``--pids-limit``
on a system container is in neither, and those two words rest on the engine's own meaning.

**``--read-only`` and the inner Docker do not meet in these words.** Sysbox's source does say what
a read-only root does in a system container (``sysbox-runc``, ``libsysbox/syscont/spec.go`` at
``583e8008fcf5``, and ``sysbox-mgr``'s ``main.go`` at ``a14866548fcb``, read for 027 T207): the
mounts Sysbox adds are made read-only with the root, the inner Docker's data-root among them,
unless ``sysbox-mgr`` runs with ``--relaxed-read-only`` (off by default); and the paths Sysbox
emulates, ``/proc/sys`` among them, are made read-only with no such exception. The inner Docker
writes to both. So the tier's words, as they stand, are expected to keep an inner Docker from
running on a host whose Sysbox runs as installed. (The review of round 2 measured the two ways
under plain ``runc``, with those conditions made by hand: ``dockerd`` exited at once on a
read-only data-root, and with a writable one the inner ``docker run`` failed on a read-only
``/proc/sys``.) The engine row that starts an inner container is there to show it. FR-PLT-023
asks a read-only root and FR-PLT-022 containers inside: which of the two gives way here is the
owner's decision, recorded with the card on this tier running as root inside: a host run with
``--relaxed-read-only`` (which by the source opens the data-root and not ``/proc/sys``), a tier
that sends no ``--read-only`` and so owns a writable root layer the disk limit does not reach, or
a third design. The first host with Sysbox is to run ``pytest -m docker
tests/sandbox/test_strong_tiers_engine.py`` and report what the rows show."""

from __future__ import annotations

from typing import ClassVar

from sdlc.sandbox.container import (
    RUN_TMPFS_MB,
    SYSBOX_RUNTIME,
    ContainerRuntime,
    Containment,
    EngineError,
    EngineInfo,
)
from sdlc.sandbox.runtime import SandboxSpec, SandboxTier, SandboxUnavailable

INSTALL = (
    "Install Sysbox and let it register that runtime with the engine, so that "
    f"`docker run --runtime={SYSBOX_RUNTIME} hello-world` works."
)
"""The way out of either refusal about the runtime, in one place."""

MISSING_SYSBOX_SAID = ("unknown or invalid runtime name",)
"""How the engine words a runtime name it has not registered: the one wording that can be about
``sysbox-runc``, which the engine starts through its own runc shim. The words about a containerd
shim that is missing belong to Kata's way and, here, to the engine's own breakage, which stays the
engine's error."""


def missing_sysbox(error: EngineError) -> str | None:
    """Why an engine's failure is that it has no Sysbox, when it is: its own words for a runtime
    it has not, with what they were."""
    said = error.stderr or ""
    if not any(word in said for word in MISSING_SYSBOX_SAID):
        return None
    return (
        f"this engine has no runtime named {SYSBOX_RUNTIME}: the container-nested tier is Sysbox "
        f"and nothing else. {INSTALL} The engine said: {said.strip()}"
    )


class NestedRuntime(ContainerRuntime):
    """The ``container-nested`` tier: each sandbox is one Sysbox system container."""

    tier: ClassVar[SandboxTier] = SandboxTier.CONTAINER_NESTED

    def delivery(self, info: EngineInfo) -> Containment:
        if SYSBOX_RUNTIME not in info.runtimes:
            raise SandboxUnavailable(
                f"this engine offers no Sysbox (a runtime named {SYSBOX_RUNTIME}), and the "
                f"container-nested tier is Sysbox and nothing else. {INSTALL} Until then the "
                "container tier is what this host can give a code task"
            )
        if info.rootless:
            raise SandboxUnavailable(
                f"the container-nested tier needs {SYSBOX_RUNTIME} on a rootful engine: Sysbox "
                "runs as root on the host, by its own account, and this engine is rootless. Run "
                "the engine rootful where Sysbox is installed"
            )
        return Containment.SYSBOX

    def _isolation(self, containment: Containment, info: EngineInfo) -> str:
        del containment, info
        return f"Sysbox ({SYSBOX_RUNTIME})"

    def _missing_runtime(self, error: EngineError) -> str | None:
        return missing_sysbox(error)

    def _writable_mb(self, spec: SandboxSpec) -> int:
        return spec.limits.disk_mb + RUN_TMPFS_MB
