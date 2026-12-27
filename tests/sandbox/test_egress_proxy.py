"""027 T208 (stage BE-2): what the egress proxy is (FR-PLT-023).

The proxy's image, its configuration, its place in the compose file, and the two scripts that
build its image: read from the tree, with no engine. Its access log too, as the worker
reads it. What a sandbox is given, and the rows that ask real sandboxes, are in
``test_egress.py``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from sdlc.sandbox.policy import decisions, refusals

ROOT = Path(__file__).resolve().parents[2]
EGRESS = ROOT / "deploy" / "sandbox" / "egress"
COMPOSE = ROOT / "docker-compose.prod.yml"
EXAMPLE = ROOT / ".env.prod.example"
PROXY_IMAGE = "ghcr.io/kit-kroker/kroker-sandbox-egress:${KROKER_IMAGE_TAG:-latest}"
SCRIPTS = ("install.sh", "upgrade.sh")


# The proxy's configuration.
def _said() -> list[str]:
    """The proxy's configuration without its comments: one directive a line."""
    lines = (EGRESS / "squid.conf").read_text().splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def test_the_squid_configuration_lets_only_connect_past_http_access() -> None:
    # Every CONNECT is answered 200 on an ssl-bump port (the proxy reads the first TLS message
    # before it can decide), and one that http_access refuses is then bumped, to show an error
    # page, which needs a signing certificate this proxy has not: Squid dies on the spot, with
    # every sandbox's way out (measured, probes 14 and 14c: exit 139). So no rule there may
    # refuse a CONNECT: each carries !CONNECT, or stands behind the allow. Everything that is
    # not a CONNECT, plain HTTP of any kind, is refused there with 403.
    said = _said()
    access = [line for line in said if line.startswith("http_access ")]

    assert access == [
        "http_access deny !CONNECT",
        "http_access allow CONNECT",
        "http_access deny all",
    ]
    assert "acl CONNECT method CONNECT" in said and "acl SSL_ports port 443" in said
    # the port is looked at in the steps, by the port of TLS alone: nothing else names a port
    assert not any(line.startswith("acl Safe_ports") for line in said)
    assert any(line.startswith("acl numeric url_regex") for line in said)
    assert "cache deny all" in said and "forwarded_for delete" in said
    assert "access_log none healthcheck" in said


def test_the_room_the_proxy_has_is_written_once() -> None:
    # The review's round 1: one sandbox held 715 tunnels and the proxy ran out of descriptors.
    # A tunnel takes two descriptors and a client may hold 4,096 connections: half. A tunnel on
    # which nothing passes for 30 minutes is closed by read_timeout (measured, probe 18: 21.8
    # seconds against 20); client_lifetime ends nothing here (the same probe: 75 seconds against
    # 20), so it is not set.
    said = _said()

    assert "max_filedescriptors 16384" in said
    assert "acl too_many maxconn 4096" in said
    assert "read_timeout 30 minutes" in said
    assert "cache_store_log none" in said
    assert not any(line.startswith("client_lifetime") for line in said)


def test_the_list_s_comment_says_what_naming_the_hosts_did_and_did_not_do() -> None:
    # The review's round 3: the allowlist's own comment said the GitHub half was closed. It says
    # what the five hosts took off the list, and that the residual stays through two of them.
    comment = " ".join(
        line for line in (EGRESS / "allowlist.txt").read_text().splitlines() if line.startswith("#")
    )

    assert "does not close" in comment
    assert "raw.githubusercontent.com" in comment
    assert " closed" not in comment


def test_the_allowlist_the_proxy_reads_is_the_one_shipped() -> None:
    assert 'dstdomain "/etc/squid/allowlist.txt"' in (EGRESS / "squid.conf").read_text()
    assert (EGRESS / "README.md").is_file()


def test_the_proxy_holds_a_tunnel_to_the_list_at_every_step() -> None:
    # A CONNECT is answered 200 before anything is looked at, so the tunnel is decided in the
    # steps, each before anything is spliced (measured, probes 15 and 16):
    #   - the ceiling of connections (a CONNECT refused by http_access would kill the proxy);
    #   - a port but 443: a listed name is reachable on no other port;
    #   - an address: dstdomain looks one up backwards, and 140.82.121.4 is GitHub's, whose
    #     .github.com is on a list of that shape;
    #   - the name asked for AND the server name of the first TLS message: a tunnel is let by
    #     the name asked for and is then opaque, so through api.openai.com (Cloudflare's) a
    #     sandbox reached www.cloudflare.com (the review of round 1, C1: 200 and TLS up);
    #   - everything else is terminated, and the host is never connected to (HIER_NONE).
    # There is no step 3: no rule at step 2 stares or bumps, so none is ever reached (the
    # review's round 2). A rule at step 1 does nothing for the port or the address (measured,
    # probe 15), and a rule without its step, or an http_access rule at step 2, lets the trick
    # through (the review's probes 10 to 12).
    said = _said()
    bump = [line for line in said if line.startswith("ssl_bump ")]

    assert "http_port 3128 ssl-bump" in said
    assert 'acl allowed_sni ssl::server_name "/etc/squid/allowlist.txt"' in said
    assert "acl too_many maxconn 4096" in said
    assert bump == [
        "ssl_bump peek step1",
        "ssl_bump terminate step2 too_many",
        "ssl_bump terminate step2 !SSL_ports",
        "ssl_bump terminate step2 numeric",
        "ssl_bump splice step2 allowed allowed_sni",
        "ssl_bump terminate step2",
    ]
    assert not any("step3" in line or "SslBump3" in line for line in said)
    # every named refusal comes before the splice, and the splice is without neither of its lists
    assert sum("terminate" in rule for rule in bump[:4]) == 3
    assert " allowed allowed_sni" in bump[4]
    # Squid starts its certificate helpers whatever the rules say, and dies without the database
    assert (
        "sslcrtd_program /usr/lib/squid/security_file_certgen -s /run/squid/ssl_db -M 4MB" in said
    )


def test_every_access_line_names_the_server_name_and_what_the_proxy_did_at_it() -> None:
    # A tunnel that is refused and one that is made answer the sandbox alike, 200; then the
    # first ends and the second does not. The log alone tells them apart (measured, probe 12).
    said = _said()
    formats = [line for line in said if line.startswith("logformat ")]

    assert len(formats) == 1 and formats[0].split()[1] == "kroker"
    assert formats[0].endswith("sni=[%tls::>sni] bump=[%ssl::bump_mode]")
    assert "access_log stdio:/dev/stdout kroker" in said  # the container's own log: docker logs
    assert "cache_log stdio:/dev/stderr" in said


def test_only_the_health_check_s_own_refusal_is_kept_off_the_log() -> None:
    # The review's round 1: kept off by what was asked for, a sandbox's own line for that name
    # would have gone with it. It is kept off by who asks, and nothing reaches the proxy from
    # its own loopback but the proxy.
    said = _said()

    assert [line for line in said if line.startswith("acl healthcheck ")] == [
        "acl healthcheck src 127.0.0.1"
    ]
    assert "access_log none healthcheck" in said


def test_the_image_is_ubuntu_by_digest_with_squid_s_openssl_build_pinned() -> None:
    # The GnuTLS build, the stock image's, reads no server name inside a tunnel (measured); the
    # OpenSSL build is Ubuntu's package. The base is pinned by digest and Squid by its version:
    # a newer package is a deliberate change here, not a quiet one at install time.
    dockerfile = (EGRESS / "Dockerfile").read_text()
    froms = re.findall(r"(?m)^FROM (\S+)", dockerfile)
    # one logical RUN line: the continuation is a backslash at the end of a line
    install = re.search(r"apt-get install ([^&]+)", " ".join(dockerfile.splitlines()))

    assert len(froms) == 1 and re.fullmatch(r"ubuntu:24\.04@sha256:[0-9a-f]{64}", froms[0])
    assert install is not None
    packages = install.group(1).split()
    squid = [package for package in packages if package.startswith("squid")]
    assert squid and all(re.fullmatch(r"squid[\w-]*=\d[\w.+:~-]*", package) for package in squid)
    assert (
        len({package.split("=")[1] for package in squid}) == 1
    )  # one version, however many packages
    assert "squid" not in {package.split("=")[0] for package in squid}  # the GnuTLS build
    users = re.findall(r"(?m)^USER (\S+)", dockerfile)
    assert users and users[-1] == "proxy"  # uid 13, the compose's tmpfs names it too
    # mounted, not baked: a deployment edits either without a build (what the file copies is all)
    assert re.findall(r"(?m)^(?:COPY|ADD) (.+)$", dockerfile) == [
        "entrypoint.sh /usr/local/bin/entrypoint.sh"
    ]
    assert re.search(r"(?m)^COPY entrypoint\.sh ", dockerfile)
    assert re.search(r'(?m)^ENTRYPOINT \["/usr/local/bin/entrypoint\.sh"\]', dockerfile)


def test_the_image_starts_squid_on_this_configuration_alone_after_its_certificate_database() -> (
    None
):
    # Squid wants the database even to splice a tunnel, and dies without it (measured, the
    # review's probes 11 and 12); /run is memory (the compose's tmpfs), so it is made at each
    # start. -N: in the foreground and no children; -f: this file alone; -C: no signal caught,
    # so the engine's stop ends it at once.
    script = (EGRESS / "entrypoint.sh").read_text()
    done = [line.strip() for line in script.splitlines()]
    done = [line for line in done[1:] if line and not line.startswith("#")]

    assert script.startswith("#!/bin/sh\n") and os.access(EGRESS / "entrypoint.sh", os.X_OK)
    assert "set -eu" in done
    assert "/usr/lib/squid/security_file_certgen -c -s /run/squid/ssl_db -M 4MB" in done
    assert done[-1] == "exec /usr/sbin/squid -N -f /etc/squid/squid.conf -NYC"
    assert "pebble" not in script  # the stock image's start keeps the log to itself (measured)


# The compose file.
def _service() -> dict:
    return yaml.safe_load(COMPOSE.read_text())["services"]["sandbox-egress"]


def _networks() -> dict:
    return yaml.safe_load(COMPOSE.read_text())["networks"]


def test_the_sandbox_network_is_internal_with_a_fixed_subnet_and_the_egress_one_is_the_door() -> (
    None
):
    networks = _networks()

    assert networks["kroker-sandbox"]["internal"] is True
    assert (
        networks["kroker-sandbox"]["ipam"]["config"][0]["subnet"]
        == "${KROKER_SANDBOX_SUBNET:-10.208.0.0/24}"
    )
    assert "name" not in networks["kroker-sandbox"]  # the engine names it after its project
    assert not (networks["kroker-egress"] or {}).get("internal")


def test_the_proxy_is_on_two_networks_only_and_never_on_the_system_zone() -> None:
    service = _service()

    assert set(service["networks"]) == {"kroker-sandbox", "kroker-egress"}
    assert (
        service["networks"]["kroker-sandbox"]["ipv4_address"]
        == "${KROKER_SANDBOX_EGRESS_ADDRESS:-10.208.0.2}"
    )
    assert "ports" not in service


def test_the_proxy_image_is_built_from_the_tree_as_the_worker_image_is() -> None:
    # The proxy must read the server name a sandbox sends inside a CONNECT tunnel, and only
    # Squid's OpenSSL build can (measured; the review of round 1, C1). No registry offers one
    # pinned, so the image is this tree's, built as the kroker image is and named as it is.
    service = _service()

    assert service["image"] == PROXY_IMAGE
    assert service["build"] == {"context": "./deploy/sandbox/egress"}
    assert "entrypoint" not in service and "command" not in service  # the image's own start


def test_the_proxy_runs_with_the_least_the_engine_can_leave_it() -> None:
    # Measured on the image before it came into the tree (the review's probes 9 and 12): Squid
    # starts, and holds the list, under all of this. /run is memory: the certificate database
    # Squid makes at each start is nothing a sandbox sees, and nothing outlives the container.
    service = _service()

    assert service["read_only"] is True
    assert service["cap_drop"] == ["ALL"]
    assert service["security_opt"] == ["no-new-privileges:true"]
    assert [mounted.split(":")[0] for mounted in service["tmpfs"]] == ["/run/squid"]
    assert service["restart"] == "unless-stopped"
    # A tunnel takes two descriptors and a sandbox may hold 4,096 connections (squid.conf): the
    # engine's ceiling is the one the proxy asks it for, and both are written once, here in mind.
    assert service["ulimits"]["nofile"] == {"soft": 16384, "hard": 16384}
    assert "max_filedescriptors 16384" in _said()
    assert set(service["volumes"]) == {
        "./deploy/sandbox/egress/squid.conf:/etc/squid/squid.conf:ro",
        "./deploy/sandbox/egress/allowlist.txt:/etc/squid/allowlist.txt:ro",
    }


def test_the_proxy_heals_on_a_health_check_that_proves_it_is_up_and_refusing() -> None:
    # A CONNECT proves nothing (every one is answered 200), and a plain request is refused by
    # its method alone, before any name or port is looked at. So the check proves exactly this:
    # the proxy is up, on its port, and refusing what is not a tunnel. It asks in plain HTTP for
    # TLS's own port, so that it would also notice plain HTTP let through to 443. It cannot prove
    # the list is loaded; only a sandbox's tunnel can (the review's round 2).
    test = _service()["healthcheck"]["test"]
    asked = " ".join(test)

    assert "GET http://healthcheck.invalid:443/" in asked
    assert "CONNECT" not in asked
    # and it is Perl that compiles: a health check that cannot run reports unhealthy (the one
    # typo of this pass was caught by the engine row alone, at the cost of a whole stack)
    if shutil.which("perl") is None:
        pytest.skip("the check's text is Perl; perl is not on this host")
    checked = subprocess.run(
        ["perl", "-c", "-MIO::Socket", "-e", test[-1].replace("$$", "$")],
        capture_output=True,
        text=True,
    )
    assert checked.stderr.strip().endswith("syntax OK"), checked.stderr


def test_the_example_names_the_variables_of_both_the_compose_and_the_worker() -> None:
    for name in (
        "KROKER_SANDBOX_SUBNET",
        "KROKER_SANDBOX_EGRESS_ADDRESS",
    ):
        assert f"{name}=" in EXAMPLE.read_text()


def test_the_worker_s_default_network_is_the_name_the_engine_gives_it() -> None:
    # The review's round 2: when the fixed `name` of round 1 went, the engine began to name the
    # network after the compose project, and the worker's default and the example stayed behind.
    # An install that followed the example refused every sandbox by name, its proxy healthy.
    from sdlc.sandbox.policy import EGRESS_NETWORK, SANDBOX_NETWORK_ENV

    if shutil.which("docker") is None:
        pytest.skip("needs the engine's compose")
    if subprocess.run(["docker", "compose", "version"], capture_output=True).returncode != 0:
        pytest.skip("needs the engine's compose")
    shown = subprocess.run(
        [
            "docker",
            "compose",
            "-p",
            "kroker-prod",
            "-f",
            str(COMPOSE),
            "config",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
    )

    assert shown.returncode == 0, shown.stderr[-300:]
    named = json.loads(shown.stdout)["networks"]["kroker-sandbox"]["name"]
    assert named == EGRESS_NETWORK
    assert f"{SANDBOX_NETWORK_ENV}={named}\n" in EXAMPLE.read_text()


def test_both_scripts_build_the_proxy_image_unless_nothing_is_to_be_fetched() -> None:
    # The image is this tree's and no registry has it (egress/README.md): a run that pulls, or
    # one that builds, makes it too, or the stack's `up --no-build --pull never` has nothing to
    # start the proxy with. --no-pull promises to fetch nothing, so there it must be on the host.
    for name in SCRIPTS:
        text = (ROOT / "deploy" / "scripts").joinpath(name).read_text()
        # the arms of `case $MODE in`, each up to its own `;;` (their depth differs by the script)
        branches = re.split(r"\n\s+;;\n", re.split(r"\n\s+pull\)\n", text, maxsplit=1)[1])
        pull, build, none = branches[0], branches[1], branches[2]

        assert "compose build --quiet sandbox-egress" in pull, name
        assert "compose build --quiet migrate sandbox-egress" in build, name
        assert 'docker image inspect "$EGRESS_IMAGE"' in none, name


def test_both_scripts_refuse_where_the_workers_are_told_another_network_than_the_engine_names() -> (
    None
):
    # The engine names the sandboxes' network after the compose project, and a worker is told it
    # by KROKER_SANDBOX_EGRESS_NETWORK: told another name, it refuses every sandbox while the
    # proxy is up and healthy (the review's round 2). Both scripts read the two names before
    # anything is started, and refuse by both.
    for name in SCRIPTS:
        text = (ROOT / "deploy" / "scripts").joinpath(name).read_text()

        assert "envvar KROKER_SANDBOX_EGRESS_NETWORK" in text, name
        assert "from sdlc.sandbox.policy import EGRESS_NETWORK" in text, name
        assert "/^networks:/{f=1;next} f && /^  kroker-sandbox:/{g=1;next}" in text, name
        assert '"$WORKER_NETWORK" != "$ENGINE_NETWORK"' in text, name
        # and the message says where the name came from: the file, or the image's own default
        assert "the image's default" in text, name

    upgrade = (ROOT / "deploy" / "scripts" / "upgrade.sh").read_text()

    # and the way back for the proxy's image is printed in its own right (the review's round 2)
    assert 'if [ -n "$ROLLBACK" ] || [ -n "$EGRESS_ROLLBACK" ]; then' in upgrade
    assert '[ -z "$EGRESS_ROLLBACK" ] || printf' in upgrade


def test_the_page_names_what_a_tunnel_with_no_server_name_reaches() -> None:
    # The owner's decision on C1: a tunnel whose first TLS message names no server is let to the
    # host it asked for and to nothing else. The page says so beside the guarantee.
    page = (ROOT / "docs" / "operations" / "sandbox.md").read_text()
    egress = page.split("## Egress: what a sandbox may reach", 1)[1].split("\n## ", 1)[0]

    assert "names no server" in egress


def test_the_page_says_there_are_two_things_the_proxy_cannot_hold() -> None:
    # The review's round 2: the page said "one thing", and measured a second. Its round 3: the
    # GitHub half of the second was said closed, and two of the five hosts named sit on the same
    # front door as the Pages hostnames. The page says the second thing on both edges, by name.
    page = (ROOT / "docs" / "operations" / "sandbox.md").read_text()
    egress = page.split("## Egress: what a sandbox may reach", 1)[1].split("\n## ", 1)[0]
    second = egress.split("The second:", 1)[1].split("\n\n", 1)[0]

    assert "**Two things the proxy cannot hold.**" in egress
    for name in ("pypi.org", "raw.githubusercontent.com", "objects.githubusercontent.com"):
        assert name in second, name
    assert "octocat.github.io" in second and "www.fastly.com" in second
    # the list's change took hostnames off it; it did not close this
    assert "does not close" in second
    assert "is closed" not in second and "closes every" not in egress
    assert "gist.github.com" in second


def test_the_readme_says_the_second_residual_on_both_edges() -> None:
    readme = (EGRESS / "README.md").read_text()
    second = readme.split("The second:", 1)[1].split("\n\n", 1)[0]

    for name in ("pypi.org", "raw.githubusercontent.com", "objects.githubusercontent.com"):
        assert name in second, name
    assert "does not close" in second
    assert "**One thing" not in readme


# The proxy's access log, as the worker reads it.
# Lines of the proxy's access log as the engine shows them (probe 16, the review of round 2).
DENIED = (
    "1798116074.059      0 10.208.0.3 TCP_DENIED/403 3366 GET http://pypi.org/ - HIER_NONE/- "
    "text/html sni=[-] bump=[-]\n"
)
TUNNEL = (
    "1798116073.501    109 10.208.0.3 TCP_TUNNEL/200 23748 CONNECT pypi.org:443 - "
    "HIER_DIRECT/151.101.0.223 - sni=[pypi.org] bump=[splice]\n"
)


# The proxy's log.
def test_every_line_of_the_access_log_is_a_decision_and_a_refusal_is_named() -> None:
    log = "2026/12/24 02:00:42| Processing Configuration File\n" + TUNNEL + DENIED + "noise\n"

    parsed = decisions(log)
    refused = refusals(log)

    assert [(d.method, d.destination, d.code, d.client) for d in parsed] == [
        ("CONNECT", "pypi.org:443", 200, "10.208.0.3"),
        ("GET", "http://pypi.org/", 403, "10.208.0.3"),
    ]
    assert [(d.destination, d.code) for d in refused] == [("http://pypi.org/", 403)]
    assert parsed[0].when == 1798116073.501


def test_a_denial_by_the_proxy_itself_is_a_refusal_even_with_another_status() -> None:
    log = "1.0 0 10.208.0.3 TCP_DENIED/403 0 GET http://github.com/ - HIER_NONE/- text/html\n"

    assert [d.destination for d in refusals(log)] == ["http://github.com/"]


# The proxy's log: every refusal, and a tunnel's server name.
PARSED_TRICK = (
    "1798082675.536      0 10.253.207.3 NONE_NONE/400 1793 - pypi.org@140.82.121.4:443 - "
    "HIER_NONE/- text/html\n"
)


REFUSED_NAME = (
    "1798085979.062      2 172.17.0.1 NONE_NONE/200 0 CONNECT api.openai.com:443 - HIER_NONE/- - "
    "sni=[www.cloudflare.com] bump=[terminate]\n"
)


ACCEPTED_NAME = (
    "1798085863.242    299 172.17.0.1 TCP_TUNNEL/200 23747 CONNECT pypi.org:443 - "
    "HIER_DIRECT/151.101.0.223 - "
    "sni=[pypi.org] bump=[splice]\n"
)


def test_a_line_of_the_compose_log_with_its_prefix_is_read() -> None:
    # `docker compose logs` opens each line with "<service>  | " (the review of round 1: the
    # README's own command produced what the reader could not parse).
    prefixed = "sandbox-egress-1  | " + DENIED

    assert [d.destination for d in refusals(prefixed)] == ["http://pypi.org/"]


def test_a_refusal_the_proxy_answers_400_or_501_is_read() -> None:
    # The review of round 1 found 35 of 94 refusals unread: the parsing tricks, the most
    # adversarial class.
    refused = refusals(PARSED_TRICK + DENIED + TUNNEL)

    assert [d.destination for d in refused] == ["pypi.org@140.82.121.4:443", "http://pypi.org/"]


def test_a_tunnel_that_never_came_to_tls_is_recorded_and_is_no_refusal() -> None:
    # A CONNECT answered 200 on which no TLS ever came ends in `bump=[peek]`: the proxy closed it
    # because bytes came that were not TLS (measured, probe 16), or the sandbox closed it itself
    # (measured by the review of round 2: 34 of 86 lines, a CONNECT closed at once). The log
    # cannot tell the two apart, so it is no refusal: nothing was asked of any host. It is kept,
    # marked, for whoever reads a task's tunnels.
    closed = (
        "1798116074.057      0 10.208.0.3 NONE_NONE/200 0 CONNECT pypi.org:22 - HIER_NONE/- - "
        "sni=[-] bump=[peek]\n"
    )

    (record, *rest) = decisions(closed + TUNNEL)

    assert (record.destination, record.bump, record.before_tls, record.denied) == (
        "pypi.org:22",
        "peek",
        True,
        False,
    )
    assert [d.destination for d in rest] == ["pypi.org:443"]
    assert [d.destination for d in refusals(closed + REFUSED_NAME)] == ["api.openai.com:443"]


def test_a_tunnel_refused_at_its_server_name_is_a_refusal_not_its_acceptance_line() -> None:
    acceptance = ACCEPTED_NAME.replace("TCP_TUNNEL/200 23747", "NONE_NONE/200 0").replace(
        "HIER_DIRECT/151.101.0.223", "HIER_NONE/-"
    )
    parsed = decisions(REFUSED_NAME + acceptance + ACCEPTED_NAME)

    assert [(d.destination, d.sni, d.bump, d.denied) for d in parsed] == [
        ("api.openai.com:443", "www.cloudflare.com", "terminate", True),
        ("pypi.org:443", "pypi.org", "splice", False),
    ]
