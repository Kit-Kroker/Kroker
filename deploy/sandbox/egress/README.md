# deploy/sandbox/egress

The one way out of a sandbox (027 T208, FR-PLT-023). The tiers themselves are described in
[`docs/operations/sandbox.md`](../../../docs/operations/sandbox.md).

## What is here

| File            | What it is                                                                                                                          |
| --------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `Dockerfile`    | The proxy's image: Ubuntu 24.04 by digest, with Squid's build against OpenSSL, by the version of its package. Built from this tree. |
| `entrypoint.sh` | The image's start: Squid's certificate database, in memory, then Squid in the foreground on `squid.conf`.                           |
| `squid.conf`    | The proxy's whole configuration. Squid is started on this file alone: the image's own allows every private network.                 |
| `allowlist.txt` | The destination names a sandbox may reach: the model API, the git host and the package mirror. This is the list of a deployment.    |

## Why the image is built here

A `CONNECT` tunnel is let by the name that was asked for and is then opaque. Through a listed name
that sits behind a shared edge (`api.openai.com` is Cloudflare's) a sandbox reached any host of
that edge, on no list: measured, the review of round 1 (200, and TLS up for `www.cloudflare.com`).
So the proxy reads the server name of the sandbox's first TLS message and holds it to the same
list. Only Squid's build with OpenSSL can do that; the GnuTLS build of the stock `ubuntu/squid`
image cannot (measured). No registry offers an OpenSSL build pinned, so the image is this tree's:

- `FROM ubuntu:24.04@sha256:…`: the base by digest.
- `squid-openssl=6.14-0ubuntu0.24.04.5`, `squid-common` at the same version: when the archive
  moves on, the build fails by name, and the pin moves in a reviewed change, not quietly at an
  install.

The compose names it as it names the kroker image, `ghcr.io/kit-kroker/kroker-sandbox-egress` at
`KROKER_IMAGE_TAG`, and builds it from `./deploy/sandbox/egress`. `install.sh` and `upgrade.sh`
build it in every mode but `--no-pull`, which needs it on the host and says so. **No workflow
publishes it yet**: until one does, the first install of a release has to be from the checkout.
Card filed.

## What a sandbox can and cannot do

The proxy is the compose service `sandbox-egress`, on two engine networks and only two.
`kroker-sandbox` is marked internal and holds the sandboxes; it has no route to anywhere, and the
engine's own DNS does not answer for the outside on it (measured: a direct connection is `Network
is unreachable` at once, and a name does not resolve). `kroker-egress` is the door to the internet.
The proxy is on neither `kroker-internal` nor the project's default network, so it reaches nothing
of the system zone, and a sandbox reaches nothing but the proxy.

**Every `CONNECT` is answered `200`.** On a port that reads TLS the proxy cannot refuse a tunnel
until it has seen the sandbox's first TLS message, and the sandbox sees `200`, and then the tunnel
lives or ends at that message. The status line proves nothing; the log says which.

| Asked for by a sandbox                                                         | What the proxy does                                                |
| ------------------------------------------------------------------------------ | ------------------------------------------------------------------ |
| a listed name, over TLS to 443, the first TLS message naming that name         | splices the tunnel (`bump=[splice]`); nothing is cached            |
| a name on no list, a listed name naming another host, an address, another port | terminates it (`bump=[terminate]`); the host is never connected to |
| plain HTTP of any kind, to any port                                            | `403` there and then                                               |
| a `CONNECT`, then bytes that are not TLS                                    | closes it (`bump=[peek]`)                                          |
| a `CONNECT`, and then silence                                               | `200`, and the connection is held until the sandbox closes it             |

A tool that ignores the proxy variables reaches nothing at all: there is no route. A tunnel is
spliced: the proxy reads no byte of it and sends the destination nothing of its own, so the
sandbox's address is not passed on. (No plain request gets past `http_access` at all.)

**No rule of `http_access` may refuse a `CONNECT`.** One that does is bumped by Squid, to show an
error page, which needs a signing certificate this proxy has not and must not have: Squid dies on
the spot, with every sandbox's way out (measured: exit 139, twice). So `http_access` refuses
everything that is not a `CONNECT`, and a `CONNECT` is decided in the `ssl_bump` steps. Of each
refusal, the host is never connected to (the log line says `HIER_NONE`). `tests/sandbox/
test_egress_proxy.py` holds every word of that block, and an engine row asks a sandbox for all of
it and then for a listed name, on a proxy that never restarted.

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

## Changing what may be reached

Edit `allowlist.txt` for the deployment (one name a line; `.example.com` covers its subdomains) and
restart the proxy. `src/sdlc/sandbox/policy.py` has `read_allowlist()`, which refuses what is not a
host name: it is what the rows hold the shipped list with; nothing under `src/` reads the file at
run time, the proxy does. The list is read twice by the proxy, as the name asked for and as the
server name of the TLS message, from the one file.

## Reading refusals

Every decision is on the access log, written to the container's own output:

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml logs --no-log-prefix sandbox-egress | grep -E 'TCP_DENIED|NONE_NONE'
```

Every line names the time, the sandbox's address on the internal network, what it asked for, and
`sni=[…] bump=[…]`: the server name it sent and what the proxy did. A refusal is:

- `TCP_DENIED/403`: plain HTTP;
- `NONE_NONE/200 … bump=[terminate]`: a tunnel the proxy ended (a name on no list, another host
  named, an address, another port, the connection ceiling);
- `NONE_NONE/200 … bump=[peek]`: a `CONNECT` on which no TLS ever came, closed;
- `NONE_NONE/400` and `NONE_NONE/501`: a request the proxy could not parse (the userinfo and
  address tricks). The review of round 1 found a `grep TCP_DENIED` dropping every one of these.

A line:

```
1798116074.048      0 10.208.0.3 NONE_NONE/200 0 CONNECT example.com:443 - HIER_NONE/- - sni=[example.com] bump=[terminate]
```

`policy.decisions()` and `policy.refusals()` read these lines, with or without the prefix that
`docker compose logs` puts on them (AS-PLT-07: every attempt that is not allowed fails and is
logged). A line names a sandbox by its address on the network, which the engine hands out again:
reading a refusal per task is T209's or T216's.

The engine's health check asks, from the proxy's own loopback and in plain HTTP, for TLS's own
port, and must be answered `403`: a plain request is refused by its method alone, before any name
or port is looked at, so `403` proves that the proxy is up, on its port, and refusing what is not
a tunnel. It cannot prove the list is loaded (every `CONNECT` is answered `200`). That line, and
no other, stays off the log.

## Room

Every refusal is a log line and a sandbox can make five hundred a second; one sandbox held 715
tunnels before the proxy ran out of descriptors for the others (the review of round 1). The proxy
has 16,384 descriptors (the compose's `ulimits` and `max_filedescriptors`), two a tunnel, and a
client may hold at most 4,096 tunnels that send a TLS message (`maxconn`, held in the steps: the
next is terminated and logged): no one sandbox takes more than half from the others. Two can. Squid has no limit per task
without an external helper; that is T209's. A tunnel on which nothing passes for 30 minutes is
closed (`read_timeout`: measured, at 21.8 seconds against 20); the store log is off; and the
engine keeps at most 20 MB × 3 of the proxy's log. `client_lifetime` is not set: measured, it
ends neither a made tunnel nor a `CONNECT` that waits.

**A `CONNECT` that is answered `200` and then says nothing holds its connection until the client
closes it.** No time limit of this file ends one (measured: 90 seconds against a `client_lifetime`
of 45), **and the 4,096 ceiling does not count it**: the ceiling is looked at when a TLS message
comes. A sandbox can take the proxy's descriptors with silent `CONNECT`s alone (measured by the
review of round 2: 20,371 accepted in 24 seconds, the proxy warning it was running out of file
descriptors). A limit per task, or on a sandbox's own descriptors, is what bounds it: card
filed.

## The addresses

| Variable | Default | What it is |
| --- | --- | --- |
| `KROKER_SANDBOX_SUBNET` | `10.208.0.0/24` | The internal network's subnet. Choose one no other network on the host uses. |
| `KROKER_SANDBOX_EGRESS_ADDRESS` | `10.208.0.2` | The proxy's address on it; the sandboxes' `HTTPS_PROXY` names it. |
| `KROKER_SANDBOX_EGRESS_NETWORK` | `kroker-prod_kroker-sandbox` | The engine network the sandboxes and the proxy share, as a worker is told it. The engine names a network after its compose project: `<project>_kroker-sandbox`. This default is the compose file's own project; under another project (`KROKER_COMPOSE_PROJECT`) set it to `<that project>_kroker-sandbox`. |

The compose reads the first two; a worker reads all three through `policy.egress_rules()`. The
proxy's address has one name for both (`KROKER_SANDBOX_EGRESS_ADDRESS`): the review of round 1 found
two, with nothing to check that they agreed. A worker and the compose must agree on the subnet,
and on the network's name. A worker told another name than the engine gives refuses every
sandbox by name while the proxy is up and healthy: the tier and the doctor's row name the network
the stack did make, and `install.sh` and `upgrade.sh` read that the two names agree before
anything is started (the review of round 2 found a default that did not follow the engine).
With `KROKER_SANDBOX_EGRESS=none` a worker's sandboxes have no network at all (the dev stack sets
it: it has no proxy); an evaluation sandbox has none whatever the deployment says
(`SandboxSpec(egress=False)`, FR-PLT-024).

Before a sandbox is made the tier asks the engine three things of the network and refuses by name on
any `no`: that it is internal, that the proxy's address is in its subnet, and that a running
container holds that address. The doctor's row "sandbox runtimes" asks the same and says what it
found. The refusal is written once (`runtime.egress_refusal`), for both.

## One sandbox can reach another

Every sandbox shares the one network, and on a bridge network a container reaches the others
(measured). The bridge's own switch for inter-container traffic, `enable_icc=false`, cuts the proxy
off with them (measured). Closing the side means a network of each sandbox's own with the proxy on
it: the rules are one runtime's (`Egress(network=…, address=…)`), so that is T209's to build with
the sandbox per code task. Until then a task's sandbox can reach another task's sandbox directly,
not through the proxy and not logged.

## Not measured

The Sysbox tier's inner containers were not run here (no host of this project had Sysbox). They
leave through the outer sandbox's network, so the proxy is their way out too, but an inner container
is given no proxy variables of its own. And the proxy was measured on one host, with Docker 29 and
the engine's compose (the probes 13 to 17 of the task, 2026-12-24): a later Squid may answer a
`CONNECT` otherwise, and the rows of `tests/sandbox/test_egress.py` would say so.
