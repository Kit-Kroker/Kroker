"""027 T208 (stage BE-2): the egress allowlist (FR-PLT-023, FR-PLT-024).

Every OS-level tier's sandbox sits on an engine network marked internal, whose only other member is
a proxy, and reaches the outside only through it: by destination name, over TLS to 443, nothing
else, every refusal on the proxy's log. An evaluation sandbox has no network at all.

The rows that need no engine read the policy and what each tier says. The engine rows build the
proxy's image and bring the proxy up through the compose file itself, on a project, a tag and a
subnet of their own, and ask real sandboxes. Each skips, at setup, where the host offers nothing
to run. What the proxy is, and its log as the worker reads it, is ``test_egress_proxy.py``."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import pytest

from sdlc.sandbox import SandboxSpec, SandboxSpecError, SandboxUnavailable
from sdlc.sandbox.container import (
    NAME_PREFIX,
    SECCOMP_PROFILE,
    ContainerRuntime,
    Containment,
    create_argv,
)
from sdlc.sandbox.microvm import MicrovmRuntime
from sdlc.sandbox.policy import (
    ALLOWLIST_NAME,
    NO_EGRESS,
    SANDBOX_ADDRESS_ENV,
    SANDBOX_EGRESS_ENV,
    SANDBOX_NETWORK_ENV,
    Egress,
    SandboxPolicyError,
    decisions,
    egress_refusal,
    egress_rules,
    read_allowlist,
    refusals,
    runtime_for,
)
from sdlc.sandbox.runtime import SandboxLimits, SandboxTier
from tests.sandbox.egress_stack import proxy_container
from tests.sandbox.recorder import NAME, Engine

ROOT = Path(__file__).resolve().parents[2]
EGRESS = ROOT / "deploy" / "sandbox" / "egress"
LISTED = "pypi.org"  # on the shipped allowlist
UNLISTED = "example.com"  # on none

VARIABLES = ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "NO_PROXY", "no_proxy")


def _rule(environ: dict[str, str]) -> Egress:
    base = {key: "" for key in (SANDBOX_EGRESS_ENV, SANDBOX_NETWORK_ENV, SANDBOX_ADDRESS_ENV)}
    return egress_rules({**base, **environ})


def _spec(egress: bool = True) -> SandboxSpec:
    return SandboxSpec(
        sandbox_id="sbx_run_t08",
        image="kroker-sandbox:test",
        limits=SandboxLimits(cpus=1, memory_mb=512, pids=300, disk_mb=128),
        egress=egress,
    )


# The policy.
def test_the_default_is_the_allowlist_on_its_own_network_through_the_proxy_by_address() -> None:
    rules = _rule({})

    assert (rules.enabled, rules.network, rules.proxy) == (
        True,
        "kroker-prod_kroker-sandbox",
        "http://10.208.0.2:3128",
    )
    assert rules.address == "10.208.0.2"


def test_the_names_are_the_deployment_s() -> None:
    rules = _rule(
        {
            SANDBOX_NETWORK_ENV: "acme-sandboxes",
            SANDBOX_ADDRESS_ENV: "10.9.8.7",
        }
    )

    assert (rules.network, rules.proxy) == ("acme-sandboxes", "http://10.9.8.7:3128")


def test_the_proxy_variables_come_from_the_rules_and_nothing_else() -> None:
    rules = _rule({SANDBOX_ADDRESS_ENV: "10.9.8.7"})

    assert rules.variables() == {
        "HTTPS_PROXY": "http://10.9.8.7:3128",
        "https_proxy": "http://10.9.8.7:3128",
        "HTTP_PROXY": "http://10.9.8.7:3128",
        "http_proxy": "http://10.9.8.7:3128",
        "NO_PROXY": "localhost,127.0.0.1",
        "no_proxy": "localhost,127.0.0.1",
    }


@pytest.mark.parametrize(
    "address",
    [
        "kroker-sandbox-egress",
        "http://10.208.0.2",
        "10.208.0.2:3128",
        "999.999.999.999",
        "....",
        "10.208.0.2/x",
        "::1",
    ],
)
def test_a_proxy_that_is_not_an_address_is_refused_by_name(address: str) -> None:
    # Measured: under gVisor and Kata a sandbox cannot resolve a name, so the proxy is an address;
    # the compose reads the same variable for the proxy's own address on the network.
    with pytest.raises(SandboxPolicyError, match=SANDBOX_ADDRESS_ENV):
        _rule({SANDBOX_ADDRESS_ENV: address})


@pytest.mark.parametrize("network", ["with space", "UPPER", "-leading", "a/b", "x" * 64])
def test_a_network_name_the_engine_would_refuse_is_refused_by_name(network: str) -> None:
    with pytest.raises(SandboxPolicyError, match=SANDBOX_NETWORK_ENV):
        _rule({SANDBOX_NETWORK_ENV: network})


def test_no_network_at_all_is_a_deployment_s_decision_and_a_bad_value_is_refused() -> None:
    rules = _rule({SANDBOX_EGRESS_ENV: "none"})

    assert rules.enabled is False and rules.variables() == {}
    assert _rule({SANDBOX_EGRESS_ENV: "allowlist"}).enabled is True
    with pytest.raises(SandboxPolicyError, match=SANDBOX_EGRESS_ENV):
        _rule({SANDBOX_EGRESS_ENV: "whatever"})


def test_a_spec_says_whether_it_reaches_the_network_at_all() -> None:
    assert _spec().egress is True and _spec(egress=False).egress is False
    # a value that is not true or false is refused by name
    bad = SandboxSpec(sandbox_id="sbx_run_t08", image="i", egress="no")
    with pytest.raises(SandboxSpecError, match="egress"):
        bad.validate()


def test_the_shipped_allowlist_names_hosts_only_and_each_of_the_three_kinds(tmp_path: Path) -> None:
    listed = read_allowlist(EGRESS / "allowlist.txt")

    assert listed and all(ALLOWLIST_NAME.match(name) for name in listed)
    assert len(set(listed)) == len(listed)
    assert "api.anthropic.com" in listed and "github.com" in listed and "pypi.org" in listed
    # No dot-form: `.github.com` covered the Pages front door (raw.github.com, pages.github.com),
    # and through it a tunnel's Host header reaches any `*.github.io` site, which anyone can open
    # (the review's round 2). The GitHub hosts a task needs are named one by one.
    assert not any(name.startswith(".") for name in listed)


@pytest.mark.parametrize(
    "line",
    [
        "https://example.com",
        "example.com:443",
        "example.com/path",
        "*.example.com",
        "example..com",
        "-example.com",
        "10.208.0.2",
        "example.com,evil.example",
        "user@example.com",
    ],
)
def test_the_allowlist_refuses_what_is_not_a_host_name(tmp_path: Path, line: str) -> None:
    path = tmp_path / "list.txt"
    path.write_text(f"# a comment\n\npypi.org\n{line}\n")

    with pytest.raises(SandboxPolicyError, match="allowlist"):
        read_allowlist(path)


def test_the_allowlist_is_lower_case_names_with_comments_and_no_narrowing_duplicates(
    tmp_path: Path,
) -> None:
    path = tmp_path / "list.txt"
    path.write_text("# the model API\nAPI.Anthropic.COM\n\n.github.com\n")
    assert read_allowlist(path) == ("api.anthropic.com", ".github.com")

    path.write_text("github.com\n.github.com\n")  # squid ignores the narrower one with a warning
    with pytest.raises(SandboxPolicyError, match="github.com"):
        read_allowlist(path)
    path.write_text("pypi.org\npypi.org\n")
    with pytest.raises(SandboxPolicyError, match="twice"):
        read_allowlist(path)


# The words.
def test_every_os_level_tier_s_words_carry_the_network_and_the_proxy_variables() -> None:
    for containment in (Containment.GVISOR, Containment.ROOTLESS_SECCOMP, Containment.KATA):
        words = create_argv("docker", NAME, _spec(), containment, SECCOMP_PROFILE, egress=_rule({}))

        assert words[words.index("--network") + 1] == _rule({}).network
        for name, value in _rule({}).variables().items():
            assert words.count("--env") == 8  # home and tmpdir, and the proxy's six
            assert f"{name}={value}" in words


def test_with_no_rules_the_words_say_no_network_and_carry_no_variable() -> None:
    for rules in (None, NO_EGRESS):
        words = create_argv(
            "docker", NAME, _spec(), Containment.GVISOR, SECCOMP_PROFILE, egress=rules
        )

        assert words[words.index("--network") + 1] == "none"
        assert all(not word.startswith(tuple(name + "=" for name in VARIABLES)) for word in words)


def test_an_evaluation_sandbox_keeps_no_network_whatever_the_rules() -> None:
    words = create_argv(
        "docker",
        NAME,
        _spec(egress=False),
        Containment.GVISOR,
        SECCOMP_PROFILE,
        egress=_rule({}),
    )

    assert words[words.index("--network") + 1] == "none"
    assert all(not word.startswith(tuple(name + "=" for name in VARIABLES)) for word in words)


def test_the_words_never_name_a_way_out_but_the_proxy() -> None:
    words = " ".join(
        create_argv("docker", NAME, _spec(), Containment.GVISOR, SECCOMP_PROFILE, egress=_rule({}))
    )

    assert words.count("10.208.0.2:3128") == 4  # the two spellings of each proxy variable
    assert "--dns" not in words and "--add-host" not in words and "--network-alias" not in words


# The runtime.
# The runtime: the network is asked of the engine, and three things are read of its answer.
def _network(
    *,
    internal: bool = True,
    subnet: str = "10.208.0.0/24",
    holders: tuple[str, ...] = ("10.208.0.2",),
) -> dict:
    """The engine's record of a network: whether it is internal, its subnet, and the addresses its
    running containers hold (the review of round 1: a name alone says none of these)."""
    return {
        "Internal": internal,
        "IPAM": {"Config": [{"Subnet": subnet}]},
        "Containers": {
            f"container-{n}": {"Name": f"c{n}", "IPv4Address": f"{address}/24"}
            for n, address in enumerate(holders)
        },
    }


def test_a_sandbox_is_not_made_where_the_engine_has_not_the_network() -> None:
    cli = Engine(runtimes=("runc", "runsc"))
    runtime = ContainerRuntime(engine="docker", seccomp=SECCOMP_PROFILE, run=cli, egress=_rule({}))

    with pytest.raises(SandboxUnavailable, match="kroker-sandbox") as refused:
        runtime.ensure(_spec())
    assert "docker compose" in str(refused.value) and SANDBOX_EGRESS_ENV in str(refused.value)
    assert "--env-file .env.prod" in str(refused.value)
    assert [
        c[1] for c in cli.calls if c[1] == "create"
    ] == []  # nothing was made before the refusal


def test_where_a_stack_named_the_network_otherwise_the_refusal_names_it() -> None:
    # The review's round 2: the engine names a network after its compose project, and a worker
    # told another name refused every sandbox while the proxy was up and healthy; its refusal
    # said to start the proxy. The refusal names the network the stack did make.
    cli = Engine(runtimes=("runc", "runsc"), labelled=("acme_kroker-sandbox",))
    runtime = ContainerRuntime(engine="docker", seccomp=SECCOMP_PROFILE, run=cli, egress=_rule({}))

    with pytest.raises(SandboxUnavailable) as refused:
        runtime.ensure(_spec())

    said = str(refused.value)
    assert (
        "this engine has no network named kroker-prod_kroker-sandbox; the engine has "
        "acme_kroker-sandbox, which a compose stack made (the engine names a network after its "
        "compose project)" in said
    )
    assert SANDBOX_NETWORK_ENV in said
    assert [c[1] for c in cli.calls if c[1] == "create"] == []


def test_where_many_stacks_named_their_networks_the_refusal_names_three_and_counts_the_rest() -> (
    None
):
    # The review's round 3: every network compose labelled is listed, other projects' test stacks
    # included, so the sentence could run on. Three names and a count: enough to act on.
    cli = Engine(
        runtimes=("runc", "runsc"),
        labelled=tuple(f"stack{n}_kroker-sandbox" for n in range(1, 6)),
    )
    runtime = ContainerRuntime(engine="docker", seccomp=SECCOMP_PROFILE, run=cli, egress=_rule({}))

    with pytest.raises(SandboxUnavailable) as refused:
        runtime.ensure(_spec())

    assert (
        "the engine has stack1_kroker-sandbox, stack2_kroker-sandbox and stack3_kroker-sandbox, "
        "and 2 more, which compose stacks made" in str(refused.value)
    )


@pytest.mark.parametrize(
    ("network", "trouble"),
    [
        (_network(internal=False), "not internal"),
        (_network(subnet="10.9.0.0/24"), "not in the subnet"),
        (_network(holders=()), "no running container"),
        (_network(holders=("10.208.0.3",)), "no running container"),
    ],
    ids=[
        "a network that is not internal",
        "the address outside the subnet",
        "nobody on it",
        "the address held by another",
    ],
)
def test_a_network_that_is_not_what_the_egress_needs_is_refused_by_what_is_wrong(
    network: dict, trouble: str
) -> None:
    # Each measured by the review of round 1: a network of the right name let a sandbox straight
    # out; a stopped proxy was reported there; a sandbox took the proxy's own address.
    cli = Engine(runtimes=("runc", "runsc"), networks={_rule({}).network: network})
    runtime = ContainerRuntime(engine="docker", seccomp=SECCOMP_PROFILE, run=cli, egress=_rule({}))

    with pytest.raises(SandboxUnavailable, match=trouble):
        runtime.ensure(_spec())
    assert [c[1] for c in cli.calls if c[1] == "create"] == []


def test_where_the_engine_has_the_network_the_sandbox_is_made_on_it() -> None:
    cli = Engine(runtimes=("runc", "runsc"), networks={_rule({}).network: _network()})
    runtime = ContainerRuntime(engine="docker", seccomp=SECCOMP_PROFILE, run=cli, egress=_rule({}))

    spec = _spec()

    sandbox = runtime.ensure(spec)

    assert sandbox.tier is SandboxTier.CONTAINER
    asked = next(
        call
        for call in cli.calls
        if call[1] == "create" and call[call.index("--name") + 1] == NAME_PREFIX + spec.sandbox_id
    )
    assert asked[asked.index("--network") + 1] == _rule({}).network


def test_the_refusal_is_one_sentence_for_the_tier_and_the_doctor_and_names_the_env_file() -> None:
    said = egress_refusal("kroker-sandbox", "nobody holds the proxy's address on it")

    assert said.startswith("nobody holds the proxy's address on it.")
    assert (
        "docker compose --env-file .env.prod -f docker-compose.prod.yml up -d sandbox-egress"
        in said
    )
    assert f"{SANDBOX_EGRESS_ENV}=none" in said
    # and by what a worker is told the network's name (the review's round 2)
    assert f"{SANDBOX_NETWORK_ENV}" in said


def test_a_bare_runtime_asks_for_no_network_and_only_the_policy_s_gives_the_egress(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The review's simpler cut: the environment is read in one place, the policy's runtime_for.
    monkeypatch.setenv(SANDBOX_EGRESS_ENV, "allowlist")
    monkeypatch.setenv(SANDBOX_NETWORK_ENV, "from-the-environment")

    assert ContainerRuntime(run=Engine()).egress is None
    assert runtime_for("container").egress.network == "from-the-environment"


def test_the_worker_reads_the_egress_at_boot_beside_the_tier() -> None:
    source = (ROOT / "src" / "sdlc" / "worker.py").read_text()
    boot = source.index("check_sandbox_tier()\n")

    assert "egress_rules()" in source[boot : boot + 400]


_STAND_IN = """
import socket
try:
    socket.create_connection(("ADDRESS", 8000), timeout=5)
    print("CONNECTED")
except OSError as error:
    print(type(error).__name__)
"""

REACH = r"""
import os, socket, ssl, urllib.error, urllib.request
def fetch(url):
    try:
        return f"{urllib.request.urlopen(url, timeout=30).status}"
    except urllib.error.HTTPError as error:
        return f"HTTPError {error.code}"
    except Exception as error:
        return f"{type(error).__name__}: {error}"
def connect_line(host_port):
    # every CONNECT is answered 200; whether the tunnel then lives is the proxy's answer
    host, port = os.environ["HTTPS_PROXY"].split("//")[1].split(":")
    socket_ = socket.create_connection((host, int(port)), timeout=10)
    ask = f"CONNECT {host_port} HTTP/1.1\r\nHost: {host_port}\r\n\r\n"
    socket_.sendall(ask.encode())
    status = socket_.recv(400).split(b"\r\n")[0].decode()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        context.wrap_socket(socket_, server_hostname=host_port.rsplit(":", 1)[0])
    except (ssl.SSLError, OSError) as error:
        return f"{status} | ended: {type(error).__name__}"
    return f"{status} | TLS up"
print("listed   https://__LISTED__/simple/ ->", fetch("https://__LISTED__/simple/"))
print("unlisted https://__UNLISTED__/ ->", fetch("https://__UNLISTED__/"))
print("plain    http://__LISTED__/ ->", fetch("http://__LISTED__/"))
print("address  CONNECT 140.82.121.4:443 ->", connect_line("140.82.121.4:443"))
print("port     CONNECT __LISTED__:22 ->", connect_line("__LISTED__:22"))
try:
    socket.create_connection(("1.1.1.1", 443), timeout=4)
    print("direct   1.1.1.1:443 -> CONNECTED")
except OSError as error:
    print("direct   1.1.1.1:443 ->", type(error).__name__)
print("names    getaddrinfo __LISTED__ ->", end=" ")
try:
    socket.getaddrinfo("__LISTED__", 443); print("resolved")
except OSError as error:
    print(type(error).__name__)
"""


def _reach(runtime: object, sandbox: object) -> str:
    result = runtime.exec(
        sandbox,
        ["python3", "-c", REACH.replace("__LISTED__", LISTED).replace("__UNLISTED__", UNLISTED)],
    )
    return result.stdout


@pytest.mark.docker
def test_docker_a_sandbox_reaches_what_is_listed_and_nothing_else(
    egress_stack: Egress,
    sandbox_image: str,
    needs_gvisor: None,
    unique_id: str,
    no_leftover_sandboxes: list[str],
) -> None:
    # Measured three ways before the design (runc, gVisor, Kata), and held here through the tier.
    spec = SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=_spec().limits)
    no_leftover_sandboxes += [
        f"kroker-sandbox-{unique_id}",
        f"kroker-sandbox-{unique_id}-reference",
    ]
    runtime = ContainerRuntime(egress=egress_stack)

    said = _reach(runtime, runtime.ensure(spec))

    assert "listed   https://pypi.org/simple/ -> 200" in said, said
    # Every CONNECT is answered 200 (the proxy reads the first TLS message before it decides),
    # and a refused one ends at that message: urllib reports the TLS handshake that failed.
    assert "unlisted https://example.com/ -> URLError: <urlopen error [SSL:" in said
    assert "plain    http://pypi.org/ -> HTTPError 403" in said
    assert (
        "address  CONNECT 140.82.121.4:443 -> HTTP/1.1 200 Connection established | ended:" in said
    )
    assert "port     CONNECT pypi.org:22 -> HTTP/1.1 200 Connection established | ended:" in said
    assert "direct   1.1.1.1:443 -> OSError" in said
    assert "names    getaddrinfo pypi.org -> gaierror" in said  # no resolver reaches the outside


@pytest.mark.docker
def test_docker_under_kata_a_sandbox_reaches_what_is_listed_and_nothing_else(
    egress_stack: Egress,
    sandbox_image: str,
    needs_kata: None,
    unique_id: str,
    no_leftover_sandboxes: list[str],
) -> None:
    spec = SandboxSpec(
        sandbox_id=unique_id,
        image=sandbox_image,
        limits=SandboxLimits(cpus=1, memory_mb=128, pids=128, disk_mb=32),
    )
    no_leftover_sandboxes += [
        f"kroker-sandbox-{unique_id}",
        f"kroker-sandbox-{unique_id}-reference",
    ]
    runtime = MicrovmRuntime(egress=egress_stack)

    said = _reach(runtime, runtime.ensure(spec))

    assert "listed   https://pypi.org/simple/ -> 200" in said, said
    assert "unlisted https://example.com/ -> URLError: <urlopen error [SSL:" in said
    assert "direct   1.1.1.1:443 -> OSError" in said


@pytest.mark.docker
def test_docker_each_refusal_is_on_the_proxy_s_log(
    egress_stack: Egress,
    sandbox_image: str,
    needs_gvisor: None,
    unique_id: str,
    no_leftover_sandboxes: list[str],
) -> None:
    spec = SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=_spec().limits)
    no_leftover_sandboxes += [
        f"kroker-sandbox-{unique_id}",
        f"kroker-sandbox-{unique_id}-reference",
    ]
    runtime = ContainerRuntime(egress=egress_stack)
    sandbox = runtime.ensure(spec)
    _reach(runtime, sandbox)
    time.sleep(2)  # the proxy writes a tunnel's line when the tunnel closes

    log = subprocess.run(
        ["docker", "logs", proxy_container(egress_stack)], capture_output=True, text=True
    )
    refused = refusals(log.stdout + log.stderr)
    # this sandbox's lines only (its address on the network), not the module's shared log
    record = json.loads(
        subprocess.run(
            ["docker", "inspect", f"kroker-sandbox-{unique_id}"],
            capture_output=True,
            text=True,
        ).stdout
    )[0]
    address = record["NetworkSettings"]["Networks"][egress_stack.network]["IPAddress"]
    mine = [d for d in refused if d.client == address]

    assert {d.destination for d in mine} >= {
        "example.com:443",
        "http://pypi.org/",  # plain HTTP: refused before any name is looked at
        "140.82.121.4:443",
        "pypi.org:22",
    }
    # plain HTTP is answered 403 there and then; a tunnel is answered 200, and ended
    plain = [d for d in mine if d.method != "CONNECT"]
    tunnels = [d for d in mine if d.method == "CONNECT"]
    assert plain and all(d.code == 403 for d in plain)
    assert tunnels and all(d.code == 200 and d.bump == "terminate" for d in tunnels)
    assert all("healthcheck" not in d.destination for d in decisions(log.stdout + log.stderr))


@pytest.mark.docker
def test_docker_an_evaluation_sandbox_has_no_network_at_all(
    needs_engine: None, sandbox_image: str, unique_id: str, no_leftover_sandboxes: list[str]
) -> None:
    spec = SandboxSpec(
        sandbox_id=unique_id, image=sandbox_image, limits=_spec().limits, egress=False
    )
    name = f"kroker-sandbox-{unique_id}"
    no_leftover_sandboxes += [name, name + "-reference"]
    runtime = ContainerRuntime(egress=Egress(network="unused", address="10.208.0.2"))
    sandbox = runtime.ensure(spec)
    record = json.loads(
        subprocess.run(["docker", "inspect", name], capture_output=True, text=True).stdout
    )[0]
    said = runtime.exec(
        sandbox,
        ["python3", "-c", REACH.replace("__LISTED__", LISTED).replace("__UNLISTED__", UNLISTED)],
    )

    assert record["HostConfig"]["NetworkMode"] == "none"
    assert not any(
        word.startswith(tuple(name + "=" for name in VARIABLES)) for word in record["Config"]["Env"]
    )
    # no proxy, no resolver: the name does not resolve, and no route exists behind it
    assert (
        "listed   https://pypi.org/simple/ -> URLError: <urlopen error [Errno -3] Temporary "
        "failure in name resolution>" in said.stdout
    )


@pytest.mark.docker
def test_docker_the_network_is_internal_and_the_proxy_its_only_other_member(
    egress_stack: Egress,
) -> None:
    network = json.loads(
        subprocess.run(
            ["docker", "network", "inspect", egress_stack.network], capture_output=True, text=True
        ).stdout
    )[0]
    proxy = json.loads(
        subprocess.run(
            ["docker", "inspect", proxy_container(egress_stack)], capture_output=True, text=True
        ).stdout
    )[0]

    assert network["Internal"] is True
    assert list(network["Containers"]) == [proxy["Id"]]
    assert set(proxy["NetworkSettings"]["Networks"]) == {
        egress_stack.network,
        # the engine's own name for the door network
        f"{egress_stack.network.removesuffix('_kroker-sandbox')}_kroker-egress",
    }


@pytest.mark.docker
def test_docker_the_proxy_heals_and_its_health_check_leaves_no_refusal(
    egress_stack: Egress,
) -> None:
    deadline = time.monotonic() + 75
    status = ""
    while time.monotonic() < deadline:
        status = subprocess.run(
            [
                "docker",
                "inspect",
                "--format",
                "{{.State.Health.Status}}",
                proxy_container(egress_stack),
            ],
            capture_output=True,
            text=True,
        ).stdout.strip()
        if status == "healthy":
            break
        time.sleep(4)
    log = subprocess.run(
        ["docker", "logs", proxy_container(egress_stack)], capture_output=True, text=True
    )

    assert status == "healthy"
    assert not [d for d in decisions(log.stdout + log.stderr) if "healthcheck" in d.destination]


@pytest.mark.docker
def test_docker_where_the_engine_has_not_the_network_the_tier_refuses_by_name(
    needs_engine: None, sandbox_image: str, unique_id: str
) -> None:
    runtime = ContainerRuntime(
        egress=Egress(network=f"kroker-sandbox-absent-{unique_id}", address="10.208.0.2")
    )

    with pytest.raises(SandboxUnavailable, match=f"kroker-sandbox-absent-{unique_id}") as refused:
        runtime.ensure(
            SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=_spec().limits)
        )
    assert "docker compose" in str(refused.value)


TUNNELS = r"""
import os, socket, ssl
host, port = os.environ["HTTPS_PROXY"].split("//")[1].split(":")
def tunnel(asked, server_name):
    s = socket.create_connection((host, int(port)), timeout=20)
    s.sendall(f"CONNECT {asked}:443 HTTP/1.1\r\nHost: {asked}:443\r\n\r\n".encode())
    status = s.recv(400).split(b"\r\n")[0].decode()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        t = ctx.wrap_socket(s, server_hostname=server_name)
    except (ssl.SSLError, OSError) as error:
        return f"{status} | ended: {type(error).__name__}"
    with t:
        t.sendall(f"GET / HTTP/1.1\r\nHost: {server_name}\r\nConnection: close\r\n\r\n".encode())
        return f"{status} | TLS up: {t.recv(200).split(b'\r\n')[0].decode(errors='replace')[:40]}"
print(
    "trick   asked api.openai.com, named www.cloudflare.com ->",
    tunnel("api.openai.com", "www.cloudflare.com"),
)
print("honest  asked and named pypi.org ->", tunnel("pypi.org", "pypi.org"))
print("no name asked pypi.org, named nothing ->", tunnel("pypi.org", None))
"""


@pytest.mark.docker
def test_docker_the_proxy_is_the_same_process_after_all_it_refuses(
    egress_stack: Egress,
    sandbox_image: str,
    needs_gvisor: None,
    unique_id: str,
    no_leftover_sandboxes: list[str],
) -> None:
    # On the first OpenSSL configuration a refused CONNECT killed the proxy: every CONNECT is
    # answered 200, and one that http_access refused was then bumped for an error page, which
    # needs a signing certificate this proxy has not, and Squid died with every sandbox's way
    # out (measured, probes 14 and 14c: exit 139). A sandbox asks for all that is refused, with
    # the TLS message that was the trigger, then for a listed name: answered, by a proxy that
    # never restarted. And to no host it refused did the proxy connect (HIER_NONE on the line).
    spec = SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=_spec().limits)
    name = f"kroker-sandbox-{unique_id}"
    no_leftover_sandboxes += [name, name + "-reference"]

    def record(what: str) -> dict:
        asked = subprocess.run(["docker", "inspect", what], capture_output=True, text=True)
        return json.loads(asked.stdout)[0]

    before = record(proxy_container(egress_stack))
    runtime = ContainerRuntime(egress=egress_stack)
    sandbox = runtime.ensure(spec)
    said = _reach(runtime, sandbox)
    time.sleep(2)  # the proxy writes a tunnel's line when the tunnel closes
    after = record(proxy_container(egress_stack))
    address = record(name)["NetworkSettings"]["Networks"][egress_stack.network]["IPAddress"]
    log = subprocess.run(
        ["docker", "logs", proxy_container(egress_stack)], capture_output=True, text=True
    )
    ended = [
        line
        for line in (log.stdout + log.stderr).splitlines()
        if f" {address} " in line and "bump=[terminate]" in line
    ]

    # the triggers: a refused CONNECT, then a first TLS message on it
    assert (
        "address  CONNECT 140.82.121.4:443 -> HTTP/1.1 200 Connection established | ended:" in said
    ), said
    assert "unlisted https://example.com/ -> URLError: <urlopen error [SSL:" in said, said
    assert after["State"]["Running"] is True and after["RestartCount"] == 0
    assert before["State"]["StartedAt"] == after["State"]["StartedAt"]
    assert _reach(runtime, sandbox).count("listed   https://pypi.org/simple/ -> 200") == 1
    assert ended and all(" HIER_NONE/- " in line for line in ended)


@pytest.mark.docker
def test_docker_a_tunnel_that_names_another_host_than_the_one_it_asked_for_is_ended_and_logged(
    egress_stack: Egress,
    sandbox_image: str,
    needs_gvisor: None,
    unique_id: str,
    no_leftover_sandboxes: list[str],
) -> None:
    # The review's round 1, C1: a CONNECT tunnel was let by its name and was then opaque, so
    # through api.openai.com (Cloudflare's) a sandbox reached www.cloudflare.com, 200 and TLS
    # up on the stock image (measured, probe 8). Now the tunnel ends, and the log alone says
    # which name it carried.
    spec = SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=_spec().limits)
    name = f"kroker-sandbox-{unique_id}"
    no_leftover_sandboxes += [name, name + "-reference"]
    runtime = ContainerRuntime(egress=egress_stack)

    said = runtime.exec(runtime.ensure(spec), ["python3", "-c", TUNNELS]).stdout
    time.sleep(2)  # the proxy writes a tunnel's line when the tunnel closes
    log = subprocess.run(
        ["docker", "logs", proxy_container(egress_stack)], capture_output=True, text=True
    )
    record = json.loads(
        subprocess.run(["docker", "inspect", name], capture_output=True, text=True).stdout
    )[0]
    address = record["NetworkSettings"]["Networks"][egress_stack.network]["IPAddress"]
    mine = [
        (d.destination, d.sni, d.bump, d.denied)
        for d in decisions(log.stdout + log.stderr)
        if d.client == address
    ]

    def line(head: str) -> str:
        return next(word for word in said.splitlines() if word.startswith(head))

    assert " 200 " in line("trick") and "ended:" in line("trick"), said
    assert "TLS up" in line("honest"), said
    # the name asked for, the name carried, and the tunnel ended: a refusal, on the log
    assert ("api.openai.com:443", "www.cloudflare.com", "terminate", True) in mine
    assert not [d for d in mine if d[1] == "www.cloudflare.com" and not d[3]]
    assert ("pypi.org:443", "pypi.org", "splice", False) in mine
    # The residual the owner took with the fix (the page names it): a first TLS message that
    # names no server reaches the host asked for, and nothing else.
    assert ("pypi.org:443", "-", "splice", False) in mine


BY_HOST = r"""
import os, socket, ssl
host, port = os.environ["HTTPS_PROXY"].split("//")[1].split(":")
def by_host(asked, named):
    s = socket.create_connection((host, int(port)), timeout=20)
    s.sendall(f"CONNECT {asked}:443 HTTP/1.1\r\nHost: {asked}:443\r\n\r\n".encode())
    status = s.recv(400).split(b"\r\n")[0].decode()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        t = ctx.wrap_socket(s, server_hostname=asked)
    except (ssl.SSLError, OSError) as error:
        return f"{status} | ended: {type(error).__name__}"
    with t:
        t.sendall(f"GET / HTTP/1.1\r\nHost: {named}\r\nConnection: close\r\n\r\n".encode())
        return f"{status} | {t.recv(400).split(b'\r\n')[0].decode(errors='replace')[:40]}"
for asked, named in (
    ("pypi.org", "www.fastly.com"),
    ("raw.githubusercontent.com", "octocat.github.io"),
    ("objects.githubusercontent.com", "octocat.github.io"),
    ("api.openai.com", "www.cloudflare.com"),
):
    print(asked, "asked and named, Host", named, "->", by_host(asked, named))
"""


@pytest.mark.docker
def test_docker_the_second_residual_is_on_two_edges_as_the_page_says(
    egress_stack: Egress,
    sandbox_image: str,
    needs_gvisor: None,
    unique_id: str,
    no_leftover_sandboxes: list[str],
) -> None:
    # The page's second thing a server-name allowlist cannot hold, measured rather than assumed
    # (the reviews' rounds 2 and 3): inside a spliced tunnel that carries a listed server name, the
    # Host header picks another tenant of the same edge, on Fastly's edge and on GitHub's. The day
    # this row fails, an edge has changed its answer: the page's second thing changes with it.
    spec = SandboxSpec(sandbox_id=unique_id, image=sandbox_image, limits=_spec().limits)
    name = f"kroker-sandbox-{unique_id}"
    no_leftover_sandboxes += [name, name + "-reference"]
    runtime = ContainerRuntime(egress=egress_stack)

    said = runtime.exec(runtime.ensure(spec), ["python3", "-c", BY_HOST]).stdout

    def line(head: str) -> str:
        return next(word for word in said.splitlines() if word.startswith(head))

    for asked in ("pypi.org", "raw.githubusercontent.com", "objects.githubusercontent.com"):
        assert " | HTTP/1.1 200" in line(asked), said
    # an edge that holds its tenants: the model APIs' and the npm registry's
    assert " 403" in line("api.openai.com"), said


@pytest.mark.docker
def test_docker_the_sandbox_reaches_nothing_of_a_stand_in_for_the_system_zone(
    egress_stack: Egress, needs_engine: None, unique_id: str, no_leftover_sandboxes: list[str]
) -> None:
    # No row held the separation from kroker-internal and from the host (the review of round 1):
    # it holds by the engine's own rules. A second network of this row's own, with a listener on
    # it, stands in for the system zone; from the sandbox it is unreachable, by address.
    side = f"{egress_stack.network}-standin"
    listener = f"egress-standin-{unique_id}"
    name = f"kroker-sandbox-{unique_id}"
    no_leftover_sandboxes += [name, name + "-reference"]
    subprocess.run(
        ["docker", "network", "create", "--label", "kroker.probe=t208-egress", side],
        capture_output=True,
        text=True,
    )
    try:
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--name",
                listener,
                "--label",
                "kroker.probe=t208-egress",
                "--network",
                side,
                "kroker-sandbox:t205-test",
                "python3",
                "-m",
                "http.server",
                "8000",
                "--bind",
                "0.0.0.0",
            ],
            capture_output=True,
            text=True,
            timeout=180,
        )
        shown = subprocess.run(
            [
                "docker",
                "inspect",
                listener,
                "--format",
                "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
            ],
            capture_output=True,
            text=True,
        ).stdout.strip()
        runtime = ContainerRuntime(egress=egress_stack)
        sandbox = runtime.ensure(
            SandboxSpec(
                sandbox_id=unique_id, image="kroker-sandbox:t205-test", limits=_spec().limits
            )
        )
        asked = runtime.exec(
            sandbox,
            ["python3", "-c", _STAND_IN.replace("ADDRESS", shown)],
        )

        assert asked.stdout.strip() == "OSError", asked.stdout + asked.stderr
    finally:
        subprocess.run(["docker", "rm", "-f", listener], capture_output=True, text=True)
        subprocess.run(["docker", "network", "rm", side], capture_output=True, text=True)
