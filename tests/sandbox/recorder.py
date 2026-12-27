"""A docker-compatible CLI that answers from a script (027 T205): what the sandbox rows share.

The container that exists is a record in the shape ``container inspect`` answers; a sandbox a
test says is already there is made by the same ``create`` words the runtime would use, so a row
can alter one field of it and watch what the runtime does."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import IO, Any

from sdlc.sandbox import SandboxLimits, SandboxSpec
from sdlc.sandbox.container import (
    NAME_PREFIX,
    SECCOMP_PROFILE,
    ContainerRuntime,
    Containment,
    create_argv,
)

LIMITS = SandboxLimits(cpus=1.5, memory_mb=512, pids=300, disk_mb=128)
SPEC = SandboxSpec(
    sandbox_id="sbx_run_t04", image="kroker-sandbox:test", limits=LIMITS, env={"TASK_SECRET": "s3"}
)
NAME = NAME_PREFIX + "sbx_run_t04"


class Engine:
    """A docker-compatible CLI that answers from a script and remembers every call.

    Each container that exists is a record, in the shape ``container inspect`` answers, kept by
    name. A sandbox a test says is already there is made by the same ``create`` words the runtime
    would use, so a row can alter one field of its record and watch what the runtime does.
    """

    def __init__(
        self,
        *,
        runtimes: Sequence[str] = ("runc",),
        rootless: bool = False,
        networks: Mapping[str, dict[str, Any]] | None = None,
        labelled: Sequence[str] = (),
    ) -> None:
        self.runtimes = tuple(runtimes)
        self.rootless = rootless
        self.networks = dict(networks or {})  # what `network inspect` answers (027 T208)
        self.labelled = tuple(labelled)  # the names `network ls --filter label=...` lists
        self.records: dict[str, dict[str, Any]] = {}
        self.calls: list[tuple[str, ...]] = []
        self.environments: list[dict[str, str]] = []  # what each exec was handed, by file
        self.fail: dict[str, str] = {}  # verb -> stderr to answer with, exit 125
        self.exec_answer: subprocess.CompletedProcess[str] | None = (
            None  # what a command's exec returns
        )
        self.conflict = False  # create answers that the name is already in use
        self.on_conflict: Callable[[], None] | None = None  # what exists once it has
        self.trees: dict[str, bytes] = {}  # what a sandbox's workspace holds, by path (027 T209)

    @property
    def record(self) -> dict[str, Any] | None:
        """The record of the default sandbox's container."""
        return self.records.get(NAME)

    @record.setter
    def record(self, value: dict[str, Any]) -> None:
        self.records[NAME] = value

    def running(
        self,
        spec: SandboxSpec,
        containment: Containment,
        seccomp: Path = SECCOMP_PROFILE,
        *,
        words: dict[str, Any] | None = None,
        **alter: Any,
    ) -> None:
        """A container of this sandbox's name exists, made by the runtime's own words; ``words`` are
        the rest of them (the runtime's name, the tier); ``alter`` changes fields of its record, by
        a dotted path."""
        name = NAME_PREFIX + spec.sandbox_id
        argv = create_argv("docker", name, spec, containment, seccomp, **(words or {}))
        self.records[name] = record_of(argv)
        # a started container reads OomKillDisable as None where a created one reads False
        self.records[name]["HostConfig"]["OomKillDisable"] = None
        for path, value in alter.items():
            head, _, last = path.rpartition(".")
            (self.records[name] if not head else self.records[name][head])[last] = value

    def stream(
        self,
        argv: Sequence[str],
        source: IO[bytes] | None,
        sink: IO[bytes] | None,
        timeout: float,
    ) -> subprocess.CompletedProcess[bytes]:
        """A task's tree through the engine (027 T209): ``tar -x`` keeps what it reads at its
        ``-C`` path, ``tar -c`` writes what is kept there."""
        self.calls.append(tuple(argv))
        if "exec" in self.fail:
            return subprocess.CompletedProcess(
                list(argv), 125, b"", f"exec failed: {self.fail['exec']}".encode()
            )
        rest = list(argv[2:])
        name = next((word for word in rest if word in self.records), None)
        if name is None or not self.records[name]["State"]["Running"]:
            return subprocess.CompletedProcess(
                list(argv), 1, b"", b"Error response from daemon: Container is not running"
            )
        if "tar" in rest:
            where = rest[rest.index("-C") + 1]
            if "-x" in rest:
                assert source is not None
                self.trees[where] = source.read()
            elif "-c" in rest:
                assert sink is not None
                sink.write(self.trees.get(where, b""))
        return subprocess.CompletedProcess(list(argv), 0, b"", b"")

    def __call__(
        self, argv: Sequence[str], timeout: float | None = None
    ) -> subprocess.CompletedProcess[str]:
        self.calls.append(tuple(argv))
        verb = argv[1]
        rest = list(argv[2:])
        if verb in self.fail:
            return subprocess.CompletedProcess(
                list(argv), 125, "", f"{verb} failed: {self.fail[verb]}"
            )
        out = ""
        if verb == "info":
            out = json.dumps(
                {
                    "Runtimes": {name: {"path": f"/usr/bin/{name}"} for name in self.runtimes},
                    "SecurityOptions": ["name=rootless", "name=seccomp"] if self.rootless else [],
                }
            )
        elif verb == "network" and rest[0] == "ls":
            out = "\n".join(self.labelled) + ("\n" if self.labelled else "")
        elif verb == "network" and rest[0] == "inspect":
            if rest[1] not in self.networks:
                return subprocess.CompletedProcess(
                    list(argv), 1, "", "Error: No such network: " + rest[1]
                )
            out = json.dumps([self.networks[rest[1]]])
        elif verb == "container" and rest[0] == "inspect":
            if rest[1] not in self.records:
                return subprocess.CompletedProcess(
                    list(argv), 1, "", "Error: No such object: " + rest[1]
                )
            out = json.dumps([self.records[rest[1]]])
        elif verb == "create":
            name = rest[rest.index("--name") + 1]
            if name in self.records or self.conflict:
                self.conflict = False
                if self.on_conflict is not None:
                    self.on_conflict()
                return subprocess.CompletedProcess(
                    list(argv),
                    125,
                    "",
                    "Error response from daemon: Conflict. The container name "
                    f'"/{name}" is already in '
                    'use by container "0f17a". You have to remove (or rename) that container',
                )
            self.records[name] = record_of(argv)
            out = name
        elif verb == "start":
            self.records[rest[0]]["State"]["Running"] = True
            out = rest[0]
        elif verb == "rm":
            if rest[-1] not in self.records:
                return subprocess.CompletedProcess(
                    list(argv), 1, "", "Error: No such container: " + rest[-1]
                )
            del self.records[rest[-1]]
        elif verb == "exec":
            # the readiness probe names the container first; a command's exec, after its env file
            name = rest[0] if rest[0] in self.records else rest[rest.index("--env-file") + 2]
            if name not in self.records or not self.records[name]["State"]["Running"]:
                return subprocess.CompletedProcess(
                    list(argv),
                    1,
                    "",
                    f"Error response from daemon: Container {name} is not running",
                )
            if self.exec_answer is not None and rest[2] != "test":
                return self.exec_answer
            if "--env-file" in rest:
                handed = Path(rest[rest.index("--env-file") + 1]).read_text(encoding="utf-8")
                self.environments.append(dict(line.split("=", 1) for line in handed.splitlines()))
        else:
            raise AssertionError(f"the test's engine was not scripted for {argv}")
        return subprocess.CompletedProcess(list(argv), 0, out, "")


def record_of(argv: Sequence[str]) -> dict[str, Any]:
    """What the engine answers for a container made by this ``create`` command."""

    def value(flag: str) -> str:
        return argv[argv.index(flag) + 1]

    security = [argv[i + 1] for i, word in enumerate(argv) if word == "--security-opt"]
    for i, word in enumerate(security):
        if word.startswith("seccomp="):
            security[i] = "seccomp=" + Path(word[len("seccomp=") :]).read_text(encoding="utf-8")
    labels: dict[str, str] = {}
    for i, word in enumerate(argv):
        if word == "--label":
            key, _, named = argv[i + 1].partition("=")
            labels[key] = named
    return {
        "HostConfig": {
            "Runtime": value("--runtime") if "--runtime" in argv else "runc",
            "ReadonlyRootfs": "--read-only" in argv,
            # The engine records null, not [], for a container made without --cap-drop (027 T207
            # measured).
            "CapDrop": [value("--cap-drop")] if "--cap-drop" in argv else None,
            "Privileged": False,
            "SecurityOpt": security,
            "NetworkMode": value("--network"),
            "PidsLimit": int(value("--pids-limit")),
            "Memory": int(value("--memory")[:-1]) * 2**20,
            "MemorySwap": int(value("--memory-swap")[:-1]) * 2**20,
            "NanoCpus": round(float(value("--cpus")) * 1e9),
            "Tmpfs": {
                w.partition(":")[0]: w.partition(":")[2]
                for w in argv
                if w.startswith(("/tmp:", "/run:"))
            },
            "CapAdd": None,
            "Binds": None,
            "UsernsMode": "",
            "RestartPolicy": {"Name": "no", "MaximumRetryCount": 0},
            "OomKillDisable": False,
        },
        "Config": {
            "User": value("--user") if "--user" in argv else "",
            "Labels": labels,
            "Image": argv[argv.index("--") + 1],
            "Env": [argv[i + 1] for i, word in enumerate(argv) if word == "--env"],
            "Hostname": "0f17a",
        },
        "State": {"Running": True, "OOMKilled": False},
    }


def _once(argv: Sequence[str], flag: str) -> str:
    """The value of a flag given exactly once in a command line."""
    hits = [i for i, word in enumerate(argv) if word == flag]
    assert len(hits) == 1, f"{flag} appears {len(hits)} times in {argv}"
    return argv[hits[0] + 1]


def _runtime(**engine: Any) -> tuple[ContainerRuntime, Engine]:
    cli = Engine(**engine)
    return ContainerRuntime(run=cli, stream=cli.stream), cli
